"""Collection business service enforcing ownership and document eligibility."""

from collections.abc import Sequence

from fastapi import status
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.core.permissions import assert_resource_owner
from app.models.collection import Collection
from app.models.document import Document
from app.models.user import User
from app.repositories.collection_repository import CollectionRepository
from app.services.document_service import DocumentService


class CollectionService:
    """Coordinates collection CRUD and validated document membership."""

    @staticmethod
    def get_owned_collection(
        db: Session,
        *,
        collection_id: str,
        current_user: User,
    ) -> Collection:
        collection = CollectionRepository.get_by_id(db, collection_id)
        if collection is None:
            raise AppException(
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="RESOURCE_NOT_FOUND",
                message="Collection not found",
            )
        assert_resource_owner(collection.user_id, current_user)
        return collection

    @staticmethod
    def _validate_completed_owned_documents(
        db: Session,
        *,
        document_ids: Sequence[str],
        current_user: User,
    ) -> list[Document]:
        validated: list[Document] = []
        for doc_id in document_ids:
            document = DocumentService.get_owned_document(
                db,
                document_id=doc_id,
                current_user=current_user,
            )
            if document.processing_status != "COMPLETED":
                raise AppException(
                    status_code=status.HTTP_409_CONFLICT,
                    error_code="DOCUMENT_NOT_READY",
                    message=(
                        "Only completed documents can be added to a collection "
                        f"(found status: {document.processing_status})"
                    ),
                )
            validated.append(document)
        return validated

    @staticmethod
    def create_collection(
        db: Session,
        *,
        current_user: User,
        name: str,
        description: str | None,
        document_ids: Sequence[str] = (),
    ) -> tuple[Collection, list[Document]]:
        validated_docs = (
            CollectionService._validate_completed_owned_documents(
                db,
                document_ids=document_ids,
                current_user=current_user,
            )
            if document_ids
            else []
        )
        collection = CollectionRepository.create(
            db,
            user_id=current_user.id,
            name=name,
            description=description,
            document_ids=[doc.id for doc in validated_docs],
        )
        documents = (
            CollectionRepository.list_documents(
                db,
                collection_id=collection.id,
                user_id=current_user.id,
            )
            if validated_docs
            else []
        )
        return collection, documents

    @staticmethod
    def list_collections(
        db: Session,
        *,
        current_user: User,
        page: int,
        page_size: int,
        search: str | None,
    ) -> tuple[list[tuple[Collection, int]], int]:
        return CollectionRepository.list_for_user(
            db,
            user_id=current_user.id,
            page=page,
            page_size=page_size,
            search=search,
        )

    @staticmethod
    def get_collection_detail(
        db: Session,
        *,
        current_user: User,
        collection_id: str,
        search: str | None = None,
    ) -> tuple[Collection, list[Document], int]:
        collection = CollectionService.get_owned_collection(
            db,
            collection_id=collection_id,
            current_user=current_user,
        )
        documents = CollectionRepository.list_documents(
            db,
            collection_id=collection.id,
            user_id=current_user.id,
            search=search,
        )
        if search and search.strip():
            total_count = CollectionRepository.count_documents(
                db,
                collection_id=collection.id,
                user_id=current_user.id,
            )
        else:
            total_count = len(documents)
        return collection, documents, total_count

    @staticmethod
    def update_collection(
        db: Session,
        *,
        current_user: User,
        collection_id: str,
        update_name: bool,
        name: str | None,
        update_description: bool,
        description: str | None,
    ) -> tuple[Collection, int]:
        collection = CollectionService.get_owned_collection(
            db,
            collection_id=collection_id,
            current_user=current_user,
        )
        updated = CollectionRepository.update(
            db,
            collection=collection,
            update_name=update_name,
            name=name,
            update_description=update_description,
            description=description,
        )
        doc_count = CollectionRepository.count_documents(
            db,
            collection_id=updated.id,
            user_id=current_user.id,
        )
        return updated, doc_count

    @staticmethod
    def delete_collection(
        db: Session,
        *,
        current_user: User,
        collection_id: str,
    ) -> None:
        collection = CollectionService.get_owned_collection(
            db,
            collection_id=collection_id,
            current_user=current_user,
        )
        CollectionRepository.delete(db, collection=collection)

    @staticmethod
    def add_document(
        db: Session,
        *,
        current_user: User,
        collection_id: str,
        document_id: str,
    ) -> tuple[Collection, list[Document]]:
        collection = CollectionService.get_owned_collection(
            db,
            collection_id=collection_id,
            current_user=current_user,
        )
        validated_docs = CollectionService._validate_completed_owned_documents(
            db,
            document_ids=[document_id],
            current_user=current_user,
        )
        CollectionRepository.add_document(
            db,
            collection=collection,
            document_id=validated_docs[0].id,
        )
        documents = CollectionRepository.list_documents(
            db,
            collection_id=collection.id,
            user_id=current_user.id,
        )
        return collection, documents

    @staticmethod
    def remove_document(
        db: Session,
        *,
        current_user: User,
        collection_id: str,
        document_id: str,
    ) -> tuple[Collection, list[Document]]:
        collection = CollectionService.get_owned_collection(
            db,
            collection_id=collection_id,
            current_user=current_user,
        )
        cleaned_doc_id = (document_id or "").strip()
        if not cleaned_doc_id:
            raise AppException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                error_code="VALIDATION_ERROR",
                message="Document ID must not be blank",
            )
        CollectionRepository.remove_document(
            db,
            collection=collection,
            document_id=cleaned_doc_id,
        )
        documents = CollectionRepository.list_documents(
            db,
            collection_id=collection.id,
            user_id=current_user.id,
        )
        return collection, documents
