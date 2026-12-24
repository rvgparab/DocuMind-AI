"""Semantic retrieval service enforcing strict ownership and SQLite metadata hydration."""

from collections.abc import Sequence
from dataclasses import dataclass
import logging
import sqlite3
from typing import Protocol

from fastapi import status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import AppException
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.document_page import DocumentPage
from app.services.embedding_service import EmbeddingError, EmbeddingProvider, embedding_provider
from app.services.vector_store import VectorSearchResult, VectorStore, vector_store

logger = logging.getLogger(__name__)


class RetrievalError(AppException):
    """Raised when vector search or relational chunk hydration fails unexpectedly."""

    def __init__(self, message: str = "Document retrieval is temporarily unavailable") -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="RETRIEVAL_UNAVAILABLE",
            message=message,
        )


@dataclass(frozen=True)
class RetrievedChunk:
    """Hydrated chunk and canonical source metadata returned by a Retriever."""

    chunk_id: str
    document_id: str
    document_name: str
    page_id: str
    page_number: int
    chunk_index: int
    chunk_text: str
    similarity: float
    retrieval_method: str = "semantic"


@dataclass(frozen=True)
class RetrievalResult:
    """Typed outcome of a retrieval call, including clean empty-result diagnostics."""

    query: str
    chunks: list[RetrievedChunk]
    total_candidates: int
    filtered_below_threshold: int
    empty_reason: str | None = None

    @property
    def has_results(self) -> bool:
        return len(self.chunks) > 0


class Retriever(Protocol):
    """Interface shared by MVP semantic retrieval and later Phase 6 hybrid/reranked retrievers."""

    def retrieve(
        self,
        db: Session,
        *,
        user_id: str,
        query: str,
        document_ids: Sequence[str] | None = None,
        top_k: int | None = None,
        similarity_threshold: float | None = None,
        max_context_chunks: int | None = None,
    ) -> RetrievalResult: ...


