"""Automated tests for Phase 5 database models, vec_chunks, and Alembic migrations."""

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
    Citation,
    Conversation,
    ConversationDocument,
    Document,
    DocumentChunk,
    DocumentPage,
    Message,
    User,
)

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Phase5DatabaseAndMigrationTests(unittest.TestCase):
    """Tests Alembic reversibility, Phase 5 relational constraints, and vec_chunks."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test_phase5_db.db"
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

    def test_alembic_upgrade_downgrade_upgrade_reversibility(self) -> None:
        current_up = self._run_alembic("current").stdout
        self.assertIn("(head)", current_up)
        self._run_alembic("downgrade", "62b1538174ed")
        self.assertIn("62b1538174ed", self._run_alembic("current").stdout)

        # Downgrade to Phase 4 head and confirm Phase 5 tables + vec_chunks are removed
        self._run_alembic("downgrade", "4c1000e8a083")
        current_down = self._run_alembic("current").stdout
        self.assertIn("4c1000e8a083", current_down)

        with self.engine.connect() as conn:
            tables = {
                row[0]
                for row in conn.execute(
                    text("SELECT name FROM sqlite_master WHERE type='table'")
                ).fetchall()
            }
            self.assertNotIn("conversations", tables)
            self.assertNotIn("conversation_documents", tables)
            self.assertNotIn("messages", tables)
            self.assertNotIn("citations", tables)
            self.assertNotIn("vec_chunks", tables)

        # Upgrade back to head and verify integrity + foreign keys
        self._run_alembic("upgrade", "head")
        with self.engine.connect() as conn:
            tables = {
                row[0]
                for row in conn.execute(
                    text("SELECT name FROM sqlite_master WHERE type='table'")
                ).fetchall()
            }
            for expected in (
                "conversations",
                "conversation_documents",
                "messages",
                "citations",
                "vec_chunks",
            ):
                self.assertIn(expected, tables)

            self.assertEqual(
                conn.execute(text("PRAGMA integrity_check")).fetchall(),
                [("ok",)],
            )
            self.assertEqual(
                conn.execute(text("PRAGMA foreign_key_check")).fetchall(),
                [],
            )

    def test_conversation_message_citation_constraints_and_source_deleted_preservation(self) -> None:
        with self.SessionLocal() as db:
            user = User(
                full_name="Phase5 User",
                email="phase5@example.com",
                password_hash=hash_password("StrongPass123!"),
            )
            doc = Document(
                user=user,
                original_name="spec.pdf",
                stored_name="spec-uuid.pdf",
                storage_path="u/spec-uuid.pdf",
                mime_type="application/pdf",
                file_size=1024,
                page_count=1,
                processing_status="COMPLETED",
            )
            page = DocumentPage(
                document=doc,
                page_number=1,
                extracted_text="SQLite is the permanent relational database.",
                extraction_method="TEXT",
                extraction_status="COMPLETED",
            )
            chunk = DocumentChunk(
                document=doc,
                page=page,
                chunk_index=0,
                chunk_text="SQLite is the permanent relational database.",
                token_count=7,
                chunk_metadata={"page_number": 1},
            )
            conv = Conversation(user=user, title="Architecture Q&A")
            conv_doc = ConversationDocument(conversation=conv, document=doc)
            user_msg = Message(
                conversation=conv,
                role="USER",
                content="Which database does DocuMind use?",
            )
            assistant_msg = Message(
                conversation=conv,
                role="ASSISTANT",
                content="DocuMind uses SQLite as its permanent database.",
                insufficient_evidence=False,
                model_name="qwen2.5:3b",
                token_usage={"prompt_tokens": 25, "completion_tokens": 10},
            )
            citation = Citation(
                message=assistant_msg,
                chunk=chunk,
                document=doc,
                document_name=doc.original_name,
                page_number=1,
                quoted_text="SQLite is the permanent relational database.",
                verification_status="VERIFIED",
            )
            db.add_all([user, doc, page, chunk, conv, conv_doc, user_msg, assistant_msg, citation])
            db.commit()

            conv_id = conv.id
            doc_id = doc.id
            citation_id = citation.id

            # Duplicate ConversationDocument PK should be rejected at database level
            with self.SessionLocal() as dup_db:
                with self.assertRaises(IntegrityError):
                    dup_db.add(ConversationDocument(conversation_id=conv_id, document_id=doc_id))
                    dup_db.commit()
                dup_db.rollback()

            # Invalid Message role should fail CheckConstraint
            with self.assertRaises(IntegrityError):
                db.add(Message(conversation_id=conv_id, role="INVALID_ROLE", content="bad"))
                db.commit()
            db.rollback()

            # Invalid Citation verification_status should fail CheckConstraint
            with self.assertRaises(IntegrityError):
                db.add(
                    Citation(
                        message_id=assistant_msg.id,
                        document_name="spec.pdf",
                        page_number=1,
                        verification_status="NOT_A_STATUS",
                    )
                )
                db.commit()
            db.rollback()

            # Simulate documented source deletion: mark SOURCE_DELETED & scrub quoted_text, then delete doc
            cit_row = db.get(Citation, citation_id)
            cit_row.verification_status = "SOURCE_DELETED"
            cit_row.quoted_text = None
            db.delete(db.get(Document, doc_id))
            db.commit()

        # Verify in a fresh session (bypassing expire_on_commit=False identity cache)
        # Citation persists with NULL chunk_id & document_id while preserving document_name + page_number
        with self.SessionLocal() as verify_db:
            preserved = verify_db.execute(
                select(Citation).where(Citation.id == citation_id)
            ).scalar_one()
            self.assertIsNone(preserved.document_id)
            self.assertIsNone(preserved.chunk_id)
            self.assertEqual(preserved.document_name, "spec.pdf")
            self.assertEqual(preserved.page_number, 1)
            self.assertIsNone(preserved.quoted_text)
            self.assertEqual(preserved.verification_status, "SOURCE_DELETED")
            self.assertEqual(
                verify_db.execute(select(ConversationDocument)).scalars().all(),
                [],
            )

    def test_vec_chunks_insert_filter_isolation_and_trigger_sync(self) -> None:
        with self.SessionLocal() as db:
            u1 = User(
                full_name="User One",
                email="u1@example.com",
                password_hash=hash_password("StrongPass123!"),
            )
            u2 = User(
                full_name="User Two",
                email="u2@example.com",
                password_hash=hash_password("StrongPass123!"),
            )
            d1 = Document(
                user=u1,
                original_name="u1-doc1.pdf",
                stored_name="u1-doc1.pdf",
                storage_path="u1/u1-doc1.pdf",
                mime_type="application/pdf",
                file_size=512,
                page_count=1,
                processing_status="COMPLETED",
            )
            d2 = Document(
                user=u1,
                original_name="u1-doc2.pdf",
                stored_name="u1-doc2.pdf",
                storage_path="u1/u1-doc2.pdf",
                mime_type="application/pdf",
                file_size=512,
                page_count=1,
                processing_status="COMPLETED",
            )
            d3 = Document(
                user=u2,
                original_name="u2-doc.pdf",
                stored_name="u2-doc.pdf",
                storage_path="u2/u2-doc.pdf",
                mime_type="application/pdf",
                file_size=512,
                page_count=1,
                processing_status="COMPLETED",
            )
            p1 = DocumentPage(document=d1, page_number=1, extracted_text="A", extraction_status="COMPLETED")
            p2 = DocumentPage(document=d2, page_number=1, extracted_text="B", extraction_status="COMPLETED")
            p3 = DocumentPage(document=d3, page_number=1, extracted_text="C", extraction_status="COMPLETED")
            c1 = DocumentChunk(document=d1, page=p1, chunk_index=0, chunk_text="A", token_count=1)
            c2 = DocumentChunk(document=d2, page=p2, chunk_index=0, chunk_text="B", token_count=1)
            c3 = DocumentChunk(document=d3, page=p3, chunk_index=0, chunk_text="C", token_count=1)
            db.add_all([u1, u2, d1, d2, d3, p1, p2, p3, c1, c2, c3])
            db.commit()

            v1 = [1.0] + [0.0] * 383
            v2 = [0.0, 1.0] + [0.0] * 382
            db.execute(
                text(
                    "INSERT INTO vec_chunks(chunk_id, document_id, user_id, embedding) "
                    "VALUES (:cid, :did, :uid, :emb)"
                ),
                [
                    {"cid": c1.id, "did": d1.id, "uid": u1.id, "emb": sqlite_vec.serialize_float32(v1)},
                    {"cid": c2.id, "did": d2.id, "uid": u1.id, "emb": sqlite_vec.serialize_float32(v2)},
                    {"cid": c3.id, "did": d3.id, "uid": u2.id, "emb": sqlite_vec.serialize_float32(v1)},
                ],
            )
            db.commit()

            # Strict user isolation: querying as u1 never returns u2's identical vector c3
            u1_rows = db.execute(
                text(
                    "SELECT chunk_id, document_id, distance FROM vec_chunks "
                    "WHERE embedding MATCH :q AND user_id = :uid AND k = 5"
                ),
                {"q": sqlite_vec.serialize_float32(v1), "uid": u1.id},
            ).fetchall()
            self.assertEqual([r[0] for r in u1_rows], [c1.id, c2.id])

            # Document scoping: filtering to d2 excludes d1 and d3
            d2_rows = db.execute(
                text(
                    "SELECT chunk_id, document_id, distance FROM vec_chunks "
                    "WHERE embedding MATCH :q AND user_id = :uid AND document_id = :did AND k = 5"
                ),
                {"q": sqlite_vec.serialize_float32(v1), "uid": u1.id, "did": d2.id},
            ).fetchall()
            self.assertEqual([r[0] for r in d2_rows], [c2.id])

            # Deleting d1 automatically removes c1's vector via SQLite trigger
            db.delete(d1)
            db.commit()
            remaining_after_doc_del = {
                r[0] for r in db.execute(text("SELECT chunk_id FROM vec_chunks")).fetchall()
            }
            self.assertEqual(remaining_after_doc_del, {c2.id, c3.id})

            # Deleting chunk c2 directly removes c2's vector via SQLite trigger
            db.delete(c2)
            db.commit()
            remaining_after_chunk_del = {
                r[0] for r in db.execute(text("SELECT chunk_id FROM vec_chunks")).fetchall()
            }
            self.assertEqual(remaining_after_chunk_del, {c3.id})

            # Deleting user u2 automatically removes c3's vector via SQLite trigger
            db.delete(u2)
            db.commit()
            self.assertEqual(db.execute(text("SELECT chunk_id FROM vec_chunks")).fetchall(), [])

            self.assertEqual(db.execute(text("PRAGMA integrity_check")).fetchall(), [("ok",)])
            self.assertEqual(db.execute(text("PRAGMA foreign_key_check")).fetchall(), [])
