"""FastAPI shared dependencies (DB session, settings, optional/required JWT user)."""

from __future__ import annotations

from collections.abc import Generator
import hmac

from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from softexam_server.config import ServerSettings
from softexam_server.db import DatabaseManager
from softexam_server.models import User
from softexam_server.security import verify_access_token

bearer_scheme = HTTPBearer(auto_error=False)


def get_app_settings(request: Request) -> ServerSettings:
    return request.app.state.settings


def get_db_manager(request: Request) -> DatabaseManager:
    return request.app.state.db_manager


def get_db(db_manager: DatabaseManager = Depends(get_db_manager)) -> Generator[Session, None, None]:
    yield from db_manager.get_session()


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    settings: ServerSettings = Depends(get_app_settings),
) -> User | None:
    """Resolve authenticated User from Bearer JWT if present, else None (guest-friendly)."""
    if credentials is None or not credentials.credentials:
        return None
    try:
        claims = verify_access_token(credentials.credentials, secret=settings.jwt_secret)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired token: {exc}",
        ) from exc

    user = db.get(User, claims["sub"])
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found for token",
        )
    return user


def get_current_user(user: User | None = Depends(get_optional_user)) -> User:
    """Require an authenticated user for sync/reset/heatmap/notify endpoints."""
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required (Bearer JWT)",
        )
    return user


def require_admin(
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: ServerSettings = Depends(get_app_settings),
) -> str:
    """Require valid ADMIN_API_KEY via X-Admin-Key header or Authorization: Bearer <key>."""
    expected = (settings.admin_api_key or "").strip()
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin API key is not configured on server",
        )
    provided = (x_admin_key or "").strip()
    if not provided and credentials is not None:
        provided = (credentials.credentials or "").strip()
    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing Admin API key (provide X-Admin-Key or Bearer token)",
        )
    return "admin"
