"""Pydantic schemas for Research Reports and PDF export APIs."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator


def _clean_required_text(value: str, *, field_name: str, max_length: int) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} must not be empty")
    if len(cleaned) > max_length:
        raise ValueError(f"{field_name} must not exceed {max_length} characters")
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


class ReportCreateRequest(BaseModel):
    """Payload for POST /api/v1/reports."""

    title: str = Field(..., min_length=1, max_length=255)
    research_question: str = Field(..., min_length=1, max_length=2000)
    document_ids: list[str] = Field(default_factory=list)
    collection_id: str | None = Field(default=None, max_length=64)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        return _clean_required_text(value, field_name="Report title", max_length=255)

    @field_validator("research_question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        return _clean_required_text(value, field_name="Research question", max_length=2000)

    @field_validator("document_ids")
    @classmethod
    def validate_document_ids(cls, value: list[str]) -> list[str]:
        return _clean_document_id_list(value)

    @field_validator("collection_id")
    @classmethod
    def validate_collection_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def validate_source_selection(self) -> "ReportCreateRequest":
        if not self.document_ids and not self.collection_id:
            raise ValueError(
                "At least one completed document_id or a collection_id must be provided"
            )
        return self


class ReportUpdateRequest(BaseModel):
    """Payload for PATCH /api/v1/reports/{report_id}."""

    title: str = Field(..., min_length=1, max_length=255)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        return _clean_required_text(value, field_name="Report title", max_length=255)


class ReportSourceDocumentData(BaseModel):
    """Analyzed document snapshot associated with a research report."""

    document_id: str | None = None
    document_name: str
    source_available: bool
    added_at: datetime


class ReportCitationData(BaseModel):
    """Safe citation snapshot supporting a research report section."""

    citation_id: str
    report_id: str
    section_id: str
    chunk_id: str | None = None
    document_id: str | None = None
    document_name: str
    page_number: int
    quoted_text: str | None = None
    verification_status: str
    source_available: bool


class ReportSectionData(BaseModel):
    """Structured research report findings section with verified citations."""

    section_id: str
    title: str
    summary: str
    insufficient_evidence: bool
    has_deleted_sources: bool = False
    citations: list[ReportCitationData] = Field(default_factory=list)


class ReportSummaryData(BaseModel):
    """Lightweight report metadata used in lists, creation, and rename responses."""

    id: str
    title: str
    research_question: str
    status: str
    error_message: str | None = None
    insufficient_evidence: bool = False
    has_deleted_sources: bool = False
    deleted_source_count: int = 0
    source_document_count: int = 0
    model_name: str | None = None
    token_usage: dict[str, int] | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ReportListData(BaseModel):
    """Paginated list of research reports owned by the authenticated user."""

    items: list[ReportSummaryData]
    total: int
    page: int
    page_size: int
    total_pages: int


class ReportDetailData(ReportSummaryData):
    """Complete research report detail including executive summary, sections, and citations."""

    executive_summary: str | None = None
    evidence_gaps: list[str] = Field(default_factory=list)
    deleted_source_names: list[str] = Field(default_factory=list)
    deleted_source_warning: str | None = None
    source_documents: list[ReportSourceDocumentData] = Field(default_factory=list)
    sections: list[ReportSectionData] = Field(default_factory=list)
