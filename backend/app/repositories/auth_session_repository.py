"""SQLAlchemy repository for AuthSession persistence."""

from datetime import datetime

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.auth_session import AuthSession


class AuthSessionRepository:
    """Encapsulates SQLite queries for server-side cookie sessions."""

    @staticmethod
    def create(
        db: Session,
        *,
        user_id: str,
        session_token_hash: str,
        csrf_token_hash: str,
        expires_at: datetime,
    ) -> AuthSession:
        session_record = AuthSession(
            user_id=user_id,
            session_token_hash=session_token_hash,
            csrf_token_hash=csrf_token_hash,
            expires_at=expires_at,
        )
        db.add(session_record)
        db.commit()
        db.refresh(session_record)
        return session_record

    @staticmethod
    def get_by_token_hash(db: Session, session_token_hash: str) -> AuthSession | None:
        statement = (
            select(AuthSession)
            .options(joinedload(AuthSession.user))
            .where(AuthSession.session_token_hash == session_token_hash)
        )
        return db.scalar(statement)

    @staticmethod
    def revoke(
        db: Session,
        session_record: AuthSession,
        *,
        revoked_at: datetime,
    ) -> AuthSession:
        session_record.revoked_at = revoked_at
        db.add(session_record)
        db.commit()
        db.refresh(session_record)
        return session_record

    @staticmethod
    def prune_expired_and_revoked(db: Session, *, now: datetime) -> int:
        """Delete expired or revoked sessions in one short SQLite transaction."""
        result = db.execute(
            delete(AuthSession).where(
                or_(
                    AuthSession.expires_at <= now,
                    AuthSession.revoked_at.is_not(None),
                )
            )
        )
        db.commit()
        return int(result.rowcount or 0)
