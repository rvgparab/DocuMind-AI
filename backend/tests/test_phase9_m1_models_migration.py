"""Automated tests for Phase 9 M1 database models, constraints, migration, and cleanup."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import sqlite_vec
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.core.security import hash_password
from app.models import (
    Collection,
    CollectionDocument,
    Document,
    DocumentChunk,
    DocumentPage,
    ReportCitation,
    ReportDocument,
    ResearchReport,
    User,
)
from app.repositories.document_repository import DocumentRepository

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Phase9M1ModelsAndMigrationTests(unittest.TestCase):
    """Verify Collection/ResearchReport schema, Alembic reversibility, and SOURCE_DELETED cleanup."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test_phase9_m1.db"
        self.db_url = f"sqlite:///{self.db_path.as_posix()}"

        self.env = os.environ.copy()
        self.env["DATABASE_URL"] = self.db_url
        self.env["APP_ENV"] = "testing"
        self.env["VECTOR_BACKEND"] = "sqlite-vec"
        self.env["PYTHONPATH"] = str(BACKEND_DIR)

        self._run_alembic("upgrade", "head")

        self.engine = create_engine(
            self.db_url,
            connect_args={"check_same_thread": False},
            future=True,
        )

        @event.listens_for(self.engine, "connect")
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

        self.SessionLocal = sessionmaker(
            bind=self.engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )

    def tearDown(self) -> None:
        self.engine.dispose()
        self.tmp_dir.cleanup()

    def _run_alembic(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=str(BACKEND_DIR),
            env=self.env,
            check=True,
            capture_output=True,
            text=True,
        )

    def _seed_user_with_docs(self, db, *, email: str = "m1@example.com"):
        user = User(
            full_name="M1 Researcher",
            email=email,
            password_hash=hash_password("StrongPass123!"),
        )
        doc1 = Document(
            user=user,
            original_name="paper-one.pdf",
            stored_name="paper-one-uuid.pdf",
            storage_path="u/paper-one-uuid.pdf",
            mime_type="application/pdf",
            file_size=1024,
            page_count=2,
            processing_status="COMPLETED",
        )
        doc2 = Document(
            user=user,
            original_name="paper-two.pdf",
            stored_name="paper-two-uuid.pdf",
            storage_path="u/paper-two-uuid.pdf",
            mime_type="application/pdf",
            file_size=2048,
            page_count=1,
            processing_status="COMPLETED",
        )
        page1 = DocumentPage(
            document=doc1,
            page_number=1,
            extracted_text="Evidence snippet from paper one.",
            extraction_method="TEXT",
            extraction_status="COMPLETED",
        )
        page2 = DocumentPage(
            document=doc2,
            page_number=1,
            extracted_text="Evidence snippet from paper two.",
            extraction_method="TEXT",
            extraction_status="COMPLETED",
        )
        chunk1 = DocumentChunk(
            document=doc1,
            page=page1,
            chunk_index=0,
            chunk_text="Evidence snippet from paper one.",
            token_count=6,
            chunk_metadata={"page_number": 1},
        )
        chunk2 = DocumentChunk(
            document=doc2,
            page=page2,
            chunk_index=0,
            chunk_text="Evidence snippet from paper two.",
            token_count=6,
            chunk_metadata={"page_number": 1},
        )
        db.add_all([user, doc1, doc2, page1, page2, chunk1, chunk2])
        db.commit()
        return user, doc1, doc2, chunk1, chunk2

    def test_alembic_upgrade_downgrade_round_trip_on_disposable_db(self) -> None:
        current_head = self._run_alembic("current").stdout
        self.assertIn("e0fab1871548 (head)", current_head)

        # Downgrade to previous revision 62b1538174ed cleanly removes only M1 tables.
        self._run_alembic("downgrade", "62b1538174ed")
        current_down = self._run_alembic("current").stdout
        self.assertIn("62b1538174ed", current_down)

        with self.engine.connect() as conn:
            tables_after_down = {
                row[0]
                for row in conn.execute(
                    text("SELECT name FROM sqlite_master WHERE type='table'")
                ).fetchall()
            }
            for removed in (
                "collections",
                "collection_documents",
                "research_reports",
                "report_documents",
                "report_citations",
            ):
                self.assertNotIn(removed, tables_after_down)
            # Existing core tables stay intact.
            for preserved in ("users", "documents", "conversations", "citations", "vec_chunks"):
                self.assertIn(preserved, tables_after_down)

        # Upgrade back to head and verify integrity + foreign keys.
        self._run_alembic("upgrade", "head")
        with self.engine.connect() as conn:
            tables_after_up = {
                row[0]
                for row in conn.execute(
                    text("SELECT name FROM sqlite_master WHERE type='table'")
                ).fetchall()
            }
            for expected in (
                "collections",
                "collection_documents",
                "research_reports",
                "report_documents",
                "report_citations",
            ):
                self.assertIn(expected, tables_after_up)

            self.assertEqual(conn.execute(text("PRAGMA integrity_check")).fetchall(), [("ok",)])
            self.assertEqual(conn.execute(text("PRAGMA foreign_key_check")).fetchall(), [])

    def test_collection_membership_uniqueness_and_safe_cascade_deletes(self) -> None:
        with self.SessionLocal() as db:
            user, doc1, doc2, _c1, _c2 = self._seed_user_with_docs(db)

            col = Collection(user_id=user.id, name="ML Papers", description="Core reading")
            db.add(col)
            db.flush()

            db.add(CollectionDocument(collection_id=col.id, document_id=doc1.id))
            db.commit()

            # Duplicate (collection_id, document_id) membership must fail at DB level.
            db.add(CollectionDocument(collection_id=col.id, document_id=doc1.id))
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

            # Add doc2, then delete doc1 -> doc1 membership disappears while collection & doc2 remain.
            db.add(CollectionDocument(collection_id=col.id, document_id=doc2.id))
            db.commit()

            db.delete(doc1)
            db.commit()

            remaining_links = db.scalars(
                select(CollectionDocument).where(CollectionDocument.collection_id == col.id)
            ).all()
            self.assertEqual([link.document_id for link in remaining_links], [doc2.id])

            # Delete collection -> removes membership link while keeping doc2 intact.
            db.delete(col)
            db.commit()

            self.assertIsNotNone(db.scalar(select(Document).where(Document.id == doc2.id)))
            self.assertEqual(
                db.scalars(select(CollectionDocument)).all(),
                [],
            )

    def test_report_constraints_and_source_deleted_scrubbing(self) -> None:
        with self.SessionLocal() as db:
            user, doc1, doc2, chunk1, chunk2 = self._seed_user_with_docs(
                db, email="reports-m1@example.com"
            )

            # Invalid report status must violate CheckConstraint.
            invalid_report = ResearchReport(
                user_id=user.id,
                title="Invalid Status Report",
                research_question="Check constraint",
                status="UNKNOWN_STATUS",
            )
            db.add(invalid_report)
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

            report = ResearchReport(
                user_id=user.id,
                title="AI Literature Review",
                research_question="Compare findings across papers",
                status="COMPLETED",
                content={"executive_summary": "Summary", "sections": []},
            )
            db.add(report)
            db.flush()

            rd1 = ReportDocument(
                report_id=report.id,
                document_id=doc1.id,
                document_name=doc1.original_name,
            )
            rd2 = ReportDocument(
                report_id=report.id,
                document_id=doc2.id,
                document_name=doc2.original_name,
            )
            db.add_all([rd1, rd2])
            db.commit()

            # Duplicate non-null (report_id, document_id) must fail unique partial index.
            db.add(
                ReportDocument(
                    report_id=report.id,
                    document_id=doc1.id,
                    document_name=doc1.original_name,
                )
            )
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

            rc1 = ReportCitation(
                report_id=report.id,
                section_id="sec-1",
                chunk_id=chunk1.id,
                document_id=doc1.id,
                document_name=doc1.original_name,
                page_number=1,
                quoted_text="Evidence snippet from paper one.",
                verification_status="VERIFIED",
            )
            rc2 = ReportCitation(
                report_id=report.id,
                section_id="sec-1",
                chunk_id=chunk2.id,
                document_id=doc2.id,
                document_name=doc2.original_name,
                page_number=1,
                quoted_text="Evidence snippet from paper two.",
                verification_status="VERIFIED",
            )
            db.add_all([rc1, rc2])
            db.commit()

            # Delete doc1 cleanly: scrub citations first, then delete Document row.
            scrubbed_count = DocumentRepository.mark_citations_source_deleted(db, doc1.id)
            self.assertEqual(scrubbed_count, 1)
            db.commit()
            DocumentRepository.delete_document(db, doc1)

            db.expire_all()
            refreshed_rc1 = db.scalar(select(ReportCitation).where(ReportCitation.id == rc1.id))
            refreshed_rc2 = db.scalar(select(ReportCitation).where(ReportCitation.id == rc2.id))
            refreshed_rd1 = db.scalar(select(ReportDocument).where(ReportDocument.id == rd1.id))

            self.assertEqual(refreshed_rc1.verification_status, "SOURCE_DELETED")
            self.assertIsNone(refreshed_rc1.quoted_text)
            self.assertIsNone(refreshed_rc1.document_id)
            self.assertIsNone(refreshed_rc1.chunk_id)
            self.assertEqual(refreshed_rc1.document_name, "paper-one.pdf")
            self.assertEqual(refreshed_rc1.page_number, 1)

            self.assertEqual(refreshed_rc2.verification_status, "VERIFIED")
            self.assertEqual(refreshed_rc2.document_id, doc2.id)

            self.assertIsNone(refreshed_rd1.document_id)
            self.assertEqual(refreshed_rd1.document_name, "paper-one.pdf")

            # Deleting doc2 also leaves multiple NULL document_id report_documents cleanly (partial unique index).
            DocumentRepository.mark_citations_source_deleted(db, doc2.id)
            db.commit()
            DocumentRepository.delete_document(db, doc2)

            null_docs = db.scalars(
                select(ReportDocument).where(ReportDocument.report_id == report.id)
            ).all()
            self.assertEqual(len(null_docs), 2)
            self.assertTrue(all(item.document_id is None for item in null_docs))

            with self.engine.connect() as conn:
                self.assertEqual(conn.execute(text("PRAGMA integrity_check")).fetchall(), [("ok",)])
                self.assertEqual(conn.execute(text("PRAGMA foreign_key_check")).fetchall(), [])
