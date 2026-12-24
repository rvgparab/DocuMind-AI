"""Pydantic schemas for Collections APIs."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.document import DocumentSummary


def _clean_required_name(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Collection name must not be empty")
    if len(cleaned) > 150:
        raise ValueError("Collection name must not exceed 150 characters")
    return cleaned


def _clean_optional_description(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > 2000:
        raise ValueError("Collection description must not exceed 2000 characters")
    return cleaned


def _clean_document_id_list(values: list[str]) -> list[str]:
    cleaned_ids: list[str] = []
    seen: set[str] = set()
    for item in values:
        stripped = item.strip()
        if not stripped:
            raise ValueError("Document IDs must not be blank")
        if stripped not in seen:
            seen.add(stripped)
            cleaned_ids.append(stripped)
    return cleaned_ids


class CollectionCreateRequest(BaseModel):
    """Payload for POST /api/v1/collections."""

    name: str = Field(..., min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    document_ids: list[str] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return _clean_required_name(value)

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        return _clean_optional_description(value)

    @field_validator("document_ids")
    @classmethod
    def validate_document_ids(cls, value: list[str]) -> list[str]:
        return _clean_document_id_list(value)


class CollectionUpdateRequest(BaseModel):
    """Payload for PATCH /api/v1/collections/{collection_id}."""

    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_required_name(value)

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        return _clean_optional_description(value)

    @model_validator(mode="after")
    def validate_supplied_fields(self) -> "CollectionUpdateRequest":
        supplied = self.model_fields_set
        if not (supplied & {"name", "description"}):
            raise ValueError("At least one of 'name' or 'description' must be provided")
        if "name" in supplied and self.name is None:
            raise ValueError("Collection name must not be null")
        return self


class CollectionDocumentAddRequest(BaseModel):
    """Payload for POST /api/v1/collections/{collection_id}/documents."""

    document_id: str = Field(..., min_length=1, max_length=64)

    @field_validator("document_id")
    @classmethod
    def validate_document_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("document_id must not be empty")
        return cleaned


class CollectionSummary(BaseModel):
    """Collection metadata with member document count."""

    id: str
    name: str
    description: str | None = None
    document_count: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CollectionListData(BaseModel):
    """Paginated list of collections owned by the authenticated user."""

    items: list[CollectionSummary]
    total: int
    page: int
    page_size: int
    total_pages: int


class CollectionDetailData(BaseModel):
    """Collection metadata and member documents."""

    id: str
    name: str
    description: str | None = None
    document_count: int
    documents: list[DocumentSummary]
    created_at: datetime
    updated_at: datetime


class CollectionDocumentsData(BaseModel):
    """Updated collection document membership payload."""

    collection_id: str
    document_ids: list[str]
    documents: list[DocumentSummary]
    document_count: int
