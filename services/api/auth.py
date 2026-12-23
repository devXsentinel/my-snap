"""JWT authentication and role-based authorization for Admin and Guest sessions."""

from __future__ import annotations

import hmac
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from packages.mysnap_core.config import Settings
from packages.mysnap_core.db.models import GuestSession
from packages.mysnap_core.db.sqlite_repo import SQLiteMetadataStore

bearer_scheme = HTTPBearer(auto_error=False)


def create_access_token(
    *,
    subject: str,
    role: str,
    secret: str,
    expires_delta: timedelta,
    extra: dict[str, Any] | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, secret, algorithm="HS256")


def decode_token(token: str, secret: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, secret, algorithms=["HS256"])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Session token expired"
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authorization token"
        ) from exc


def verify_admin_credentials(username: str, password: str, settings: Settings) -> bool:
    u_ok = hmac.compare_digest(username.encode("utf-8"), settings.admin_username.encode("utf-8"))
    p_ok = hmac.compare_digest(password.encode("utf-8"), settings.admin_password.encode("utf-8"))
    return u_ok and p_ok


def get_db(request: Request) -> SQLiteMetadataStore:
    return request.app.state.db


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def require_admin(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    if creds is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Admin authentication required"
        )
    payload = decode_token(creds.credentials, settings.jwt_secret)
    if payload.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Administrator role required"
        )
    return payload


def require_guest_session(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_app_settings),
    db: SQLiteMetadataStore = Depends(get_db),
) -> GuestSession:
    if creds is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Guest session token required"
        )
    payload = decode_token(creds.credentials, settings.jwt_secret)
    if payload.get("role") != "guest":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Guest session token required"
        )
    session = db.get_guest_session(str(payload["sub"]))
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Guest session not found or revoked"
        )
    if session.expires_at < datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Guest session expired"
        )
    return session
