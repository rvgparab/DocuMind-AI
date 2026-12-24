"""Conversation, attached document scope, grounded Q&A message, and citation endpoints."""

import math

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.rate_limit import rate_limit_chat
from app.db.session import get_db
from app.models.conversation import Conversation
from app.models.document import Document
from app.models.user import User
from app.schemas.common import APIResponse
from app.schemas.conversation import (
    AskQuestionData,
    AskQuestionRequest,
    CitationData,
    ConversationCreateRequest,
    ConversationData,
    ConversationDetailData,
    ConversationDocumentsAttachRequest,
    ConversationDocumentsData,
    ConversationListData,
    ConversationUpdateRequest,
    MessageCitationsData,
    MessageData,
    MessageListData,
)
from app.schemas.document import DocumentSummary
from app.services.chat_service import ChatService, MessageDetailData, get_chat_service
from app.services.citation_verifier import CitationSnapshot

conversations_router = APIRouter(prefix="/conversations", tags=["Conversations"])
messages_router = APIRouter(prefix="/messages", tags=["Messages"])
citations_router = APIRouter(prefix="/citations", tags=["Citations"])


def _to_citation_data(snapshot: CitationSnapshot) -> CitationData:
    return CitationData.model_validate(snapshot)


def _to_message_data(detail: MessageDetailData) -> MessageData:
    return MessageData(
        message_id=detail.message_id,
        conversation_id=detail.conversation_id,
        role=detail.role,
        content=detail.content,
        insufficient_evidence=detail.insufficient_evidence,
        model_name=detail.model_name,
        token_usage=detail.token_usage,
        citations=[_to_citation_data(cit) for cit in detail.citations],
        created_at=detail.created_at,
    )


def _to_conversation_data(conversation: Conversation) -> ConversationData:
    links = sorted(
        conversation.conversation_documents,
        key=lambda link: (link.added_at, link.document_id),
    )
    return ConversationData(
        id=conversation.id,
        title=conversation.title,
        document_ids=[link.document_id for link in links],
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )


def _to_conversation_detail_data(
    conversation: Conversation,
    attached_documents: list[Document],
) -> ConversationDetailData:
    return ConversationDetailData(
        id=conversation.id,
        title=conversation.title,
        document_ids=[doc.id for doc in attached_documents],
        attached_documents=[DocumentSummary.model_validate(doc) for doc in attached_documents],
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )


def _to_conversation_documents_data(
    conversation_id: str,
    attached_documents: list[Document],
) -> ConversationDocumentsData:
    return ConversationDocumentsData(
        conversation_id=conversation_id,
        document_ids=[doc.id for doc in attached_documents],
        attached_documents=[DocumentSummary.model_validate(doc) for doc in attached_documents],
    )


@conversations_router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=APIResponse[ConversationData],
    summary="Create a new conversation",
)
def create_conversation(
    payload: ConversationCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: ChatService = Depends(get_chat_service),
) -> APIResponse[ConversationData]:
    """Create a user-owned conversation optionally scoped to selected documents."""
    conversation = service.create_conversation(
        db,
        current_user=current_user,
        title=payload.title,
        document_ids=payload.document_ids,
    )
    return APIResponse(
        success=True,
        message="Conversation created successfully",
        data=_to_conversation_data(conversation),
    )


@conversations_router.get(
    "",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[ConversationListData],
    summary="List conversations owned by the authenticated user",
)
def list_conversations(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: ChatService = Depends(get_chat_service),
) -> APIResponse[ConversationListData]:
    """Return a paginated list of the current user's conversations."""
    items, total = service.list_conversations(
        db,
        current_user=current_user,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 0
    return APIResponse(
        success=True,
        message="Conversations retrieved successfully",
        data=ConversationListData(
            items=[_to_conversation_data(item) for item in items],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        ),
    )


@conversations_router.get(
    "/{conversation_id}",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[ConversationDetailData],
    summary="Get lightweight conversation metadata and attached documents",
)
def get_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: ChatService = Depends(get_chat_service),
) -> APIResponse[ConversationDetailData]:
    """Return owned conversation metadata and attached documents without loading message history."""
    conversation, attached_documents = service.get_conversation_detail(
        db,
        current_user=current_user,
        conversation_id=conversation_id,
    )
    return APIResponse(
        success=True,
        message="Conversation retrieved successfully",
        data=_to_conversation_detail_data(conversation, attached_documents),
    )


@conversations_router.patch(
    "/{conversation_id}",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[ConversationDetailData],
    summary="Update conversation title and/or replace attached documents",
)
def update_conversation(
    conversation_id: str,
    payload: ConversationUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: ChatService = Depends(get_chat_service),
) -> APIResponse[ConversationDetailData]:
    """Update supplied fields only; an empty document_ids list detaches all documents."""
    supplied = payload.model_fields_set
    title_arg = payload.title if "title" in supplied else None
    document_ids_arg = payload.document_ids if "document_ids" in supplied else None

    conversation = service.update_conversation(
        db,
        current_user=current_user,
        conversation_id=conversation_id,
        title=title_arg,
        document_ids=document_ids_arg,
    )
    attached_documents = service.list_attached_documents(
        db,
        current_user=current_user,
        conversation_id=conversation.id,
    )
    return APIResponse(
        success=True,
        message="Conversation updated successfully",
        data=_to_conversation_detail_data(conversation, attached_documents),
    )


