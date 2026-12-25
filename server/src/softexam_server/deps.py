"""FastAPI shared dependencies (DB session, settings, optional/required JWT user)."""

from __future__ import annotations

from collections.abc import Generator

from fastapi import Depends, HTTPException, Request, status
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
