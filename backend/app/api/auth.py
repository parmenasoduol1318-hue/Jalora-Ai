from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, rate_limit
from app.auth.security import (
    create_access_token,
    create_refresh_token,
    create_totp_secret,
    hash_password,
    hash_refresh_token,
    provision_uri,
    verify_totp,
    verify_password,
)
from app.config import get_settings
from app.errors import AuthError, ConflictError
from app.models.refresh_token import PasswordResetToken, RefreshToken, new_id
from app.models.user import User
from app.schemas import (
    ChangePasswordRequest,
    DeleteAccountRequest,
    LoginRequest,
    MfaDisableRequest,
    MfaVerifyRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserOut,
)
from app.services.privacy import delete_account, delete_account_files, export_account
from app.services import credential_store

router = APIRouter(prefix="/api/auth", tags=["auth"])
REFRESH_COOKIE_NAME = "jalora_refresh"


def _create_token_pair(user: User, db: Session, response: Response) -> TokenResponse:
    """Generate an access + refresh token pair. The refresh token hash is
    persisted to the database; the raw refresh token is only sent as an
    HttpOnly cookie."""
    settings = get_settings()
    raw_refresh = create_refresh_token(user.id)
    hashed = hash_refresh_token(raw_refresh)
    expires_at = datetime.now(timezone.utc) + timedelta(
        days=settings.refresh_token_expire_days
    )
    session = RefreshToken(
        id=new_id(),
        user_id=user.id,
        token_hash=hashed,
        expires_at=expires_at,
    )
    db.add(session)
    db.commit()
    access = create_access_token(user.id, user.email, session_id=session.id)
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_refresh,
        max_age=settings.refresh_token_expire_days * 24 * 60 * 60,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        path="/api/auth",
    )
    return TokenResponse(
        access_token=access,
        refresh_token=None,
        user=UserOut.model_validate(user),
    )


@router.post("/register", response_model=TokenResponse, status_code=201)
def register(payload: RegisterRequest, request: Request, response: Response,
             db: Session = Depends(get_db)):
    rate_limit(request, "register")
    existing = db.scalar(select(User).where(User.email == payload.email.lower()))
    if existing:
        raise ConflictError("An account with this email already exists.", "EMAIL_TAKEN")
    user = User(
        email=payload.email.lower(),
        name=payload.name.strip(),
        password_hash=hash_password(payload.password),
        prefs={"memory_enabled": True, "locale": "en"},
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _create_token_pair(user, db, response)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, response: Response,
          db: Session = Depends(get_db)):
    rate_limit(request, "login")
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise AuthError("Invalid email or password.", "INVALID_CREDENTIALS")
    if not user.is_active:
        raise AuthError("This account is deactivated.", "USER_INACTIVE")
    prefs = user.prefs or {}
    if prefs.get("mfa_enabled"):
        encrypted_secret = prefs.get("mfa_secret")
        if not encrypted_secret:
            raise AuthError("MFA is enabled but no authenticator secret is available.", "MFA_NOT_CONFIGURED")
        try:
            secret = credential_store.fernet_decrypt(str(encrypted_secret))
        except credential_store.CredentialStoreError as exc:
            raise AuthError("MFA could not be verified.", "MFA_NOT_CONFIGURED") from exc
        if not payload.mfa_code:
            raise AuthError("An authenticator code is required.", "MFA_REQUIRED")
        if not verify_totp(secret, payload.mfa_code):
            raise AuthError("The authenticator code is invalid.", "MFA_INVALID")
    return _create_token_pair(user, db, response)


@router.get("/mfa")
def mfa_status(user: User = Depends(get_current_user)):
    prefs = user.prefs or {}
    return {
        "success": True,
        "enabled": bool(prefs.get("mfa_enabled", False)),
        "pending_setup": bool(prefs.get("mfa_pending_secret")),
    }


