"""SQLAlchemy ORM model linking research reports to analyzed source documents."""

import uuid

from sqlalchemy import ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.security import utc_now
from app.db.base import Base
from app.db.types import UTCDateTime


class ReportDocument(Base):
    """Associates a research report with each analyzed document and safe name snapshot."""

    __tablename__ = "report_documents"
    __table_args__ = (
        Index(
            "uq_report_documents_report_id_document_id",
            "report_id",
            "document_id",
            unique=True,
            sqlite_where=text("document_id IS NOT NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    report_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("research_reports.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    document_name: Mapped[str] = mapped_column(String(255), nullable=False)
    added_at: Mapped[object] = mapped_column(UTCDateTime, nullable=False, default=utc_now)

    report = relationship("ResearchReport", back_populates="report_documents")
    document = relationship("Document", back_populates="report_documents")
