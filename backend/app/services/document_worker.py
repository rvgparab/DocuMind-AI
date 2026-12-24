"""Sequential single-worker PDF processing loop with SQLite atomic job claiming."""

from dataclasses import dataclass
import logging
import threading
import uuid

from sqlalchemy import select

from app.core.config import settings
from app.core.security import utc_now
from app.db.session import SessionLocal, engine
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.document_page import DocumentPage
from app.models.processing_job import ProcessingJob
from app.models.report_citation import ReportCitation
from app.models.research_report import ResearchReport
from app.repositories.document_repository import DocumentRepository
from app.services.embedding_service import EmbeddingProvider, embedding_provider
from app.services.pdf_extractor import PDFExtractionError, extract_and_chunk_pdf
from app.services.storage_service import resolve_stored_file_path
from app.services.vector_store import VectorChunkInput, VectorStore, vector_store

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ClaimedJob:
    """Job and target document claimed atomically under BEGIN IMMEDIATE."""

    job_id: str
    document_id: str


@dataclass(frozen=True)
class ClaimedReportJob:
    """Queued research report claimed atomically under BEGIN IMMEDIATE."""

    report_id: str
    user_id: str


MAX_CONSECUTIVE_DOC_JOBS = 2


def _sqlite_utc_string() -> str:
    """Format current UTC timestamp matching SQLAlchemy's SQLite DateTime layout."""
    return utc_now().strftime("%Y-%m-%d %H:%M:%S.%f")


def recover_stale_jobs() -> dict[str, int]:
    """Recover jobs left in PROCESSING after an unexpected server restart."""
    requeued = 0
    failed = 0

    with SessionLocal() as db:
        stale_jobs = list(
            db.scalars(
                select(ProcessingJob).where(ProcessingJob.status == "PROCESSING")
            ).all()
        )
        if not stale_jobs:
            return {"requeued": 0, "failed": 0}

        now = utc_now()
        for job in stale_jobs:
            document = db.scalar(select(Document).where(Document.id == job.document_id))
            if document is None or document.processing_status == "DELETING":
                job.status = "FAILED"
                job.error_message = "Document was deleted before processing completed"
                job.completed_at = now
                failed += 1
                continue

            if job.attempts < settings.processing_max_attempts:
                job.status = "QUEUED"
                job.started_at = None
                job.error_message = "Recovered interrupted job after application restart"
                document.processing_status = "QUEUED"
                document.processing_error = None
                document.updated_at = now
                requeued += 1
            else:
                message = "Processing failed after exceeding maximum restart retry attempts"
                job.status = "FAILED"
                job.completed_at = now
                job.error_message = message
                document.processing_status = "FAILED"
                document.processing_error = message
                document.updated_at = now
                failed += 1

        db.commit()

    return {"requeued": requeued, "failed": failed}


def recover_stale_reports() -> dict[str, int]:
    """Recover research reports left in GENERATING after an unexpected server restart."""
    requeued = 0
    failed = 0

    with SessionLocal() as db:
        stale_reports = list(
            db.scalars(
                select(ResearchReport).where(ResearchReport.status == "GENERATING")
            ).all()
        )
        if not stale_reports:
            return {"requeued": 0, "failed": 0}

        now = utc_now()
        for report in stale_reports:
            db.query(ReportCitation).filter(ReportCitation.report_id == report.id).delete(
                synchronize_session=False
            )
            if report.attempts < settings.report_max_attempts:
                report.status = "QUEUED"
                report.started_at = None
                report.error_message = "Recovered interrupted report job after application restart"
                report.updated_at = now
                requeued += 1
            else:
                report.status = "FAILED"
                report.completed_at = now
                report.error_message = (
                    "Report generation failed after exceeding maximum restart retry attempts"
                )
                report.updated_at = now
                failed += 1

        db.commit()

    return {"requeued": requeued, "failed": failed}


def recover_deleting_documents(*, store: VectorStore | None = None) -> dict[str, int]:
    """Complete cleanup for any documents left in DELETING after an interrupted deletion."""
    from app.services.document_service import DocumentService

    recovered = 0
    failed = 0

    with SessionLocal() as db:
        deleting_ids = [doc.id for doc in DocumentRepository.list_deleting_documents(db)]

    for document_id in deleting_ids:
        try:
            with SessionLocal() as db:
                document = db.scalar(
                    select(Document).where(
                        Document.id == document_id,
                        Document.processing_status == "DELETING",
                    )
                )
                if document is None:
                    continue
                DocumentService.complete_document_deletion(db, document, store=store)
                recovered += 1
        except Exception:
            logger.exception("Failed recovering interrupted deletion for document %s", document_id)
            failed += 1

    return {"recovered": recovered, "failed": failed}


