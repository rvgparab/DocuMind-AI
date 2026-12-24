"""Tests for Phase 8 Milestone 2: parser bounds, DELETING recovery, session pruning, readiness, and backup."""

from datetime import timedelta
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import uuid

from fastapi.testclient import TestClient
import pymupdf
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from app.core.security import utc_now
from app.db.base import Base
from app.main import create_application
from app.models.auth_session import AuthSession
from app.models.citation import Citation
from app.models.conversation import Conversation
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.document_page import DocumentPage
from app.models.message import Message
from app.models.processing_job import ProcessingJob
from app.repositories.document_repository import DocumentRepository
from app.schemas.auth import LoginRequest, RegisterRequest
from app.services import document_worker as worker_module
from app.services.auth_service import AuthService
from app.services.document_worker import (
    process_next_queued_job,
    recover_deleting_documents,
)
from app.services.pdf_extractor import PDFExtractionError, extract_and_chunk_pdf
from app.services.vector_store import SQLiteVecVectorStore, VectorChunkInput, ensure_vec_chunks_schema
from scripts.sqlite_maintenance import (
    create_hot_backup,
    main as maintenance_main,
    verify_database,
)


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


class _FixedEmbedder:
    model_name = "test-384"
    dimensions = 384

    def embed_texts(self, texts, batch_size=None):
        return [[1.0 if idx == 0 else 0.0 for idx in range(384)] for _ in texts]

    def embed_query(self, text):
        return [1.0 if idx == 0 else 0.0 for idx in range(384)]