class SemanticRetrievalService:
    """Retrieves relevant COMPLETED document chunks using FastEmbed + sqlite-vec."""

    def __init__(
        self,
        *,
        embedder: EmbeddingProvider | None = None,
        store: VectorStore | None = None,
    ) -> None:
        self._embedder = embedder
        self._store = store

    def _get_embedder(self) -> EmbeddingProvider:
        return self._embedder or embedding_provider

    def _get_store(self) -> VectorStore:
        return self._store or vector_store

    def _resolve_eligible_document_ids(
        self,
        db: Session,
        *,
        user_id: str,
        document_ids: Sequence[str] | None,
    ) -> tuple[list[str], str | None]:
        """Validate requested document_ids or gather all COMPLETED docs owned by user_id."""
        if document_ids is not None:
            if any(not doc_id or not doc_id.strip() for doc_id in document_ids):
                raise AppException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    error_code="VALIDATION_ERROR",
                    message="Document IDs must not be blank",
                )
            requested_ids = list(dict.fromkeys(doc_id.strip() for doc_id in document_ids))
            if not requested_ids:
                return [], "NO_SELECTED_DOCUMENTS"

            rows = db.execute(
                select(Document.id, Document.user_id, Document.processing_status).where(
                    Document.id.in_(requested_ids)
                )
            ).all()
            docs_by_id = {row.id: row for row in rows}

            for req_id in requested_ids:
                doc_row = docs_by_id.get(req_id)
                if doc_row is None or doc_row.processing_status == "DELETING":
                    raise AppException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        error_code="RESOURCE_NOT_FOUND",
                        message="One or more requested documents were not found",
                    )
                if doc_row.user_id != user_id:
                    raise AppException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        error_code="FORBIDDEN",
                        message="You do not have permission to access one or more requested documents",
                    )
                if doc_row.processing_status != "COMPLETED":
                    raise AppException(
                        status_code=status.HTTP_409_CONFLICT,
                        error_code="DOCUMENT_NOT_READY",
                        message=(
                            "All selected documents must finish processing before querying "
                            f"(found status: {doc_row.processing_status})"
                        ),
                    )
            return requested_ids, None

        completed_ids = list(
            db.scalars(
                select(Document.id).where(
                    Document.user_id == user_id,
                    Document.processing_status == "COMPLETED",
                )
            ).all()
        )
        if not completed_ids:
            return [], "NO_COMPLETED_DOCUMENTS"
        return completed_ids, None

    def _hydrate_chunks(
        self,
        db: Session,
        *,
        user_id: str,
        matches: Sequence[VectorSearchResult],
    ) -> list[RetrievedChunk]:
        """Load canonical chunk text and page/document metadata from SQLite in match order."""
        if not matches:
            return []

        chunk_ids = [match.chunk_id for match in matches]
        rows = db.execute(
            select(
                DocumentChunk.id.label("chunk_id"),
                DocumentChunk.document_id.label("document_id"),
                DocumentChunk.page_id.label("page_id"),
                DocumentChunk.chunk_index.label("chunk_index"),
                DocumentChunk.chunk_text.label("chunk_text"),
                Document.original_name.label("document_name"),
                DocumentPage.page_number.label("page_number"),
            )
            .join(Document, DocumentChunk.document_id == Document.id)
            .join(DocumentPage, DocumentChunk.page_id == DocumentPage.id)
            .where(
                DocumentChunk.id.in_(chunk_ids),
                Document.user_id == user_id,
                Document.processing_status == "COMPLETED",
            )
        ).all()

        hydrated_by_chunk_id = {row.chunk_id: row for row in rows}
        ordered_chunks: list[RetrievedChunk] = []
        for match in matches:
            row = hydrated_by_chunk_id.get(match.chunk_id)
            if row is None:
                continue
            ordered_chunks.append(
                RetrievedChunk(
                    chunk_id=row.chunk_id,
                    document_id=row.document_id,
                    document_name=row.document_name,
                    page_id=row.page_id,
                    page_number=int(row.page_number),
                    chunk_index=int(row.chunk_index),
                    chunk_text=row.chunk_text,
                    similarity=float(match.similarity),
                    retrieval_method="semantic",
                )
            )
        return ordered_chunks

    def retrieve(
        self,
        db: Session,
        *,
        user_id: str,
        query: str,
        document_ids: Sequence[str] | None = None,
        top_k: int | None = None,
        similarity_threshold: float | None = None,
        max_context_chunks: int | None = None,
    ) -> RetrievalResult:
        """Embed the query, search owned COMPLETED vectors, filter, and hydrate metadata."""
        cleaned_user_id = (user_id or "").strip()
        if not cleaned_user_id:
            raise AppException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                error_code="UNAUTHORIZED",
                message="Authenticated user context is required for retrieval",
            )

        cleaned_query = (query or "").strip()
        if not cleaned_query:
            raise AppException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="VALIDATION_ERROR",
                message="Question must not be empty",
            )

        effective_top_k = max(1, int(top_k if top_k is not None else settings.rag_top_k))
        effective_max_chunks = max(
            1,
            int(max_context_chunks if max_context_chunks is not None else settings.rag_max_context_chunks),
        )
        effective_threshold = float(
            similarity_threshold
            if similarity_threshold is not None
            else settings.rag_similarity_threshold
        )
        if not (0.0 <= effective_threshold <= 1.0):
            raise ValueError("similarity_threshold must be between 0.0 and 1.0")

        try:
            eligible_doc_ids, empty_reason = self._resolve_eligible_document_ids(
                db,
                user_id=cleaned_user_id,
                document_ids=document_ids,
            )
        except AppException:
            raise
        except (SQLAlchemyError, sqlite3.Error) as exc:
            logger.exception("Database error validating retrieval documents for user %s", cleaned_user_id)
            raise RetrievalError() from exc

        if not eligible_doc_ids:
            return RetrievalResult(
                query=cleaned_query,
                chunks=[],
                total_candidates=0,
                filtered_below_threshold=0,
                empty_reason=empty_reason,
            )

        # Release the implicit read transaction before running CPU embedding inference.
        if db.in_transaction() and not (db.new or db.dirty or db.deleted):
            db.rollback()

        try:
            query_embedding = self._get_embedder().embed_query(cleaned_query)
        except EmbeddingError:
            raise
        except Exception as exc:
            logger.exception("Unexpected embedding error during retrieval for user %s", cleaned_user_id)
            raise EmbeddingError("Embedding service is currently unavailable") from exc

        try:
            raw_matches = self._get_store().search(
                db,
                query_embedding=query_embedding,
                user_id=cleaned_user_id,
                document_ids=eligible_doc_ids,
                top_k=effective_top_k,
            )
            if not raw_matches:
                return RetrievalResult(
                    query=cleaned_query,
                    chunks=[],
                    total_candidates=0,
                    filtered_below_threshold=0,
                    empty_reason="NO_MATCHING_VECTORS",
                )

            threshold_matches = [
                match for match in raw_matches if match.similarity >= effective_threshold
            ]
            filtered_count = len(raw_matches) - len(threshold_matches)
            if not threshold_matches:
                return RetrievalResult(
                    query=cleaned_query,
                    chunks=[],
                    total_candidates=len(raw_matches),
                    filtered_below_threshold=filtered_count,
                    empty_reason="BELOW_SIMILARITY_THRESHOLD",
                )

            hydrated = self._hydrate_chunks(
                db,
                user_id=cleaned_user_id,
                matches=threshold_matches,
            )
        except AppException:
            raise
        except (SQLAlchemyError, sqlite3.Error, ValueError) as exc:
            logger.exception("Vector retrieval error for user %s", cleaned_user_id)
            raise RetrievalError() from exc

        bounded_chunks = hydrated[:effective_max_chunks]
        return RetrievalResult(
            query=cleaned_query,
            chunks=bounded_chunks,
            total_candidates=len(raw_matches),
            filtered_below_threshold=filtered_count,
            empty_reason=None if bounded_chunks else "SOURCE_UNAVAILABLE",
        )


RetrievalService = SemanticRetrievalService
retrieval_service = SemanticRetrievalService()


def get_retrieval_service() -> SemanticRetrievalService:
    """Return the shared semantic retrieval service instance."""
    return retrieval_service
