"""Grounded research report orchestration, verification, and deletion safety."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
import json
import logging
import re

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import AppException
from app.db.session import SessionLocal
from app.models.document import Document
from app.models.report_citation import ReportCitation
from app.models.research_report import ResearchReport
from app.models.user import User
from app.repositories.collection_repository import CollectionRepository
from app.repositories.report_repository import ReportRepository
from app.schemas.report import (
    ReportCitationData,
    ReportDetailData,
    ReportSectionData,
    ReportSourceDocumentData,
    ReportSummaryData,
)
from app.services.chat_service import (
    RAG_RESPONSE_JSON_SCHEMA,
    build_deterministic_grounding_candidates,
    parse_llm_rag_response,
    resolve_evidence_ref_aliases,
)
from app.services.citation_verifier import (
    CitationVerifier,
    VerifiedCitation,
    citation_verifier,
)
from app.services.collection_service import CollectionService
from app.services.document_service import DocumentService
from app.services.llm_provider import (
    LLMGenerationError,
    LLMMessage,
    LLMProvider,
    LLMUnavailableError,
    get_llm_provider,
)
from app.services.prompt_builder import PromptBuilder
from app.services.retrieval_service import RetrievalError, Retriever, retrieval_service

logger = logging.getLogger(__name__)

_JSON_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL | re.IGNORECASE)
_DELETED_SOURCE_WARNING_PREFIX = (
    "One or more source documents were deleted after this report was generated. "
    "Affected quotations have been removed and deleted-source citations can no longer be verified."
)

_PLAN_JSON_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "sections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "query": {"type": "string"},
                },
                "required": ["title", "query"],
            },
        }
    },
    "required": ["sections"],
}

_SUMMARY_JSON_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "executive_summary": {"type": "string"},
    },
    "required": ["executive_summary"],
}


@dataclass(frozen=True)
class _PlannedSection:
    section_id: str
    title: str
    query: str


def _accumulate_usage(total: dict[str, int], addition: dict[str, int] | None) -> None:
    if not addition:
        return
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        val = addition.get(key)
        if isinstance(val, int) and val >= 0:
            total[key] = total.get(key, 0) + val


def _strip_fence(raw: str) -> str:
    match = _JSON_FENCE_RE.match(raw or "")
    return match.group(1) if match else (raw or "").strip()


def _fallback_planned_sections(research_question: str, max_sections: int) -> list[_PlannedSection]:
    target_count = max(2, min(max_sections, 3))
    angles = [
        ("Key Findings & Direct Evidence", research_question),
        (
            "Supporting Metrics & Technical Details",
            f"specific details, metrics, evidence, and mechanisms for: {research_question}",
        ),
        (
            "Comparisons, Caveats & Conclusions",
            f"comparisons, limitations, conditions, or conclusions regarding: {research_question}",
        ),
    ]
    return [
        _PlannedSection(section_id=f"section-{idx}", title=title, query=query)
        for idx, (title, query) in enumerate(angles[:target_count], start=1)
    ]


def _parse_planned_sections(
    raw_content: str,
    *,
    research_question: str,
    max_sections: int,
) -> list[_PlannedSection]:
    """Parse 2-3 bounded planned sections from planner JSON, with deterministic fallback."""
    target_count = max(2, min(max_sections, 3))
    fallback = _fallback_planned_sections(research_question, target_count)

    try:
        payload = json.loads(_strip_fence(raw_content))
    except (ValueError, TypeError):
        return fallback

    if not isinstance(payload, dict) or not isinstance(payload.get("sections"), list):
        return fallback

    parsed: list[_PlannedSection] = []
    seen_titles: set[str] = set()
    for item in payload["sections"]:
        if not isinstance(item, dict):
            continue
        raw_title = item.get("title")
        raw_query = item.get("query")
        if not isinstance(raw_title, str) or not isinstance(raw_query, str):
            continue
        title = " ".join(raw_title.split())[:140]
        query = " ".join(raw_query.split())[:500]
        if not title or not query or title.lower() in seen_titles:
            continue
        seen_titles.add(title.lower())
        parsed.append(
            _PlannedSection(
                section_id=f"section-{len(parsed) + 1}",
                title=title,
                query=query,
            )
        )
        if len(parsed) >= target_count:
            break

    if len(parsed) < 2:
        for candidate in fallback:
            if candidate.title.lower() not in seen_titles:
                parsed.append(
                    _PlannedSection(
                        section_id=f"section-{len(parsed) + 1}",
                        title=candidate.title,
                        query=candidate.query,
                    )
                )
                seen_titles.add(candidate.title.lower())
            if len(parsed) >= 2:
                break

    return parsed


def _parse_executive_summary(
    raw_content: str,
    *,
    supported_summaries: Sequence[str],
) -> str:
    deduped = list(dict.fromkeys(part.strip() for part in supported_summaries if part.strip()))
    fallback = " ".join(deduped)[:1600]
    try:
        payload = json.loads(_strip_fence(raw_content))
    except (ValueError, TypeError):
        return fallback

    if isinstance(payload, dict) and isinstance(payload.get("executive_summary"), str):
        candidate = " ".join(payload["executive_summary"].split())
        if candidate and "insufficient document evidence was provided" not in candidate.lower():
            return candidate[:1600]
    return fallback


class ResearchReportService:
    """Coordinates research report creation, listing, detail/export views, and generation."""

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
        self._prompt_builder = prompt_builder or PromptBuilder(max_history_messages=0)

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
    def _to_summary(report: ResearchReport) -> ReportSummaryData:
        content = report.content if isinstance(report.content, dict) else {}
        report_docs = report.report_documents or []
        deleted_docs = [
            rd
            for rd in report_docs
            if rd.document_id is None
            or (rd.document is not None and rd.document.processing_status == "DELETING")
        ]
        return ReportSummaryData(
            id=report.id,
            title=report.title,
            research_question=report.research_question,
            status=report.status,
            error_message=report.error_message,
            insufficient_evidence=bool(content.get("insufficient_evidence", False)),
            has_deleted_sources=len(deleted_docs) > 0,
            deleted_source_count=len(deleted_docs),
            source_document_count=len(report_docs),
            model_name=report.model_name,
            token_usage=report.token_usage,
            started_at=report.started_at,
            completed_at=report.completed_at,
            created_at=report.created_at,
            updated_at=report.updated_at,
        )

    @staticmethod
    def _to_detail(report: ResearchReport) -> ReportDetailData:
        summary = ResearchReportService._to_summary(report)
        content = report.content if isinstance(report.content, dict) else {}

        source_documents: list[ReportSourceDocumentData] = []
        deleted_source_names: list[str] = []
        for rd in report.report_documents or []:
            is_available = rd.document_id is not None and (
                rd.document is None or rd.document.processing_status != "DELETING"
            )
            if not is_available and rd.document_name not in deleted_source_names:
                deleted_source_names.append(rd.document_name)
            source_documents.append(
                ReportSourceDocumentData(
                    document_id=rd.document_id if is_available else None,
                    document_name=rd.document_name,
                    source_available=is_available,
                    added_at=rd.added_at,
                )
            )

        citations_by_section: dict[str, list[ReportCitationData]] = {}
        deleted_citation_found = False
        for cit in report.report_citations or []:
            snap = CitationVerifier.to_safe_report_snapshot(cit)
            if snap.verification_status == "SOURCE_DELETED":
                deleted_citation_found = True
                if snap.document_name not in deleted_source_names:
                    deleted_source_names.append(snap.document_name)
            citations_by_section.setdefault(snap.section_id, []).append(
                ReportCitationData(
                    citation_id=snap.citation_id,
                    report_id=snap.report_id,
                    section_id=snap.section_id,
                    chunk_id=snap.chunk_id,
                    document_id=snap.document_id,
                    document_name=snap.document_name,
                    page_number=snap.page_number,
                    quoted_text=snap.quoted_text,
                    verification_status=snap.verification_status,
                    source_available=snap.source_available,
                )
            )

        raw_sections = content.get("sections") if isinstance(content.get("sections"), list) else []
        sections: list[ReportSectionData] = []
        for idx, raw_sec in enumerate(raw_sections, start=1):
            if not isinstance(raw_sec, dict):
                continue
            section_id = str(raw_sec.get("section_id") or f"section-{idx}")
            sec_citations = citations_by_section.get(section_id, [])
            sec_has_deleted = any(
                c.verification_status == "SOURCE_DELETED" for c in sec_citations
            )
            sections.append(
                ReportSectionData(
                    section_id=section_id,
                    title=str(raw_sec.get("title") or f"Section {idx}"),
                    summary=str(raw_sec.get("summary") or ""),
                    insufficient_evidence=bool(raw_sec.get("insufficient_evidence", False)),
                    has_deleted_sources=sec_has_deleted,
                    citations=sec_citations,
                )
            )

        has_deleted = bool(deleted_source_names) or deleted_citation_found
        warning: str | None = None
        if has_deleted:
            names_text = ", ".join(deleted_source_names) if deleted_source_names else "deleted files"
            warning = f"{_DELETED_SOURCE_WARNING_PREFIX} Affected sources: {names_text}."

        raw_gaps = content.get("evidence_gaps") if isinstance(content.get("evidence_gaps"), list) else []
        evidence_gaps = [str(item) for item in raw_gaps if isinstance(item, str) and item.strip()]

        return ReportDetailData(
            id=summary.id,
            title=summary.title,
            research_question=summary.research_question,
            status=summary.status,
            error_message=summary.error_message,
            insufficient_evidence=summary.insufficient_evidence,
            has_deleted_sources=has_deleted,
            deleted_source_count=len(deleted_source_names) if deleted_source_names else summary.deleted_source_count,
            source_document_count=summary.source_document_count,
            model_name=summary.model_name,
            token_usage=summary.token_usage,
            started_at=summary.started_at,
            completed_at=summary.completed_at,
            created_at=summary.created_at,
            updated_at=summary.updated_at,
            executive_summary=(
                str(content.get("executive_summary"))
                if isinstance(content.get("executive_summary"), str)
                else None
            ),
            evidence_gaps=evidence_gaps,
            deleted_source_names=deleted_source_names,
            deleted_source_warning=warning,
            source_documents=source_documents,
            sections=sections,
        )

    @staticmethod
    def _resolve_source_documents(
        db: Session,
        *,
        current_user: User,
        document_ids: Sequence[str],
        collection_id: str | None,
    ) -> list[Document]:
        ordered_ids: list[str] = []
        seen: set[str] = set()

        if collection_id is not None:
            collection = CollectionService.get_owned_collection(
                db,
                collection_id=collection_id,
                current_user=current_user,
            )
            collection_docs = CollectionRepository.list_documents(
                db,
                collection_id=collection.id,
                user_id=current_user.id,
            )
            for doc in collection_docs:
                if doc.id not in seen:
                    seen.add(doc.id)
                    ordered_ids.append(doc.id)

        for raw_id in document_ids:
            cleaned = raw_id.strip()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                ordered_ids.append(cleaned)

        if not ordered_ids:
            raise AppException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                error_code="VALIDATION_ERROR",
                message="Select at least one completed document or a non-empty collection",
            )

        if len(ordered_ids) > settings.report_max_documents:
            raise AppException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                error_code="VALIDATION_ERROR",
                message=f"A research report may include at most {settings.report_max_documents} documents",
            )

        validated: list[Document] = []
        for doc_id in ordered_ids:
            doc = DocumentService.get_owned_document(
                db,
                document_id=doc_id,
                current_user=current_user,
            )
            if doc.processing_status != "COMPLETED":
                raise AppException(
                    status_code=status.HTTP_409_CONFLICT,
                    error_code="DOCUMENT_NOT_READY",
                    message=(
                        "Only completed documents can be included in a research report "
                        f"(found status: {doc.processing_status})"
                    ),
                )
            validated.append(doc)
        return validated

    @staticmethod
    def enqueue_report(
        db: Session,
        *,
        current_user: User,
        title: str,
        research_question: str,
        document_ids: Sequence[str],
        collection_id: str | None = None,
        notify_worker: Callable[[], None] | None = None,
    ) -> ReportSummaryData:
        """Validate source documents/collection and queue sequential report generation."""
        source_docs = ResearchReportService._resolve_source_documents(
            db,
            current_user=current_user,
            document_ids=document_ids,
            collection_id=collection_id,
        )
        report = ReportRepository.create_queued_report(
            db,
            user_id=current_user.id,
            title=title,
            research_question=research_question,
            source_documents=source_docs,
        )
        if notify_worker is not None:
            notify_worker()
        else:
            from app.services.document_worker import document_worker

            document_worker.notify()
        return ResearchReportService._to_summary(report)

    @staticmethod
    def list_reports(
        db: Session,
        *,
        current_user: User,
        page: int,
        page_size: int,
        status_filter: str | None,
        search: str | None,
    ) -> tuple[list[ReportSummaryData], int]:
        reports, total = ReportRepository.list_for_user(
            db,
            user_id=current_user.id,
            page=page,
            page_size=page_size,
            status_filter=status_filter,
            search=search,
        )
        return [ResearchReportService._to_summary(item) for item in reports], total

    @staticmethod
    def get_report_detail(
        db: Session,
        *,
        current_user: User,
        report_id: str,
    ) -> ReportDetailData:
        report = ReportRepository.get_owned(
            db,
            report_id=report_id,
            current_user=current_user,
            with_relations=True,
        )
        return ResearchReportService._to_detail(report)

    @staticmethod
    def rename_report(
        db: Session,
        *,
        current_user: User,
        report_id: str,
        title: str,
    ) -> ReportSummaryData:
        report = ReportRepository.get_owned(
            db,
            report_id=report_id,
            current_user=current_user,
            with_relations=True,
        )
        updated = ReportRepository.update_title(db, report=report, title=title)
        return ResearchReportService._to_summary(updated)

    @staticmethod
    def delete_report(
        db: Session,
        *,
        current_user: User,
        report_id: str,
    ) -> None:
        report = ReportRepository.get_owned(
            db,
            report_id=report_id,
            current_user=current_user,
            with_relations=False,
        )
        ReportRepository.delete(db, report=report)

    def _plan_sections(
        self,
        llm: LLMProvider,
        *,
        research_question: str,
        document_names: Sequence[str],
        total_usage: dict[str, int],
    ) -> list[_PlannedSection]:
        max_sections = max(2, min(settings.report_max_sections, 3))
        names_preview = ", ".join(document_names[:6])
        plan_messages = [
            LLMMessage(
                role="system",
                content=(
                    "You are a research planning assistant. Break a research question into "
                    f"2 to {max_sections} focused, distinct research sub-topics.\n"
                    'Return ONLY JSON matching: {"sections": [{"title": string, "query": string}]}.'
                ),
            ),
            LLMMessage(
                role="user",
                content=(
                    f"Research question: {research_question}\n"
                    f"Available document titles: {names_preview}\n"
                    f"Generate 2 to {max_sections} non-overlapping sub-queries to retrieve evidence."
                ),
            ),
        ]
        plan_result = llm.generate(plan_messages, response_format=_PLAN_JSON_SCHEMA)
        _accumulate_usage(total_usage, plan_result.token_usage)
        return _parse_planned_sections(
            plan_result.content,
            research_question=research_question,
            max_sections=max_sections,
        )

    def _synthesize_executive_summary(
        self,
        llm: LLMProvider,
        *,
        research_question: str,
        section_entries: Sequence[dict],
        total_usage: dict[str, int],
    ) -> str:
        supported = [sec for sec in section_entries if not sec["insufficient_evidence"]]
        if not supported:
            return (
                "Insufficient supporting evidence was found across the selected documents "
                "to verify findings for this research question."
            )

        verified_context = "\n".join(
            f'<verified_section title="{sec["title"]}">\n{sec["summary"]}\n</verified_section>'
            for sec in supported
        )
        messages = [
            LLMMessage(
                role="system",
                content=(
                    "You summarize ONLY the verified research sections provided in <verified_section> tags. "
                    "Do not add outside claims or invent numbers.\n"
                    'Return ONLY valid JSON: {"executive_summary": string}.'
                ),
            ),
            LLMMessage(
                role="user",
                content=(
                    f"Research question: {research_question}\n\n"
                    f"{verified_context}\n\n"
                    "Write a concise 2 to 4 sentence executive summary grounded strictly above."
                ),
            ),
        ]
        result = llm.generate(messages, response_format=_SUMMARY_JSON_SCHEMA)
        _accumulate_usage(total_usage, result.token_usage)
        return _parse_executive_summary(
            result.content,
            supported_summaries=[sec["summary"] for sec in supported],
        )

    def generate_report_for_worker(
        self,
        report_id: str,
        *,
        session_factory=None,
    ) -> None:
        """Execute multi-step retrieval, LLM synthesis, and citation verification outside SQLite locks."""
        factory = session_factory or SessionLocal
        retriever = self._get_retriever()
        verifier = self._get_verifier()

        # Step 1: Short read-only load of report metadata and active source documents.
        with factory() as db:
            report = ReportRepository.get_by_id(db, report_id, with_relations=True)
            if report is None:
                return
            user_id = report.user_id
            research_question = report.research_question
            active_docs = [
                (rd.document_id, rd.document_name)
                for rd in report.report_documents
                if rd.document_id
                and rd.document is not None
                and rd.document.processing_status == "COMPLETED"
            ]
            db.rollback()

        if not active_docs:
            with factory() as db:
                report = ReportRepository.get_by_id(db, report_id, with_relations=True)
                if report is not None:
                    ReportRepository.mark_failed(
                        db,
                        report=report,
                        error_message=(
                            "No completed source documents remain available for this report."
                        ),
                    )
            return

        active_doc_ids = [doc_id for doc_id, _name in active_docs]
        active_doc_names = [name for _doc_id, name in active_docs]

        try:
            llm = self._get_llm()
            total_usage: dict[str, int] = {}

            # Step 2: Plan 2-3 bounded sections outside SQLite locks.
            planned_sections = self._plan_sections(
                llm,
                research_question=research_question,
                document_names=active_doc_names,
                total_usage=total_usage,
            )

            section_entries: list[dict] = []
            verified_orm_citations: list[ReportCitation] = []
            evidence_gaps: list[str] = []

            # Step 3: Retrieve, synthesize, and deterministically verify each section.
            for planned in planned_sections:
                with factory() as db:
                    retrieval_result = retriever.retrieve(
                        db,
                        user_id=user_id,
                        query=planned.query,
                        document_ids=active_doc_ids,
                        max_context_chunks=settings.rag_max_context_chunks,
                    )
                    db.rollback()

                if not retrieval_result.has_results:
                    gap_msg = (
                        f"Insufficient supporting evidence found for section '{planned.title}'."
                    )
                    evidence_gaps.append(gap_msg)
                    section_entries.append(
                        {
                            "section_id": planned.section_id,
                            "title": planned.title,
                            "summary": gap_msg,
                            "insufficient_evidence": True,
                        }
                    )
                    continue

                prompt_messages = self._prompt_builder.build_rag_messages(
                    question=f"{research_question}\nSection focus ({planned.title}): {planned.query}",
                    retrieved_chunks=retrieval_result.chunks,
                )
                llm_result = llm.generate(
                    prompt_messages,
                    response_format=RAG_RESPONSE_JSON_SCHEMA,
                )
                _accumulate_usage(total_usage, llm_result.token_usage)

                parsed = parse_llm_rag_response(llm_result.content)
                trusted_citations: list[VerifiedCitation] = []
                sec_insufficient = parsed.insufficient_evidence
                sec_summary = parsed.answer

                if not parsed.malformed and not parsed.insufficient_evidence:
                    resolved = resolve_evidence_ref_aliases(
                        parsed.candidates,
                        retrieval_result.chunks,
                    )
                    with factory() as db:
                        if resolved:
                            verified_all = verifier.verify_candidates(
                                db,
                                user_id=user_id,
                                retrieved_chunks=retrieval_result.chunks,
                                candidates=resolved,
                            )
                            trusted_citations = [
                                cit
                                for cit in verified_all
                                if cit.verification_status in {"VERIFIED", "REVIEW_REQUIRED"}
                            ]
                        else:
                            fallback_candidates = build_deterministic_grounding_candidates(
                                parsed.answer,
                                retrieval_result.chunks,
                            )
                            if fallback_candidates:
                                verified_fallback = verifier.verify_candidates(
                                    db,
                                    user_id=user_id,
                                    retrieved_chunks=retrieval_result.chunks,
                                    candidates=fallback_candidates,
                                )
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
                        db.rollback()

                    if not trusted_citations:
                        sec_insufficient = True
                        sec_summary = (
                            f"Insufficient verified citations found for section '{planned.title}'."
                        )

                if sec_insufficient:
                    trusted_citations = []
                    evidence_gaps.append(
                        f"Limited or insufficient verified evidence for '{planned.title}'."
                    )

                for vcit in trusted_citations:
                    verified_orm_citations.append(
                        ReportCitation(
                            report_id=report_id,
                            section_id=planned.section_id,
                            chunk_id=vcit.chunk_id,
                            document_id=vcit.document_id,
                            document_name=vcit.document_name,
                            page_number=vcit.page_number,
                            quoted_text=vcit.quoted_text,
                            verification_status=vcit.verification_status,
                        )
                    )

                section_entries.append(
                    {
                        "section_id": planned.section_id,
                        "title": planned.title,
                        "summary": sec_summary,
                        "insufficient_evidence": sec_insufficient,
                    }
                )

            # Step 4: Synthesize grounded executive summary outside SQLite locks.
            executive_summary = self._synthesize_executive_summary(
                llm,
                research_question=research_question,
                section_entries=section_entries,
                total_usage=total_usage,
            )
            overall_insufficient = all(sec["insufficient_evidence"] for sec in section_entries)

            content_payload = {
                "executive_summary": executive_summary,
                "insufficient_evidence": overall_insufficient,
                "evidence_gaps": evidence_gaps,
                "sections": section_entries,
            }

            # Step 5: Short atomic SQLite write transaction; sanitize any mid-run deleted sources.
            with factory() as db:
                report = ReportRepository.get_by_id(db, report_id, with_relations=True)
                if report is None:
                    return

                candidate_doc_ids = {
                    cit.document_id for cit in verified_orm_citations if cit.document_id
                }
                existing_ready_ids: set[str] = set()
                if candidate_doc_ids:
                    existing_ready_ids = set(
                        db.scalars(
                            select(Document.id).where(
                                Document.id.in_(candidate_doc_ids),
                                Document.user_id == user_id,
                                Document.processing_status == "COMPLETED",
                            )
                        ).all()
                    )

                safe_citations: list[ReportCitation] = []
                for cit in verified_orm_citations:
                    if cit.document_id and cit.document_id not in existing_ready_ids:
                        safe_citations.append(
                            ReportCitation(
                                report_id=report.id,
                                section_id=cit.section_id,
                                chunk_id=None,
                                document_id=None,
                                document_name=cit.document_name,
                                page_number=cit.page_number,
                                quoted_text=None,
                                verification_status="SOURCE_DELETED",
                            )
                        )
                    else:
                        safe_citations.append(cit)

                ReportRepository.save_generated_result(
                    db,
                    report=report,
                    content=content_payload,
                    model_name=llm.model_name,
                    token_usage=total_usage or None,
                    citations=safe_citations,
                )

        except (LLMUnavailableError, LLMGenerationError, RetrievalError) as exc:
            logger.warning("Research report %s failed cleanly: %s", report_id, exc.error_code)
            with factory() as db:
                report = ReportRepository.get_by_id(db, report_id, with_relations=False)
                if report is not None:
                    ReportRepository.mark_failed(db, report=report, error_message=exc.message)
        except Exception:
            logger.exception("Unexpected failure generating research report %s", report_id)
            with factory() as db:
                report = ReportRepository.get_by_id(db, report_id, with_relations=False)
                if report is not None:
                    ReportRepository.mark_failed(
                        db,
                        report=report,
                        error_message="Unexpected error while generating the research report.",
                    )


research_report_service = ResearchReportService()