@router.post("/mfa/setup")
def mfa_setup(user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    prefs = dict(user.prefs or {})
    if prefs.get("mfa_enabled"):
        raise ConflictError("MFA is already enabled.", "MFA_ALREADY_ENABLED")
    secret = create_totp_secret()
    prefs["mfa_pending_secret"] = credential_store.fernet_encrypt(secret)
    user.prefs = prefs
    db.commit()
    return {
        "success": True,
        "secret": secret,
        "provision_uri": provision_uri(secret, user.email),
    }


@router.post("/mfa/verify")
def mfa_verify(payload: MfaVerifyRequest,
               user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    prefs = dict(user.prefs or {})
    encrypted_secret = prefs.get("mfa_pending_secret")
    if not encrypted_secret:
        raise AuthError("Start MFA setup before verifying a code.", "MFA_SETUP_REQUIRED")
    try:
        secret = credential_store.fernet_decrypt(str(encrypted_secret))
    except credential_store.CredentialStoreError as exc:
        raise AuthError("MFA setup could not be decrypted.", "MFA_SETUP_INVALID") from exc
    if not verify_totp(secret, payload.code):
        raise AuthError("The authenticator code is invalid.", "MFA_INVALID")
    prefs["mfa_enabled"] = True
    prefs["mfa_secret"] = encrypted_secret
    prefs.pop("mfa_pending_secret", None)
    user.prefs = prefs
    db.commit()
    return {"success": True, "enabled": True}


@router.post("/mfa/disable")
def mfa_disable(payload: MfaDisableRequest,
                user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    if not verify_password(payload.current_password, user.password_hash):
        raise AuthError("Current password is incorrect.", "INVALID_CREDENTIALS")
    prefs = dict(user.prefs or {})
    encrypted_secret = prefs.get("mfa_secret")
    if not prefs.get("mfa_enabled") or not encrypted_secret:
        raise AuthError("MFA is not enabled.", "MFA_NOT_ENABLED")
    try:
        secret = credential_store.fernet_decrypt(str(encrypted_secret))
    except credential_store.CredentialStoreError as exc:
        raise AuthError("MFA could not be verified.", "MFA_NOT_CONFIGURED") from exc
    if not verify_totp(secret, payload.code):
        raise AuthError("The authenticator code is invalid.", "MFA_INVALID")
    prefs.pop("mfa_enabled", None)
    prefs.pop("mfa_secret", None)
    prefs.pop("mfa_pending_secret", None)
    user.prefs = prefs
    db.commit()
    return {"success": True, "enabled": False}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, request: Request,
                    db: Session = Depends(get_db)):
    rate_limit(request, "forgot-password")
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    response: dict = {
        "success": True,
        "message": "If an account exists for this email, reset instructions are available.",
    }
    if user is None or not user.is_active:
        return response

    raw_token = create_refresh_token(user.id)
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=30)
    db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id)
        .where(PasswordResetToken.used_at.is_(None))
        .values(used_at=datetime.now(timezone.utc).replace(tzinfo=None))
    )
    db.add(PasswordResetToken(
        id=new_id(),
        user_id=user.id,
        token_hash=hash_refresh_token(raw_token),
        expires_at=expires_at,
    ))
    db.commit()
    if not get_settings().is_production:
        response["reset_token"] = raw_token
        response["delivery"] = "development-only-token-no-email-sent"
    else:
        response["delivery"] = "email-required"
    return response


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, request: Request,
                   db: Session = Depends(get_db)):
    rate_limit(request, "reset-password")
    token_hash = hash_refresh_token(payload.token)
    reset = db.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    )
    now = datetime.now(timezone.utc)
    if reset is None or reset.used_at is not None:
        raise AuthError("Reset token is invalid or already used.", "RESET_TOKEN_INVALID")
    expires = reset.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if now >= expires:
        raise AuthError("Reset token has expired.", "RESET_TOKEN_EXPIRED")

    user = db.get(User, reset.user_id)
    if user is None or not user.is_active:
        raise AuthError("Account not found or deactivated.", "USER_INACTIVE")
    user.password_hash = hash_password(payload.new_password)
    reset.used_at = now.replace(tzinfo=None)
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id)
        .where(RefreshToken.revoked.is_(False))
        .values(revoked=True)
    )
    db.commit()
    return {"success": True, "message": "Password reset. All sessions were revoked."}


