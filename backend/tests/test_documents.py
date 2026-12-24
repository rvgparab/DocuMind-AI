"""Automated tests for Phase 4 document upload, storage, sequential worker, and APIs."""

import hashlib
import http.cookiejar
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
import uuid

import pymupdf
import sqlite_vec
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.base import Base
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.document_page import DocumentPage
from app.models.processing_job import ProcessingJob
from app.repositories.document_repository import DocumentRepository
from app.schemas.auth import RegisterRequest
from app.services.auth_service import AuthService
from app.services import document_worker
from app.services.document_worker import (
    process_next_queued_job,
    recover_stale_jobs,
)
from app.services.vector_store import ensure_vec_chunks_schema


class _TestDeterministicEmbedder:
    """Offline 384-d unit-vector embedder used only in isolated Phase 4/5 test harnesses."""

    model_name = "test-deterministic-384"
    dimensions = 384

    def embed_texts(self, texts, batch_size=None):
        vectors = []
        for item in texts:
            digest = hashlib.sha256(item.encode("utf-8")).digest()
            raw = [float(digest[i % len(digest)] + 1) if i < 16 else 0.0 for i in range(self.dimensions)]
            norm = math.sqrt(sum(v * v for v in raw))
            vectors.append([v / norm for v in raw])
        return vectors

    def embed_query(self, text: str):
        return self.embed_texts([text])[0]

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _make_text_pdf_bytes(pages_text: list[str]) -> bytes:
    """Create a valid in-memory PDF with the provided text per page."""
    doc = pymupdf.open()
    try:
        for page_text in pages_text:
            page = doc.new_page()
            if page_text:
                page.insert_text((72, 72), page_text)
        return doc.tobytes()
    finally:
        doc.close()


