"""Automated tests for Phase 5.4 ConversationRepository."""

from pathlib import Path
import tempfile
import unittest
import uuid

import sqlite_vec
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from app.core.exceptions import AppException
from app.db.base import Base
from app.models import (
    Citation,
    Conversation,
    ConversationDocument,
    Document,
    DocumentChunk,
    DocumentPage,
    Message,
)
from app.repositories.conversation_repository import ConversationRepository
from app.schemas.auth import RegisterRequest
from app.services.auth_service import AuthService
from app.services.citation_verifier import VerifiedCitation
from app.services.document_service import DocumentService
from app.services.vector_store import ensure_vec_chunks_schema


class Phase5ConversationRepositoryTests(unittest.TestCase):
    """Covers ConversationRepository CRUD, ownership, document links, messages, and citations."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test_conv_repo.db"
        self.db_url = f"sqlite:///{self.db_path.as_posix()}"

        self.engine = create_engine(
            self.db_url,
            connect_args={"check_same_thread": False},
            future=True,
        )

        @event.listens_for(self.engine, "connect")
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

        Base.metadata.create_all(bind=self.engine)
        with self.engine.begin() as conn:
            ensure_vec_chunks_schema(conn)

        self.SessionLocal = sessionmaker(
            bind=self.engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )

        with self.SessionLocal() as db:
            self.alice = AuthService.register_user(
                db,
                RegisterRequest(
                    full_name="Alice Repo",
                    email=f"alice.{uuid.uuid4().hex[:8]}@example.com",
                    password="StrongPassword123",
                ),
            )
            self.bob = AuthService.register_user(
                db,
                RegisterRequest(
                    full_name="Bob Repo",
                    email=f"bob.{uuid.uuid4().hex[:8]}@example.com",
                    password="StrongPassword123",
                ),
            )

    def tearDown(self) -> None:
        self.engine.dispose()
        self.tmp_dir.cleanup()

    def _seed_doc(self, *, user_id: str, name: str, status_value: str = "COMPLETED") -> tuple[Document, DocumentChunk]:
        with self.SessionLocal() as db:
            doc = Document(
                user_id=user_id,
                original_name=name,
                stored_name=f"{uuid.uuid4().hex}.pdf",
                storage_path=f"{user_id}/{uuid.uuid4().hex}.pdf",
                mime_type="application/pdf",
                file_size=512,
                page_count=2,
                processing_status=status_value,
            )
            db.add(doc)
            db.flush()
            page = DocumentPage(
                document_id=doc.id,
                page_number=2,
                extracted_text="SQLite evidence passage on page two.",
                extraction_method="TEXT",
                extraction_status="COMPLETED",
            )
            db.add(page)
            db.flush()
            chunk = DocumentChunk(
                document_id=doc.id,
                page_id=page.id,
                chunk_index=0,
                chunk_text="SQLite evidence passage on page two.",
                token_count=6,
                chunk_metadata={"page_number": 2},
            )
            db.add(chunk)
            db.commit()
            return doc, chunk

    def test_conversation_crud_listing_pagination_and_ownership(self) -> None:
        alice_doc, _ = self._seed_doc(user_id=self.alice.id, name="alice.pdf")
        bob_doc, _ = self._seed_doc(user_id=self.bob.id, name="bob.pdf")

        with self.SessionLocal() as db:
            # Cross-user document attachment rejected at creation
            with self.assertRaises(AppException) as forbidden_doc:
                ConversationRepository.create(
                    db,
                    user_id=self.alice.id,
                    title="Attempt Cross-User",
                    document_ids=[bob_doc.id],
                )
            self.assertEqual(forbidden_doc.exception.status_code, 403)

            c1 = ConversationRepository.create(
                db,
                user_id=self.alice.id,
                title="First Chat",
                document_ids=[alice_doc.id],
            )
            c2 = ConversationRepository.create(db, user_id=self.alice.id, title="Second Chat")
            c3 = ConversationRepository.create(db, user_id=self.alice.id, title="Third Chat")
            bob_conv = ConversationRepository.create(db, user_id=self.bob.id, title="Bob Chat")

            # Listing isolated per user + paginated
            page1, total = ConversationRepository.list_for_user(
                db,
                user_id=self.alice.id,
                page=1,
                page_size=2,
            )
            page2, total2 = ConversationRepository.list_for_user(
                db,
                user_id=self.alice.id,
                page=2,
                page_size=2,
            )
            self.assertEqual(total, 3)
            self.assertEqual(total2, 3)
            self.assertEqual(len(page1), 2)
            self.assertEqual(len(page2), 1)
            all_alice_ids = {c.id for c in page1 + page2}
            self.assertEqual(all_alice_ids, {c1.id, c2.id, c3.id})
            self.assertNotIn(bob_conv.id, all_alice_ids)

            # Cross-user get/update/delete rejected with 403 FORBIDDEN
            with self.assertRaises(AppException) as ctx_get:
                ConversationRepository.get_owned(
                    db,
                    conversation_id=bob_conv.id,
                    user_id=self.alice.id,
                )
            self.assertEqual(ctx_get.exception.status_code, 403)

            # Update title & delete safely
            updated = ConversationRepository.update_title(
                db,
                conversation_id=c1.id,
                user_id=self.alice.id,
                title="Renamed Chat",
            )
            self.assertEqual(updated.title, "Renamed Chat")

            ConversationRepository.delete(db, conversation_id=c2.id, user_id=self.alice.id)
            self.assertIsNone(ConversationRepository.get_by_id(db, c2.id))

    def test_document_attach_detach_and_deduplication(self) -> None:
        doc1, _ = self._seed_doc(user_id=self.alice.id, name="doc1.pdf")
        doc2, _ = self._seed_doc(user_id=self.alice.id, name="doc2.pdf")
        bob_doc, _ = self._seed_doc(user_id=self.bob.id, name="bob.pdf")

        with self.SessionLocal() as db:
            conv = ConversationRepository.create(
                db,
                user_id=self.alice.id,
                title="Docs Scope",
                document_ids=[doc1.id],
            )
            # Re-attaching doc1 alongside doc2 stays idempotent
            attached = ConversationRepository.attach_documents(
                db,
                conversation_id=conv.id,
                user_id=self.alice.id,
                document_ids=[doc1.id, doc2.id],
            )
            self.assertEqual([d.id for d in attached], [doc1.id, doc2.id])

            # Cross-user attach rejected
            with self.assertRaises(AppException) as cross_ctx:
                ConversationRepository.attach_documents(
                    db,
                    conversation_id=conv.id,
                    user_id=self.alice.id,
                    document_ids=[bob_doc.id],
                )
            self.assertEqual(cross_ctx.exception.status_code, 403)

            # Detach doc1
            removed = ConversationRepository.detach_documents(
                db,
                conversation_id=conv.id,
                user_id=self.alice.id,
                document_ids=[doc1.id],
            )
            self.assertEqual(removed, 1)
            remaining = ConversationRepository.list_attached_documents(
                db,
                conversation_id=conv.id,
                user_id=self.alice.id,
            )
            self.assertEqual([d.id for d in remaining], [doc2.id])
            self.assertEqual(
                db.scalars(select(ConversationDocument).where(ConversationDocument.conversation_id == conv.id)).all().__len__(),
                1,
            )

    def test_messages_citations_pagination_and_deleted_source_snapshots(self) -> None:
        doc, chunk = self._seed_doc(user_id=self.alice.id, name="source_report.pdf")

        with self.SessionLocal() as db:
            conv = ConversationRepository.create(
                db,
                user_id=self.alice.id,
                title="Citations Test",
                document_ids=[doc.id],
            )
            u1 = ConversationRepository.add_user_message(
                db,
                conversation_id=conv.id,
                user_id=self.alice.id,
                content="Question 1",
            )
            a1 = ConversationRepository.add_assistant_message_with_citations(
                db,
                conversation_id=conv.id,
                user_id=self.alice.id,
                content="Answer 1",
                insufficient_evidence=False,
                model_name="mock-llm",
                token_usage={"prompt_tokens": 12, "completion_tokens": 6, "total_tokens": 18},
                verified_citations=[
                    VerifiedCitation(
                        chunk_id=chunk.id,
                        document_id=doc.id,
                        document_name="source_report.pdf",
                        page_number=2,
                        quoted_text="SQLite evidence passage on page two.",
                        verification_status="VERIFIED",
                        reason="EXACT_MATCH",
                    )
                ],
            )
            u2 = ConversationRepository.add_user_message(
                db,
                conversation_id=conv.id,
                user_id=self.alice.id,
                content="Question 2",
            )

            # Paginate messages
            p1, total = ConversationRepository.list_messages(
                db,
                conversation_id=conv.id,
                user_id=self.alice.id,
                page=1,
                page_size=2,
            )
            p2, _ = ConversationRepository.list_messages(
                db,
                conversation_id=conv.id,
                user_id=self.alice.id,
                page=2,
                page_size=2,
            )
            self.assertEqual(total, 3)
            self.assertEqual([m.id for m in p1], [u1.id, a1.id])
            self.assertEqual([m.id for m in p2], [u2.id])

            # Retrieve citations & cross-user rejection
            cits = ConversationRepository.list_citations_for_message(
                db,
                message_id=a1.id,
                user_id=self.alice.id,
            )
            self.assertEqual(len(cits), 1)
            self.assertEqual(cits[0].verification_status, "VERIFIED")
            self.assertEqual(cits[0].document_name, "source_report.pdf")
            self.assertEqual(cits[0].page_number, 2)

            with self.assertRaises(AppException) as bob_cit:
                ConversationRepository.get_citation_snapshot_owned(
                    db,
                    citation_id=cits[0].citation_id,
                    user_id=self.bob.id,
                )
            self.assertEqual(bob_cit.exception.status_code, 403)

            # Delete source document -> safe SOURCE_DELETED citation snapshot preserved
            DocumentService.delete_document(db, document_id=doc.id, current_user=self.alice)

        with self.SessionLocal() as verify_db:
            snap = ConversationRepository.get_citation_snapshot_owned(
                verify_db,
                citation_id=cits[0].citation_id,
                user_id=self.alice.id,
            )
            self.assertEqual(snap.verification_status, "SOURCE_DELETED")
            self.assertFalse(snap.source_available)
            self.assertIsNone(snap.document_id)
            self.assertIsNone(snap.chunk_id)
            self.assertIsNone(snap.quoted_text)
            self.assertEqual(snap.document_name, "source_report.pdf")
            self.assertEqual(snap.page_number, 2)

            # Deleting conversation cascades messages & citations cleanly
            ConversationRepository.delete(
                verify_db,
                conversation_id=conv.id,
                user_id=self.alice.id,
            )
            self.assertEqual(verify_db.scalars(select(Message)).all(), [])
            self.assertEqual(verify_db.scalars(select(Citation)).all(), [])
