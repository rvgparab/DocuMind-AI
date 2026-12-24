"""Integration tests for Phase 9 M3 Research Reports, fair worker scheduling, and PDF export."""

import http.cookiejar
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import unittest
import urllib.error
import urllib.request
import uuid

import pymupdf
import sqlite_vec
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.security import hash_password, utc_now
from app.models.collection import Collection
from app.models.collection_document import CollectionDocument
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.document_page import DocumentPage
from app.models.processing_job import ProcessingJob
from app.models.report_citation import ReportCitation
from app.models.report_document import ReportDocument
from app.models.research_report import ResearchReport
from app.models.user import User
from app.repositories.document_repository import DocumentRepository
from app.schemas.auth import RegisterRequest
from app.services import document_worker
from app.services.auth_service import AuthService
from app.services.document_service import DocumentService
from app.services.llm_provider import LLMGenerationResult, MockLLMProvider
from app.services.research_report_service import ResearchReportService
from app.services.retrieval_service import SemanticRetrievalService
from app.services.vector_store import VectorChunkInput, VectorStore, ensure_vec_chunks_schema

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _make_text_pdf_bytes(pages_text: list[str]) -> bytes:
    doc = pymupdf.open()
    try:
        for page_text in pages_text:
            page = doc.new_page()
            if page_text:
                page.insert_text((72, 72), page_text)
        return doc.tobytes()
    finally:
        doc.close()


class _SemanticTopicTestEmbedder:
    """Deterministic 384-d embedder separating finance, engineering, and astronomy topics."""

    model_name = "test-topic-384"
    dimensions = 384

    def _vec(self, raw_text: str) -> list[float]:
        lower = raw_text.lower()
        vec = [0.0] * 384
        if any(tok in lower for tok in ("revenue", "margin", "q4", "profit", "growth")):
            vec[0] = 1.0
        elif any(tok in lower for tok in ("latency", "sqlite", "ram", "architecture", "cpu")):
            vec[1] = 1.0
        elif any(tok in lower for tok in ("exoplanet", "galaxy", "nebula")):
            vec[2] = 1.0
        else:
            vec[3] = 1.0
        norm = math.sqrt(sum(v * v for v in vec))
        return [v / norm for v in vec]

    def embed_texts(self, texts: list[str], batch_size: int | None = None) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, raw_text: str) -> list[float]:
        return self._vec(raw_text)


class _CookieSessionClient:
    """Cookie-aware HTTP client sending X-CSRF-Token automatically on mutations."""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url
        self.cookie_jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cookie_jar)
        )

    def get_cookie(self, name: str) -> str | None:
        for cookie in self.cookie_jar:
            if cookie.name == name:
                return cookie.value
        return None

    def request_raw(
        self,
        method: str,
        path: str,
        *,
        json_body: dict | None = None,
        include_csrf: bool = True,
        csrf_override: str | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        headers: dict[str, str] = {}
        data: bytes | None = None
        if json_body is not None:
            data = json.dumps(json_body).encode("utf-8")
            headers["Content-Type"] = "application/json"

        if method.upper() in {"POST", "PUT", "PATCH", "DELETE"} and include_csrf:
            csrf_token = csrf_override if csrf_override is not None else self.get_cookie("documind_csrf")
            if csrf_token:
                headers["X-CSRF-Token"] = csrf_token

        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            headers=headers,
            method=method.upper(),
        )
        try:
            with self.opener.open(req, timeout=15) as resp:
                resp_headers = {k.lower(): v for k, v in resp.headers.items()}
                return resp.status, resp_headers, resp.read()
        except urllib.error.HTTPError as exc:
            resp_headers = {k.lower(): v for k, v in exc.headers.items()}
            return exc.code, resp_headers, exc.read()

    def request_json(
        self,
        method: str,
        path: str,
        *,
        json_body: dict | None = None,
        include_csrf: bool = True,
        csrf_override: str | None = None,
    ) -> tuple[int, dict[str, str], dict]:
        code, headers, raw = self.request_raw(
            method,
            path,
            json_body=json_body,
            include_csrf=include_csrf,
            csrf_override=csrf_override,
        )
        return code, headers, json.loads(raw.decode("utf-8"))