def _encode_multipart_file(field_name: str, filename: str, content: bytes, content_type: str) -> tuple[bytes, str]:
    boundary = f"----DocuMindBoundary{uuid.uuid4().hex}"
    parts = [
        f"--{boundary}\r\n".encode("utf-8"),
        (
            f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode("utf-8"),
        content,
        f"\r\n--{boundary}--\r\n".encode("utf-8"),
    ]
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


class DocumentWorkerAndDatabaseTests(unittest.TestCase):
    """Tests sequential SQLite job claiming, extraction, stale recovery, and cascades."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.storage_dir = Path(self.tmp_dir.name) / "storage"
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = Path(self.tmp_dir.name) / "test_worker.db"
        self.db_url = f"sqlite:///{self.db_path.as_posix()}"

        self.test_engine = create_engine(
            self.db_url,
            connect_args={"check_same_thread": False},
            future=True,
        )

        @event.listens_for(self.test_engine, "connect")
        def _set_pragmas(dbapi_conn, _record) -> None:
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

        Base.metadata.create_all(bind=self.test_engine)
        with self.test_engine.begin() as conn:
            ensure_vec_chunks_schema(conn)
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
        document_worker.embedding_provider = _TestDeterministicEmbedder()

        with self.TestSessionLocal() as db:
            self.user = AuthService.register_user(
                db,
                RegisterRequest(
                    full_name="Worker Tester",
                    email=f"worker.{uuid.uuid4().hex[:8]}@example.com",
                    password="StrongPassword123",
                ),
            )

    def tearDown(self) -> None:
        document_worker.embedding_provider = self.prev_worker_embedder
        document_worker.engine = self.prev_worker_engine
        document_worker.SessionLocal = self.prev_worker_session
        settings.storage_path = self.prev_storage
        self.test_engine.dispose()
        for _ in range(10):
            try:
                self.tmp_dir.cleanup()
                break
            except PermissionError:
                time.sleep(0.1)

    def _create_queued_doc_on_disk(self, pdf_bytes: bytes, original_name: str) -> tuple[Document, ProcessingJob]:
        user_dir = self.storage_dir / self.user.id
        user_dir.mkdir(parents=True, exist_ok=True)
        stored_name = f"{uuid.uuid4()}.pdf"
        rel_path = f"{self.user.id}/{stored_name}"
        (self.storage_dir / rel_path).write_bytes(pdf_bytes)

        with self.TestSessionLocal() as db:
            return DocumentRepository.create_with_queued_job(
                db,
                user_id=self.user.id,
                original_name=original_name,
                stored_name=stored_name,
                storage_path=rel_path,
                mime_type="application/pdf",
                file_size=len(pdf_bytes),
            )

    def test_sequential_extraction_chunks_and_cascade_delete(self) -> None:
        pdf_bytes = _make_text_pdf_bytes(
            [
                "Page one discusses Retrieval-Augmented Generation and hybrid search architecture in detail.",
                "Page two explains page-level citation verification and SQLite WAL mode concurrency.",
            ]
        )
        doc, job = self._create_queued_doc_on_disk(pdf_bytes, "research_notes.pdf")

        processed = process_next_queued_job()
        self.assertTrue(processed)

        with self.TestSessionLocal() as db:
            refreshed_doc = db.get(Document, doc.id)
            refreshed_job = db.get(ProcessingJob, job.id)
            pages = list(
                db.scalars(
                    select(DocumentPage)
                    .where(DocumentPage.document_id == doc.id)
                    .order_by(DocumentPage.page_number)
                ).all()
            )
            chunks = list(
                db.scalars(
                    select(DocumentChunk)
                    .where(DocumentChunk.document_id == doc.id)
                    .order_by(DocumentChunk.chunk_index)
                ).all()
            )

            assert refreshed_doc is not None and refreshed_job is not None
            self.assertEqual(refreshed_doc.processing_status, "COMPLETED")
            self.assertEqual(refreshed_doc.page_count, 2)
            self.assertEqual(refreshed_job.status, "COMPLETED")
            self.assertEqual(refreshed_job.attempts, 1)
            self.assertIsNotNone(refreshed_job.started_at)
            self.assertEqual(len(pages), 2)
            self.assertEqual(pages[0].page_number, 1)
            self.assertEqual(pages[1].page_number, 2)
            self.assertGreaterEqual(len(chunks), 2)
            self.assertEqual(chunks[0].chunk_metadata["page_number"], 1)

            # Deleting document must cascade pages, chunks, and jobs via SQLite FKs.
            db.delete(refreshed_doc)
            db.commit()

            self.assertIsNone(db.scalar(select(DocumentPage).where(DocumentPage.document_id == doc.id)))
            self.assertIsNone(db.scalar(select(DocumentChunk).where(DocumentChunk.document_id == doc.id)))
            self.assertIsNone(db.scalar(select(ProcessingJob).where(ProcessingJob.document_id == doc.id)))

    def test_scanned_empty_pdf_fails_gracefully_with_ocr_notice(self) -> None:
        empty_pdf = _make_text_pdf_bytes([""])
        doc, job = self._create_queued_doc_on_disk(empty_pdf, "scanned.pdf")

        process_next_queued_job()

        with self.TestSessionLocal() as db:
            refreshed_doc = db.get(Document, doc.id)
            refreshed_job = db.get(ProcessingJob, job.id)
            pages = list(db.scalars(select(DocumentPage).where(DocumentPage.document_id == doc.id)).all())

            assert refreshed_doc is not None and refreshed_job is not None
            self.assertEqual(refreshed_doc.processing_status, "FAILED")
            self.assertIn("OCR support will be added in Phase 7", refreshed_doc.processing_error or "")
            self.assertEqual(refreshed_job.status, "FAILED")
            self.assertEqual(len(pages), 1)
            self.assertEqual(pages[0].extraction_status, "EMPTY_OR_SCANNED")

    def test_corrupted_pdf_fails_safely_and_preserves_file(self) -> None:
        corrupted_bytes = b"%PDF-1.4\n%%%THIS_IS_CORRUPTED_AND_NOT_PARSEABLE%%%"
        doc, job = self._create_queued_doc_on_disk(corrupted_bytes, "corrupted.pdf")

        process_next_queued_job()

        with self.TestSessionLocal() as db:
            refreshed_doc = db.get(Document, doc.id)
            refreshed_job = db.get(ProcessingJob, job.id)
            assert refreshed_doc is not None and refreshed_job is not None
            self.assertEqual(refreshed_doc.processing_status, "FAILED")
            self.assertIn("Failed to read PDF document", refreshed_doc.processing_error or "")
            self.assertEqual(refreshed_job.status, "FAILED")
            # Original document must remain on disk even when extraction fails.
            self.assertTrue((self.storage_dir / refreshed_doc.storage_path).exists())

    def test_password_protected_pdf_fails_safely(self) -> None:
        pdf = pymupdf.open()
        try:
            page = pdf.new_page()
            page.insert_text((72, 72), "Secret encrypted content.")
            encrypted_bytes = pdf.tobytes(
                encryption=pymupdf.PDF_ENCRYPT_AES_256,
                user_pw="usersecret",
                owner_pw="ownersecret",
            )
        finally:
            pdf.close()

        doc, job = self._create_queued_doc_on_disk(encrypted_bytes, "locked.pdf")
        process_next_queued_job()

        with self.TestSessionLocal() as db:
            refreshed_doc = db.get(Document, doc.id)
            refreshed_job = db.get(ProcessingJob, job.id)
            assert refreshed_doc is not None and refreshed_job is not None
            self.assertEqual(refreshed_doc.processing_status, "FAILED")
            self.assertIn("password-protected or encrypted", refreshed_doc.processing_error or "")
            self.assertEqual(refreshed_job.status, "FAILED")

    def test_startup_stale_job_recovery_requeues_and_completes(self) -> None:
        pdf_bytes = _make_text_pdf_bytes(["Recovered PDF text content after unexpected restart."])
        doc, job = self._create_queued_doc_on_disk(pdf_bytes, "interrupted.pdf")

        with self.TestSessionLocal() as db:
            db_doc = db.get(Document, doc.id)
            db_job = db.get(ProcessingJob, job.id)
            assert db_doc is not None and db_job is not None
            db_doc.processing_status = "PROCESSING"
            db_job.status = "PROCESSING"
            db_job.attempts = 1
            db.commit()

        summary = recover_stale_jobs()
        self.assertGreaterEqual(summary["requeued"], 1)

        processed = process_next_queued_job()
        self.assertTrue(processed)

        with self.TestSessionLocal() as db:
            refreshed_doc = db.get(Document, doc.id)
            assert refreshed_doc is not None
            self.assertEqual(refreshed_doc.processing_status, "COMPLETED")


class DocumentHTTPIntegrationTests(unittest.TestCase):
    """End-to-end HTTP tests for upload, listing, preview/download, isolation, and deletion."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp_dir = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.tmp_dir.name) / "test_docs_http.db"
        cls.storage_path = Path(cls.tmp_dir.name) / "storage"
        cls.storage_path.mkdir(parents=True, exist_ok=True)
        cls.db_url = f"sqlite:///{cls.db_path.as_posix()}"

        env = os.environ.copy()
        env["DATABASE_URL"] = cls.db_url
        env["STORAGE_PATH"] = str(cls.storage_path)
        env["MAX_UPLOAD_SIZE_MB"] = "1"
        env["APP_ENV"] = "development"
        env["PYTHONPATH"] = str(BACKEND_DIR)

        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(BACKEND_DIR),
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )

        cls.port = _find_free_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}/api/v1"

        cls.runner_script = Path(cls.tmp_dir.name) / "run_docs_test_server.py"
        cls.runner_script.write_text(
            "\n".join(
                [
                    "import hashlib, math",
                    "import uvicorn",
                    "from app.services import document_worker",
                    "from app.main import app",
                    "",
                    "class _HTTPTesterEmbedder:",
                    "    model_name = 'test-deterministic-384'",
                    "    dimensions = 384",
                    "    def embed_texts(self, texts, batch_size=None):",
                    "        out = []",
                    "        for item in texts:",
                    "            d = hashlib.sha256(item.encode('utf-8')).digest()",
                    "            raw = [float(d[i % len(d)] + 1) if i < 16 else 0.0 for i in range(384)]",
                    "            norm = math.sqrt(sum(v * v for v in raw))",
                    "            out.append([v / norm for v in raw])",
                    "        return out",
                    "    def embed_query(self, text):",
                    "        return self.embed_texts([text])[0]",
                    "",
                    "document_worker.embedding_provider = _HTTPTesterEmbedder()",
                    "",
                    "if __name__ == '__main__':",
                    f"    uvicorn.run(app, host='127.0.0.1', port={cls.port}, log_level='warning')",
                ]
            ),
            encoding="utf-8",
        )

        cls.server_proc = subprocess.Popen(
            [sys.executable, str(cls.runner_script)],
            cwd=str(BACKEND_DIR),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

        deadline = time.time() + 30.0
        while time.time() < deadline:
            if cls.server_proc.poll() is not None:
                output = cls.server_proc.stdout.read() if cls.server_proc.stdout else ""
                raise RuntimeError(f"Test server exited early:\n{output}")
            try:
                with urllib.request.urlopen(f"{cls.base_url}/health", timeout=1) as resp:
                    if resp.status == 200:
                        break
            except Exception:
                time.sleep(0.2)
        else:
            cls.server_proc.terminate()
            raise RuntimeError("Timed out waiting for test server")

    @classmethod
    def tearDownClass(cls) -> None:
        if getattr(cls, "server_proc", None) and cls.server_proc.poll() is None:
            cls.server_proc.terminate()
            try:
                cls.server_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                cls.server_proc.kill()
                cls.server_proc.wait(timeout=5)
        for _ in range(15):
            try:
                cls.tmp_dir.cleanup()
                break
            except PermissionError:
                time.sleep(0.1)

    def _new_client(self):
        jar = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        return opener, jar

    def _request(
        self,
        opener,
        method: str,
        path: str,
        *,
        json_body: dict | None = None,
        raw_body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, bytes, dict[str, str]]:
        body = raw_body
        req_headers = dict(headers or {})
        if json_body is not None:
            body = json.dumps(json_body).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json")

        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=body,
            headers=req_headers,
            method=method,
        )
        try:
            with opener.open(req, timeout=5) as resp:
                return resp.status, resp.read(), {k.lower(): v for k, v in resp.headers.items()}
        except urllib.error.HTTPError as err:
            return err.code, err.read(), {k.lower(): v for k, v in err.headers.items()}

    @staticmethod
    def _cookie_value(jar: http.cookiejar.CookieJar, name: str) -> str:
        for cookie in jar:
            if cookie.name == name:
                return cookie.value
        return ""

    def _register_and_login(self, full_name: str, email: str, password: str):
        client, jar = self._new_client()
        s, raw, _ = self._request(
            client,
            "POST",
            "/auth/register",
            json_body={"full_name": full_name, "email": email, "password": password},
        )
        self.assertEqual(s, 201, raw.decode())

        s, raw, _ = self._request(
            client,
            "POST",
            "/auth/login",
            json_body={"email": email, "password": password},
        )
        self.assertEqual(s, 200, raw.decode())
        csrf = self._cookie_value(jar, "documind_csrf")
        self.assertTrue(csrf)
        return client, csrf

    def test_upload_validation_processing_preview_isolation_and_delete(self) -> None:
        anon_client, _ = self._new_client()
        alice_client, alice_csrf = self._register_and_login(
            "Alice DocOwner",
            "alice.docs@example.com",
            "StrongPassword123",
        )
        bob_client, bob_csrf = self._register_and_login(
            "Bob Intruder",
            "bob.docs@example.com",
            "StrongPassword123",
        )

        # 1. Unauthenticated requests are rejected.
        s, _, _ = self._request(anon_client, "GET", "/documents")
        self.assertEqual(s, 401)

        # 2. Upload without CSRF token is rejected (403).
        valid_pdf = _make_text_pdf_bytes(
            [
                "DocuMind AI Phase 4 test page one with sufficient text for extraction.",
                "DocuMind AI Phase 4 test page two discussing secure PDF storage.",
            ]
        )
        body, ctype = _encode_multipart_file("file", "../../traversal.pdf", valid_pdf, "application/pdf")
        s, raw, _ = self._request(
            alice_client,
            "POST",
            "/documents/upload",
            raw_body=body,
            headers={"Content-Type": ctype},
        )
        self.assertEqual(s, 403)
        self.assertEqual(json.loads(raw)["error_code"], "CSRF_VALIDATION_FAILED")

        # 3. Non-PDF extension and spoofed PDF content are rejected (415).
        bad_ext_body, bad_ext_ctype = _encode_multipart_file("file", "notes.txt", b"hello", "text/plain")
        s, raw, _ = self._request(
            alice_client,
            "POST",
            "/documents/upload",
            raw_body=bad_ext_body,
            headers={"Content-Type": bad_ext_ctype, "X-CSRF-Token": alice_csrf},
        )
        self.assertEqual(s, 415)

        spoof_body, spoof_ctype = _encode_multipart_file("file", "fake.pdf", b"NOT A REAL PDF", "application/pdf")
        s, raw, _ = self._request(
            alice_client,
            "POST",
            "/documents/upload",
            raw_body=spoof_body,
            headers={"Content-Type": spoof_ctype, "X-CSRF-Token": alice_csrf},
        )
        self.assertEqual(s, 415)

        # 3b. Empty 0-byte PDF upload is rejected (400).
        empty_body, empty_ctype = _encode_multipart_file("file", "empty.pdf", b"", "application/pdf")
        s, raw, _ = self._request(
            alice_client,
            "POST",
            "/documents/upload",
            raw_body=empty_body,
            headers={"Content-Type": empty_ctype, "X-CSRF-Token": alice_csrf},
        )
        self.assertEqual(s, 400)
        self.assertEqual(json.loads(raw)["error_code"], "INVALID_FILE")

        # 4. Oversized PDF (> 1 MB test limit) is rejected (413).
        oversized_bytes = b"%PDF-1.4\n" + (b"0" * (1024 * 1024 + 1024))
        big_body, big_ctype = _encode_multipart_file("file", "huge.pdf", oversized_bytes, "application/pdf")
        s, raw, _ = self._request(
            alice_client,
            "POST",
            "/documents/upload",
            raw_body=big_body,
            headers={"Content-Type": big_ctype, "X-CSRF-Token": alice_csrf},
        )
        self.assertEqual(s, 413)
        self.assertEqual(json.loads(raw)["error_code"], "FILE_TOO_LARGE")

        # 5. Valid PDF upload returns 202 Accepted and sanitizes traversal filename.
        s, raw, _ = self._request(
            alice_client,
            "POST",
            "/documents/upload",
            raw_body=body,
            headers={"Content-Type": ctype, "X-CSRF-Token": alice_csrf},
        )
        self.assertEqual(s, 202, raw.decode())
        upload_payload = json.loads(raw)
        doc_id = upload_payload["data"]["document_id"]
        self.assertEqual(upload_payload["data"]["processing_status"], "QUEUED")

        # 6. Poll until sequential worker marks it COMPLETED.
        final_status = None
        for _ in range(30):
            s, raw, _ = self._request(alice_client, "GET", f"/documents/{doc_id}/status")
            self.assertEqual(s, 200)
            final_status = json.loads(raw)["data"]["processing_status"]
            if final_status in {"COMPLETED", "FAILED"}:
                break
            time.sleep(0.2)
        self.assertEqual(final_status, "COMPLETED")

        # 7. Verify list, details (no storage_path leaked), pages, preview, and download.
        s, raw, _ = self._request(alice_client, "GET", "/documents?search=traversal")
        self.assertEqual(s, 200)
        list_data = json.loads(raw)["data"]
        self.assertEqual(list_data["total"], 1)
        self.assertEqual(list_data["items"][0]["original_name"], "traversal.pdf")
        self.assertNotIn("storage_path", list_data["items"][0])

        s, raw, _ = self._request(alice_client, "GET", f"/documents/{doc_id}/pages")
        self.assertEqual(s, 200)
        pages = json.loads(raw)["data"]
        self.assertEqual(len(pages), 2)
        self.assertIn("sufficient text", pages[0]["extracted_text"])

        s, file_bytes, resp_headers = self._request(alice_client, "GET", f"/documents/{doc_id}/file")
        self.assertEqual(s, 200)
        self.assertTrue(file_bytes.startswith(b"%PDF-"))
        self.assertIn("inline", resp_headers.get("content-disposition", "").lower())

        s, _, dl_headers = self._request(alice_client, "GET", f"/documents/{doc_id}/file?download=true")
        self.assertEqual(s, 200)
        self.assertIn("attachment", dl_headers.get("content-disposition", "").lower())

        # 8. Strict individual ownership: Bob sees empty list and gets 403 on all Alice endpoints.
        s, raw, _ = self._request(bob_client, "GET", "/documents")
        self.assertEqual(s, 200)
        self.assertEqual(json.loads(raw)["data"]["total"], 0)

        for method, path in [
            ("GET", f"/documents/{doc_id}"),
            ("GET", f"/documents/{doc_id}/status"),
            ("GET", f"/documents/{doc_id}/pages"),
            ("GET", f"/documents/{doc_id}/file"),
            ("DELETE", f"/documents/{doc_id}"),
        ]:
            s, raw, _ = self._request(
                bob_client,
                method,
                path,
                headers={"X-CSRF-Token": bob_csrf},
            )
            self.assertEqual(s, 403, f"Expected 403 for Bob on {method} {path}, got {s}: {raw}")

        # 9. Alice deletes her document; file and DB record are cleaned up.
        stored_files_before = list(self.storage_path.rglob("*.pdf"))
        self.assertEqual(len(stored_files_before), 1)

        s, raw, _ = self._request(
            alice_client,
            "DELETE",
            f"/documents/{doc_id}",
            headers={"X-CSRF-Token": alice_csrf},
        )
        self.assertEqual(s, 200)

        stored_files_after = list(self.storage_path.rglob("*.pdf"))
        self.assertEqual(len(stored_files_after), 0)

        s, raw, _ = self._request(alice_client, "GET", f"/documents/{doc_id}")
        self.assertEqual(s, 404)


if __name__ == "__main__":
    unittest.main()
