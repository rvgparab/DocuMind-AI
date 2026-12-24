"""Deterministic citation verification service enforcing source traceability and ownership."""

from collections.abc import Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
import logging
import re
from typing import Literal

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.citation import Citation
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.document_page import DocumentPage
from app.models.report_citation import ReportCitation
from app.services.retrieval_service import RetrievedChunk

logger = logging.getLogger(__name__)

VerificationStatus = Literal["VERIFIED", "REVIEW_REQUIRED", "FAILED", "SOURCE_DELETED"]

_WORD_TOKEN_RE = re.compile(r"[a-z0-9]+")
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
_UNAVAILABLE_DOCUMENT_NAME = "Unavailable source"
_MAX_QUOTED_TEXT_CHARS = 1000


@dataclass(frozen=True)
class CitationCandidate:
    """Candidate citation produced by an LLM or caller (metadata outside chunk_id is untrusted)."""

    chunk_id: str | None
    quoted_text: str | None = None
    # Optional LLM-supplied fields accepted only to be explicitly ignored in favor of SQLite.
    document_name: str | None = None
    page_number: int | None = None


@dataclass(frozen=True)
class VerifiedCitation:
    """Deterministically verified citation payload ready for SQLite persistence."""

    chunk_id: str | None
    document_id: str | None
    document_name: str
    page_number: int
    quoted_text: str | None
    verification_status: VerificationStatus
    reason: str


@dataclass(frozen=True)
class CitationSnapshot:
    """Safe API-ready view of a persisted Citation, scrubbing deleted source content."""

    citation_id: str
    message_id: str
    chunk_id: str | None
    document_id: str | None
    document_name: str
    page_number: int
    quoted_text: str | None
    verification_status: str
    source_available: bool


@dataclass(frozen=True)
class ReportCitationSnapshot:
    """Safe API-ready view of a persisted ReportCitation, scrubbing deleted sources."""

    citation_id: str
    report_id: str
    section_id: str
    chunk_id: str | None
    document_id: str | None
    document_name: str
    page_number: int
    quoted_text: str | None
    verification_status: str
    source_available: bool


def _normalize_whitespace(text: str) -> str:
    return " ".join(text.split())


def _tokenize(text: str) -> list[str]:
    return _WORD_TOKEN_RE.findall(text.lower())