@conversations_router.delete(
    "/{conversation_id}",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[None],
    summary="Delete an owned conversation",
)
def delete_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: ChatService = Depends(get_chat_service),
) -> APIResponse[None]:
    """Delete an owned conversation and its messages/citations."""
    service.delete_conversation(
        db,
        current_user=current_user,
        conversation_id=conversation_id,
    )
    return APIResponse(
        success=True,
        message="Conversation deleted successfully",
        data=None,
    )


@conversations_router.post(
    "/{conversation_id}/documents",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[ConversationDocumentsData],
    summary="Attach one or more owned documents to a conversation",
)
def attach_conversation_documents(
    conversation_id: str,
    payload: ConversationDocumentsAttachRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: ChatService = Depends(get_chat_service),
) -> APIResponse[ConversationDocumentsData]:
    """Attach owned documents incrementally to the conversation scope."""
    attached_documents = service.attach_documents(
        db,
        current_user=current_user,
        conversation_id=conversation_id,
        document_ids=payload.document_ids,
    )
    return APIResponse(
        success=True,
        message="Documents attached to conversation",
        data=_to_conversation_documents_data(conversation_id, attached_documents),
    )


@conversations_router.delete(
    "/{conversation_id}/documents/{document_id}",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[ConversationDocumentsData],
    summary="Detach a document from a conversation",
)
def detach_conversation_document(
    conversation_id: str,
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: ChatService = Depends(get_chat_service),
) -> APIResponse[ConversationDocumentsData]:
    """Detach a single document from an owned conversation."""
    attached_documents = service.detach_document(
        db,
        current_user=current_user,
        conversation_id=conversation_id,
        document_id=document_id,
    )
    return APIResponse(
        success=True,
        message="Document detached from conversation",
        data=_to_conversation_documents_data(conversation_id, attached_documents),
    )


@conversations_router.get(
    "/{conversation_id}/messages",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[MessageListData],
    summary="List paginated messages in a conversation",
)
def list_conversation_messages(
    conversation_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: ChatService = Depends(get_chat_service),
) -> APIResponse[MessageListData]:
    """Return chronological paginated message history with safe citation snapshots."""
    items, total = service.get_messages(
        db,
        current_user=current_user,
        conversation_id=conversation_id,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 0
    return APIResponse(
        success=True,
        message="Messages retrieved successfully",
        data=MessageListData(
            items=[_to_message_data(item) for item in items],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        ),
    )


@conversations_router.post(
    "/{conversation_id}/messages",
    status_code=status.HTTP_201_CREATED,
    response_model=APIResponse[AskQuestionData],
    summary="Ask a grounded question inside a conversation",
)
def ask_conversation_question(
    conversation_id: str,
    payload: AskQuestionRequest,
    current_user: User = Depends(get_current_user),
    _rate_limit: None = Depends(rate_limit_chat),
    db: Session = Depends(get_db),
    service: ChatService = Depends(get_chat_service),
) -> APIResponse[AskQuestionData]:
    """Retrieve owned evidence, run RAG generation, verify citations, and persist turn."""
    result = service.ask_question(
        db,
        conversation_id=conversation_id,
        current_user=current_user,
        question=payload.question,
    )
    response_message = (
        "Insufficient evidence in selected documents"
        if result.insufficient_evidence
        else "Answer generated successfully"
    )
    return APIResponse(
        success=True,
        message=response_message,
        data=AskQuestionData(
            message_id=result.message_id,
            conversation_id=result.conversation_id,
            user_message_id=result.user_message_id,
            answer=result.answer,
            citations=[_to_citation_data(cit) for cit in result.citations],
            insufficient_evidence=result.insufficient_evidence,
            model_name=result.model_name,
            token_usage=result.token_usage,
        ),
    )


@messages_router.get(
    "/{message_id}",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[MessageData],
    summary="Get a single message with its citation snapshots",
)
def get_message_detail(
    message_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: ChatService = Depends(get_chat_service),
) -> APIResponse[MessageData]:
    """Return an owned conversation message and its safe citations."""
    detail = service.get_message_detail(
        db,
        current_user=current_user,
        message_id=message_id,
    )
    return APIResponse(
        success=True,
        message="Message retrieved successfully",
        data=_to_message_data(detail),
    )


@messages_router.get(
    "/{message_id}/citations",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[MessageCitationsData],
    summary="List safe citations associated with a message",
)
def list_message_citations(
    message_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: ChatService = Depends(get_chat_service),
) -> APIResponse[MessageCitationsData]:
    """Return verified/safe citation snapshots attached to an owned message."""
    snapshots = service.get_message_citations(
        db,
        current_user=current_user,
        message_id=message_id,
    )
    return APIResponse(
        success=True,
        message="Message citations retrieved successfully",
        data=MessageCitationsData(
            message_id=message_id,
            citations=[_to_citation_data(cit) for cit in snapshots],
        ),
    )


@citations_router.get(
    "/{citation_id}",
    status_code=status.HTTP_200_OK,
    response_model=APIResponse[CitationData],
    summary="Get a single verified or historical citation snapshot",
)
def get_citation_detail(
    citation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: ChatService = Depends(get_chat_service),
) -> APIResponse[CitationData]:
    """Return one safe citation snapshot owned by the authenticated user."""
    snapshot = service.get_citation_detail(
        db,
        current_user=current_user,
        citation_id=citation_id,
    )
    return APIResponse(
        success=True,
        message="Citation retrieved successfully",
        data=_to_citation_data(snapshot),
    )
