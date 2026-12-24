"""SQLAlchemy repository for conversations, attached documents, messages, and citations."""

from collections.abc import Sequence

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.exceptions import AppException
from app.core.permissions import assert_resource_owner
from app.core.security import utc_now
from app.models.citation import Citation
from app.models.conversation import Conversation
from app.models.conversation_document import ConversationDocument
from app.models.document import Document
from app.models.message import Message
from app.services.citation_verifier import (
    CitationSnapshot,
    CitationVerifier,
    VerifiedCitation,
)


class ConversationRepository:
    """Encapsulates strictly user-owned SQLite persistence for conversations and Q&A history."""

    @staticmethod
    def _validate_owned_document_ids(
        db: Session,
        *,
        user_id: str,
        document_ids: Sequence[str],
    ) -> list[Document]:
        """Verify every supplied document_id exists, is not DELETING, and belongs to user_id."""
        if any(not doc_id or not doc_id.strip() for doc_id in document_ids):
            raise AppException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                error_code="VALIDATION_ERROR",
                message="Document IDs must not be blank",
            )
        unique_ids = list(dict.fromkeys(doc_id.strip() for doc_id in document_ids))
        if not unique_ids:
            return []

        docs = list(db.scalars(select(Document).where(Document.id.in_(unique_ids))).all())
        docs_by_id = {doc.id: doc for doc in docs}

        ordered_docs: list[Document] = []
        for doc_id in unique_ids:
            doc = docs_by_id.get(doc_id)
            if doc is None or doc.processing_status == "DELETING":
                raise AppException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    error_code="RESOURCE_NOT_FOUND",
                    message="One or more requested documents were not found",
                )
            assert_resource_owner(doc.user_id, _OwnerProxy(user_id))
            ordered_docs.append(doc)
        return ordered_docs

    @staticmethod
    def get_by_id(db: Session, conversation_id: str) -> Conversation | None:
        statement = (
            select(Conversation)
            .options(selectinload(Conversation.conversation_documents))
            .where(Conversation.id == conversation_id)
        )
        return db.scalar(statement)

    @staticmethod
    def get_owned(
        db: Session,
        *,
        conversation_id: str,
        user_id: str,
    ) -> Conversation:
        conversation = ConversationRepository.get_by_id(db, conversation_id)
        if conversation is None:
            raise AppException(
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="RESOURCE_NOT_FOUND",
                message="Conversation not found",
            )
        if conversation.user_id != user_id:
            raise AppException(
                status_code=status.HTTP_403_FORBIDDEN,
                error_code="FORBIDDEN",
                message="You do not have permission to access this resource",
            )
        return conversation

    @staticmethod
    def create(
        db: Session,
        *,
        user_id: str,
        title: str,
        document_ids: Sequence[str] | None = None,
    ) -> Conversation:
        cleaned_title = (title or "").strip()
        if not cleaned_title:
            raise AppException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                error_code="VALIDATION_ERROR",
                message="Conversation title must not be empty",
            )

        owned_docs = (
            ConversationRepository._validate_owned_document_ids(
                db,
                user_id=user_id,
                document_ids=document_ids,
            )
            if document_ids
            else []
        )

        conversation = Conversation(
            user_id=user_id,
            title=cleaned_title[:255],
        )
        db.add(conversation)
        db.flush()

        for doc in owned_docs:
            db.add(
                ConversationDocument(
                    conversation_id=conversation.id,
                    document_id=doc.id,
                )
            )

        db.commit()
        return ConversationRepository.get_owned(
            db,
            conversation_id=conversation.id,
            user_id=user_id,
        )

    @staticmethod
    def list_for_user(
        db: Session,
        *,
        user_id: str,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Conversation], int]:
        total = (
            db.scalar(
                select(func.count(Conversation.id)).where(Conversation.user_id == user_id)
            )
            or 0
        )
        offset = max(0, (page - 1) * page_size)
        items = list(
            db.scalars(
                select(Conversation)
                .options(selectinload(Conversation.conversation_documents))
                .where(Conversation.user_id == user_id)
                .order_by(Conversation.updated_at.desc(), Conversation.created_at.desc())
                .offset(offset)
                .limit(page_size)
            ).all()
        )
        return items, int(total)

    @staticmethod
    def update_title(
        db: Session,
        *,
        conversation_id: str,
        user_id: str,
        title: str,
    ) -> Conversation:
        cleaned_title = (title or "").strip()
        if not cleaned_title:
            raise AppException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                error_code="VALIDATION_ERROR",
                message="Conversation title must not be empty",
            )
        conversation = ConversationRepository.get_owned(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
        )
        conversation.title = cleaned_title[:255]
        conversation.updated_at = utc_now()
        db.add(conversation)
        db.commit()
        db.refresh(conversation)
        return conversation

    @staticmethod
    def delete(
        db: Session,
        *,
        conversation_id: str,
        user_id: str,
    ) -> None:
        conversation = ConversationRepository.get_owned(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
        )
        db.delete(conversation)
        db.commit()

    @staticmethod
    def attach_documents(
        db: Session,
        *,
        conversation_id: str,
        user_id: str,
        document_ids: Sequence[str],
    ) -> list[Document]:
        conversation = ConversationRepository.get_owned(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
        )
        owned_docs = ConversationRepository._validate_owned_document_ids(
            db,
            user_id=user_id,
            document_ids=document_ids,
        )
        existing_ids = {link.document_id for link in conversation.conversation_documents}
        added_any = False
        for doc in owned_docs:
            if doc.id not in existing_ids:
                db.add(
                    ConversationDocument(
                        conversation_id=conversation.id,
                        document_id=doc.id,
                    )
                )
                existing_ids.add(doc.id)
                added_any = True

        if added_any:
            conversation.updated_at = utc_now()
            db.add(conversation)
            db.commit()

        return ConversationRepository.list_attached_documents(
            db,
            conversation_id=conversation.id,
            user_id=user_id,
        )

    @staticmethod
    def detach_documents(
        db: Session,
        *,
        conversation_id: str,
        user_id: str,
        document_ids: Sequence[str],
    ) -> int:
        conversation = ConversationRepository.get_owned(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
        )
        unique_ids = list(
            dict.fromkeys(doc_id.strip() for doc_id in document_ids if doc_id and doc_id.strip())
        )
        if not unique_ids:
            return 0

        removed = (
            db.query(ConversationDocument)
            .filter(
                ConversationDocument.conversation_id == conversation.id,
                ConversationDocument.document_id.in_(unique_ids),
            )
            .delete(synchronize_session=False)
        )
        if removed:
            conversation.updated_at = utc_now()
            db.add(conversation)
        db.commit()
        return int(removed or 0)

    @staticmethod
    def replace_attached_documents(
        db: Session,
        *,
        conversation_id: str,
        user_id: str,
        document_ids: Sequence[str],
    ) -> list[Document]:
        conversation = ConversationRepository.get_owned(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
        )
        owned_docs = ConversationRepository._validate_owned_document_ids(
            db,
            user_id=user_id,
            document_ids=document_ids,
        )

        db.query(ConversationDocument).filter(
            ConversationDocument.conversation_id == conversation.id
        ).delete(synchronize_session=False)

        for doc in owned_docs:
            db.add(
                ConversationDocument(
                    conversation_id=conversation.id,
                    document_id=doc.id,
                )
            )
        conversation.updated_at = utc_now()
        db.add(conversation)
        db.commit()

        return ConversationRepository.list_attached_documents(
            db,
            conversation_id=conversation.id,
            user_id=user_id,
        )

    @staticmethod
    def update(
        db: Session,
        *,
        conversation_id: str,
        user_id: str,
        title: str | None = None,
        document_ids: Sequence[str] | None = None,
    ) -> Conversation:
        """Atomically update title and/or replace attached documents when supplied."""
        if title is None and document_ids is None:
            raise AppException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                error_code="VALIDATION_ERROR",
                message="At least one of 'title' or 'document_ids' must be supplied",
            )

        cleaned_title: str | None = None
        if title is not None:
            cleaned_title = title.strip()
            if not cleaned_title:
                raise AppException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    error_code="VALIDATION_ERROR",
                    message="Conversation title must not be empty",
                )

        conversation = ConversationRepository.get_owned(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
        )

        owned_docs: list[Document] | None = None
        if document_ids is not None:
            owned_docs = ConversationRepository._validate_owned_document_ids(
                db,
                user_id=user_id,
                document_ids=document_ids,
            )

        if cleaned_title is not None:
            conversation.title = cleaned_title[:255]

        if owned_docs is not None:
            db.query(ConversationDocument).filter(
                ConversationDocument.conversation_id == conversation.id
            ).delete(synchronize_session=False)
            for doc in owned_docs:
                db.add(
                    ConversationDocument(
                        conversation_id=conversation.id,
                        document_id=doc.id,
                    )
                )

        conversation.updated_at = utc_now()
        db.add(conversation)
        db.commit()
        return ConversationRepository.get_owned(
            db,
            conversation_id=conversation.id,
            user_id=user_id,
        )

    @staticmethod
    def list_attached_documents(
        db: Session,
        *,
        conversation_id: str,
        user_id: str,
    ) -> list[Document]:
        ConversationRepository.get_owned(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
        )
        statement = (
            select(Document)
            .join(ConversationDocument, ConversationDocument.document_id == Document.id)
            .where(
                ConversationDocument.conversation_id == conversation_id,
                Document.user_id == user_id,
                Document.processing_status != "DELETING",
            )
            .order_by(ConversationDocument.added_at.asc())
        )
        return list(db.scalars(statement).all())

    @staticmethod
    def add_user_message(
        db: Session,
        *,
        conversation_id: str,
        user_id: str,
        content: str,
    ) -> Message:
        cleaned = (content or "").strip()
        if not cleaned:
            raise AppException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                error_code="VALIDATION_ERROR",
                message="Message content must not be empty",
            )
        conversation = ConversationRepository.get_owned(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
        )
        now = utc_now()
        message = Message(
            conversation_id=conversation.id,
            role="USER",
            content=cleaned,
            insufficient_evidence=False,
            created_at=now,
        )
        conversation.updated_at = now
        db.add(message)
        db.add(conversation)
        db.commit()
        db.refresh(message)
        return message

    @staticmethod
    def add_assistant_message_with_citations(
        db: Session,
        *,
        conversation_id: str,
        user_id: str,
        content: str,
        insufficient_evidence: bool,
        model_name: str | None = None,
        token_usage: dict[str, int] | None = None,
        verified_citations: Sequence[VerifiedCitation] = (),
    ) -> Message:
        cleaned = (content or "").strip()
        if not cleaned:
            raise AppException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                error_code="VALIDATION_ERROR",
                message="Assistant message content must not be empty",
            )
        conversation = ConversationRepository.get_owned(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
        )
        now = utc_now()
        message = Message(
            conversation_id=conversation.id,
            role="ASSISTANT",
            content=cleaned,
            insufficient_evidence=bool(insufficient_evidence),
            model_name=model_name,
            token_usage=token_usage,
            created_at=now,
        )
        db.add(message)
        db.flush()

        for cit in verified_citations:
            db.add(
                Citation(
                    message_id=message.id,
                    chunk_id=cit.chunk_id,
                    document_id=cit.document_id,
                    document_name=cit.document_name,
                    page_number=cit.page_number,
                    quoted_text=cit.quoted_text,
                    verification_status=cit.verification_status,
                )
            )

        conversation.updated_at = now
        db.add(conversation)
        db.commit()

        return ConversationRepository.get_message_owned(
            db,
            message_id=message.id,
            user_id=user_id,
        )

    @staticmethod
    def add_citations(
        db: Session,
        *,
        message_id: str,
        user_id: str,
        verified_citations: Sequence[VerifiedCitation],
    ) -> list[Citation]:
        message = ConversationRepository.get_message_owned(
            db,
            message_id=message_id,
            user_id=user_id,
        )
        created: list[Citation] = []
        for cit in verified_citations:
            row = Citation(
                message_id=message.id,
                chunk_id=cit.chunk_id,
                document_id=cit.document_id,
                document_name=cit.document_name,
                page_number=cit.page_number,
                quoted_text=cit.quoted_text,
                verification_status=cit.verification_status,
            )
            db.add(row)
            created.append(row)
        db.commit()
        for row in created:
            db.refresh(row)
        return created

    @staticmethod
    def list_messages(
        db: Session,
        *,
        conversation_id: str,
        user_id: str,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[Message], int]:
        ConversationRepository.get_owned(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
        )
        total = (
            db.scalar(
                select(func.count(Message.id)).where(
                    Message.conversation_id == conversation_id
                )
            )
            or 0
        )
        offset = max(0, (page - 1) * page_size)
        items = list(
            db.scalars(
                select(Message)
                .options(selectinload(Message.citations).selectinload(Citation.document))
                .where(Message.conversation_id == conversation_id)
                .order_by(Message.created_at.asc(), Message.id.asc())
                .offset(offset)
                .limit(page_size)
            ).all()
        )
        return items, int(total)

    @staticmethod
    def list_recent_messages(
        db: Session,
        *,
        conversation_id: str,
        user_id: str,
        limit: int = 6,
    ) -> list[Message]:
        """Return the most recent messages in chronological order for prompt history."""
        ConversationRepository.get_owned(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
        )
        if limit <= 0:
            return []
        recent_desc = list(
            db.scalars(
                select(Message)
                .where(Message.conversation_id == conversation_id)
                .order_by(Message.created_at.desc(), Message.id.desc())
                .limit(limit)
            ).all()
        )
        recent_desc.reverse()
        return recent_desc

    @staticmethod
    def get_message_owned(
        db: Session,
        *,
        message_id: str,
        user_id: str,
    ) -> Message:
        message = db.scalar(
            select(Message)
            .options(
                joinedload(Message.conversation),
                selectinload(Message.citations).selectinload(Citation.document),
            )
            .where(Message.id == message_id)
        )
        if message is None or message.conversation is None:
            raise AppException(
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="RESOURCE_NOT_FOUND",
                message="Message not found",
            )
        if message.conversation.user_id != user_id:
            raise AppException(
                status_code=status.HTTP_403_FORBIDDEN,
                error_code="FORBIDDEN",
                message="You do not have permission to access this resource",
            )
        return message

    @staticmethod
    def list_citations_for_message(
        db: Session,
        *,
        message_id: str,
        user_id: str,
    ) -> list[CitationSnapshot]:
        message = ConversationRepository.get_message_owned(
            db,
            message_id=message_id,
            user_id=user_id,
        )
        return [CitationVerifier.to_safe_snapshot(cit) for cit in message.citations]

    @staticmethod
    def get_citation_snapshot_owned(
        db: Session,
        *,
        citation_id: str,
        user_id: str,
    ) -> CitationSnapshot:
        citation = db.scalar(
            select(Citation)
            .options(
                joinedload(Citation.message).joinedload(Message.conversation),
                joinedload(Citation.document),
            )
            .where(Citation.id == citation_id)
        )
        if (
            citation is None
            or citation.message is None
            or citation.message.conversation is None
        ):
            raise AppException(
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="RESOURCE_NOT_FOUND",
                message="Citation not found",
            )
        if citation.message.conversation.user_id != user_id:
            raise AppException(
                status_code=status.HTTP_403_FORBIDDEN,
                error_code="FORBIDDEN",
                message="You do not have permission to access this resource",
            )
        return CitationVerifier.to_safe_snapshot(citation)


class _OwnerProxy:
    """Lightweight User-compatible id wrapper for assert_resource_owner."""

    def __init__(self, user_id: str) -> None:
        self.id = user_id
