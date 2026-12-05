from __future__ import annotations

import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.auth.security import decode_access_token
from app.config import get_settings
from app.database.session import get_db
from app.errors import AuthError, BadRequestError, ForbiddenError
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.services.model_router import ModelRouter, get_model_router

__all__ = ["get_db", "get_current_user", "get_router", "rate_limit"]


def get_router() -> ModelRouter:
    return get_model_router()


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        raise AuthError("Missing bearer token.", "NO_TOKEN")
    return _user_from_access_token(header.removeprefix("Bearer ").strip(), db)


def get_current_user_for_asset(request: Request, db: Session = Depends(get_db)) -> User:
    """Authenticate read-only media requests from tags that cannot send headers."""
    header = request.headers.get("Authorization", "")
    token = header.removeprefix("Bearer ").strip() if header.startswith("Bearer ") else ""
    if not token and request.method == "GET":
        token = request.query_params.get("token", "")
    if not token:
        raise AuthError("Missing bearer token.", "NO_TOKEN")
    return _user_from_access_token(token, db)


def _user_from_access_token(token: str, db: Session) -> User:
    payload = decode_access_token(token)
    validate_access_token_session(payload, db)
    user = db.get(User, str(payload.get("sub", "")))
    if user is None or not user.is_active:
        raise AuthError("Account not found or deactivated.", "USER_INACTIVE")
    return user


def validate_access_token_session(payload: dict, db: Session) -> None:
    """Reject access tokens whose refresh-token session is no longer active."""
    session_id = payload.get("sid")
    if not isinstance(session_id, str) or not session_id:
        raise AuthError(
            "Session is no longer active. Please sign in again.",
            "SESSION_REVOKED",
        )
    session = db.get(RefreshToken, session_id)
    if (
        session is None
        or session.user_id != str(payload.get("sub", ""))
        or session.revoked
        or session.is_expired()
    ):
        raise AuthError(
            "Session is no longer active. Please sign in again.",
            "SESSION_REVOKED",
        )


# --- lightweight in-memory rate limiting (Phase 8 moves this to Redis) ------
_windows: dict[str, deque[float]] = defaultdict(deque)
_windows_lock = Lock()


def rate_limit(request: Request, key: str, limit_per_min: int | None = None) -> None:
    limit = limit_per_min or get_settings().rate_limit_auth_per_min
    if limit <= 0:
        return
    client = request.client.host if request.client else "unknown"
    bucket = f"{key}:{client}"
    now = time.monotonic()
    with _windows_lock:
        q = _windows[bucket]
        while q and now - q[0] > 60.0:
            q.popleft()
        if len(q) >= limit:
            raise ForbiddenError(
                "Too many requests. Please wait a moment and try again.", "RATE_LIMITED"
            )
        q.append(now)


def require_json_fields(data: dict, *fields: str) -> None:
    for f in fields:
        if not data.get(f):
            raise BadRequestError(f"Field '{f}' is required.", "MISSING_FIELD")
