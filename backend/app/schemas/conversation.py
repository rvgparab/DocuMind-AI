"""Pydantic schemas for Conversation, Document Scope, Q&A Message, and Citation APIs."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.document import DocumentSummary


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


class ConversationCreateRequest(BaseModel):
    """Payload for POST /api/v1/conversations."""

    title: str = Field(..., min_length=1, max_length=255)
    document_ids: list[str] = Field(default_factory=list)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        return _clean_required_text(value, field_name="Conversation title", max_length=255)

    @field_validator("document_ids")
    @classmethod
    def validate_document_ids(cls, value: list[str]) -> list[str]:
        return _clean_document_id_list(value)


class ConversationUpdateRequest(BaseModel):
    """Payload for PATCH /api/v1/conversations/{conversation_id}.

    PATCH semantics:
    - title updates only when supplied
    - document_ids replaces the full attached-document selection when supplied
    - omitted fields remain unchanged
    - an empty document_ids list detaches all documents
    """

    title: str | None = Field(default=None, min_length=1, max_length=255)
    document_ids: list[str] | None = Field(default=None)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_required_text(value, field_name="Conversation title", max_length=255)

    @field_validator("document_ids")
    @classmethod
    def validate_document_ids(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return _clean_document_id_list(value)

    @model_validator(mode="after")
    def validate_partial_update_fields(self) -> "ConversationUpdateRequest":
        supplied = self.model_fields_set
        if not (supplied & {"title", "document_ids"}):
            raise ValueError("At least one of 'title' or 'document_ids' must be provided")
        if "title" in supplied and self.title is None:
            raise ValueError("Conversation title must not be null")
        if "document_ids" in supplied and self.document_ids is None:
            raise ValueError("document_ids must be a list of document IDs, not null")
        return self


class ConversationDocumentsAttachRequest(BaseModel):
    """Payload for POST /api/v1/conversations/{conversation_id}/documents."""

    document_ids: list[str] = Field(..., min_length=1)

    @field_validator("document_ids")
    @classmethod
    def validate_document_ids(cls, value: list[str]) -> list[str]:
        cleaned = _clean_document_id_list(value)
        if not cleaned:
            raise ValueError("At least one document ID must be provided")
        return cleaned


class AskQuestionRequest(BaseModel):
    """Payload for POST /api/v1/conversations/{conversation_id}/messages."""

    question: str = Field(..., min_length=1, max_length=4000)

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        return _clean_required_text(value, field_name="Question", max_length=4000)


class CitationData(BaseModel):
    """Safe citation representation suitable for API responses."""

    citation_id: str
    message_id: str
    chunk_id: str | None = None
    document_id: str | None = None
    document_name: str
    page_number: int
    quoted_text: str | None = None
    verification_status: str
    source_available: bool

    model_config = ConfigDict(from_attributes=True)


class MessageData(BaseModel):
    """Serialized conversation message with safe citation snapshots."""

    message_id: str
    conversation_id: str
    role: str
    content: str
    insufficient_evidence: bool
    model_name: str | None = None
    token_usage: dict[str, int] | None = None
    citations: list[CitationData]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MessageListData(BaseModel):
    """Paginated conversation messages owned by the authenticated user."""

    items: list[MessageData]
    total: int
    page: int
    page_size: int
    total_pages: int


class MessageCitationsData(BaseModel):
    """Citation list associated with a single owned message."""

    message_id: str
    citations: list[CitationData]


class AskQuestionData(BaseModel):
    """Synchronous grounded Q&A turn response payload."""

    message_id: str
    conversation_id: str
    user_message_id: str
    answer: str
    citations: list[CitationData]
    insufficient_evidence: bool
    model_name: str | None = None
    token_usage: dict[str, int] | None = None


class ConversationData(BaseModel):
    """Summary metadata for a single conversation."""

    id: str
    title: str
    document_ids: list[str]
    created_at: datetime
    updated_at: datetime


class ConversationDetailData(BaseModel):
    """Lightweight conversation metadata and attached documents (without full history)."""

    id: str
    title: str
    document_ids: list[str]
    attached_documents: list[DocumentSummary]
    created_at: datetime
    updated_at: datetime


class ConversationDocumentsData(BaseModel):
    """Updated attached document list for a conversation."""

    conversation_id: str
    document_ids: list[str]
    attached_documents: list[DocumentSummary]


class ConversationListData(BaseModel):
    """Paginated list of conversations owned by the authenticated user."""

    items: list[ConversationData]
    total: int
    page: int
    page_size: int
    total_pages: int
