"""FastAPI dependencies for cookie session authentication and CSRF verification."""

from fastapi import Depends, Request, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import AppException
from app.core.security import constant_time_equals, hash_token
from app.db.session import get_db
from app.models.auth_session import AuthSession
from app.models.user import User
from app.services.auth_service import AuthService

UNSAFE_HTTP_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def validate_csrf_for_session(request: Request, auth_session: AuthSession) -> None:
    """Validate double-submit CSRF cookie and header bound to the active session."""
    if request.method.upper() not in UNSAFE_HTTP_METHODS:
        return

    csrf_cookie = request.cookies.get(settings.csrf_cookie_name)
    csrf_header = request.headers.get(settings.csrf_header_name)

    if not csrf_cookie or not csrf_header:
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="CSRF_VALIDATION_FAILED",
            message="CSRF token is missing",
        )

    if not constant_time_equals(csrf_cookie, csrf_header):
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="CSRF_VALIDATION_FAILED",
            message="CSRF token mismatch",
        )

    if not constant_time_equals(hash_token(csrf_header), auth_session.csrf_token_hash):
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="CSRF_VALIDATION_FAILED",
            message="CSRF token is invalid for this session",
        )


def get_current_auth(
    request: Request,
    db: Session = Depends(get_db),
) -> tuple[AuthSession, User]:
    """Authenticate the caller from the HttpOnly session cookie and verify CSRF on writes."""
    raw_session_token = request.cookies.get(settings.session_cookie_name)
    auth_session, user = AuthService.get_authenticated_session(db, raw_session_token)
    validate_csrf_for_session(request, auth_session)
    return auth_session, user


def get_current_user(
    auth: tuple[AuthSession, User] = Depends(get_current_auth),
) -> User:
    """Return the currently authenticated, active user for protected routes."""
    return auth[1]
