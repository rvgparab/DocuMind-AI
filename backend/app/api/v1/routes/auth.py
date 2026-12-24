"""Authentication endpoints: register, login, logout, and current user."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_auth, get_current_user
from app.core.config import settings
from app.core.rate_limit import rate_limit_auth
from app.db.session import get_db
from app.models.auth_session import AuthSession
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest, UserPublic
from app.schemas.common import APIResponse
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _set_auth_cookies(
    response: Response,
    *,
    raw_session_token: str,
    raw_csrf_token: str,
) -> None:
    """Attach HttpOnly session cookie and readable CSRF cookie to the response."""
    secure_flag = settings.cookie_secure_effective
    max_age = settings.session_max_age_seconds

    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_session_token,
        max_age=max_age,
        httponly=True,
        secure=secure_flag,
        samesite=settings.cookie_samesite,
        path="/",
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=raw_csrf_token,
        max_age=max_age,
        httponly=False,
        secure=secure_flag,
        samesite=settings.cookie_samesite,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    """Expire both session and CSRF cookies in the browser."""
    secure_flag = settings.cookie_secure_effective
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        secure=secure_flag,
        samesite=settings.cookie_samesite,
    )
    response.delete_cookie(
        key=settings.csrf_cookie_name,
        path="/",
        secure=secure_flag,
        samesite=settings.cookie_samesite,
    )


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=APIResponse[UserPublic],
    summary="Register a new user account",
)
def register(
    payload: RegisterRequest,
    _rate_limit: None = Depends(rate_limit_auth),
    db: Session = Depends(get_db),
) -> APIResponse[UserPublic]:
    """Create a new user account with securely hashed password."""
    user = AuthService.register_user(db, payload)
    return APIResponse(
        success=True,
        message="User registered successfully",
        data=UserPublic.model_validate(user),
    )


@router.post(
    "/login",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[UserPublic],
    summary="Authenticate user and start cookie session",
)
def login(
    payload: LoginRequest,
    response: Response,
    _rate_limit: None = Depends(rate_limit_auth),
    db: Session = Depends(get_db),
) -> APIResponse[UserPublic]:
    """Verify credentials, create a server-side session, and set secure cookies."""
    user, raw_session_token, raw_csrf_token = AuthService.login_user(db, payload)
    _set_auth_cookies(
        response,
        raw_session_token=raw_session_token,
        raw_csrf_token=raw_csrf_token,
    )
    return APIResponse(
        success=True,
        message="Login successful",
        data=UserPublic.model_validate(user),
    )


@router.post(
    "/logout",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[None],
    summary="Invalidate current session and clear cookies",
)
def logout(
    response: Response,
    auth: tuple[AuthSession, User] = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> APIResponse[None]:
    """Revoke the server-side session in SQLite and clear authentication cookies."""
    auth_session, _ = auth
    AuthService.logout_session(db, auth_session)
    _clear_auth_cookies(response)
    return APIResponse(
        success=True,
        message="Logged out successfully",
        data=None,
    )


@router.get(
    "/me",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[UserPublic],
    summary="Get currently authenticated user",
)
def get_me(current_user: User = Depends(get_current_user)) -> APIResponse[UserPublic]:
    """Return the authenticated user's profile."""
    return APIResponse(
        success=True,
        message="Current user retrieved successfully",
        data=UserPublic.model_validate(current_user),
    )