def _best_window_similarity(quote: str, source: str) -> float:
    """Compute bounded SequenceMatcher similarity against the best-length source window."""
    if not quote or not source:
        return 0.0
    q_len = len(quote)
    if len(source) <= q_len:
        return SequenceMatcher(None, quote, source).ratio()

    step = max(1, q_len // 4)
    best = 0.0
    for start in range(0, len(source) - q_len + 1, step):
        window = source[start : start + q_len]
        ratio = SequenceMatcher(None, quote, window).ratio()
        if ratio > best:
            best = ratio
    tail_ratio = SequenceMatcher(None, quote, source[-q_len:]).ratio()
    return max(best, tail_ratio)


def _evaluate_quotation_support(
    quoted_text: str | None,
    source_chunk_text: str,
) -> tuple[VerificationStatus, str | None, str]:
    """Verify whether quoted_text is supported by source_chunk_text."""
    stripped_quote = (quoted_text or "").strip()
    if not stripped_quote:
        return "FAILED", None, "UNSUPPORTED_QUOTE"

    bounded_quote = stripped_quote[:_MAX_QUOTED_TEXT_CHARS]

    # Rule 1: Exact substring match.
    if bounded_quote in source_chunk_text:
        return "VERIFIED", bounded_quote, "EXACT_MATCH"

    # Rule 2: Whitespace-normalized exact substring match.
    norm_quote = _normalize_whitespace(bounded_quote)
    norm_source = _normalize_whitespace(source_chunk_text)
    if norm_quote and norm_quote in norm_source:
        return "VERIFIED", norm_quote, "WHITESPACE_NORMALIZED_MATCH"

    # Rule 3: Approximate match or high token overlap -> REVIEW_REQUIRED.
    quote_tokens = _tokenize(norm_quote)
    source_tokens = _tokenize(norm_source)
    if not quote_tokens or not source_tokens:
        return "FAILED", None, "UNSUPPORTED_QUOTE"

    quote_set = set(quote_tokens)
    source_set = set(source_tokens)
    token_overlap = len(quote_set & source_set) / len(quote_set)

    quote_content = {tok for tok in quote_tokens if tok not in _STOPWORDS}
    source_content = {tok for tok in source_tokens if tok not in _STOPWORDS}
    content_shared = len(quote_content & source_content)
    content_overlap = (
        content_shared / len(quote_content) if quote_content else token_overlap
    )

    seq_ratio = _best_window_similarity(norm_quote.lower(), norm_source.lower())

    if seq_ratio >= 0.72 or (
        len(quote_tokens) >= 3
        and token_overlap >= 0.65
        and content_overlap >= 0.60
        and (content_shared >= 2 or not quote_content)
    ):
        return "REVIEW_REQUIRED", norm_quote, "APPROXIMATE_MATCH"

    return "FAILED", None, "UNSUPPORTED_QUOTE"


def _failed_citation(reason: str) -> VerifiedCitation:
    """Return a safe FAILED citation that never leaks private metadata or links."""
    return VerifiedCitation(
        chunk_id=None,
        document_id=None,
        document_name=_UNAVAILABLE_DOCUMENT_NAME,
        page_number=0,
        quoted_text=None,
        verification_status="FAILED",
        reason=reason,
    )


class CitationVerifier:
    """Deterministic citation verifier using retrieved context and canonical SQLite records."""

    def verify_candidates(
        self,
        db: Session,
        *,
        user_id: str,
        retrieved_chunks: Sequence[RetrievedChunk],
        candidates: Sequence[CitationCandidate],
    ) -> list[VerifiedCitation]:
        """Validate candidate citations strictly against retrieved context and SQLite."""
        cleaned_user_id = (user_id or "").strip()
        if not cleaned_user_id:
            raise AppException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                error_code="UNAUTHORIZED",
                message="Authenticated user context is required for citation verification",
            )

        if not candidates:
            return []

        retrieved_by_id = {chunk.chunk_id: chunk for chunk in retrieved_chunks}

        # Only query SQLite for chunk IDs actually present in the session's retrieved context.
        eligible_lookup_ids = list(
            dict.fromkeys(
                c.chunk_id.strip()
                for c in candidates
                if isinstance(c, CitationCandidate)
                and isinstance(c.chunk_id, str)
                and c.chunk_id.strip()
                and c.chunk_id.strip() in retrieved_by_id
            )
        )

        canonical_by_chunk_id: dict[str, object] = {}
        if eligible_lookup_ids:
            rows = db.execute(
                select(
                    DocumentChunk.id.label("chunk_id"),
                    DocumentChunk.document_id.label("document_id"),
                    DocumentChunk.chunk_text.label("chunk_text"),
                    Document.user_id.label("owner_user_id"),
                    Document.original_name.label("document_name"),
                    Document.page_count.label("page_count"),
                    Document.processing_status.label("processing_status"),
                    DocumentPage.page_number.label("page_number"),
                )
                .join(Document, DocumentChunk.document_id == Document.id)
                .join(DocumentPage, DocumentChunk.page_id == DocumentPage.id)
                .where(DocumentChunk.id.in_(eligible_lookup_ids))
            ).all()
            canonical_by_chunk_id = {row.chunk_id: row for row in rows}

        verified_results: list[VerifiedCitation] = []
        seen_pairs: set[tuple[str | None, str | None]] = set()

        for candidate in candidates:
            if not isinstance(candidate, CitationCandidate):
                verified_results.append(_failed_citation("MALFORMED_CANDIDATE"))
                continue

            raw_chunk_id = (
                candidate.chunk_id.strip()
                if isinstance(candidate.chunk_id, str)
                else ""
            )
            if not raw_chunk_id:
                verified_results.append(_failed_citation("EMPTY_CANDIDATE"))
                continue

            if raw_chunk_id not in retrieved_by_id:
                # Never trust or look up arbitrary chunk IDs absent from retrieval context.
                logger.warning("Rejected fabricated or unretrieved citation chunk_id for user %s", cleaned_user_id)
                verified_results.append(_failed_citation("FABRICATED_CHUNK_ID"))
                continue

            row = canonical_by_chunk_id.get(raw_chunk_id)
            if row is None or row.owner_user_id != cleaned_user_id:
                logger.warning("Rejected unauthorized or missing citation source for user %s", cleaned_user_id)
                verified_results.append(_failed_citation("UNAUTHORIZED_OR_UNAVAILABLE_SOURCE"))
                continue

            if row.processing_status == "DELETING":
                page_num = int(row.page_number) if int(row.page_number) >= 1 else 0
                verified_results.append(
                    VerifiedCitation(
                        chunk_id=None,
                        document_id=None,
                        document_name=row.document_name,
                        page_number=page_num,
                        quoted_text=None,
                        verification_status="SOURCE_DELETED",
                        reason="SOURCE_DELETED",
                    )
                )
                continue

            if row.processing_status != "COMPLETED":
                verified_results.append(_failed_citation("UNAUTHORIZED_OR_UNAVAILABLE_SOURCE"))
                continue

            page_number = int(row.page_number)
            if page_number < 1 or (row.page_count is not None and page_number > int(row.page_count)):
                verified_results.append(_failed_citation("INVALID_PAGE_REFERENCE"))
                continue

            retrieved_chunk = retrieved_by_id[raw_chunk_id]
            if (
                retrieved_chunk.document_id != row.document_id
                or retrieved_chunk.page_number != page_number
            ):
                verified_results.append(_failed_citation("METADATA_MISMATCH"))
                continue

            ver_status, resolved_quote, reason = _evaluate_quotation_support(
                candidate.quoted_text,
                row.chunk_text,
            )

            pair_key = (row.chunk_id, resolved_quote)
            if pair_key in seen_pairs:
                continue
            seen_pairs.add(pair_key)

            verified_results.append(
                VerifiedCitation(
                    chunk_id=row.chunk_id,
                    document_id=row.document_id,
                    document_name=row.document_name,
                    page_number=page_number,
                    quoted_text=resolved_quote,
                    verification_status=ver_status,
                    reason=reason,
                )
            )

        return verified_results

    @staticmethod
    def to_safe_snapshot(citation: Citation) -> CitationSnapshot:
        """Convert a persisted Citation ORM row into a safe snapshot, scrubbing deleted sources."""
        is_deleted = (
            citation.verification_status == "SOURCE_DELETED"
            or citation.document_id is None
            or citation.chunk_id is None
            or (
                citation.document is not None
                and citation.document.processing_status == "DELETING"
            )
        )
        if is_deleted:
            return CitationSnapshot(
                citation_id=citation.id,
                message_id=citation.message_id,
                chunk_id=None,
                document_id=None,
                document_name=citation.document_name,
                page_number=int(citation.page_number),
                quoted_text=None,
                verification_status="SOURCE_DELETED",
                source_available=False,
            )

        return CitationSnapshot(
            citation_id=citation.id,
            message_id=citation.message_id,
            chunk_id=citation.chunk_id,
            document_id=citation.document_id,
            document_name=citation.document_name,
            page_number=int(citation.page_number),
            quoted_text=citation.quoted_text,
            verification_status=citation.verification_status,
            source_available=citation.verification_status in {"VERIFIED", "REVIEW_REQUIRED"},
        )

    @staticmethod
    def to_safe_report_snapshot(citation: ReportCitation) -> ReportCitationSnapshot:
        """Convert a ReportCitation ORM row into a safe snapshot, scrubbing deleted sources."""
        is_deleted = (
            citation.verification_status == "SOURCE_DELETED"
            or citation.document_id is None
            or citation.chunk_id is None
            or (
                citation.document is not None
                and citation.document.processing_status == "DELETING"
            )
        )
        if is_deleted:
            return ReportCitationSnapshot(
                citation_id=citation.id,
                report_id=citation.report_id,
                section_id=citation.section_id,
                chunk_id=None,
                document_id=None,
                document_name=citation.document_name,
                page_number=int(citation.page_number),
                quoted_text=None,
                verification_status="SOURCE_DELETED",
                source_available=False,
            )

        return ReportCitationSnapshot(
            citation_id=citation.id,
            report_id=citation.report_id,
            section_id=citation.section_id,
            chunk_id=citation.chunk_id,
            document_id=citation.document_id,
            document_name=citation.document_name,
            page_number=int(citation.page_number),
            quoted_text=citation.quoted_text,
            verification_status=citation.verification_status,
            source_available=citation.verification_status in {"VERIFIED", "REVIEW_REQUIRED"},
        )


citation_verifier = CitationVerifier()


def get_citation_verifier() -> CitationVerifier:
    """Return the shared deterministic CitationVerifier instance."""
    return citation_verifier
