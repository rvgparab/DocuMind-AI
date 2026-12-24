"""SQLAlchemy repository for Document, DocumentPage, DocumentChunk, and ProcessingJob."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import utc_now
from app.models.citation import Citation
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.document_page import DocumentPage
from app.models.processing_job import ProcessingJob
from app.models.report_citation import ReportCitation


class DocumentRepository:
    """Encapsulates SQLite persistence for documents, pages, chunks, and jobs."""

    @staticmethod
    def create_with_queued_job(
        db: Session,
        *,
        user_id: str,
        original_name: str,
        stored_name: str,
        storage_path: str,
        mime_type: str,
        file_size: int,
    ) -> tuple[Document, ProcessingJob]:
        document = Document(
            user_id=user_id,
            original_name=original_name,
            stored_name=stored_name,
            storage_path=storage_path,
            mime_type=mime_type,
            file_size=file_size,
            processing_status="UPLOADED",
        )
        db.add(document)
        db.flush()

        job = ProcessingJob(
            document_id=document.id,
            job_type="PDF_EXTRACTION",
            status="QUEUED",
            attempts=0,
        )
        db.add(job)
        document.processing_status = "QUEUED"
        db.commit()
        db.refresh(document)
        db.refresh(job)
        return document, job

    @staticmethod
    def get_by_id(db: Session, document_id: str) -> Document | None:
        statement = select(Document).where(
            Document.id == document_id,
            Document.processing_status != "DELETING",
        )
        return db.scalar(statement)

    @staticmethod
    def list_for_user(
        db: Session,
        *,
        user_id: str,
        page: int,
        page_size: int,
        status_filter: str | None = None,
        search: str | None = None,
    ) -> tuple[list[Document], int]:
        filters = [
            Document.user_id == user_id,
            Document.processing_status != "DELETING",
        ]
        if status_filter:
            filters.append(Document.processing_status == status_filter.strip().upper())
        if search:
            cleaned_search = search.strip().lower()
            if cleaned_search:
                filters.append(func.lower(Document.original_name).contains(cleaned_search))

        total = db.scalar(select(func.count(Document.id)).where(*filters)) or 0
        offset = (page - 1) * page_size
        items = list(
            db.scalars(
                select(Document)
                .where(*filters)
                .order_by(Document.created_at.desc())
                .offset(offset)
                .limit(page_size)
            ).all()
        )
        return items, int(total)

    @staticmethod
    def list_pages(db: Session, document_id: str) -> list[DocumentPage]:
        statement = (
            select(DocumentPage)
            .where(DocumentPage.document_id == document_id)
            .order_by(DocumentPage.page_number.asc())
        )
        return list(db.scalars(statement).all())

    @staticmethod
    def mark_deleting(db: Session, document: Document) -> Document:
        if document.processing_status != "DELETING":
            document.processing_status = "DELETING"
            document.updated_at = utc_now()
            db.add(document)
            db.commit()
            db.refresh(document)
        return document

    @staticmethod
    def list_deleting_documents(db: Session) -> list[Document]:
        """Return documents left in DELETING state after an interrupted deletion."""
        statement = select(Document).where(Document.processing_status == "DELETING")
        return list(db.scalars(statement).all())

    @staticmethod
    def delete_document(db: Session, document: Document) -> None:
        db.delete(document)
        db.commit()

    @staticmethod
    def get_job_by_id(db: Session, job_id: str) -> ProcessingJob | None:
        return db.scalar(select(ProcessingJob).where(ProcessingJob.id == job_id))

    @staticmethod
    def clear_extracted_content(db: Session, document_id: str) -> None:
        db.query(DocumentChunk).filter(DocumentChunk.document_id == document_id).delete()
        db.query(DocumentPage).filter(DocumentPage.document_id == document_id).delete()
        db.flush()

    @staticmethod
    def mark_citations_source_deleted(db: Session, document_id: str) -> int:
        """Transition chat and report citations referencing a deleted document to SOURCE_DELETED."""
        updated_chat = (
            db.query(Citation)
            .filter(Citation.document_id == document_id)
            .update(
                {
                    Citation.verification_status: "SOURCE_DELETED",
                    Citation.quoted_text: None,
                },
                synchronize_session=False,
            )
        )
        updated_reports = (
            db.query(ReportCitation)
            .filter(ReportCitation.document_id == document_id)
            .update(
                {
                    ReportCitation.verification_status: "SOURCE_DELETED",
                    ReportCitation.quoted_text: None,
                },
                synchronize_session=False,
            )
        )
        db.flush()
        return int((updated_chat or 0) + (updated_reports or 0))