@router.post("/refresh", response_model=TokenResponse)
def refresh(request: Request, response: Response,
            payload: RefreshRequest | None = None, db: Session = Depends(get_db)):
    rate_limit(request, "refresh")
    raw_token = (
        payload.refresh_token if payload and payload.refresh_token
        else request.cookies.get(REFRESH_COOKIE_NAME, "")
    )
    if not raw_token:
        raise AuthError("Invalid or expired refresh token.", "TOKEN_INVALID")
    stored = db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_refresh_token(raw_token))
        .where(RefreshToken.revoked.is_(False))
    )
    if stored is None:
        raise AuthError("Invalid or expired refresh token.", "TOKEN_INVALID")
    if stored.is_expired():
        stored.revoked = True
        db.commit()
        raise AuthError("Refresh token expired. Please log in again.", "TOKEN_EXPIRED")
    user = db.get(User, stored.user_id)
    if user is None or not user.is_active:
        raise AuthError("Account not found or deactivated.", "USER_INACTIVE")
    # Rotate the refresh secret in place so access tokens remain bound to the
    # same session while concurrent refresh requests cannot create new sessions.
    new_raw_token = create_refresh_token(user.id)
    expires_at = datetime.now(timezone.utc) + timedelta(
        days=get_settings().refresh_token_expire_days
    )
    rotated = db.execute(
        update(RefreshToken)
        .where(RefreshToken.id == stored.id)
        .where(RefreshToken.token_hash == hash_refresh_token(raw_token))
        .where(RefreshToken.revoked.is_(False))
        .values(
            token_hash=hash_refresh_token(new_raw_token),
            expires_at=expires_at,
        )
    )
    if rotated.rowcount != 1:
        db.rollback()
        raise AuthError("Invalid or expired refresh token.", "TOKEN_INVALID")
    db.commit()
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=new_raw_token,
        max_age=get_settings().refresh_token_expire_days * 24 * 60 * 60,
        httponly=True,
        secure=get_settings().is_production,
        samesite="lax",
        path="/api/auth",
    )
    return TokenResponse(
        access_token=create_access_token(user.id, user.email, session_id=stored.id),
        refresh_token=None,
        user=UserOut.model_validate(user),
    )


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    payload: RefreshRequest | None = None,
    db: Session = Depends(get_db),
):
    """Revoke this session's refresh and access tokens."""
    rate_limit(request, "logout")
    raw_token = request.cookies.get(REFRESH_COOKIE_NAME) or (
        payload.refresh_token if payload and payload.refresh_token else ""
    )
    if raw_token:
        stored = db.scalar(
            select(RefreshToken).where(
                RefreshToken.token_hash == hash_refresh_token(raw_token)
            )
        )
        if stored is not None and not stored.revoked:
            stored.revoked = True
            db.commit()
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        httponly=True,
        secure=get_settings().is_production,
        samesite="lax",
        path="/api/auth",
    )
    return {"success": True, "message": "Logged out successfully."}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Change the user's password and revoke all their refresh tokens (§74).

    The caller must present a valid access token.  After a password change
    every active refresh token for the user is revoked, forcing re-login
    everywhere.
    """
    rate_limit(request, "change-password")
    if not verify_password(payload.current_password, user.password_hash):
        raise AuthError("Current password is incorrect.", "INVALID_CREDENTIALS")
    user.password_hash = hash_password(payload.new_password)
    # Revoke all outstanding refresh tokens for this user.
    db.execute(
        RefreshToken.__table__.update()
        .where(RefreshToken.user_id == user.id)
        .where(RefreshToken.revoked.is_(False))
        .values(revoked=True)
    )
    db.commit()
    db.refresh(user)
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        httponly=True,
        secure=get_settings().is_production,
        samesite="lax",
        path="/api/auth",
    )
    return {"success": True, "message": "Password changed. All sessions revoked."}


@router.get("/export")
def export_account_data(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Export owner-scoped account data as a downloadable JSON document."""
    payload = export_account(db, user)
    return JSONResponse(
        content=payload,
        headers={
            "Content-Disposition": f'attachment; filename="jalora-data-{user.id}.json"',
        },
    )


@router.post("/delete-account")
def delete_account_data(
    payload: DeleteAccountRequest,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, user.password_hash):
        raise AuthError("Current password is incorrect.", "INVALID_CREDENTIALS")
    delete_account(db, user)
    db.commit()
    delete_account_files(user.id)
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        httponly=True,
        secure=get_settings().is_production,
        samesite="lax",
        path="/api/auth",
    )
    return {"success": True, "message": "Account and owned data deleted."}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return UserOut.model_validate(user)
