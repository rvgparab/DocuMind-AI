"""SQLAlchemy ORM model for uploaded documents."""

import uuid

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.security import utc_now
from app.db.base import Base
from app.db.types import UTCDateTime


class Document(Base):
    """Metadata and processing status for an uploaded PDF owned by a single user."""

    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_name: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    processing_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="UPLOADED",
        index=True,
    )
    processing_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[object] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[object] = mapped_column(
        UTCDateTime,
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )

    user = relationship("User", back_populates="documents")
    pages = relationship(
        "DocumentPage",
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="DocumentPage.page_number",
    )
    chunks = relationship(
        "DocumentChunk",
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="DocumentChunk.chunk_index",
    )
    processing_jobs = relationship(
        "ProcessingJob",
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    conversation_documents = relationship(
        "ConversationDocument",
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    collection_documents = relationship(
        "CollectionDocument",
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    report_documents = relationship(
        "ReportDocument",
        back_populates="document",
        passive_deletes=True,
    )
    citations = relationship(
        "Citation",
        back_populates="document",
        passive_deletes=True,
    )
    report_citations = relationship(
        "ReportCitation",
        back_populates="document",
        passive_deletes=True,
    )