class ParserBoundsAndLifecycleTests(unittest.TestCase):
    """Covers streaming PDF char limits, DELETING recovery, and auth session pruning."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name)
        self.db_path = self.root / "m2_lifecycle.db"
        self.storage_dir = self.root / "storage"
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.db_url = f"sqlite:///{self.db_path.as_posix()}"

        self.engine = create_engine(
            self.db_url,
            connect_args={"check_same_thread": False},
            future=True,
        )

        @event.listens_for(self.engine, "connect")
        def _pragmas(dbapi_conn, _record) -> None:
            import sqlite_vec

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

        Base.metadata.create_all(bind=self.engine)
        with self.engine.begin() as conn:
            ensure_vec_chunks_schema(conn, dimensions=384)

        self.SessionLocal = sessionmaker(
            bind=self.engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
        self.store = SQLiteVecVectorStore(dimensions=384)

        self.patchers = [
            patch("app.core.config.settings.storage_path", str(self.storage_dir)),
            patch("app.services.document_worker.SessionLocal", self.SessionLocal),
            patch("app.services.document_worker.engine", self.engine),
            patch("app.services.document_worker.embedding_provider", _FixedEmbedder()),
            patch("app.services.document_worker.vector_store", self.store),
        ]
        for p in self.patchers:
            p.start()

    def tearDown(self) -> None:
        for p in reversed(self.patchers):
            p.stop()
        self.engine.dispose()
        self.tmp_dir.cleanup()

    def _create_user_doc(self, *, email: str, pages_text: list[str], filename: str) -> tuple[str, Document, ProcessingJob]:
        with self.SessionLocal() as db:
            user = AuthService.register_user(
                db,
                RegisterRequest(
                    full_name=f"User {email}",
                    email=email,
                    password="StrongPassword123",
                ),
            )
            pdf_bytes = _make_text_pdf_bytes(pages_text)
            user_dir = self.storage_dir / user.id
            user_dir.mkdir(parents=True, exist_ok=True)
            stored_name = f"{uuid.uuid4()}.pdf"
            rel_path = f"{user.id}/{stored_name}"
            (self.storage_dir / rel_path).write_bytes(pdf_bytes)
            doc, job = DocumentRepository.create_with_queued_job(
                db,
                user_id=user.id,
                original_name=filename,
                stored_name=stored_name,
                storage_path=rel_path,
                mime_type="application/pdf",
                file_size=len(pdf_bytes),
            )
            return user.id, doc, job

    def test_pdf_character_limit_boundary_and_partial_failure_cleanup(self) -> None:
        pdf_path = self.root / "bounded.pdf"
        # Two pages (~60 chars each) + third page (~60 chars)
        p1 = "Alpha text sentence on page one with enough characters to extract."
        p2 = "Beta text sentence on page two with enough characters to extract."
        p3 = "Gamma text sentence on page three must never be reached when limit hits."
        pdf_path.write_bytes(_make_text_pdf_bytes([p1, p2, p3]))

        # Exact boundary passes cleanly
        full_result = extract_and_chunk_pdf(pdf_path, max_extracted_chars=5000)
        total_chars = sum(len(page.extracted_text) for page in full_result.pages)
        exact_ok = extract_and_chunk_pdf(pdf_path, max_extracted_chars=total_chars)
        self.assertEqual(exact_ok.page_count, 3)

        # Strict below-limit fails during streaming page extraction (before page 3 finishes)
        with self.assertRaises(PDFExtractionError) as ctx:
            extract_and_chunk_pdf(pdf_path, max_extracted_chars=100)
        self.assertIn("character limit", str(ctx.exception))

        # Worker integration: partial rows (even if simulated from earlier attempt) are cleared cleanly
        _uid, doc, job = self._create_user_doc(
            email="charlimit@example.com",
            pages_text=[p1, p2, p3],
            filename="oversized_text.pdf",
        )
        with self.SessionLocal() as db:
            stale_page = DocumentPage(
                document_id=doc.id,
                page_number=1,
                extracted_text="stale",
                extraction_method="TEXT",
                extraction_status="EXTRACTED",
            )
            db.add(stale_page)
            db.flush()
            db.add(
                DocumentChunk(
                    id="stale-chunk-id",
                    document_id=doc.id,
                    page_id=stale_page.id,
                    chunk_index=0,
                    chunk_text="stale",
                    token_count=1,
                    chunk_metadata={"page_number": 1},
                )
            )
            db.commit()

        with patch("app.services.pdf_extractor.settings.max_extracted_chars_per_doc", 100):
            processed = process_next_queued_job()
        self.assertTrue(processed)

        with self.SessionLocal() as db:
            refreshed_doc = db.get(Document, doc.id)
            refreshed_job = db.get(ProcessingJob, job.id)
            assert refreshed_doc is not None and refreshed_job is not None
            self.assertEqual(refreshed_doc.processing_status, "FAILED")
            self.assertIn("100-character limit", refreshed_doc.processing_error or "")
            self.assertEqual(refreshed_job.status, "FAILED")
            self.assertIsNone(db.scalar(select(DocumentPage).where(DocumentPage.document_id == doc.id)))
            self.assertIsNone(db.scalar(select(DocumentChunk).where(DocumentChunk.document_id == doc.id)))
            self.assertEqual(self.store.count_for_document(db, document_id=doc.id), 0)

    def test_deleting_document_recovery_is_idempotent_and_isolated(self) -> None:
        alice_id, alice_doc, _ = self._create_user_doc(
            email="alice.m2@example.com",
            pages_text=["Alice proprietary PDF evidence line on page one."],
            filename="alice_report.pdf",
        )
        bob_id, bob_doc, _ = self._create_user_doc(
            email="bob.m2@example.com",
            pages_text=["Bob confidential PDF line that must never be deleted."],
            filename="bob_report.pdf",
        )

        self.assertTrue(process_next_queued_job())
        self.assertTrue(process_next_queued_job())

        with self.SessionLocal() as db:
            alice_chunk = db.scalar(select(DocumentChunk).where(DocumentChunk.document_id == alice_doc.id))
            assert alice_chunk is not None
            conv = Conversation(user_id=alice_id, title="Alice history")
            db.add(conv)
            db.flush()
            msg = Message(conversation_id=conv.id, role="ASSISTANT", content="Answer", insufficient_evidence=False)
            db.add(msg)
            db.flush()
            cit = Citation(
                message_id=msg.id,
                chunk_id=alice_chunk.id,
                document_id=alice_doc.id,
                document_name="alice_report.pdf",
                page_number=1,
                quoted_text="Alice proprietary PDF evidence line",
                verification_status="VERIFIED",
            )
            db.add(cit)
            # Simulate crash right after marking Alice's doc DELETING before cleanup finished
            alice_row = db.get(Document, alice_doc.id)
            assert alice_row is not None
            alice_row.processing_status = "DELETING"
            db.commit()
            cit_id = cit.id

        stats_first = recover_deleting_documents(store=self.store)
        self.assertEqual(stats_first, {"recovered": 1, "failed": 0})

        # Repeated startup recovery must be safe and idempotent
        stats_second = recover_deleting_documents(store=self.store)
        self.assertEqual(stats_second, {"recovered": 0, "failed": 0})

        with self.SessionLocal() as db:
            # Alice doc/file/vectors removed; citation safely marked SOURCE_DELETED
            self.assertIsNone(db.get(Document, alice_doc.id))
            self.assertEqual(self.store.count_for_document(db, document_id=alice_doc.id), 0)
            self.assertFalse((self.storage_dir / alice_doc.storage_path).exists())

            refreshed_cit = db.get(Citation, cit_id)
            assert refreshed_cit is not None
            self.assertEqual(refreshed_cit.verification_status, "SOURCE_DELETED")
            self.assertIsNone(refreshed_cit.document_id)
            self.assertIsNone(refreshed_cit.chunk_id)
            self.assertIsNone(refreshed_cit.quoted_text)
            self.assertEqual(refreshed_cit.document_name, "alice_report.pdf")
            self.assertEqual(refreshed_cit.page_number, 1)

            # Bob's document, PDF file, and vectors remain untouched
            bob_row = db.get(Document, bob_doc.id)
            assert bob_row is not None
            self.assertEqual(bob_row.processing_status, "COMPLETED")
            self.assertTrue((self.storage_dir / bob_doc.storage_path).exists())
            self.assertGreaterEqual(self.store.count_for_document(db, document_id=bob_doc.id), 1)

    def test_auth_session_pruning_deletes_expired_and_revoked_only(self) -> None:
        with self.SessionLocal() as db:
            AuthService.register_user(
                db,
                RegisterRequest(
                    full_name="Session Owner",
                    email="sessions.m2@example.com",
                    password="StrongPassword123",
                ),
            )
            _, active_tok, _ = AuthService.login_user(
                db, LoginRequest(email="sessions.m2@example.com", password="StrongPassword123")
            )
            _, expired_tok, _ = AuthService.login_user(
                db, LoginRequest(email="sessions.m2@example.com", password="StrongPassword123")
            )
            _, revoked_tok, _ = AuthService.login_user(
                db, LoginRequest(email="sessions.m2@example.com", password="StrongPassword123")
            )

            expired_rec, _ = AuthService.get_authenticated_session(db, expired_tok)
            expired_rec.expires_at = utc_now() - timedelta(minutes=1)

            revoked_rec, _ = AuthService.get_authenticated_session(db, revoked_tok)
            AuthService.logout_session(db, revoked_rec)

            db.commit()

            pruned = AuthService.prune_stale_sessions(db)
            self.assertEqual(pruned, 2)

            remaining_rows = list(db.scalars(select(AuthSession)).all())
            self.assertEqual(len(remaining_rows), 1)

            # Active session remains completely usable
            active_rec, user_obj = AuthService.get_authenticated_session(db, active_tok)
            self.assertEqual(user_obj.email, "sessions.m2@example.com")
            self.assertEqual(active_rec.id, remaining_rows[0].id)


class ReadinessAndHotBackupTests(unittest.TestCase):
    """Covers enhanced /health/ready checks and WAL-safe sqlite_maintenance utility."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name)
        self.db_path = self.root / "m2_ready.db"
        self.storage_dir = self.root / "storage"
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.db_url = f"sqlite:///{self.db_path.as_posix()}"

        self.engine = create_engine(
            self.db_url,
            connect_args={"check_same_thread": False},
            future=True,
        )

        @event.listens_for(self.engine, "connect")
        def _pragmas(dbapi_conn, _record) -> None:
            import sqlite_vec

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

        Base.metadata.create_all(bind=self.engine)
        with self.engine.begin() as conn:
            ensure_vec_chunks_schema(conn, dimensions=384)

        self.SessionLocal = sessionmaker(
            bind=self.engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )

    def tearDown(self) -> None:
        self.engine.dispose()
        self.tmp_dir.cleanup()

    def test_readiness_endpoint_success_and_dependency_failures_without_path_leaks(self) -> None:
        app = create_application()
        with patch("app.core.config.settings.storage_path", str(self.storage_dir)), patch(
            "app.db.session.engine", self.engine
        ), patch("app.services.document_worker.SessionLocal", self.SessionLocal), patch(
            "app.services.document_worker.engine", self.engine
        ), patch("app.main.SessionLocal", self.SessionLocal):
            with TestClient(app) as client:
                # Compatible basic /health endpoint still succeeds
                h = client.get("/api/v1/health")
                self.assertEqual(h.status_code, 200)

                # Healthy /health/ready verifies SQLite + WAL + FKs + vec_chunks + storage + worker
                ready = client.get("/api/v1/health/ready")
                self.assertEqual(ready.status_code, 200, ready.text)
                body = ready.json()
                self.assertTrue(body["success"])
                self.assertEqual(body["data"]["status"], "ready")
                self.assertTrue(body["data"]["database"]["connected"])
                self.assertTrue(body["data"]["database"]["foreign_keys_enabled"])
                self.assertEqual(body["data"]["database"]["journal_mode"], "wal")
                self.assertTrue(body["data"]["vector_store"]["ready"])
                self.assertTrue(body["data"]["storage"]["writable"])
                self.assertTrue(body["data"]["worker"]["ready"])
                self.assertEqual(body["data"]["worker"]["max_concurrency"], 1)
                self.assertNotIn(str(self.storage_dir), ready.text)
                self.assertNotIn(str(self.db_path), ready.text)

                # Storage failure -> 503 SERVICE_UNAVAILABLE
                with patch("app.api.v1.routes.health.check_storage_writable", return_value=False):
                    r_storage = client.get("/api/v1/health/ready")
                    self.assertEqual(r_storage.status_code, 503)
                    err = r_storage.json()
                    self.assertEqual(err["error_code"], "SERVICE_UNAVAILABLE")
                    self.assertFalse(err["details"]["storage"])
                    self.assertTrue(err["details"]["database"])

                # Vector table missing -> 503 SERVICE_UNAVAILABLE
                with patch(
                    "app.api.v1.routes.health.check_vector_table_ready",
                    return_value={"ready": False, "backend": "sqlite-vec"},
                ):
                    r_vec = client.get("/api/v1/health/ready")
                    self.assertEqual(r_vec.status_code, 503)
                    self.assertFalse(r_vec.json()["details"]["vector_store"])

                # Worker down -> 503 SERVICE_UNAVAILABLE
                with patch.object(
                    worker_module.document_worker,
                    "status_snapshot",
                    return_value={"ready": False, "max_concurrency": 1},
                ):
                    r_worker = client.get("/api/v1/health/ready")
                    self.assertEqual(r_worker.status_code, 503)
                    self.assertFalse(r_worker.json()["details"]["worker"])

                # Database failure -> 503 without leaking exceptions or paths
                with patch(
                    "app.api.v1.routes.health.check_database_connection",
                    side_effect=SQLAlchemyError(f"cannot open {self.db_path}"),
                ):
                    r_db = client.get("/api/v1/health/ready")
                    self.assertEqual(r_db.status_code, 503)
                    self.assertFalse(r_db.json()["details"]["database"])
                    self.assertNotIn(str(self.db_path), r_db.text)

    def test_wal_safe_hot_backup_includes_wal_frames_and_prevents_overwrite(self) -> None:
        # Insert records under WAL mode (do not checkpoint away from -wal sidecar)
        with self.SessionLocal() as db:
            user = AuthService.register_user(
                db,
                RegisterRequest(
                    full_name="Backup User",
                    email="backup@example.com",
                    password="StrongPassword123",
                ),
            )
            doc = Document(
                user_id=user.id,
                original_name="wal_doc.pdf",
                stored_name="wal_doc.pdf",
                storage_path=f"{user.id}/wal_doc.pdf",
                mime_type="application/pdf",
                file_size=1234,
                processing_status="COMPLETED",
                page_count=1,
            )
            db.add(doc)
            db.flush()
            page = DocumentPage(
                document_id=doc.id,
                page_number=1,
                extracted_text="WAL page text",
                extraction_method="TEXT",
                extraction_status="EXTRACTED",
            )
            db.add(page)
            db.flush()
            chunk = DocumentChunk(
                id="wal-chunk-1",
                document_id=doc.id,
                page_id=page.id,
                chunk_index=0,
                chunk_text="WAL chunk content",
                token_count=3,
                chunk_metadata={"page_number": 1},
            )
            db.add(chunk)
            db.commit()

            store = SQLiteVecVectorStore(dimensions=384)
            store.insert_chunks_batch(
                db,
                [
                    VectorChunkInput(
                        chunk_id=chunk.id,
                        document_id=doc.id,
                        user_id=user.id,
                        embedding=[1.0 if idx == 0 else 0.0 for idx in range(384)],
                    )
                ],
            )
            db.commit()

        report = verify_database(self.db_path)
        self.assertTrue(report.integrity_ok)
        self.assertEqual(report.foreign_key_violations, 0)
        self.assertEqual(report.journal_mode, "wal")
        self.assertTrue(report.foreign_keys_enabled)
        self.assertEqual(report.table_counts["documents"], 1)
        self.assertEqual(report.table_counts["vec_chunks"], 1)

        backup_path = self.root / "backups" / "wal_snapshot.db"
        backup_report = create_hot_backup(self.db_path, backup_path, overwrite=False)
        self.assertTrue(backup_report.integrity_ok)
        self.assertEqual(backup_report.foreign_key_violations, 0)
        self.assertEqual(backup_report.table_counts["users"], 1)
        self.assertEqual(backup_report.table_counts["documents"], 1)
        self.assertEqual(backup_report.table_counts["vec_chunks"], 1)

        # Must refuse unexpected overwrite by default
        with self.assertRaises(FileExistsError):
            create_hot_backup(self.db_path, backup_path, overwrite=False)

        # CLI verification mode and backup failure codes
        self.assertEqual(maintenance_main(["--db", str(self.db_path), "--verify-only"]), 0)
        self.assertEqual(maintenance_main(["--db", str(self.root / "missing.db"), "--verify-only"]), 1)
        self.assertEqual(
            maintenance_main(["--db", str(self.db_path), "--backup", str(backup_path)]),
            1,
        )
