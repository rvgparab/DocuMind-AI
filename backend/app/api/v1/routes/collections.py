"""Collection management and document membership API endpoints."""

import math

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.session import get_db
from app.models.collection import Collection
from app.models.document import Document
from app.models.user import User
from app.schemas.collection import (
    CollectionCreateRequest,
    CollectionDetailData,
    CollectionDocumentAddRequest,
    CollectionDocumentsData,
    CollectionListData,
    CollectionSummary,
    CollectionUpdateRequest,
)
from app.schemas.common import APIResponse
from app.schemas.document import DocumentSummary
from app.services.collection_service import CollectionService

router = APIRouter(prefix="/collections", tags=["Collections"])


def _to_collection_summary(collection: Collection, document_count: int) -> CollectionSummary:
    return CollectionSummary(
        id=collection.id,
        name=collection.name,
        description=collection.description,
        document_count=document_count,
        created_at=collection.created_at,
        updated_at=collection.updated_at,
    )


def _to_collection_detail(
    collection: Collection,
    documents: list[Document],
    document_count: int,
) -> CollectionDetailData:
    return CollectionDetailData(
        id=collection.id,
        name=collection.name,
        description=collection.description,
        document_count=document_count,
        documents=[DocumentSummary.model_validate(doc) for doc in documents],
        created_at=collection.created_at,
        updated_at=collection.updated_at,
    )


def _to_collection_documents(
    collection_id: str,
    documents: list[Document],
) -> CollectionDocumentsData:
    return CollectionDocumentsData(
        collection_id=collection_id,
        document_ids=[doc.id for doc in documents],
        documents=[DocumentSummary.model_validate(doc) for doc in documents],
        document_count=len(documents),
    )


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=APIResponse[CollectionDetailData],
    summary="Create a new document collection",
)
def create_collection(
    payload: CollectionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[CollectionDetailData]:
    """Create a user-owned collection optionally pre-populated with completed documents."""
    collection, documents = CollectionService.create_collection(
        db,
        current_user=current_user,
        name=payload.name,
        description=payload.description,
        document_ids=payload.document_ids,
    )
    return APIResponse(
        success=True,
        message="Collection created successfully",
        data=_to_collection_detail(collection, documents, len(documents)),
    )


@router.get(
    "",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[CollectionListData],
    summary="List collections owned by the authenticated user",
)
def list_collections(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    search: str | None = Query(default=None, max_length=255),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[CollectionListData]:
    """Return a paginated, searchable list of the current user's collections."""
    rows, total = CollectionService.list_collections(
        db,
        current_user=current_user,
        page=page,
        page_size=page_size,
        search=search,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 0
    return APIResponse(
        success=True,
        message="Collections retrieved successfully",
        data=CollectionListData(
            items=[_to_collection_summary(col, doc_count) for col, doc_count in rows],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        ),
    )


@router.get(
    "/{collection_id}",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[CollectionDetailData],
    summary="Get collection details and member documents",
)
def get_collection_detail(
    collection_id: str,
    search: str | None = Query(default=None, max_length=255),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[CollectionDetailData]:
    """Return metadata and owned member documents for a single collection."""
    collection, documents, total_count = CollectionService.get_collection_detail(
        db,
        current_user=current_user,
        collection_id=collection_id,
        search=search,
    )
    return APIResponse(
        success=True,
        message="Collection retrieved successfully",
        data=_to_collection_detail(collection, documents, total_count),
    )


@router.patch(
    "/{collection_id}",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[CollectionSummary],
    summary="Update collection name or description",
)
def update_collection(
    collection_id: str,
    payload: CollectionUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[CollectionSummary]:
    """Partially update supplied collection name and/or description."""
    supplied = payload.model_fields_set
    updated, doc_count = CollectionService.update_collection(
        db,
        current_user=current_user,
        collection_id=collection_id,
        update_name="name" in supplied,
        name=payload.name,
        update_description="description" in supplied,
        description=payload.description,
    )
    return APIResponse(
        success=True,
        message="Collection updated successfully",
        data=_to_collection_summary(updated, doc_count),
    )


@router.delete(
    "/{collection_id}",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[None],
    summary="Delete an owned collection without deleting its documents",
)
def delete_collection(
    collection_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[None]:
    """Delete an owned collection and its membership links only."""
    CollectionService.delete_collection(
        db,
        current_user=current_user,
        collection_id=collection_id,
    )
    return APIResponse(
        success=True,
        message="Collection deleted successfully",
        data=None,
    )


@router.post(
    "/{collection_id}/documents",
    status_code=status.HTTP_201_CREATED,
    response_model=APIResponse[CollectionDocumentsData],
    summary="Add an owned completed document to a collection",
)
def add_collection_document(
    collection_id: str,
    payload: CollectionDocumentAddRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[CollectionDocumentsData]:
    """Add an owned COMPLETED document to a collection without duplicating membership."""
    collection, documents = CollectionService.add_document(
        db,
        current_user=current_user,
        collection_id=collection_id,
        document_id=payload.document_id,
    )
    return APIResponse(
        success=True,
        message="Document added to collection",
        data=_to_collection_documents(collection.id, documents),
    )


@router.delete(
    "/{collection_id}/documents/{document_id}",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[CollectionDocumentsData],
    summary="Remove a document from a collection",
)
def remove_collection_document(
    collection_id: str,
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[CollectionDocumentsData]:
    """Remove a document membership link without deleting the underlying document."""
    collection, documents = CollectionService.remove_document(
        db,
        current_user=current_user,
        collection_id=collection_id,
        document_id=document_id,
    )
    return APIResponse(
        success=True,
        message="Document removed from collection",
        data=_to_collection_documents(collection.id, documents),
    )
