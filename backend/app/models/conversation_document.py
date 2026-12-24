"""SQLAlchemy ORM model linking conversations to selected documents."""

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.security import utc_now
from app.db.base import Base
from app.db.types import UTCDateTime


class ConversationDocument(Base):
    """Join table storing the owned documents scoped to a conversation."""

    __tablename__ = "conversation_documents"

    conversation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
    )
    document_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
        index=True,
    )
    added_at: Mapped[object] = mapped_column(UTCDateTime, nullable=False, default=utc_now)

    conversation = relationship("Conversation", back_populates="conversation_documents")
    document = relationship("Document", back_populates="conversation_documents")
