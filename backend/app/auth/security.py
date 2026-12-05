from __future__ import annotations

import hashlib
import secrets
import base64
import hmac
import struct
import time
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError, VerificationError

from app.config import get_settings
from app.errors import AuthError

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def create_access_token(
    user_id: str,
    email: str,
    session_id: str,
) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_expire_minutes),
        "iss": "jalora",
        "sid": session_id,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    try:
        return jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            issuer="jalora",
            options={"require": ["exp", "sub"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthError("Session expired. Please log in again.", "TOKEN_EXPIRED") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthError("Invalid or malformed session token.", "TOKEN_INVALID") from exc


# ---- refresh tokens (Phase L, sec 74) -------------------------------------

def hash_refresh_token(raw: str) -> str:
    """SHA-256 hex digest of a raw refresh token for server-side storage."""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def verify_refresh_token(raw: str, stored_hash: str) -> bool:
    """Constant-time comparison of a raw token against its stored hash."""
    return secrets.compare_digest(hash_refresh_token(raw), stored_hash)


def create_refresh_token(user_id: str, secret_key: str | None = None) -> str:
    """Generate a cryptographically-random raw refresh token.

    Returns the *raw* token (to send to the client).  The caller must
    hash it via ``hash_refresh_token`` before persisting.
    """
    return secrets.token_urlsafe(32)


def create_totp_secret(length: int = 20) -> str:
    return base64.b32encode(secrets.token_bytes(length)).decode("ascii").rstrip("=")


def totp_code(secret: str, *, for_time: int | None = None) -> str:
    cleaned = secret.strip().upper().replace(" ", "")
    padding = "=" * ((8 - len(cleaned) % 8) % 8)
    key = base64.b32decode(cleaned + padding, casefold=True)
    counter = (int(time.time()) if for_time is None else int(for_time)) // 30
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{binary % 1_000_000:06d}"


def verify_totp(secret: str, code: str, *, window: int = 1) -> bool:
    candidate = "".join(str(code).split())
    if not candidate.isdigit() or len(candidate) != 6:
        return False
    current = int(time.time()) // 30
    return any(
        secrets.compare_digest(totp_code(secret, for_time=(counter * 30)), candidate)
        for counter in range(current - window, current + window + 1)
    )


def provision_uri(secret: str, account_name: str, issuer: str = "Jalora") -> str:
    from urllib.parse import quote

    return (
        "otpauth://totp/"
        f"{quote(issuer)}:{quote(account_name)}"
        f"?secret={quote(secret)}&issuer={quote(issuer)}&algorithm=SHA1&digits=6&period=30"
    )