def claim_next_fair_work_item(
    consecutive_doc_jobs: int = 0,
) -> tuple[ClaimedJob | ClaimedReportJob | None, int]:
    """Atomically claim one queued document or report job using fair bounded alternation.

    Fairness policy when both queues have pending work:
    - Process at most 2 consecutive document jobs before claiming 1 queued report job.
    - After a report runs, reset the document streak to 0 so pending document jobs run next.
    - If only one queue has pending jobs, drain that queue FIFO.
    """
    raw_conn = engine.raw_connection()
    previous_isolation = getattr(raw_conn, "isolation_level", "")
    try:
        raw_conn.isolation_level = None
        cursor = raw_conn.cursor()
        cursor.execute("BEGIN IMMEDIATE")

        doc_row = cursor.execute(
            """
            SELECT pj.id, pj.document_id, pj.attempts
            FROM processing_jobs AS pj
            JOIN documents AS d ON d.id = pj.document_id
            WHERE pj.status = 'QUEUED' AND d.processing_status != 'DELETING'
            ORDER BY pj.created_at ASC, pj.rowid ASC
            LIMIT 1
            """
        ).fetchone()

        report_row = cursor.execute(
            """
            SELECT id, user_id, attempts
            FROM research_reports
            WHERE status = 'QUEUED'
            ORDER BY created_at ASC, rowid ASC
            LIMIT 1
            """
        ).fetchone()

        if doc_row is None and report_row is None:
            cursor.execute("COMMIT")
            return None, 0

        choose_report = False
        if report_row is not None and (
            doc_row is None or consecutive_doc_jobs >= MAX_CONSECUTIVE_DOC_JOBS
        ):
            choose_report = True

        now_str = _sqlite_utc_string()
        if choose_report and report_row is not None:
            report_id, user_id, attempts = report_row
            cursor.execute(
                """
                UPDATE research_reports
                SET status = 'GENERATING', attempts = ?, started_at = ?, error_message = NULL, updated_at = ?
                WHERE id = ?
                """,
                (int(attempts) + 1, now_str, now_str, report_id),
            )
            cursor.execute("COMMIT")
            return ClaimedReportJob(report_id=report_id, user_id=user_id), 0

        job_id, document_id, attempts = doc_row
        cursor.execute(
            """
            UPDATE processing_jobs
            SET status = 'PROCESSING', attempts = ?, started_at = ?
            WHERE id = ?
            """,
            (int(attempts) + 1, now_str, job_id),
        )
        cursor.execute(
            """
            UPDATE documents
            SET processing_status = 'PROCESSING', processing_error = NULL, updated_at = ?
            WHERE id = ?
            """,
            (now_str, document_id),
        )
        cursor.execute("COMMIT")
        return ClaimedJob(job_id=job_id, document_id=document_id), consecutive_doc_jobs + 1
    except Exception:
        try:
            raw_conn.execute("ROLLBACK")
        except Exception:
            pass
        raise
    finally:
        try:
            raw_conn.isolation_level = previous_isolation
        except Exception:
            pass
        raw_conn.close()


def claim_next_queued_job() -> ClaimedJob | None:
    """Atomically claim one QUEUED document job using a SQLite BEGIN IMMEDIATE transaction."""
    raw_conn = engine.raw_connection()
    previous_isolation = getattr(raw_conn, "isolation_level", "")
    try:
        raw_conn.isolation_level = None
        cursor = raw_conn.cursor()
        cursor.execute("BEGIN IMMEDIATE")
        row = cursor.execute(
            """
            SELECT pj.id, pj.document_id, pj.attempts
            FROM processing_jobs AS pj
            JOIN documents AS d ON d.id = pj.document_id
            WHERE pj.status = 'QUEUED' AND d.processing_status != 'DELETING'
            ORDER BY pj.created_at ASC
            LIMIT 1
            """
        ).fetchone()

        if row is None:
            cursor.execute("COMMIT")
            return None

        job_id, document_id, attempts = row
        now_str = _sqlite_utc_string()
        cursor.execute(
            """
            UPDATE processing_jobs
            SET status = 'PROCESSING', attempts = ?, started_at = ?
            WHERE id = ?
            """,
            (int(attempts) + 1, now_str, job_id),
        )
        cursor.execute(
            """
            UPDATE documents
            SET processing_status = 'PROCESSING', processing_error = NULL, updated_at = ?
            WHERE id = ?
            """,
            (now_str, document_id),
        )
        cursor.execute("COMMIT")
        return ClaimedJob(job_id=job_id, document_id=document_id)
    except Exception:
        try:
            raw_conn.execute("ROLLBACK")
        except Exception:
            pass
        raise
    finally:
        try:
            raw_conn.isolation_level = previous_isolation
        except Exception:
            pass
        raw_conn.close()


