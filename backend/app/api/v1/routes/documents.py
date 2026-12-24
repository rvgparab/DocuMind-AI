"""Document management endpoints: upload, list, details, status, pages, file, delete."""

import math

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.rate_limit import rate_limit_upload
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import APIResponse
from app.schemas.document import (
    DocumentListData,
    DocumentPageItem,
    DocumentStatusData,
    DocumentSummary,
    DocumentUploadData,
)
from app.services.document_service import DocumentService

router = APIRouter(prefix="/documents", tags=["Documents"])

_VALID_STATUS_FILTERS = {"UPLOADED", "QUEUED", "PROCESSING", "COMPLETED", "FAILED"}


@router.post(
    "/upload",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=APIResponse[DocumentUploadData],
    summary="Upload a PDF document for sequential processing",
)
async def upload_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    _rate_limit: None = Depends(rate_limit_upload),
    db: Session = Depends(get_db),
) -> APIResponse[DocumentUploadData]:
    """Validate and store a PDF, then queue sequential text extraction."""
    document = await DocumentService.upload_pdf(
        db,
        upload_file=file,
        current_user=current_user,
    )
    return APIResponse(
        success=True,
        message="Document uploaded and queued for processing",
        data=DocumentUploadData(
            document_id=document.id,
            processing_status=document.processing_status,
        ),
    )


@router.get(
    "",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[DocumentListData],
    summary="List documents owned by the authenticated user",
)
def list_documents(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None, max_length=255),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[DocumentListData]:
    """Return a paginated list of the current user's documents."""
    normalized_status: str | None = None
    if status_filter is not None and status_filter.strip():
        candidate = status_filter.strip().upper()
        if candidate in _VALID_STATUS_FILTERS:
            normalized_status = candidate

    items, total = DocumentService.list_documents(
        db,
        current_user=current_user,
        page=page,
        page_size=page_size,
        status_filter=normalized_status,
        search=search,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 0

    return APIResponse(
        success=True,
        message="Documents retrieved successfully",
        data=DocumentListData(
            items=[DocumentSummary.model_validate(item) for item in items],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        ),
    )


@router.get(
    "/{document_id}",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[DocumentSummary],
    summary="Get document metadata",
)
def get_document_details(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[DocumentSummary]:
    """Return metadata for a single owned document."""
    document = DocumentService.get_owned_document(
        db,
        document_id=document_id,
        current_user=current_user,
    )
    return APIResponse(
        success=True,
        message="Document retrieved successfully",
        data=DocumentSummary.model_validate(document),
    )


@router.get(
    "/{document_id}/status",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[DocumentStatusData],
    summary="Check document processing status",
)
def get_document_status(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[DocumentStatusData]:
    """Return processing status and any extraction errors for an owned document."""
    document = DocumentService.get_owned_document(
        db,
        document_id=document_id,
        current_user=current_user,
    )
    return APIResponse(
        success=True,
        message="Document status retrieved successfully",
        data=DocumentStatusData(
            document_id=document.id,
            processing_status=document.processing_status,
            processing_error=document.processing_error,
            page_count=document.page_count,
            updated_at=document.updated_at,
        ),
    )


@router.get(
    "/{document_id}/pages",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[list[DocumentPageItem]],
    summary="Get extracted text pages for a document",
)
def get_document_pages(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[list[DocumentPageItem]]:
    """Return page-by-page extracted text for an owned document."""
    pages = DocumentService.get_document_pages(
        db,
        document_id=document_id,
        current_user=current_user,
    )
    return APIResponse(
        success=True,
        message="Document pages retrieved successfully",
        data=[DocumentPageItem.model_validate(page) for page in pages],
    )


@router.get(
    "/{document_id}/file",
    status_code=status.HTTP_200_OK,
    summary="Preview or download the original PDF file",
)
def get_document_file(
    document_id: str,
    download: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Stream the original PDF inline for preview or as a download attachment."""
    document, file_path = DocumentService.get_document_file(
        db,
        document_id=document_id,
        current_user=current_user,
    )
    disposition = "attachment" if download else "inline"
    return FileResponse(
        path=str(file_path),
        media_type="application/pdf",
        filename=document.original_name,
        content_disposition_type=disposition,
    )


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[None],
    summary="Delete an owned document and associated records",
)
def delete_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[None]:
    """Delete an owned document across filesystem storage and SQLite."""
    DocumentService.delete_document(
        db,
        document_id=document_id,
        current_user=current_user,
    )
    return APIResponse(
        success=True,
        message="Document deleted successfully",
        data=None,
    )
