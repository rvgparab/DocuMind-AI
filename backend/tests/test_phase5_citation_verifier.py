"""Automated tests for Phase 5 Substep 5.3 CitationVerifier."""

from pathlib import Path
import tempfile
import unittest
import uuid

import sqlite_vec
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.exceptions import AppException
from app.db.base import Base
from app.models import (
    Citation,
    Conversation,
    Document,
    DocumentChunk,
    DocumentPage,
    Message,
)
from app.schemas.auth import RegisterRequest
from app.services.auth_service import AuthService
from app.services.citation_verifier import (
    CitationCandidate,
    CitationSnapshot,
    CitationVerifier,
    VerifiedCitation,
)
from app.services.document_service import DocumentService
from app.services.retrieval_service import RetrievedChunk
from app.services.vector_store import ensure_vec_chunks_schema


class Phase5CitationVerifierTests(unittest.TestCase):
    """Covers deterministic citation verification, ownership, canonical metadata, and SOURCE_DELETED."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test_citation_verifier.db"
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
        self.verifier = CitationVerifier()

        with self.SessionLocal() as db:
            self.alice = AuthService.register_user(
                db,
                RegisterRequest(
                    full_name="Alice Verifier",
                    email=f"alice.{uuid.uuid4().hex[:8]}@example.com",
                    password="StrongPassword123",
                ),
            )
            self.bob = AuthService.register_user(
                db,
                RegisterRequest(
                    full_name="Bob Verifier",
                    email=f"bob.{uuid.uuid4().hex[:8]}@example.com",
                    password="StrongPassword123",
                ),
            )

    def tearDown(self) -> None:
        self.engine.dispose()
        self.tmp_dir.cleanup()

    def _seed_chunk(
        self,
        *,
        user_id: str,
        doc_name: str,
        page_number: int,
        page_count: int,
        chunk_text: str,
        status_value: str = "COMPLETED",
    ) -> tuple[Document, DocumentPage, DocumentChunk, RetrievedChunk]:
        with self.SessionLocal() as db:
            doc = Document(
                user_id=user_id,
                original_name=doc_name,
                stored_name=f"{uuid.uuid4().hex}.pdf",
                storage_path=f"{user_id}/{uuid.uuid4().hex}.pdf",
                mime_type="application/pdf",
                file_size=512,
                page_count=page_count,
                processing_status=status_value,
            )
            db.add(doc)
            db.flush()

            page = DocumentPage(
                document_id=doc.id,
                page_number=page_number,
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
                chunk_metadata={"page_number": page_number},
            )
            db.add(chunk)
            db.commit()

            retrieved = RetrievedChunk(
                chunk_id=chunk.id,
                document_id=doc.id,
                document_name=doc.original_name,
                page_id=page.id,
                page_number=page.page_number,
                chunk_index=0,
                chunk_text=chunk.chunk_text,
                similarity=0.9,
            )
            return doc, page, chunk, retrieved

    def test_valid_exact_and_whitespace_normalized_quotations_are_verified(self) -> None:
        source_text = (
            "DocuMind AI uses SQLite in WAL mode\n"
            "with foreign_keys enabled on every connection."
        )
        doc, _page, chunk, retrieved = self._seed_chunk(
            user_id=self.alice.id,
            doc_name="architecture.pdf",
            page_number=3,
            page_count=5,
            chunk_text=source_text,
        )

        with self.SessionLocal() as db:
            # Exact substring match
            exact_res = self.verifier.verify_candidates(
                db,
                user_id=self.alice.id,
                retrieved_chunks=[retrieved],
                candidates=[
                    CitationCandidate(
                        chunk_id=chunk.id,
                        quoted_text="SQLite in WAL mode",
                    )
                ],
            )
            self.assertEqual(len(exact_res), 1)
            self.assertIsInstance(exact_res[0], VerifiedCitation)
            self.assertEqual(exact_res[0].verification_status, "VERIFIED")
            self.assertEqual(exact_res[0].reason, "EXACT_MATCH")
            self.assertEqual(exact_res[0].document_id, doc.id)
            self.assertEqual(exact_res[0].document_name, "architecture.pdf")
            self.assertEqual(exact_res[0].page_number, 3)
            self.assertEqual(exact_res[0].quoted_text, "SQLite in WAL mode")

            # Whitespace-normalized substring match (spaces instead of newline/tabs)
            norm_res = self.verifier.verify_candidates(
                db,
                user_id=self.alice.id,
                retrieved_chunks=[retrieved],
                candidates=[
                    CitationCandidate(
                        chunk_id=chunk.id,
                        quoted_text="WAL   mode   with   foreign_keys enabled",
                    )
                ],
            )
            self.assertEqual(len(norm_res), 1)
            self.assertEqual(norm_res[0].verification_status, "VERIFIED")
            self.assertEqual(norm_res[0].reason, "WHITESPACE_NORMALIZED_MATCH")
            self.assertEqual(norm_res[0].quoted_text, "WAL mode with foreign_keys enabled")

    def test_approximate_and_unsupported_quotations(self) -> None:
        source_text = (
            "DocuMind AI stores relational records in SQLite using WAL mode and busy timeout."
        )
        _doc, _page, chunk, retrieved = self._seed_chunk(
            user_id=self.alice.id,
            doc_name="db_spec.pdf",
            page_number=2,
            page_count=4,
            chunk_text=source_text,
        )

        with self.SessionLocal() as db:
            # Approximate quotation / high token overlap -> REVIEW_REQUIRED
            approx_res = self.verifier.verify_candidates(
                db,
                user_id=self.alice.id,
                retrieved_chunks=[retrieved],
                candidates=[
                    CitationCandidate(
                        chunk_id=chunk.id,
                        quoted_text="DocuMind AI stores relational records in SQLite with WAL mode",
                    )
                ],
            )
            self.assertEqual(len(approx_res), 1)
            self.assertEqual(approx_res[0].verification_status, "REVIEW_REQUIRED")
            self.assertEqual(approx_res[0].reason, "APPROXIMATE_MATCH")
            self.assertEqual(approx_res[0].document_name, "db_spec.pdf")
            self.assertEqual(approx_res[0].page_number, 2)

            # Unsupported fabricated quote on an otherwise valid chunk -> FAILED
            unsupported_res = self.verifier.verify_candidates(
                db,
                user_id=self.alice.id,
                retrieved_chunks=[retrieved],
                candidates=[
                    CitationCandidate(
                        chunk_id=chunk.id,
                        quoted_text="PostgreSQL clusters and Redis caches are mandatory in AWS.",
                    )
                ],
            )
            self.assertEqual(len(unsupported_res), 1)
            self.assertEqual(unsupported_res[0].verification_status, "FAILED")
            self.assertEqual(unsupported_res[0].reason, "UNSUPPORTED_QUOTE")
            self.assertIsNone(unsupported_res[0].quoted_text)

    def test_fabricated_unretrieved_cross_user_and_non_completed_sources_fail_safely(self) -> None:
        # Unretrieved chunk belonging to Alice in SQLite (must NOT bypass retrieval context)
        _a_doc, _a_page, unretrieved_alice_chunk, _ = self._seed_chunk(
            user_id=self.alice.id,
            doc_name="unretrieved_alice.pdf",
            page_number=1,
            page_count=1,
            chunk_text="Unretrieved secret text.",
        )
        # Bob's chunk injected into retrieved_chunks (must be rejected for Alice without leaking name)
        _b_doc, _b_page, bob_chunk, bob_retrieved = self._seed_chunk(
            user_id=self.bob.id,
            doc_name="bob_confidential.pdf",
            page_number=7,
            page_count=10,
            chunk_text="Bob private strategy details.",
        )
        # Non-completed document belonging to Alice
        _p_doc, _p_page, proc_chunk, proc_retrieved = self._seed_chunk(
            user_id=self.alice.id,
            doc_name="still_processing.pdf",
            page_number=1,
            page_count=2,
            chunk_text="Partial processing text.",
            status_value="PROCESSING",
        )

        with self.SessionLocal() as db:
            results = self.verifier.verify_candidates(
                db,
                user_id=self.alice.id,
                retrieved_chunks=[bob_retrieved, proc_retrieved],
                candidates=[
                    # 1. Completely fabricated UUID
                    CitationCandidate(chunk_id=str(uuid.uuid4()), quoted_text="Made up text"),
                    # 2. Existing chunk in DB absent from retrieved_chunks
                    CitationCandidate(chunk_id=unretrieved_alice_chunk.id, quoted_text="Unretrieved secret text."),
                    # 3. Cross-user attempt (Bob's chunk)
                    CitationCandidate(chunk_id=bob_chunk.id, quoted_text="Bob private strategy details."),
                    # 4. Non-completed document chunk
                    CitationCandidate(chunk_id=proc_chunk.id, quoted_text="Partial processing text."),
                ],
            )

        self.assertEqual(len(results), 4)
        for res in results:
            self.assertEqual(res.verification_status, "FAILED")
            self.assertIsNone(res.chunk_id)
            self.assertIsNone(res.document_id)
            self.assertIsNone(res.quoted_text)
            self.assertEqual(res.page_number, 0)
            self.assertNotIn("bob_confidential.pdf", res.document_name)
            self.assertNotIn("unretrieved_alice.pdf", res.document_name)

        self.assertEqual(results[0].reason, "FABRICATED_CHUNK_ID")
        self.assertEqual(results[1].reason, "FABRICATED_CHUNK_ID")
        self.assertEqual(results[2].reason, "UNAUTHORIZED_OR_UNAVAILABLE_SOURCE")
        self.assertEqual(results[3].reason, "UNAUTHORIZED_OR_UNAVAILABLE_SOURCE")

    def test_canonical_sqlite_document_name_and_page_number_resolution_and_mismatch(self) -> None:
        doc, page, chunk, _ = self._seed_chunk(
            user_id=self.alice.id,
            doc_name="canonical_report.pdf",
            page_number=5,
            page_count=8,
            chunk_text="Canonical SQLite verified passage.",
        )

        # Even if retrieved_chunk carries a stale/wrong document_name, canonical SQLite original_name wins
        stale_name_retrieved = RetrievedChunk(
            chunk_id=chunk.id,
            document_id=doc.id,
            document_name="WRONG_STALE_NAME.pdf",
            page_id=page.id,
            page_number=5,
            chunk_index=0,
            chunk_text="Canonical SQLite verified passage.",
            similarity=0.88,
        )
        # If page_number in retrieved_chunk disagrees with canonical SQLite page_number -> FAILED
        tampered_page_retrieved = RetrievedChunk(
            chunk_id=chunk.id,
            document_id=doc.id,
            document_name="canonical_report.pdf",
            page_id=page.id,
            page_number=99,
            chunk_index=0,
            chunk_text="Canonical SQLite verified passage.",
            similarity=0.88,
        )

        with self.SessionLocal() as db:
            ok_res = self.verifier.verify_candidates(
                db,
                user_id=self.alice.id,
                retrieved_chunks=[stale_name_retrieved],
                candidates=[
                    CitationCandidate(
                        chunk_id=chunk.id,
                        quoted_text="Canonical SQLite verified passage.",
                        document_name="LLM_HALLUCINATED.pdf",
                        page_number=999,
                    )
                ],
            )
            self.assertEqual(ok_res[0].verification_status, "VERIFIED")
            self.assertEqual(ok_res[0].document_name, "canonical_report.pdf")
            self.assertEqual(ok_res[0].page_number, 5)

            mismatch_res = self.verifier.verify_candidates(
                db,
                user_id=self.alice.id,
                retrieved_chunks=[tampered_page_retrieved],
                candidates=[
                    CitationCandidate(chunk_id=chunk.id, quoted_text="Canonical SQLite verified passage.")
                ],
            )
            self.assertEqual(mismatch_res[0].verification_status, "FAILED")
            self.assertEqual(mismatch_res[0].reason, "METADATA_MISMATCH")

    def test_deleted_source_handling_and_safe_citation_snapshots(self) -> None:
        doc, _page, chunk, _retrieved = self._seed_chunk(
            user_id=self.alice.id,
            doc_name="deleted_contract.pdf",
            page_number=4,
            page_count=6,
            chunk_text="Sensitive clause on page four.",
        )

        with self.SessionLocal() as db:
            conv = Conversation(user_id=self.alice.id, title="Deletion Snapshot Test")
            msg = Message(
                conversation=conv,
                role="ASSISTANT",
                content="The clause appears on page 4.",
                insufficient_evidence=False,
            )
            citation = Citation(
                message=msg,
                chunk_id=chunk.id,
                document_id=doc.id,
                document_name=doc.original_name,
                page_number=4,
                quoted_text="Sensitive clause on page four.",
                verification_status="VERIFIED",
            )
            db.add_all([conv, msg, citation])
            db.commit()

            active_snap = CitationVerifier.to_safe_snapshot(citation)
            self.assertIsInstance(active_snap, CitationSnapshot)
            self.assertEqual(active_snap.verification_status, "VERIFIED")
            self.assertTrue(active_snap.source_available)
            self.assertEqual(active_snap.quoted_text, "Sensitive clause on page four.")

            # Delete document via DocumentService (runs multi-store cleanup + SOURCE_DELETED)
            doc_row = db.get(Document, doc.id)
            assert doc_row is not None
            DocumentService.delete_document(
                db,
                document_id=doc_row.id,
                current_user=self.alice,
            )

        with self.SessionLocal() as verify_db:
            persisted = verify_db.get(Citation, citation.id)
            assert persisted is not None
            deleted_snap = CitationVerifier.to_safe_snapshot(persisted)
            self.assertEqual(deleted_snap.verification_status, "SOURCE_DELETED")
            self.assertFalse(deleted_snap.source_available)
            self.assertIsNone(deleted_snap.document_id)
            self.assertIsNone(deleted_snap.chunk_id)
            self.assertIsNone(deleted_snap.quoted_text)
            self.assertEqual(deleted_snap.document_name, "deleted_contract.pdf")
            self.assertEqual(deleted_snap.page_number, 4)

        # Verify in-flight DELETING source also transitions cleanly to SOURCE_DELETED
        del_doc, _del_page, del_chunk, del_retrieved = self._seed_chunk(
            user_id=self.alice.id,
            doc_name="in_flight_delete.pdf",
            page_number=2,
            page_count=3,
            chunk_text="In flight deleted passage.",
            status_value="DELETING",
        )
        with self.SessionLocal() as db:
            del_res = self.verifier.verify_candidates(
                db,
                user_id=self.alice.id,
                retrieved_chunks=[del_retrieved],
                candidates=[
                    CitationCandidate(
                        chunk_id=del_chunk.id,
                        quoted_text="In flight deleted passage.",
                    )
                ],
            )
            self.assertEqual(len(del_res), 1)
            self.assertEqual(del_res[0].verification_status, "SOURCE_DELETED")
            self.assertIsNone(del_res[0].document_id)
            self.assertIsNone(del_res[0].chunk_id)
            self.assertIsNone(del_res[0].quoted_text)
            self.assertEqual(del_res[0].document_name, del_doc.original_name)
            self.assertEqual(del_res[0].page_number, 2)

    def test_multiple_citations_empty_and_malformed_candidates(self) -> None:
        _d1, _p1, c1, r1 = self._seed_chunk(
            user_id=self.alice.id,
            doc_name="doc_one.pdf",
            page_number=1,
            page_count=2,
            chunk_text="First document states that FastEmbed outputs 384 dimensions.",
        )
        _d2, _p2, c2, r2 = self._seed_chunk(
            user_id=self.alice.id,
            doc_name="doc_two.pdf",
            page_number=2,
            page_count=2,
            chunk_text="Second document confirms sqlite-vec filters by user_id.",
        )

        with self.SessionLocal() as db:
            # Empty candidate list returns []
            self.assertEqual(
                self.verifier.verify_candidates(
                    db,
                    user_id=self.alice.id,
                    retrieved_chunks=[r1, r2],
                    candidates=[],
                ),
                [],
            )

            # Blank user_id rejected
            with self.assertRaises(AppException) as auth_ctx:
                self.verifier.verify_candidates(
                    db,
                    user_id=" ",
                    retrieved_chunks=[r1],
                    candidates=[CitationCandidate(chunk_id=c1.id, quoted_text="FastEmbed outputs 384 dimensions.")],
                )
            self.assertEqual(auth_ctx.exception.status_code, 401)

            # Mixed valid, approximate, empty, blank, and malformed candidates
            mixed = self.verifier.verify_candidates(
                db,
                user_id=self.alice.id,
                retrieved_chunks=[r1, r2],
                candidates=[
                    CitationCandidate(chunk_id=c1.id, quoted_text="FastEmbed outputs 384 dimensions."),
                    CitationCandidate(
                        chunk_id=c2.id,
                        quoted_text="Second document says sqlite-vec filters by user_id",
                    ),
                    CitationCandidate(chunk_id=c1.id, quoted_text=""),
                    CitationCandidate(chunk_id=None, quoted_text="missing id"),
                    CitationCandidate(chunk_id="   ", quoted_text="blank id"),
                    {"chunk_id": c1.id},  # type: ignore[list-item] - malformed non-CitationCandidate
                ],
            )

        self.assertEqual(len(mixed), 6)
        self.assertEqual(mixed[0].verification_status, "VERIFIED")
        self.assertEqual(mixed[0].document_name, "doc_one.pdf")
        self.assertEqual(mixed[1].verification_status, "REVIEW_REQUIRED")
        self.assertEqual(mixed[1].document_name, "doc_two.pdf")
        self.assertEqual(mixed[2].verification_status, "FAILED")
        self.assertEqual(mixed[3].verification_status, "FAILED")
        self.assertEqual(mixed[4].verification_status, "FAILED")
        self.assertEqual(mixed[5].verification_status, "FAILED")
        self.assertEqual(mixed[5].reason, "MALFORMED_CANDIDATE")