def _mark_job_failed(
    *,
    document_id: str,
    job_id: str,
    message: str,
    store: VectorStore | None = None,
) -> None:
    """Persist FAILED status and clear partial extracted/vector state in a short transaction."""
    active_store = store or vector_store
    with SessionLocal() as db:
        document = DocumentRepository.get_by_id(db, document_id)
        job = DocumentRepository.get_job_by_id(db, job_id)
        active_store.delete_by_document(db, document_id=document_id)
        DocumentRepository.clear_extracted_content(db, document_id)
        now = utc_now()
        if document is not None:
            document.processing_status = "FAILED"
            document.processing_error = message
            document.updated_at = now
        if job is not None:
            job.status = "FAILED"
            job.error_message = message
            job.completed_at = now
        db.commit()


def process_claimed_job(
    claimed: ClaimedJob,
    *,
    embedder: EmbeddingProvider | None = None,
    store: VectorStore | None = None,
) -> None:
    """Extract PDF text, create chunks, embed, and index vectors outside long SQLite locks."""
    active_embedder = embedder or embedding_provider
    active_store = store or vector_store

    # Step 1: Read metadata in a short read-only session.
    with SessionLocal() as db:
        document = DocumentRepository.get_by_id(db, claimed.document_id)
        if document is None:
            return
        relative_storage_path = document.storage_path
        owner_user_id = document.user_id

    # Step 2: Run PyMuPDF extraction & chunking outside SQLite write transactions.
    error_message: str | None = None
    extraction_result = None
    try:
        pdf_path = resolve_stored_file_path(relative_storage_path)
        extraction_result = extract_and_chunk_pdf(pdf_path)
    except PDFExtractionError as exc:
        error_message = str(exc)
    except Exception as exc:
        logger.exception("Unexpected error processing document %s", claimed.document_id)
        error_message = f"Unexpected document processing failure: {exc}"

    if error_message is not None or extraction_result is None:
        _mark_job_failed(
            document_id=claimed.document_id,
            job_id=claimed.job_id,
            message=error_message or "Document extraction failed",
            store=active_store,
        )
        return

    # Step 3: Short atomic SQLite transaction to clear stale content and persist pages/chunks.
    chunk_records: list[tuple[str, str]] = []
    partial_note: str | None = None
    with SessionLocal() as db:
        document = DocumentRepository.get_by_id(db, claimed.document_id)
        job = DocumentRepository.get_job_by_id(db, claimed.job_id)
        if document is None or job is None:
            return

        # Clear any partial pages, chunks, and vector rows from earlier attempts.
        active_store.delete_by_document(db, document_id=document.id)
        DocumentRepository.clear_extracted_content(db, document.id)

        for page_data in extraction_result.pages:
            page_row = DocumentPage(
                document_id=document.id,
                page_number=page_data.page_number,
                extracted_text=page_data.extracted_text,
                extraction_method=page_data.extraction_method,
                extraction_status=page_data.extraction_status,
            )
            db.add(page_row)
            db.flush()

            for chunk_data in page_data.chunks:
                chunk_id = str(uuid.uuid4())
                db.add(
                    DocumentChunk(
                        id=chunk_id,
                        document_id=document.id,
                        page_id=page_row.id,
                        chunk_index=chunk_data.chunk_index,
                        chunk_text=chunk_data.chunk_text,
                        token_count=chunk_data.token_count,
                        chunk_metadata=chunk_data.metadata,
                    )
                )
                chunk_records.append((chunk_id, chunk_data.chunk_text))

        now = utc_now()
        document.page_count = extraction_result.page_count
        document.updated_at = now

        if extraction_result.extracted_pages_count == 0 or not chunk_records:
            scanned_msg = (
                "No extractable text found. This PDF appears to be scanned or image-only; "
                "OCR support will be added in Phase 7."
            )
            document.processing_status = "FAILED"
            document.processing_error = scanned_msg
            job.status = "FAILED"
            job.error_message = scanned_msg
            job.completed_at = now
            db.commit()
            return

        if extraction_result.scanned_or_empty_pages_count > 0:
            partial_note = (
                f"{extraction_result.scanned_or_empty_pages_count} page(s) contained little or "
                "no extractable text (OCR deferred to Phase 7)."
            )

        # Keep status PROCESSING until embedding & vector indexing succeed.
        db.commit()

    # Step 4: Generate 384-d embeddings outside any SQLite write transaction.
    try:
        embeddings = active_embedder.embed_texts([text for _cid, text in chunk_records])
        if len(embeddings) != len(chunk_records):
            raise RuntimeError(
                f"Embedding count mismatch: expected {len(chunk_records)}, got {len(embeddings)}"
            )
    except Exception as exc:
        logger.exception("Embedding indexing failed for document %s", claimed.document_id)
        _mark_job_failed(
            document_id=claimed.document_id,
            job_id=claimed.job_id,
            message=f"Vector indexing failed: {exc}",
            store=active_store,
        )
        return

    # Step 5: Short SQLite write transaction to insert vectors and mark COMPLETED.
    try:
        with SessionLocal() as db:
            document = DocumentRepository.get_by_id(db, claimed.document_id)
            job = DocumentRepository.get_job_by_id(db, claimed.job_id)
            if document is None or job is None:
                return

            active_store.delete_by_document(db, document_id=document.id)
            vector_items = [
                VectorChunkInput(
                    chunk_id=chunk_id,
                    document_id=document.id,
                    user_id=owner_user_id,
                    embedding=embedding,
                )
                for (chunk_id, _text), embedding in zip(chunk_records, embeddings)
            ]
            active_store.insert_chunks_batch(db, vector_items, replace_existing=False)

            now = utc_now()
            document.processing_status = "COMPLETED"
            document.processing_error = partial_note
            document.updated_at = now
            job.status = "COMPLETED"
            job.error_message = None
            job.completed_at = now
            db.commit()
    except Exception as exc:
        logger.exception("Failed persisting vector index for document %s", claimed.document_id)
        _mark_job_failed(
            document_id=claimed.document_id,
            job_id=claimed.job_id,
            message=f"Vector index persistence failed: {exc}",
            store=active_store,
        )


