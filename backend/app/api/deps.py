"""Shared route dependencies: require a logged-in user."""

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.database.session import get_db
from app.models.user import User
from app.services import user_service

# auto_error=False so we return our own consistent 401 message.
bearer_scheme = HTTPBearer(
    auto_error=False,
    description="Paste the access_token returned by /api/auth/login.",
)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Use in a route as: current_user: User = Depends(get_current_user)"""
    if credentials is None:
        raise _unauthorized("Not authenticated.")

    subject = decode_access_token(credentials.credentials)
    if subject is None or not subject.isdigit():
        raise _unauthorized("Invalid or expired token.")

    user = user_service.get_user(db, int(subject))
    if user is None or not user.is_active:
        raise _unauthorized("Invalid or expired token.")
    return user