class ResearchReportsWorkerAndPipelineTests(unittest.TestCase):
    """Isolated SQLite tests for worker fairness, recovery, RAG synthesis, and deletion."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.storage_dir = Path(self.tmp_dir.name) / "storage"
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = Path(self.tmp_dir.name) / "test_phase9_m3_unit.db"
        self.db_url = f"sqlite:///{self.db_path.as_posix()}"

        env = os.environ.copy()
        env["DATABASE_URL"] = self.db_url
        env["APP_ENV"] = "testing"
        env["VECTOR_BACKEND"] = "sqlite-vec"
        env["PYTHONPATH"] = str(BACKEND_DIR)
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(BACKEND_DIR),
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )

        self.test_engine = create_engine(
            self.db_url,
            connect_args={"check_same_thread": False},
            future=True,
        )

        @event.listens_for(self.test_engine, "connect")
        def _configure_conn(dbapi_conn, _record) -> None:
            cur = dbapi_conn.cursor()
            try:
                cur.execute("PRAGMA busy_timeout = 5000")
                cur.execute("PRAGMA foreign_keys = ON")
                cur.execute("PRAGMA journal_mode = WAL")
            finally:
                cur.close()
            dbapi_conn.enable_load_extension(True)
            try:
                sqlite_vec.load(dbapi_conn)
            finally:
                dbapi_conn.enable_load_extension(False)

        self.TestSessionLocal = sessionmaker(
            bind=self.test_engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )

        self.prev_storage = settings.storage_path
        self.prev_worker_engine = document_worker.engine
        self.prev_worker_session = document_worker.SessionLocal
        self.prev_worker_embedder = document_worker.embedding_provider
        settings.storage_path = str(self.storage_dir)
        document_worker.engine = self.test_engine
        document_worker.SessionLocal = self.TestSessionLocal
        document_worker.embedding_provider = _SemanticTopicTestEmbedder()

        with self.TestSessionLocal() as db:
            self.user = AuthService.register_user(
                db,
                RegisterRequest(
                    full_name="Report Worker Tester",
                    email=f"report-worker.{uuid.uuid4().hex[:8]}@example.com",
                    password="StrongPassword123",
                ),
            )

    def tearDown(self) -> None:
        document_worker.embedding_provider = self.prev_worker_embedder
        document_worker.engine = self.prev_worker_engine
        document_worker.SessionLocal = self.prev_worker_session
        settings.storage_path = self.prev_storage
        self.test_engine.dispose()
        for _ in range(15):
            try:
                self.tmp_dir.cleanup()
                break
            except PermissionError:
                time.sleep(0.1)

    def _create_queued_doc(self, name: str, content: str) -> Document:
        pdf_bytes = _make_text_pdf_bytes([content])
        user_dir = self.storage_dir / self.user.id
        user_dir.mkdir(parents=True, exist_ok=True)
        stored_name = f"{uuid.uuid4()}.pdf"
        rel_path = f"{self.user.id}/{stored_name}"
        (self.storage_dir / rel_path).write_bytes(pdf_bytes)
        with self.TestSessionLocal() as db:
            doc, _job = DocumentRepository.create_with_queued_job(
                db,
                user_id=self.user.id,
                original_name=name,
                stored_name=stored_name,
                storage_path=rel_path,
                mime_type="application/pdf",
                file_size=len(pdf_bytes),
            )
            return doc

    def _create_completed_indexed_doc(self, name: str, chunk_text: str) -> tuple[Document, DocumentChunk]:
        embedder = _SemanticTopicTestEmbedder()
        store = VectorStore()
        pdf_bytes = _make_text_pdf_bytes([chunk_text])
        user_dir = self.storage_dir / self.user.id
        user_dir.mkdir(parents=True, exist_ok=True)
        stored_name = f"{uuid.uuid4()}.pdf"
        rel_path = f"{self.user.id}/{stored_name}"
        (self.storage_dir / rel_path).write_bytes(pdf_bytes)

        with self.TestSessionLocal() as db:
            doc = Document(
                user_id=self.user.id,
                original_name=name,
                stored_name=stored_name,
                storage_path=rel_path,
                mime_type="application/pdf",
                file_size=len(pdf_bytes),
                page_count=1,
                processing_status="COMPLETED",
            )
            db.add(doc)
            db.flush()
            page = DocumentPage(
                document_id=doc.id,
                page_number=1,
                extracted_text=chunk_text,
                extraction_method="TEXT",
                extraction_status="COMPLETED",
            )
            db.add(page)
            db.flush()
            chunk = DocumentChunk(
                document_id=doc.id,
                page_id=page.id,
                chunk_index=0,
                chunk_text=chunk_text,
                token_count=len(chunk_text.split()),
                chunk_metadata={"page_number": 1},
            )
            db.add(chunk)
            db.flush()
            vec = embedder.embed_texts([chunk_text])[0]
            store.insert_chunks_batch(
                db,
                [
                    VectorChunkInput(
                        chunk_id=chunk.id,
                        document_id=doc.id,
                        user_id=self.user.id,
                        embedding=vec,
                    )
                ],
            )
            db.commit()
            db.refresh(doc)
            db.refresh(chunk)
            return doc, chunk

    def test_fair_scheduling_processes_two_docs_then_one_report_sequentially(self) -> None:
        # Prepare completed seed doc for reports and 4 queued doc uploads + 2 queued reports.
        seed_doc, _ = self._create_completed_indexed_doc(
            "SeedRevenue.pdf",
            "Q4 revenue reached 120 million with strong operating margin.",
        )

        queued_docs = [
            self._create_queued_doc(f"Upload-{i}.pdf", f"Uploaded document {i} revenue notes.")
            for i in range(1, 5)
        ]

        queued_reports = []
        with self.TestSessionLocal() as db:
            for idx in range(1, 3):
                report = ResearchReport(
                    user_id=self.user.id,
                    title=f"Report {idx}",
                    research_question="Analyze Q4 revenue and growth",
                    status="QUEUED",
                    attempts=0,
                )
                db.add(report)
                db.flush()
                db.add(
                    ReportDocument(
                        report_id=report.id,
                        document_id=seed_doc.id,
                        document_name=seed_doc.original_name,
                    )
                )
                db.commit()
                queued_reports.append(report.id)

        execution_order: list[str] = []
        max_concurrent = 0
        active_now = 0

        class _TrackingReportService:
            def generate_report_for_worker(self_inner, report_id: str, *, session_factory=None):
                nonlocal active_now, max_concurrent
                active_now += 1
                max_concurrent = max(max_concurrent, active_now)
                try:
                    execution_order.append(f"REPORT:{report_id}")
                    svc = ResearchReportService(
                        retriever=SemanticRetrievalService(embedder=_SemanticTopicTestEmbedder()),
                        llm_provider=MockLLMProvider(mode="normal"),
                    )
                    svc.generate_report_for_worker(report_id, session_factory=session_factory)
                finally:
                    active_now -= 1

        tracker = _TrackingReportService()
        streak = 0
        while True:
            claimed, next_streak = document_worker.claim_next_fair_work_item(streak)
            if claimed is None:
                break
            if isinstance(claimed, document_worker.ClaimedReportJob):
                tracker.generate_report_for_worker(
                    claimed.report_id,
                    session_factory=self.TestSessionLocal,
                )
            else:
                execution_order.append(f"DOC:{claimed.document_id}")
                document_worker.process_claimed_job(
                    claimed,
                    embedder=_SemanticTopicTestEmbedder(),
                )
            streak = next_streak

        expected_order = [
            f"DOC:{queued_docs[0].id}",
            f"DOC:{queued_docs[1].id}",
            f"REPORT:{queued_reports[0]}",
            f"DOC:{queued_docs[2].id}",
            f"DOC:{queued_docs[3].id}",
            f"REPORT:{queued_reports[1]}",
        ]
        self.assertEqual(execution_order, expected_order)
        self.assertEqual(max_concurrent, 1)

    def test_report_generation_no_write_lock_during_llm_and_stale_recovery(self) -> None:
        doc, _chunk = self._create_completed_indexed_doc(
            "Architecture.pdf",
            "SQLite WAL mode allows concurrent readers with a single writer on 8 GB RAM.",
        )

        concurrent_write_succeeded = False

        class _LockCheckingLLM(MockLLMProvider):
            def generate(self_llm, messages, **kwargs):
                nonlocal concurrent_write_succeeded
                # Another session must be able to write to SQLite freely while LLM runs.
                with self.TestSessionLocal() as probe_db:
                    probe_db.execute(text("CREATE TABLE IF NOT EXISTS _lock_probe (x INTEGER)"))
                    probe_db.execute(text("INSERT INTO _lock_probe VALUES (1)"))
                    probe_db.commit()
                    probe_db.execute(text("DROP TABLE _lock_probe"))
                    probe_db.commit()
                concurrent_write_succeeded = True
                return super().generate(messages, **kwargs)

        with self.TestSessionLocal() as db:
            report = ResearchReport(
                user_id=self.user.id,
                title="Lock Freedom Audit",
                research_question="How does SQLite architecture perform?",
                status="GENERATING",
                attempts=1,
            )
            db.add(report)
            db.flush()
            db.add(
                ReportDocument(
                    report_id=report.id,
                    document_id=doc.id,
                    document_name=doc.original_name,
                )
            )
            # Stale partial citation should be cleared by recovery.
            db.add(
                ReportCitation(
                    report_id=report.id,
                    section_id="section-1",
                    chunk_id=None,
                    document_id=None,
                    document_name="Architecture.pdf",
                    page_number=1,
                    quoted_text=None,
                    verification_status="PENDING",
                )
            )
            exhausted = ResearchReport(
                user_id=self.user.id,
                title="Exhausted Stale Report",
                research_question="Will exceed max attempts",
                status="GENERATING",
                attempts=settings.report_max_attempts,
            )
            db.add(exhausted)
            db.commit()
            recoverable_id = report.id
            exhausted_id = exhausted.id

        recovery = document_worker.recover_stale_reports()
        self.assertEqual(recovery, {"requeued": 1, "failed": 1})

        with self.TestSessionLocal() as db:
            requeued = db.scalar(select(ResearchReport).where(ResearchReport.id == recoverable_id))
            failed = db.scalar(select(ResearchReport).where(ResearchReport.id == exhausted_id))
            stale_cits = db.scalars(
                select(ReportCitation).where(ReportCitation.report_id == recoverable_id)
            ).all()
            self.assertEqual(requeued.status, "QUEUED")
            self.assertEqual(failed.status, "FAILED")
            self.assertEqual(stale_cits, [])

        # Claim and run the recovered report using lock-probing LLM.
        claimed, _ = document_worker.claim_next_fair_work_item(0)
        self.assertIsInstance(claimed, document_worker.ClaimedReportJob)

        service = ResearchReportService(
            retriever=SemanticRetrievalService(embedder=_SemanticTopicTestEmbedder()),
            llm_provider=_LockCheckingLLM(mode="normal"),
        )
        service.generate_report_for_worker(claimed.report_id, session_factory=self.TestSessionLocal)

        self.assertTrue(concurrent_write_succeeded)
        with self.TestSessionLocal() as db:
            completed = db.scalar(select(ResearchReport).where(ResearchReport.id == recoverable_id))
            self.assertEqual(completed.status, "COMPLETED")
            self.assertGreaterEqual(len(completed.content["sections"]), 2)
            self.assertLessEqual(len(completed.content["sections"]), 3)


class ResearchReportsHTTPIntegrationTests(unittest.TestCase):
    """End-to-end HTTP integration tests for /api/v1/reports, export, security, and privacy."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp_dir = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.tmp_dir.name) / "test_phase9_m3_api.db"
        cls.storage_path = Path(cls.tmp_dir.name) / "storage"
        cls.storage_path.mkdir(parents=True, exist_ok=True)
        cls.db_url = f"sqlite:///{cls.db_path.as_posix()}"

        env = os.environ.copy()
        env["DATABASE_URL"] = cls.db_url
        env["STORAGE_PATH"] = str(cls.storage_path)
        env["APP_ENV"] = "development"
        env["MODEL_PROVIDER"] = "mock"
        env["RAG_SIMILARITY_THRESHOLD"] = "0.5"
        env["RATE_LIMIT_REPORTS_REQUESTS"] = "10"
        env["RATE_LIMIT_WINDOW_SECONDS"] = "60"
        env["PYTHONPATH"] = str(BACKEND_DIR)

        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(BACKEND_DIR),
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )

        cls.engine = create_engine(
            cls.db_url,
            connect_args={"check_same_thread": False},
            future=True,
        )

        @event.listens_for(cls.engine, "connect")
        def _configure_conn(dbapi_conn, _record) -> None:
            cur = dbapi_conn.cursor()
            try:
                cur.execute("PRAGMA busy_timeout = 5000")
                cur.execute("PRAGMA foreign_keys = ON")
                cur.execute("PRAGMA journal_mode = WAL")
            finally:
                cur.close()
            dbapi_conn.enable_load_extension(True)
            try:
                sqlite_vec.load(dbapi_conn)
            finally:
                dbapi_conn.enable_load_extension(False)

        cls.SessionLocal = sessionmaker(
            bind=cls.engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )

        cls.port = _find_free_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}/api/v1"

        cls.runner_script = Path(cls.tmp_dir.name) / "run_m3_reports_server.py"
        cls.runner_script.write_text(
            "\n".join(
                [
                    "import math",
                    "import uvicorn",
                    "from app.services import document_worker",
                    "from app.services.retrieval_service import retrieval_service",
                    "from app.main import app",
                    "",
                    "class _TopicEmbedder:",
                    "    model_name = 'test-topic-384'",
                    "    dimensions = 384",
                    "    def _vec(self, raw_text: str):",
                    "        lower = raw_text.lower()",
                    "        vec = [0.0] * 384",
                    "        if any(tok in lower for tok in ('revenue', 'margin', 'q4', 'profit')):",
                    "            vec[0] = 1.0",
                    "        elif any(tok in lower for tok in ('latency', 'sqlite', 'ram', 'cpu')):",
                    "            vec[1] = 1.0",
                    "        elif any(tok in lower for tok in ('exoplanet', 'galaxy', 'nebula')):",
                    "            vec[2] = 1.0",
                    "        else:",
                    "            vec[3] = 1.0",
                    "        norm = math.sqrt(sum(v * v for v in vec))",
                    "        return [v / norm for v in vec]",
                    "    def embed_texts(self, texts, batch_size=None):",
                    "        return [self._vec(t) for t in texts]",
                    "    def embed_query(self, raw_text):",
                    "        return self._vec(raw_text)",
                    "",
                    "_embedder = _TopicEmbedder()",
                    "document_worker.embedding_provider = _embedder",
                    "retrieval_service._embedder = _embedder",
                    "",
                    "if __name__ == '__main__':",
                    f"    uvicorn.run(app, host='127.0.0.1', port={cls.port}, log_level='warning')",
                ]
            ),
            encoding="utf-8",
        )

        cls.server_log_path = Path(cls.tmp_dir.name) / "server.log"
        cls.server_log_file = cls.server_log_path.open("w", encoding="utf-8")
        cls.server_proc = subprocess.Popen(
            [sys.executable, "-u", str(cls.runner_script)],
            cwd=str(BACKEND_DIR),
            env=env,
            stdout=cls.server_log_file,
            stderr=subprocess.STDOUT,
            text=True,
        )

        deadline = time.time() + 30.0
        while time.time() < deadline:
            if cls.server_proc.poll() is not None:
                cls.server_log_file.flush()
                output = cls.server_log_path.read_text(encoding="utf-8", errors="replace")
                raise RuntimeError(f"Reports API test server exited early:\n{output}")
            try:
                with urllib.request.urlopen(f"{cls.base_url}/health", timeout=1) as resp:
                    if resp.status == 200:
                        break
            except Exception:
                time.sleep(0.25)
        else:
            cls.server_proc.terminate()
            cls.server_proc.wait(timeout=5)
            cls.server_log_file.flush()
            output = cls.server_log_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"Timed out waiting for Reports server:\n{output}")

    @classmethod
    def tearDownClass(cls) -> None:
        if getattr(cls, "server_proc", None):
            if cls.server_proc.poll() is None:
                cls.server_proc.terminate()
                try:
                    cls.server_proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    cls.server_proc.kill()
                    cls.server_proc.wait(timeout=5)
        if getattr(cls, "server_log_file", None) is not None:
            cls.server_log_file.close()
        if getattr(cls, "engine", None):
            cls.engine.dispose()
        for _ in range(15):
            try:
                cls.tmp_dir.cleanup()
                break
            except PermissionError:
                time.sleep(0.1)

    def _register_and_login(self, prefix: str) -> tuple[_CookieSessionClient, str]:
        client = _CookieSessionClient(self.base_url)
        email = f"{prefix}.{uuid.uuid4().hex[:8]}@example.com"
        status_reg, _, body_reg = client.request_json(
            "POST",
            "/auth/register",
            json_body={
                "full_name": f"{prefix.title()} Researcher",
                "email": email,
                "password": "StrongPassword123",
            },
            include_csrf=False,
        )
        self.assertEqual(status_reg, 201)
        user_id = body_reg["data"]["id"]

        status_login, _, _ = client.request_json(
            "POST",
            "/auth/login",
            json_body={"email": email, "password": "StrongPassword123"},
            include_csrf=False,
        )
        self.assertEqual(status_login, 200)
        return client, user_id

    def _seed_completed_pdf_with_vectors(
        self,
        *,
        user_id: str,
        original_name: str,
        page_text: str,
    ) -> str:
        embedder = _SemanticTopicTestEmbedder()
        store = VectorStore()
        pdf_bytes = _make_text_pdf_bytes([page_text])
        doc_id = str(uuid.uuid4())
        stored_name = f"{doc_id}.pdf"
        rel_path = f"{user_id}/{stored_name}"
        user_dir = self.storage_path / user_id
        user_dir.mkdir(parents=True, exist_ok=True)
        (self.storage_path / rel_path).write_bytes(pdf_bytes)

        now = utc_now()
        with self.SessionLocal() as db:
            doc = Document(
                id=doc_id,
                user_id=user_id,
                original_name=original_name,
                stored_name=stored_name,
                storage_path=rel_path,
                mime_type="application/pdf",
                file_size=len(pdf_bytes),
                page_count=1,
                processing_status="COMPLETED",
                created_at=now,
                updated_at=now,
            )
            db.add(doc)
            db.flush()
            page = DocumentPage(
                document_id=doc.id,
                page_number=1,
                extracted_text=page_text,
                extraction_method="TEXT",
                extraction_status="COMPLETED",
            )
            db.add(page)
            db.flush()
            chunk = DocumentChunk(
                document_id=doc.id,
                page_id=page.id,
                chunk_index=0,
                chunk_text=page_text,
                token_count=len(page_text.split()),
                chunk_metadata={"page_number": 1},
            )
            db.add(chunk)
            db.flush()
            vec = embedder.embed_texts([page_text])[0]
            store.insert_chunks_batch(
                db,
                [
                    VectorChunkInput(
                        chunk_id=chunk.id,
                        document_id=doc.id,
                        user_id=user_id,
                        embedding=vec,
                    )
                ],
            )
            db.commit()
        return doc_id

    def _seed_pending_doc(self, *, user_id: str, original_name: str, status_value: str) -> str:
        doc_id = str(uuid.uuid4())
        stored_name = f"{doc_id}.pdf"
        rel_path = f"{user_id}/{stored_name}"
        user_dir = self.storage_path / user_id
        user_dir.mkdir(parents=True, exist_ok=True)
        (self.storage_path / rel_path).write_bytes(_make_text_pdf_bytes(["Pending"]))
        now = utc_now()
        with self.SessionLocal() as db:
            db.add(
                Document(
                    id=doc_id,
                    user_id=user_id,
                    original_name=original_name,
                    stored_name=stored_name,
                    storage_path=rel_path,
                    mime_type="application/pdf",
                    file_size=128,
                    page_count=None,
                    processing_status=status_value,
                    created_at=now,
                    updated_at=now,
                )
            )
            db.commit()
        return doc_id

    def _wait_for_report_terminal(
        self,
        client: _CookieSessionClient,
        report_id: str,
        *,
        timeout_seconds: float = 20.0,
    ) -> dict:
        deadline = time.time() + timeout_seconds
        while time.time() < deadline:
            code, _, body = client.request_json("GET", f"/reports/{report_id}")
            self.assertEqual(code, 200)
            if body["data"]["status"] in {"COMPLETED", "FAILED"}:
                return body["data"]
            time.sleep(0.25)
        self.fail(f"Report {report_id} did not reach terminal status within {timeout_seconds}s")

    def test_end_to_end_report_lifecycle_citations_pdf_export_and_deleted_source(self) -> None:
        owner, owner_id = self._register_and_login("report-owner")

        finance_doc = self._seed_completed_pdf_with_vectors(
            user_id=owner_id,
            original_name="Q4-Financials <script>alert(1)</script>.pdf",
            page_text=(
                "Q4 revenue rose 24 percent to 145 million USD driven by enterprise subscriptions. "
                "Operating margin improved to 18 percent."
            ),
        )
        arch_doc = self._seed_completed_pdf_with_vectors(
            user_id=owner_id,
            original_name="System-Architecture.pdf",
            page_text=(
                "SQLite WAL mode with single-writer serialization kept 8 GB RAM usage bounded "
                "while maintaining p95 retrieval latency under 35 ms."
            ),
        )

        # Validation checks.
        bad_code, _, bad_body = owner.request_json(
            "POST",
            "/reports",
            json_body={"title": "No Sources", "research_question": "Anything", "document_ids": []},
        )
        self.assertEqual(bad_code, 422)
        self.assertEqual(bad_body["error_code"], "VALIDATION_ERROR")

        queued_doc = self._seed_pending_doc(
            user_id=owner_id, original_name="NotReady.pdf", status_value="FAILED"
        )
        not_ready_code, _, not_ready_body = owner.request_json(
            "POST",
            "/reports",
            json_body={
                "title": "Unready Doc Report",
                "research_question": "Summarize",
                "document_ids": [queued_doc],
            },
        )
        self.assertEqual(not_ready_code, 409)
        self.assertEqual(not_ready_body["error_code"], "DOCUMENT_NOT_READY")

        # Create Collection and enqueue report via collection_id.
        col_code, _, col_body = owner.request_json(
            "POST",
            "/collections",
            json_body={"name": "Quarter + Architecture", "document_ids": [finance_doc, arch_doc]},
        )
        self.assertEqual(col_code, 201)
        col_id = col_body["data"]["id"]

        create_code, _, create_body = owner.request_json(
            "POST",
            "/reports",
            json_body={
                "title": "Q4 Revenue & System Report <unsafe>",
                "research_question": "What were Q4 revenue growth and profit outcomes?",
                "collection_id": col_id,
            },
        )
        self.assertEqual(create_code, 202)
        report_id = create_body["data"]["id"]

        # Wait for sequential worker completion.
        detail = self._wait_for_report_terminal(owner, report_id)
        self.assertEqual(detail["status"], "COMPLETED")
        self.assertFalse(detail["insufficient_evidence"])
        self.assertFalse(detail["has_deleted_sources"])
        self.assertGreaterEqual(len(detail["sections"]), 2)
        self.assertLessEqual(len(detail["sections"]), 3)
        self.assertTrue(detail["executive_summary"])

        all_citations = [c for sec in detail["sections"] for c in sec["citations"]]
        self.assertGreater(len(all_citations), 0)
        for cit in all_citations:
            self.assertIn(cit["verification_status"], {"VERIFIED", "REVIEW_REQUIRED"})
            self.assertTrue(cit["source_available"])
            self.assertEqual(cit["page_number"], 1)
            self.assertTrue(cit["quoted_text"])

        # Rename report via PATCH.
        rename_code, _, rename_body = owner.request_json(
            "PATCH",
            f"/reports/{report_id}",
            json_body={"title": "Verified Q4 Executive Brief"},
        )
        self.assertEqual(rename_code, 200)
        self.assertEqual(rename_body["data"]["title"], "Verified Q4 Executive Brief")

        # Export PDF cleanly (verifies %PDF-1.7 header, readable text, escaped untrusted script text).
        exp_code, exp_headers, exp_bytes = owner.request_raw("GET", f"/reports/{report_id}/export?format=pdf")
        self.assertEqual(exp_code, 200)
        self.assertEqual(exp_headers.get("content-type"), "application/pdf")
        self.assertIn("attachment; filename=", exp_headers.get("content-disposition", ""))
        self.assertTrue(exp_bytes.startswith(b"%PDF-1."))

        exported_pdf = pymupdf.open(stream=exp_bytes, filetype="pdf")
        try:
            raw_pdf_text = "\n".join(page.get_text() for page in exported_pdf)
        finally:
            exported_pdf.close()

        full_pdf_text = unicodedata.normalize("NFKC", raw_pdf_text)
        self.assertIn("Verified Q4 Executive Brief", full_pdf_text)
        self.assertIn("Q4-Financials <script>alert(1)</script>.pdf", full_pdf_text)
        self.assertIn("[VERIFIED]", full_pdf_text)

        # Insufficient-evidence report when query topic (astronomy) is absent from documents.
        ins_code, _, ins_body = owner.request_json(
            "POST",
            "/reports",
            json_body={
                "title": "Exoplanet Study",
                "research_question": "What does this corpus conclude about exoplanet nebula spectra?",
                "document_ids": [finance_doc],
            },
        )
        self.assertEqual(ins_code, 202)
        ins_detail = self._wait_for_report_terminal(owner, ins_body["data"]["id"])
        self.assertEqual(ins_detail["status"], "COMPLETED")
        self.assertTrue(ins_detail["insufficient_evidence"])
        self.assertEqual([c for s in ins_detail["sections"] for c in s["citations"]], [])

        # Delete finance_doc -> report citations must scrub quoted_text & mark SOURCE_DELETED.
        del_doc_code, _, _ = owner.request_json("DELETE", f"/documents/{finance_doc}")
        self.assertEqual(del_doc_code, 200)

        after_del_code, _, after_del_body = owner.request_json("GET", f"/reports/{report_id}")
        self.assertEqual(after_del_code, 200)
        after_del = after_del_body["data"]
        self.assertTrue(after_del["has_deleted_sources"])
        self.assertIn("Q4-Financials <script>alert(1)</script>.pdf", after_del["deleted_source_names"])
        self.assertIsNotNone(after_del["deleted_source_warning"])

        deleted_cits = [
            c
            for sec in after_del["sections"]
            for c in sec["citations"]
            if c["document_name"] == "Q4-Financials <script>alert(1)</script>.pdf"
        ]
        self.assertGreater(len(deleted_cits), 0)
        for cit in deleted_cits:
            self.assertEqual(cit["verification_status"], "SOURCE_DELETED")
            self.assertFalse(cit["source_available"])
            self.assertIsNone(cit["quoted_text"])
            self.assertIsNone(cit["document_id"])
            self.assertIsNone(cit["chunk_id"])

        # Re-export PDF after document deletion: must contain warning and must NOT expose deleted verbatim quote.
        exp2_code, _, exp2_bytes = owner.request_raw("GET", f"/reports/{report_id}/export?format=pdf")
        self.assertEqual(exp2_code, 200)
        pdf2 = pymupdf.open(stream=exp2_bytes, filetype="pdf")
        try:
            pdf2_text = "\n".join(page.get_text() for page in pdf2)
        finally:
            pdf2.close()
        self.assertIn("[SOURCE DELETED]", pdf2_text)
        self.assertIn("Deleted Source Notice", pdf2_text)
        self.assertIn("Source document deleted", pdf2_text)
        self.assertIn("Deleted (source removed)", pdf2_text)
        # Historical narrative remains preserved while deleted-source verbatim quotes/badges are gone.
        self.assertIn("Based on the retrieved document evidence:", pdf2_text)
        self.assertNotIn("[VERIFIED]", pdf2_text)
        self.assertNotIn("\u201c", pdf2_text)

        # Delete report -> removes report while preserving remaining arch_doc!
        del_rep_code, _, _ = owner.request_json("DELETE", f"/reports/{report_id}")
        self.assertEqual(del_rep_code, 200)
        gone_code, _, _ = owner.request_json("GET", f"/reports/{report_id}")
        self.assertEqual(gone_code, 404)
        arch_still_ok, _, _ = owner.request_json("GET", f"/documents/{arch_doc}")
        self.assertEqual(arch_still_ok, 200)

    def test_failed_generation_rejected_from_export(self) -> None:
        owner, owner_id = self._register_and_login("failed-owner")
        # Create a FAILED report directly to verify failed state API + export guard cleanly.
        report_id = str(uuid.uuid4())
        with self.SessionLocal() as db:
            db.add(
                ResearchReport(
                    id=report_id,
                    user_id=owner_id,
                    title="Failed Report",
                    research_question="Test error",
                    status="FAILED",
                    error_message="Configured LLM runtime is unavailable.",
                    attempts=1,
                )
            )
            db.commit()

        detail_code, _, detail_body = owner.request_json("GET", f"/reports/{report_id}")
        self.assertEqual(detail_code, 200)
        self.assertEqual(detail_body["data"]["status"], "FAILED")
        self.assertEqual(
            detail_body["data"]["error_message"],
            "Configured LLM runtime is unavailable.",
        )

        export_code, _, export_body = owner.request_json(
            "GET", f"/reports/{report_id}/export?format=pdf"
        )
        self.assertEqual(export_code, 409)
        self.assertEqual(export_body["error_code"], "REPORT_NOT_READY")

    def test_isolation_csrf_and_rate_limiting(self) -> None:
        alice, alice_id = self._register_and_login("rep-alice")
        bob, bob_id = self._register_and_login("rep-bob")

        alice_doc = self._seed_completed_pdf_with_vectors(
            user_id=alice_id,
            original_name="AliceSecretReportSrc.pdf",
            page_text="Q4 revenue for Alice was confidential 99 million.",
        )
        bob_doc = self._seed_completed_pdf_with_vectors(
            user_id=bob_id,
            original_name="BobDoc.pdf",
            page_text="Q4 revenue for Bob was 40 million.",
        )

        # Create Alice's report.
        rep_code, _, rep_body = alice.request_json(
            "POST",
            "/reports",
            json_body={
                "title": "Alice Confidential Report",
                "research_question": "Summarize Alice revenue",
                "document_ids": [alice_doc],
            },
        )
        self.assertEqual(rep_code, 202)
        alice_report_id = rep_body["data"]["id"]

        # Unauthenticated rejection.
        anon = _CookieSessionClient(self.base_url)
        anon_code, _, anon_body = anon.request_json("GET", "/reports", include_csrf=False)
        self.assertEqual(anon_code, 401)
        self.assertEqual(anon_body["error_code"], "UNAUTHORIZED")

        # Cross-user rejection without leakage.
        for method, path, body in (
            ("GET", f"/reports/{alice_report_id}", None),
            ("PATCH", f"/reports/{alice_report_id}", {"title": "Hijacked"}),
            ("DELETE", f"/reports/{alice_report_id}", None),
            ("GET", f"/reports/{alice_report_id}/export?format=pdf", None),
        ):
            code, _, err_body = bob.request_json(method, path, json_body=body)
            self.assertEqual(code, 403, f"Expected 403 for cross-user {method} {path}")
            self.assertEqual(err_body["error_code"], "FORBIDDEN")
            self.assertNotIn("Alice", json.dumps(err_body))

        # Bob cannot create report from Alice's document.
        foreign_doc_code, _, foreign_doc_body = bob.request_json(
            "POST",
            "/reports",
            json_body={
                "title": "Foreign Doc Attempt",
                "research_question": "Steal info",
                "document_ids": [alice_doc],
            },
        )
        self.assertEqual(foreign_doc_code, 403)
        self.assertEqual(foreign_doc_body["error_code"], "FORBIDDEN")

        # CSRF rejection on POST, PATCH, DELETE.
        for method, path, body in (
            ("POST", "/reports", {"title": "No CSRF", "research_question": "Q", "document_ids": [bob_doc]}),
            ("PATCH", f"/reports/{alice_report_id}", {"title": "No CSRF"}),
            ("DELETE", f"/reports/{alice_report_id}", None),
        ):
            no_csrf_code, _, no_csrf_body = alice.request_json(
                method, path, json_body=body, include_csrf=False
            )
            self.assertEqual(no_csrf_code, 403)
            self.assertEqual(no_csrf_body["error_code"], "CSRF_VALIDATION_FAILED")

        # Dedicated user rate limit: 10 POST /reports succeed, 11th returns 429 + Retry-After.
        rate_user, rate_user_id = self._register_and_login("rep-ratelimit")
        rate_doc = self._seed_completed_pdf_with_vectors(
            user_id=rate_user_id,
            original_name="RateLimitDoc.pdf",
            page_text="Q4 revenue for rate-limit user was 55 million.",
        )
        for idx in range(10):
            ok_code, _, _ = rate_user.request_json(
                "POST",
                "/reports",
                json_body={
                    "title": f"Rate Test {idx}",
                    "research_question": "Q4 revenue",
                    "document_ids": [rate_doc],
                },
            )
            self.assertEqual(ok_code, 202)

        rl_code, rl_headers, rl_body = rate_user.request_json(
            "POST",
            "/reports",
            json_body={
                "title": "Rate Test Overflow",
                "research_question": "Q4 revenue",
                "document_ids": [rate_doc],
            },
        )
        self.assertEqual(rl_code, 429)
        self.assertEqual(rl_body["error_code"], "RATE_LIMIT_EXCEEDED")
        self.assertIn("retry-after", rl_headers)
        self.assertGreaterEqual(int(rl_headers["retry-after"]), 1)

        with self.engine.connect() as conn:
            self.assertEqual(conn.execute(text("PRAGMA integrity_check")).fetchall(), [("ok",)])
            self.assertEqual(conn.execute(text("PRAGMA foreign_key_check")).fetchall(), [])
