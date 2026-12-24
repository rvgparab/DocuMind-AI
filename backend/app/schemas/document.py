"""Pydantic schemas for Document Management APIs."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class DocumentUploadData(BaseModel):
    """Payload returned by POST /api/v1/documents/upload (202 Accepted)."""

    document_id: str
    processing_status: str


class DocumentSummary(BaseModel):
    """Public document metadata (never exposes internal filesystem paths)."""

    id: str
    original_name: str
    mime_type: str
    file_size: int
    page_count: int | None = None
    processing_status: str
    processing_error: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DocumentListData(BaseModel):
    """Paginated list of documents owned by the authenticated user."""

    items: list[DocumentSummary]
    total: int
    page: int
    page_size: int
    total_pages: int


class DocumentStatusData(BaseModel):
    """Payload returned by GET /api/v1/documents/{document_id}/status."""

    document_id: str
    processing_status: str
    processing_error: str | None = None
    page_count: int | None = None
    updated_at: datetime


class DocumentPageItem(BaseModel):
    """Page-level extracted text returned by GET /api/v1/documents/{document_id}/pages."""

    id: str
    page_number: int
    extracted_text: str
    extraction_method: str
    extraction_status: str

    model_config = ConfigDict(from_attributes=True)