def process_next_fair_work_item(
    consecutive_doc_jobs: int = 0,
    *,
    embedder: EmbeddingProvider | None = None,
    store: VectorStore | None = None,
    report_service=None,
) -> tuple[bool, int]:
    """Claim and run one queued document or report job sequentially (max_concurrency = 1)."""
    claimed, next_streak = claim_next_fair_work_item(consecutive_doc_jobs)
    if claimed is None:
        return False, 0
    if isinstance(claimed, ClaimedReportJob):
        if report_service is not None:
            report_service.generate_report_for_worker(
                claimed.report_id,
                session_factory=SessionLocal,
            )
        else:
            from app.services.research_report_service import research_report_service

            research_report_service.generate_report_for_worker(
                claimed.report_id,
                session_factory=SessionLocal,
            )
        return True, next_streak

    process_claimed_job(claimed, embedder=embedder, store=store)
    return True, next_streak


def process_next_queued_job(
    *,
    embedder: EmbeddingProvider | None = None,
    store: VectorStore | None = None,
) -> bool:
    """Claim and process a single queued job synchronously (helpful in tests too)."""
    claimed = claim_next_queued_job()
    if claimed is None:
        return False
    process_claimed_job(claimed, embedder=embedder, store=store)
    return True


class SequentialDocumentWorker:
    """Single-worker background thread guaranteeing max_concurrency = 1."""

    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._consecutive_doc_jobs: int = 0

    def start(self) -> None:
        """Recover interrupted jobs and deleting documents, then launch single worker thread."""
        if self._thread is not None and self._thread.is_alive():
            return
        recover_deleting_documents()
        recover_stale_jobs()
        recover_stale_reports()
        self._consecutive_doc_jobs = 0
        self._stop_event.clear()
        self._wake_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            name="documind-sequential-worker",
            daemon=True,
        )
        self._thread.start()

    @property
    def is_running(self) -> bool:
        """Return True when the sequential worker thread is alive."""
        return self._thread is not None and self._thread.is_alive()

    def status_snapshot(self) -> dict[str, int | bool]:
        """Return non-sensitive sequential worker readiness metadata."""
        return {
            "ready": self.is_running,
            "max_concurrency": 1,
        }

    def notify(self) -> None:
        """Wake the worker immediately when a new PDF upload is queued."""
        self._wake_event.set()

    def stop(self) -> None:
        """Signal the worker to exit cleanly and wait for the current step."""
        self._stop_event.set()
        self._wake_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=5.0)
        self._thread = None

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                processed_one, next_streak = process_next_fair_work_item(
                    self._consecutive_doc_jobs
                )
                self._consecutive_doc_jobs = next_streak
                if processed_one:
                    continue
            except Exception:
                logger.exception("Sequential document/report worker iteration failed")

            self._wake_event.wait(timeout=settings.processing_poll_interval_seconds)
            self._wake_event.clear()


document_worker = SequentialDocumentWorker()
