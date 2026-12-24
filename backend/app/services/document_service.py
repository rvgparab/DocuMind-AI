"""Document management business service enforcing strict individual ownership."""

from pathlib import Path

from fastapi import UploadFile, status
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.core.permissions import assert_resource_owner
from app.models.document import Document
from app.models.document_page import DocumentPage
from app.models.user import User
from app.repositories.document_repository import DocumentRepository
from app.services.document_worker import document_worker
from app.services.storage_service import (
    delete_stored_file,
    resolve_stored_file_path,
    save_uploaded_pdf,
)
from app.services.vector_store import VectorStore, vector_store


class DocumentService:
    """Coordinates document upload, listing, ownership validation, preview, and deletion."""

    @staticmethod
    async def upload_pdf(
        db: Session,
        *,
        upload_file: UploadFile,
        current_user: User,
    ) -> Document:
        stored = await save_uploaded_pdf(upload_file, user_id=current_user.id)
        try:
            document, _ = DocumentRepository.create_with_queued_job(
                db,
                user_id=current_user.id,
                original_name=stored.original_name,
                stored_name=stored.stored_name,
                storage_path=stored.relative_storage_path,
                mime_type=stored.mime_type,
                file_size=stored.file_size,
            )
        except Exception:
            delete_stored_file(stored.relative_storage_path)
            raise

        document_worker.notify()
        return document

    @staticmethod
    def get_owned_document(
        db: Session,
        *,
        document_id: str,
        current_user: User,
    ) -> Document:
        document = DocumentRepository.get_by_id(db, document_id)
        if document is None:
            raise AppException(
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="RESOURCE_NOT_FOUND",
                message="Document not found",
            )
        assert_resource_owner(document.user_id, current_user)
        return document

    @staticmethod
    def list_documents(
        db: Session,
        *,
        current_user: User,
        page: int,
        page_size: int,
        status_filter: str | None,
        search: str | None,
    ) -> tuple[list[Document], int]:
        return DocumentRepository.list_for_user(
            db,
            user_id=current_user.id,
            page=page,
            page_size=page_size,
            status_filter=status_filter,
            search=search,
        )

    @staticmethod
    def get_document_pages(
        db: Session,
        *,
        document_id: str,
        current_user: User,
    ) -> list[DocumentPage]:
        document = DocumentService.get_owned_document(
            db,
            document_id=document_id,
            current_user=current_user,
        )
        return DocumentRepository.list_pages(db, document.id)

    @staticmethod
    def get_document_file(
        db: Session,
        *,
        document_id: str,
        current_user: User,
    ) -> tuple[Document, Path]:
        document = DocumentService.get_owned_document(
            db,
            document_id=document_id,
            current_user=current_user,
        )
        file_path = resolve_stored_file_path(document.storage_path)
        if not file_path.exists() or not file_path.is_file():
            raise AppException(
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="RESOURCE_NOT_FOUND",
                message="Stored PDF file is missing",
            )
        return document, file_path

    @staticmethod
    def complete_document_deletion(
        db: Session,
        document: Document,
        *,
        store: VectorStore | None = None,
    ) -> None:
        """Execute coordinated idempotent multi-store cleanup for an owned or DELETING document."""
        active_store = store or vector_store
        relative_path = document.storage_path

        # Step 1: Mark DELETING so no new operations target this document.
        DocumentRepository.mark_deleting(db, document)

        # Step 2: Remove vector rows explicitly and transition historical citations safely.
        active_store.delete_by_document(db, document_id=document.id, user_id=document.user_id)
        DocumentRepository.mark_citations_source_deleted(db, document.id)
        db.commit()

        # Step 3: Remove original PDF from filesystem storage (idempotent if already removed).
        delete_stored_file(relative_path)

        # Step 4: Delete document row in SQLite (cascading pages, chunks, and jobs; nullifying citation FKs).
        DocumentRepository.delete_document(db, document)

    @staticmethod
    def delete_document(
        db: Session,
        *,
        document_id: str,
        current_user: User,
    ) -> None:
        document = DocumentService.get_owned_document(
            db,
            document_id=document_id,
            current_user=current_user,
        )
        DocumentService.complete_document_deletion(db, document)
