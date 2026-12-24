"""SQLAlchemy ORM model for structured evidence-backed research reports."""

import uuid

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.security import utc_now
from app.db.base import Base
from app.db.types import UTCDateTime


class ResearchReport(Base):
    """Asynchronous research report synthesized from owned completed PDFs."""

    __tablename__ = "research_reports"
    __table_args__ = (
        CheckConstraint(
            "status IN ('QUEUED', 'GENERATING', 'COMPLETED', 'FAILED')",
            name="valid_report_status",
        ),
        Index("ix_research_reports_user_id_created_at", "user_id", "created_at"),
    )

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
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    research_question: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="QUEUED", index=True)
    content: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    model_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    token_usage: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    started_at: Mapped[object | None] = mapped_column(UTCDateTime, nullable=True)
    completed_at: Mapped[object | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[object] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[object] = mapped_column(
        UTCDateTime,
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )

    user = relationship("User", back_populates="research_reports")
    report_documents = relationship(
        "ReportDocument",
        back_populates="report",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ReportDocument.added_at",
    )
    report_citations = relationship(
        "ReportCitation",
        back_populates="report",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ReportCitation.created_at",
    )
