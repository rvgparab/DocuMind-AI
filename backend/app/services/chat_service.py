"""RAG orchestration service coordinating retrieval, prompting, LLM generation, and citation verification."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
import json
import logging
import re

from fastapi import status
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.conversation import Conversation
from app.models.document import Document
from app.models.message import Message
from app.models.user import User
from app.repositories.conversation_repository import ConversationRepository
from app.services.citation_verifier import (
    CitationCandidate,
    CitationSnapshot,
    CitationVerifier,
    VerifiedCitation,
    citation_verifier,
)
from app.services.llm_provider import LLMProvider, LLMUnavailableError, get_llm_provider
from app.services.prompt_builder import PromptBuilder
from app.services.retrieval_service import RetrievedChunk, Retriever, retrieval_service

logger = logging.getLogger(__name__)

_MAX_QUESTION_CHARS = 4000
_JSON_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL | re.IGNORECASE)
_WORD_RE = re.compile(r"[a-z0-9]+")
_NUM_RE = re.compile(r"\b\d+(?:\.\d+)?\b")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "this",
        "to",
        "was",
        "were",
        "with",
    }
)
_REFUSAL_PHRASES = (
    "do not contain",
    "does not contain",
    "not enough evidence",
    "insufficient evidence",
    "insufficient supporting",
    "cannot determine",
    "not mentioned in the",
    "no supporting evidence",
)
_RAG_RESPONSE_JSON_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "insufficient_evidence": {"type": "boolean"},
        "citations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "chunk_id": {"type": "string"},
                    "quoted_text": {"type": "string"},
                },
                "required": ["chunk_id", "quoted_text"],
            },
        },
    },
    "required": ["answer", "insufficient_evidence", "citations"],
}


@dataclass(frozen=True)
class ParsedLLMResponse:
    """Validated structured payload extracted from an LLM JSON response."""

    answer: str
    insufficient_evidence: bool
    candidates: list[CitationCandidate]
    malformed: bool = False


@dataclass(frozen=True)
class MessageDetailData:
    """Typed message DTO with safe citation snapshots suitable for API responses."""

    message_id: str
    conversation_id: str
    role: str
    content: str
    insufficient_evidence: bool
    model_name: str | None
    token_usage: dict[str, int] | None
    citations: list[CitationSnapshot]
    created_at: datetime


@dataclass(frozen=True)
class AskQuestionResult:
    """Typed answer payload returned after persisting a Q&A turn."""

    message_id: str
    conversation_id: str
    user_message_id: str
    answer: str
    citations: list[CitationSnapshot]
    insufficient_evidence: bool
    model_name: str | None
    token_usage: dict[str, int] | None


def _strip_json_fence(raw_text: str) -> str:
    match = _JSON_FENCE_RE.match(raw_text or "")
    return match.group(1) if match else (raw_text or "").strip()


def parse_llm_rag_response(raw_content: str) -> ParsedLLMResponse:
    """Parse and validate structured JSON output from the LLM safely."""
    cleaned = _strip_json_fence(raw_content)
    try:
        payload = json.loads(cleaned)
    except (ValueError, TypeError):
        return ParsedLLMResponse(
            answer=(
                "Unable to verify a structured grounded answer from the model output. "
                "Please try asking your question again."
            ),
            insufficient_evidence=True,
            candidates=[],
            malformed=True,
        )

    if not isinstance(payload, dict):
        return ParsedLLMResponse(
            answer=(
                "Unable to verify a structured grounded answer from the model output. "
                "Please try asking your question again."
            ),
            insufficient_evidence=True,
            candidates=[],
            malformed=True,
        )

    raw_answer = payload.get("answer")
    answer = raw_answer.strip() if isinstance(raw_answer, str) else ""
    raw_insufficient = payload.get("insufficient_evidence")
    insufficient = bool(raw_insufficient) if isinstance(raw_insufficient, bool) else False

    if not answer:
        return ParsedLLMResponse(
            answer="Insufficient supporting evidence was found in the selected documents.",
            insufficient_evidence=True,
            candidates=[],
            malformed=not insufficient,
        )

    raw_citations = payload.get("citations")
    candidates: list[CitationCandidate] = []
    if isinstance(raw_citations, list):
        for item in raw_citations:
            if not isinstance(item, dict):
                continue
            raw_chunk_id = item.get("chunk_id")
            if not isinstance(raw_chunk_id, str) or not raw_chunk_id.strip():
                raw_chunk_id = item.get("ref")
            quoted_text = item.get("quoted_text")
            doc_name = item.get("document_name")
            page_num = item.get("page_number")
            candidates.append(
                CitationCandidate(
                    chunk_id=raw_chunk_id if isinstance(raw_chunk_id, str) else None,
                    quoted_text=quoted_text if isinstance(quoted_text, str) else None,
                    document_name=doc_name if isinstance(doc_name, str) else None,
                    page_number=page_num if isinstance(page_num, int) and not isinstance(page_num, bool) else None,
                )
            )

    return ParsedLLMResponse(
        answer=answer,
        insufficient_evidence=insufficient,
        candidates=candidates,
        malformed=False,
    )


def _resolve_evidence_ref_aliases(
    candidates: Sequence[CitationCandidate],
    retrieved_chunks: Sequence[RetrievedChunk],
) -> list[CitationCandidate]:
    """Map short prompt reference aliases (e.g. 'E1') deterministically to chunk UUIDs."""
    ref_map = {f"E{idx}": chunk.chunk_id for idx, chunk in enumerate(retrieved_chunks, start=1)}
    resolved: list[CitationCandidate] = []
    for candidate in candidates:
        raw_id = (candidate.chunk_id or "").strip()
        canonical_id = ref_map.get(raw_id.upper(), candidate.chunk_id)
        if canonical_id != candidate.chunk_id:
            resolved.append(
                CitationCandidate(
                    chunk_id=canonical_id,
                    quoted_text=candidate.quoted_text,
                    document_name=candidate.document_name,
                    page_number=candidate.page_number,
                )
            )
        else:
            resolved.append(candidate)
    return resolved


def _is_refusal_answer(answer: str) -> bool:
    lowered = (answer or "").lower()
    return any(phrase in lowered for phrase in _REFUSAL_PHRASES)


def _build_deterministic_grounding_candidates(
    answer: str,
    retrieved_chunks: Sequence[RetrievedChunk],
    *,
    max_candidates: int = 2,
) -> list[CitationCandidate]:
    """Construct conservative citation candidates ONLY when retrieved chunks strongly support answer.

    Used strictly when the model sets insufficient_evidence=false with a substantive answer
    but omits the citations array. Never matches unsupported or numeric-contradicting claims.
    """
    if not answer or _is_refusal_answer(answer) or not retrieved_chunks:
        return []

    answer_tokens = _WORD_RE.findall(answer.lower())
    answer_content = [tok for tok in answer_tokens if tok not in _STOPWORDS]
    if not answer_content:
        return []

    answer_content_set = set(answer_content)
    answer_numbers = set(_NUM_RE.findall(answer))
    bigrams = {
        f"{answer_content[i]} {answer_content[i + 1]}"
        for i in range(len(answer_content) - 1)
    }

    scored: list[tuple[float, str, str]] = []
    seen_chunks: set[str] = set()

    for chunk in retrieved_chunks:
        if chunk.chunk_id in seen_chunks:
            continue
        raw_sentences = [
            seg.strip()
            for seg in _SENTENCE_SPLIT_RE.split(chunk.chunk_text or "")
            if seg and seg.strip()
        ]
        if not raw_sentences and (chunk.chunk_text or "").strip():
            raw_sentences = [(chunk.chunk_text or "").strip()]

        best_score = 0.0
        best_sentence = ""

        for sentence in raw_sentences:
            sent_tokens = _WORD_RE.findall(sentence.lower())
            sent_content = [tok for tok in sent_tokens if tok not in _STOPWORDS]
            if not sent_content:
                continue

            sent_content_set = set(sent_content)
            shared = answer_content_set & sent_content_set
            if not shared:
                continue

            if answer_numbers:
                sent_numbers = set(_NUM_RE.findall(sentence))
                if not (answer_numbers & sent_numbers):
                    continue

            overlap_ratio = len(shared) / len(answer_content_set)
            min_shared_required = 1 if len(answer_content_set) <= 2 else 2
            sent_norm_content = " ".join(sent_content)
            has_phrase_match = any(bg in sent_norm_content for bg in bigrams)

            if len(shared) < min_shared_required:
                continue
            if overlap_ratio < 0.5 and not has_phrase_match:
                continue

            score = overlap_ratio + (0.25 if has_phrase_match else 0.0) + (0.1 * chunk.similarity)
            if score > best_score:
                best_score = score
                best_sentence = sentence

        if best_sentence:
            seen_chunks.add(chunk.chunk_id)
            scored.append((best_score, chunk.chunk_id, best_sentence[:1000]))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [
        CitationCandidate(chunk_id=chunk_id, quoted_text=sentence)
        for _score, chunk_id, sentence in scored[:max_candidates]
    ]


def _to_message_detail(message: Message) -> MessageDetailData:
    return MessageDetailData(
        message_id=message.id,
        conversation_id=message.conversation_id,
        role=message.role,
        content=message.content,
        insufficient_evidence=bool(message.insufficient_evidence),
        model_name=message.model_name,
        token_usage=message.token_usage,
        citations=[CitationVerifier.to_safe_snapshot(cit) for cit in message.citations],
        created_at=message.created_at,
    )


class ChatService:
    """Coordinates conversations, RAG retrieval, LLM calls, and deterministic citations."""

    def __init__(
        self,
        *,
        retriever: Retriever | None = None,
        llm_provider: LLMProvider | None = None,
        verifier: CitationVerifier | None = None,
        prompt_builder: PromptBuilder | None = None,
    ) -> None:
        self._retriever = retriever
        self._llm_provider = llm_provider
        self._verifier = verifier
        self._prompt_builder = prompt_builder or PromptBuilder()

    def _get_retriever(self) -> Retriever:
        return self._retriever or retrieval_service

    def _get_llm(self) -> LLMProvider:
        if self._llm_provider is not None:
            return self._llm_provider
        try:
            return get_llm_provider()
        except ValueError as exc:
            logger.warning("Invalid LLM provider configuration: %s", exc)
            raise LLMUnavailableError("Configured LLM runtime is unavailable.") from exc

    def _get_verifier(self) -> CitationVerifier:
        return self._verifier or citation_verifier

    @staticmethod
    def _require_authenticated_user_id(current_user: User | None) -> str:
        if current_user is None or not (current_user.id or "").strip():
            raise AppException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                error_code="UNAUTHORIZED",
                message="Authentication is required",
            )
        return current_user.id

    def create_conversation(
        self,
        db: Session,
        *,
        current_user: User,
        title: str,
        document_ids: Sequence[str] | None = None,
    ) -> Conversation:
        user_id = self._require_authenticated_user_id(current_user)
        return ConversationRepository.create(
            db,
            user_id=user_id,
            title=title,
            document_ids=document_ids,
        )

    def list_conversations(
        self,
        db: Session,
        *,
        current_user: User,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Conversation], int]:
        user_id = self._require_authenticated_user_id(current_user)
        return ConversationRepository.list_for_user(
            db,
            user_id=user_id,
            page=page,
            page_size=page_size,
        )

    def get_conversation(
        self,
        db: Session,
        *,
        current_user: User,
        conversation_id: str,
    ) -> Conversation:
        user_id = self._require_authenticated_user_id(current_user)
        return ConversationRepository.get_owned(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
        )

    def get_conversation_detail(
        self,
        db: Session,
        *,
        current_user: User,
        conversation_id: str,
    ) -> tuple[Conversation, list[Document]]:
        """Return lightweight owned conversation metadata and attached documents."""
        user_id = self._require_authenticated_user_id(current_user)
        conversation = ConversationRepository.get_owned(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
        )
        attached_docs = ConversationRepository.list_attached_documents(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
        )
        return conversation, attached_docs

    def list_attached_documents(
        self,
        db: Session,
        *,
        current_user: User,
        conversation_id: str,
    ) -> list[Document]:
        user_id = self._require_authenticated_user_id(current_user)
        return ConversationRepository.list_attached_documents(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
        )

    def update_conversation(
        self,
        db: Session,
        *,
        current_user: User,
        conversation_id: str,
        title: str | None = None,
        document_ids: Sequence[str] | None = None,
    ) -> Conversation:
        user_id = self._require_authenticated_user_id(current_user)
        return ConversationRepository.update(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
            title=title,
            document_ids=document_ids,
        )

    def delete_conversation(
        self,
        db: Session,
        *,
        current_user: User,
        conversation_id: str,
    ) -> None:
        user_id = self._require_authenticated_user_id(current_user)
        ConversationRepository.delete(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
        )

    def attach_documents(
        self,
        db: Session,
        *,
        current_user: User,
        conversation_id: str,
        document_ids: Sequence[str],
    ) -> list[Document]:
        user_id = self._require_authenticated_user_id(current_user)
        return ConversationRepository.attach_documents(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
            document_ids=document_ids,
        )

    def detach_documents(
        self,
        db: Session,
        *,
        current_user: User,
        conversation_id: str,
        document_ids: Sequence[str],
    ) -> int:
        user_id = self._require_authenticated_user_id(current_user)
        return ConversationRepository.detach_documents(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
            document_ids=document_ids,
        )

    def detach_document(
        self,
        db: Session,
        *,
        current_user: User,
        conversation_id: str,
        document_id: str,
    ) -> list[Document]:
        """Detach one document from an owned conversation and return remaining docs."""
        user_id = self._require_authenticated_user_id(current_user)
        cleaned_doc_id = (document_id or "").strip()
        if not cleaned_doc_id:
            raise AppException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                error_code="VALIDATION_ERROR",
                message="Document ID must not be blank",
            )
        removed = ConversationRepository.detach_documents(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
            document_ids=[cleaned_doc_id],
        )
        if removed == 0:
            raise AppException(
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="RESOURCE_NOT_FOUND",
                message="Document is not attached to this conversation",
            )
        return ConversationRepository.list_attached_documents(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
        )

    def get_messages(
        self,
        db: Session,
        *,
        current_user: User,
        conversation_id: str,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[MessageDetailData], int]:
        user_id = self._require_authenticated_user_id(current_user)
        messages, total = ConversationRepository.list_messages(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
            page=page,
            page_size=page_size,
        )
        return [_to_message_detail(msg) for msg in messages], total

    def get_message_detail(
        self,
        db: Session,
        *,
        current_user: User,
        message_id: str,
    ) -> MessageDetailData:
        user_id = self._require_authenticated_user_id(current_user)
        message = ConversationRepository.get_message_owned(
            db,
            message_id=message_id,
            user_id=user_id,
        )
        return _to_message_detail(message)

    def get_message_citations(
        self,
        db: Session,
        *,
        current_user: User,
        message_id: str,
    ) -> list[CitationSnapshot]:
        """Return safe citation snapshots for an owned conversation message."""
        user_id = self._require_authenticated_user_id(current_user)
        return ConversationRepository.list_citations_for_message(
            db,
            message_id=message_id,
            user_id=user_id,
        )

    def get_citation_detail(
        self,
        db: Session,
        *,
        current_user: User,
        citation_id: str,
    ) -> CitationSnapshot:
        user_id = self._require_authenticated_user_id(current_user)
        return ConversationRepository.get_citation_snapshot_owned(
            db,
            citation_id=citation_id,
            user_id=user_id,
        )

    def ask_question(
        self,
        db: Session,
        *,
        conversation_id: str,
        current_user: User,
        question: str,
    ) -> AskQuestionResult:
        """Execute end-to-end grounded RAG Q&A for a user's conversation."""
        # 1. Validate authenticated user, question, and conversation ownership.
        user_id = self._require_authenticated_user_id(current_user)
        cleaned_question = (question or "").strip()
        if not cleaned_question:
            raise AppException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                error_code="VALIDATION_ERROR",
                message="Question must not be empty",
            )
        if len(cleaned_question) > _MAX_QUESTION_CHARS:
            raise AppException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                error_code="VALIDATION_ERROR",
                message=f"Question must not exceed {_MAX_QUESTION_CHARS} characters",
            )

        ConversationRepository.get_owned(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
        )

        # 2. Validate attached document scope before persisting messages.
        attached_docs = ConversationRepository.list_attached_documents(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
        )
        for doc in attached_docs:
            if doc.processing_status != "COMPLETED":
                raise AppException(
                    status_code=status.HTTP_409_CONFLICT,
                    error_code="DOCUMENT_NOT_READY",
                    message=(
                        "All documents in this conversation must complete processing "
                        f"before asking questions (found status: {doc.processing_status})"
                    ),
                )
        attached_doc_ids = [doc.id for doc in attached_docs]

        # Read recent bounded history before committing the new user turn.
        prior_history = ConversationRepository.list_recent_messages(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
        )

        # 3. Persist the user message in a short atomic SQLite transaction (no lock held after).
        user_message = ConversationRepository.add_user_message(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
            content=cleaned_question,
        )

        # 4. Retrieve relevant passages outside any write transaction.
        retrieval_result = self._get_retriever().retrieve(
            db,
            user_id=user_id,
            query=cleaned_question,
            document_ids=attached_doc_ids,
        )
        # End SQLAlchemy's implicit read transaction cleanly before any LLM network call.
        db.rollback()

        # 5. If retrieval found no qualifying evidence, skip the LLM completely.
        if not retrieval_result.has_results:
            insufficient_answer = (
                "No documents are currently attached to this conversation. "
                "Please select at least one completed document to ask grounded questions."
                if retrieval_result.empty_reason == "NO_SELECTED_DOCUMENTS"
                else (
                    "I could not find sufficient supporting evidence in the selected documents "
                    "to answer this question reliably."
                )
            )
            assistant_msg = ConversationRepository.add_assistant_message_with_citations(
                db,
                conversation_id=conversation_id,
                user_id=user_id,
                content=insufficient_answer,
                insufficient_evidence=True,
                model_name=None,
                token_usage=None,
                verified_citations=(),
            )
            return AskQuestionResult(
                message_id=assistant_msg.id,
                conversation_id=conversation_id,
                user_message_id=user_message.id,
                answer=assistant_msg.content,
                citations=[],
                insufficient_evidence=True,
                model_name=None,
                token_usage=None,
            )

        # 6-8. Build untrusted-evidence-delimited prompt with JSON schema instructions.
        prompt_messages = self._prompt_builder.build_rag_messages(
            question=cleaned_question,
            retrieved_chunks=retrieval_result.chunks,
            history=prior_history,
        )

        # 9. Call LLM outside any SQLite transaction.
        llm_result = self._get_llm().generate(
            prompt_messages,
            response_format=_RAG_RESPONSE_JSON_SCHEMA,
        )

        # 10. Parse and validate structured LLM output safely.
        parsed = parse_llm_rag_response(llm_result.content)

        # 11-13. Deterministically verify citations, keep only VERIFIED / REVIEW_REQUIRED,
        # never promote REVIEW_REQUIRED to VERIFIED, and mark insufficient evidence if unsupported.
        trusted_citations: list[VerifiedCitation] = []
        final_insufficient = parsed.insufficient_evidence
        final_answer = parsed.answer

        if not parsed.malformed and not parsed.insufficient_evidence:
            resolved_candidates = _resolve_evidence_ref_aliases(
                parsed.candidates,
                retrieval_result.chunks,
            )
            if resolved_candidates:
                verified_all = self._get_verifier().verify_candidates(
                    db,
                    user_id=user_id,
                    retrieved_chunks=retrieval_result.chunks,
                    candidates=resolved_candidates,
                )
                db.rollback()
                trusted_citations = [
                    cit
                    for cit in verified_all
                    if cit.verification_status in {"VERIFIED", "REVIEW_REQUIRED"}
                ]
            else:
                # Deterministic server-side grounding ONLY when the model gave a substantive
                # answer (insufficient_evidence=false) but omitted the citations array.
                # Server-grounded citations remain REVIEW_REQUIRED (never auto-marked VERIFIED).
                fallback_candidates = _build_deterministic_grounding_candidates(
                    parsed.answer,
                    retrieval_result.chunks,
                )
                if fallback_candidates:
                    verified_fallback = self._get_verifier().verify_candidates(
                        db,
                        user_id=user_id,
                        retrieved_chunks=retrieval_result.chunks,
                        candidates=fallback_candidates,
                    )
                    db.rollback()
                    trusted_citations = [
                        VerifiedCitation(
                            chunk_id=cit.chunk_id,
                            document_id=cit.document_id,
                            document_name=cit.document_name,
                            page_number=cit.page_number,
                            quoted_text=cit.quoted_text,
                            verification_status="REVIEW_REQUIRED",
                            reason="SERVER_GROUNDED_OMITTED_CITATION",
                        )
                        for cit in verified_fallback
                        if cit.verification_status in {"VERIFIED", "REVIEW_REQUIRED"}
                    ]

            if not trusted_citations:
                final_insufficient = True
                final_answer = (
                    "I could not verify sufficient supporting citations from the selected documents "
                    "for this answer."
                )

        if final_insufficient:
            trusted_citations = []

        # 14. Persist assistant message and safe citations in one short atomic commit.
        assistant_msg = ConversationRepository.add_assistant_message_with_citations(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
            content=final_answer,
            insufficient_evidence=final_insufficient,
            model_name=llm_result.model_name,
            token_usage=llm_result.token_usage,
            verified_citations=trusted_citations,
        )

        return AskQuestionResult(
            message_id=assistant_msg.id,
            conversation_id=conversation_id,
            user_message_id=user_message.id,
            answer=assistant_msg.content,
            citations=[CitationVerifier.to_safe_snapshot(cit) for cit in assistant_msg.citations],
            insufficient_evidence=bool(assistant_msg.insufficient_evidence),
            model_name=assistant_msg.model_name,
            token_usage=assistant_msg.token_usage,
        )


chat_service = ChatService()
RAG_RESPONSE_JSON_SCHEMA = _RAG_RESPONSE_JSON_SCHEMA
resolve_evidence_ref_aliases = _resolve_evidence_ref_aliases
build_deterministic_grounding_candidates = _build_deterministic_grounding_candidates


def get_chat_service() -> ChatService:
    """Return the shared ChatService orchestration instance."""
    return chat_service
