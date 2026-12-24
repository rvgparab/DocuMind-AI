"""SQLAlchemy repository for persistent research reports, source links, and citations."""

from collections.abc import Sequence

from fastapi import status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import AppException
from app.core.permissions import assert_resource_owner
from app.core.security import utc_now
from app.models.document import Document
from app.models.report_citation import ReportCitation
from app.models.report_document import ReportDocument
from app.models.research_report import ResearchReport
from app.models.user import User


class ReportRepository:
    """Encapsulates strictly user-owned SQLite persistence for research reports."""

    @staticmethod
    def get_by_id(
        db: Session,
        report_id: str,
        *,
        with_relations: bool = False,
    ) -> ResearchReport | None:
        statement = select(ResearchReport).where(ResearchReport.id == report_id)
        if with_relations:
            statement = statement.options(
                selectinload(ResearchReport.report_documents).selectinload(ReportDocument.document),
                selectinload(ResearchReport.report_citations).selectinload(ReportCitation.document),
            )
        return db.scalar(statement)

    @staticmethod
    def get_owned(
        db: Session,
        *,
        report_id: str,
        current_user: User,
        with_relations: bool = False,
    ) -> ResearchReport:
        report = ReportRepository.get_by_id(db, report_id, with_relations=with_relations)
        if report is None:
            raise AppException(
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="RESOURCE_NOT_FOUND",
                message="Research report not found",
            )
        assert_resource_owner(report.user_id, current_user)
        return report

    @staticmethod
    def create_queued_report(
        db: Session,
        *,
        user_id: str,
        title: str,
        research_question: str,
        source_documents: Sequence[Document],
    ) -> ResearchReport:
        now = utc_now()
        report = ResearchReport(
            user_id=user_id,
            title=title,
            research_question=research_question,
            status="QUEUED",
            attempts=0,
            created_at=now,
            updated_at=now,
        )
        db.add(report)
        db.flush()

        for doc in source_documents:
            db.add(
                ReportDocument(
                    report_id=report.id,
                    document_id=doc.id,
                    document_name=doc.original_name[:255],
                    added_at=now,
                )
            )

        db.commit()
        return ReportRepository.get_by_id(db, report.id, with_relations=True)

    @staticmethod
    def list_for_user(
        db: Session,
        *,
        user_id: str,
        page: int = 1,
        page_size: int = 20,
        status_filter: str | None = None,
        search: str | None = None,
    ) -> tuple[list[ResearchReport], int]:
        filters = [ResearchReport.user_id == user_id]
        if status_filter:
            filters.append(ResearchReport.status == status_filter.strip().upper())
        if search:
            cleaned = search.strip().lower()
            if cleaned:
                filters.append(
                    or_(
                        func.lower(ResearchReport.title).contains(cleaned),
                        func.lower(ResearchReport.research_question).contains(cleaned),
                    )
                )

        total = db.scalar(select(func.count(ResearchReport.id)).where(*filters)) or 0
        offset = max(0, (page - 1) * page_size)
        items = list(
            db.scalars(
                select(ResearchReport)
                .options(
                    selectinload(ResearchReport.report_documents).selectinload(
                        ReportDocument.document
                    )
                )
                .where(*filters)
                .order_by(ResearchReport.created_at.desc(), ResearchReport.updated_at.desc())
                .offset(offset)
                .limit(page_size)
            ).all()
        )
        return items, int(total)

    @staticmethod
    def update_title(
        db: Session,
        *,
        report: ResearchReport,
        title: str,
    ) -> ResearchReport:
        report.title = title
        report.updated_at = utc_now()
        db.add(report)
        db.commit()
        return ReportRepository.get_by_id(db, report.id, with_relations=True)

    @staticmethod
    def delete(db: Session, *, report: ResearchReport) -> None:
        db.delete(report)
        db.commit()

    @staticmethod
    def save_generated_result(
        db: Session,
        *,
        report: ResearchReport,
        content: dict,
        model_name: str | None,
        token_usage: dict[str, int] | None,
        citations: Sequence[ReportCitation],
    ) -> ResearchReport:
        """Persist completed report content and verified citations in one short commit."""
        db.query(ReportCitation).filter(ReportCitation.report_id == report.id).delete(
            synchronize_session=False
        )
        db.flush()

        for cit in citations:
            db.add(cit)

        now = utc_now()
        report.status = "COMPLETED"
        report.content = content
        report.error_message = None
        report.model_name = model_name
        report.token_usage = token_usage
        report.completed_at = now
        report.updated_at = now
        db.add(report)
        db.commit()
        return report

    @staticmethod
    def mark_failed(
        db: Session,
        *,
        report: ResearchReport,
        error_message: str,
    ) -> None:
        db.query(ReportCitation).filter(ReportCitation.report_id == report.id).delete(
            synchronize_session=False
        )
        now = utc_now()
        report.status = "FAILED"
        report.content = None
        report.error_message = error_message[:1000]
        report.completed_at = now
        report.updated_at = now
        db.add(report)
        db.commit()
