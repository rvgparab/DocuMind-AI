"""SQLAlchemy ORM model for page-level extracted PDF text."""

import uuid

from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.security import utc_now
from app.db.base import Base
from app.db.types import UTCDateTime


class DocumentPage(Base):
    """Extracted text and extraction status for a single page of a Document."""

    __tablename__ = "document_pages"
    __table_args__ = (
        UniqueConstraint("document_id", "page_number"),
    )

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    document_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    extracted_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    extraction_method: Mapped[str] = mapped_column(String(30), nullable=False, default="TEXT")
    extraction_status: Mapped[str] = mapped_column(String(30), nullable=False)
    created_at: Mapped[object] = mapped_column(UTCDateTime, nullable=False, default=utc_now)

    document = relationship("Document", back_populates="pages")
    chunks = relationship(
        "DocumentChunk",
        back_populates="page",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
