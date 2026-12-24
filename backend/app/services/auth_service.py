"""Authentication service handling registration, login, session verification, and logout."""

from datetime import datetime, timedelta

from fastapi import status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import AppException
from app.core.security import (
    ensure_utc,
    generate_opaque_token,
    hash_password,
    hash_token,
    run_dummy_password_check,
    utc_now,
    verify_password,
)
from app.models.auth_session import AuthSession
from app.models.user import User
from app.repositories.auth_session_repository import AuthSessionRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth import LoginRequest, RegisterRequest


class AuthService:
    """Coordinates user registration and cookie-backed session lifecycle."""

    @staticmethod
    def register_user(db: Session, payload: RegisterRequest) -> User:
        existing_user = UserRepository.get_by_email(db, payload.email)
        if existing_user is not None:
            raise AppException(
                status_code=status.HTTP_409_CONFLICT,
                error_code="EMAIL_ALREADY_EXISTS",
                message="An account with this email already exists",
            )

        # Compute password hash outside the short SQLite write transaction.
        password_hash = hash_password(payload.password)

        try:
            return UserRepository.create(
                db,
                full_name=payload.full_name,
                email=payload.email,
                password_hash=password_hash,
            )
        except IntegrityError as exc:
            db.rollback()
            raise AppException(
                status_code=status.HTTP_409_CONFLICT,
                error_code="EMAIL_ALREADY_EXISTS",
                message="An account with this email already exists",
            ) from exc

    @staticmethod
    def login_user(db: Session, payload: LoginRequest) -> tuple[User, str, str]:
        user = UserRepository.get_by_email(db, payload.email)
        if user is None:
            run_dummy_password_check(payload.password)
            raise AppException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                error_code="INVALID_CREDENTIALS",
                message="Invalid email or password",
            )

        if not verify_password(payload.password, user.password_hash):
            raise AppException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                error_code="INVALID_CREDENTIALS",
                message="Invalid email or password",
            )

        if not user.is_active:
            raise AppException(
                status_code=status.HTTP_403_FORBIDDEN,
                error_code="ACCOUNT_INACTIVE",
                message="This user account is inactive",
            )

        raw_session_token = generate_opaque_token(32)
        raw_csrf_token = generate_opaque_token(32)
        expires_at = utc_now() + timedelta(hours=settings.session_expire_hours)

        AuthSessionRepository.create(
            db,
            user_id=user.id,
            session_token_hash=hash_token(raw_session_token),
            csrf_token_hash=hash_token(raw_csrf_token),
            expires_at=expires_at,
        )
        return user, raw_session_token, raw_csrf_token

    @staticmethod
    def get_authenticated_session(
        db: Session,
        raw_session_token: str | None,
    ) -> tuple[AuthSession, User]:
        if not raw_session_token:
            raise AppException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                error_code="UNAUTHORIZED",
                message="Authentication required",
            )

        session_record = AuthSessionRepository.get_by_token_hash(
            db,
            hash_token(raw_session_token),
        )
        if session_record is None or session_record.revoked_at is not None:
            raise AppException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                error_code="UNAUTHORIZED",
                message="Invalid or expired session",
            )

        if ensure_utc(session_record.expires_at) <= utc_now():
            raise AppException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                error_code="UNAUTHORIZED",
                message="Invalid or expired session",
            )

        user = session_record.user
        if user is None or not user.is_active:
            raise AppException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                error_code="UNAUTHORIZED",
                message="Authentication required",
            )

        return session_record, user

    @staticmethod
    def logout_session(db: Session, session_record: AuthSession) -> None:
        if session_record.revoked_at is None:
            AuthSessionRepository.revoke(db, session_record, revoked_at=utc_now())

    @staticmethod
    def prune_stale_sessions(db: Session, *, now: datetime | None = None) -> int:
        """Remove expired or revoked sessions while leaving active sessions untouched."""
        return AuthSessionRepository.prune_expired_and_revoked(
            db,
            now=now if now is not None else utc_now(),
        )
