"""Automated tests for Phase 5 Step 4: EmbeddingProvider, VectorStore, worker indexing, backfill, and deletion."""

from collections.abc import Sequence
import hashlib
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid

import numpy as np
import pymupdf
import sqlite_vec
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.base import Base
from app.models import (
    Citation,
    Conversation,
    Document,
    DocumentChunk,
    DocumentPage,
    Message,
    ProcessingJob,
)
from app.repositories.document_repository import DocumentRepository
from app.schemas.auth import RegisterRequest
from app.services import document_worker
from app.services.auth_service import AuthService
from app.services.document_service import DocumentService
from app.services.document_worker import process_next_queued_job
from app.services.embedding_service import EmbeddingError, FastEmbedEmbeddingProvider
from app.services.storage_service import save_uploaded_pdf
from app.services.vector_backfill import backfill_missing_document_embeddings
from app.services.vector_store import (
    VectorChunkInput,
    VectorStore,
    ensure_vec_chunks_schema,
)

BACKEND_DIR = Path(__file__).resolve().parent.parent


class DeterministicTestEmbeddingProvider:
    """Fast deterministic 384-d unit-vector embedder for isolated unit tests."""

    model_name = "deterministic-test-384"
    dimensions = 384

    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[list[str]] = []

    def embed_texts(
        self,
        texts: Sequence[str],
        batch_size: int | None = None,
    ) -> list[list[float]]:
        self.calls.append(list(texts))
        if self.fail:
            raise EmbeddingError("Simulated embedding runtime failure")
        vectors: list[list[float]] = []
        for text_item in texts:
            digest = hashlib.sha256(text_item.encode("utf-8")).digest()
            raw = [0.0] * self.dimensions
            for idx in range(16):
                raw[idx] = float(digest[idx] + 1)
            norm = math.sqrt(sum(v * v for v in raw))
            vectors.append([v / norm for v in raw])
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return self.embed_texts([text])[0]


def _make_pdf_bytes(pages_text: list[str]) -> bytes:
    doc = pymupdf.open()
    try:
        for page_text in pages_text:
            page = doc.new_page()
            page.insert_text((72, 72), page_text)
        return doc.tobytes()
    finally:
        doc.close()


class Phase5EmbeddingAndVectorTests(unittest.TestCase):
    """Tests FastEmbedEmbeddingProvider, SQLiteVecVectorStore, worker indexing, backfill, and deletion."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.storage_dir = Path(self.tmp_dir.name) / "storage"
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = Path(self.tmp_dir.name) / "test_step4.db"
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

        self.prev_storage = settings.storage_path
        self.prev_worker_engine = document_worker.engine
        self.prev_worker_session = document_worker.SessionLocal
        settings.storage_path = str(self.storage_dir)
        document_worker.engine = self.engine
        document_worker.SessionLocal = self.SessionLocal
        self.store = VectorStore()

        with self.SessionLocal() as db:
            self.user_a = AuthService.register_user(
                db,
                RegisterRequest(
                    full_name="Alice Vector",
                    email=f"alice.{uuid.uuid4().hex[:8]}@example.com",
                    password="StrongPassword123",
                ),
            )
            self.user_b = AuthService.register_user(
                db,
                RegisterRequest(
                    full_name="Bob Vector",
                    email=f"bob.{uuid.uuid4().hex[:8]}@example.com",
                    password="StrongPassword123",
                ),
            )

    def tearDown(self) -> None:
        document_worker.engine = self.prev_worker_engine
        document_worker.SessionLocal = self.prev_worker_session
        settings.storage_path = self.prev_storage
        self.engine.dispose()
        self.tmp_dir.cleanup()

    def _create_queued_doc(
        self,
        *,
        user_id: str,
        pages_text: list[str],
        filename: str = "sample.pdf",
    ) -> tuple[Document, ProcessingJob]:
        pdf_bytes = _make_pdf_bytes(pages_text)
        user_dir = self.storage_dir / user_id
        user_dir.mkdir(parents=True, exist_ok=True)
        stored_name = f"{uuid.uuid4().hex}.pdf"
        rel_path = f"{user_id}/{stored_name}"
        (self.storage_dir / rel_path).write_bytes(pdf_bytes)

        with self.SessionLocal() as db:
            return DocumentRepository.create_with_queued_job(
                db,
                user_id=user_id,
                original_name=filename,
                stored_name=stored_name,
                storage_path=rel_path,
                mime_type="application/pdf",
                file_size=len(pdf_bytes),
            )

    def test_fastembed_provider_dimensions_normalization_batching_and_lazy_reuse(self) -> None:
        recorded_batches: list[tuple[list[str], int]] = []
        created_instances: list[object] = []

        class _FakeTextEmbedding:
            def __init__(self, **kwargs) -> None:
                self.kwargs = kwargs
                created_instances.append(self)

            def embed(self, documents: list[str], batch_size: int = 256):
                recorded_batches.append((list(documents), batch_size))
                # Intentionally return unnormalized 384-d vectors to verify L2 normalization.
                for idx, _doc in enumerate(documents):
                    vec = np.zeros(384, dtype=np.float32)
                    vec[0] = float(idx + 2)
                    vec[1] = 3.0
                    yield vec

        with patch("fastembed.TextEmbedding", _FakeTextEmbedding):
            provider = FastEmbedEmbeddingProvider(
                model_name="BAAI/bge-small-en-v1.5",
                dimensions=384,
                batch_size=2,
            )
            # Lazy load: model must not be loaded on construction or empty calls
            self.assertIsNone(provider._model)
            self.assertEqual(len(created_instances), 0)
            self.assertEqual(provider.embed_texts([]), [])
            self.assertIsNone(provider._model)

            texts = [
                "SQLite is the permanent relational database for DocuMind AI.",
                "Page-level citations trace every answer to exact PDF chunks.",
                "FastEmbed generates 384-dimensional embeddings locally on CPU.",
                "Strict user isolation blocks cross-tenant document access.",
                "Vector indexes clean up automatically when documents are deleted.",
            ]
            vectors = provider.embed_texts(texts)
            self.assertEqual(len(vectors), 5)
            self.assertEqual(len(created_instances), 1)
            self.assertEqual(created_instances[0].kwargs["model_name"], "BAAI/bge-small-en-v1.5")
            self.assertEqual(recorded_batches[0][1], 2)

            first_model_instance = provider._model
            self.assertIsNotNone(first_model_instance)

            for vec in vectors:
                self.assertEqual(len(vec), 384)
                norm = math.sqrt(sum(v * v for v in vec))
                self.assertAlmostEqual(norm, 1.0, places=5)

            # Second call reuses the exact loaded model instance
            query_vec = provider.embed_query("Which database does DocuMind use?")
            self.assertIs(provider._model, first_model_instance)
            self.assertEqual(len(created_instances), 1)
            self.assertEqual(len(query_vec), 384)
            self.assertAlmostEqual(math.sqrt(sum(v * v for v in query_vec)), 1.0, places=5)

            # Empty query rejected cleanly
            with self.assertRaises(ValueError):
                provider.embed_query("   ")

    def test_embedding_provider_handles_model_load_and_dimension_errors_gracefully(self) -> None:
        with patch("fastembed.TextEmbedding", side_effect=RuntimeError("Network unreachable")):
            bad_provider = FastEmbedEmbeddingProvider(model_name="BAAI/bge-small-en-v1.5")
            with self.assertRaises(EmbeddingError):
                bad_provider.embed_texts(["test"])

        class _WrongDimModel:
            def __init__(self, **_kwargs) -> None:
                pass

            def embed(self, _docs, batch_size: int = 16):
                yield np.ones(128, dtype=np.float32)

        with patch("fastembed.TextEmbedding", _WrongDimModel):
            dim_provider = FastEmbedEmbeddingProvider(model_name="BAAI/bge-small-en-v1.5", dimensions=384)
            with self.assertRaises(EmbeddingError):
                dim_provider.embed_texts(["bad dimension"])

    def test_real_cached_fastembed_offline_inference(self) -> None:
        cache_dir = settings.resolved_embedding_cache_dir
        assert cache_dir is not None
        repo_dir = Path(cache_dir) / "models--Qdrant--bge-small-en-v1.5-onnx-Q"
        self.assertTrue(
            repo_dir.exists(),
            f"Expected cached model directory at {repo_dir}",
        )
        provider = FastEmbedEmbeddingProvider(
            model_name="BAAI/bge-small-en-v1.5",
            dimensions=384,
            cache_dir=cache_dir,
            local_files_only=True,
        )
        vec = provider.embed_query("DocuMind AI SQLite semantic search")
        self.assertEqual(len(vec), 384)
        self.assertTrue(all(math.isfinite(x) for x in vec))
        self.assertAlmostEqual(math.sqrt(sum(x * x for x in vec)), 1.0, places=4)

    def test_vector_store_crud_and_strict_user_document_isolation(self) -> None:
        v_sql = [1.0] + [0.0] * 383
        v_auth = [0.0, 1.0] + [0.0] * 382

        with self.SessionLocal() as db:
            # Batch insert with replace_existing=True prevents duplicates on retry
            inserted = self.store.insert_chunks_batch(
                db,
                [
                    VectorChunkInput("c-a1", "doc-a1", self.user_a.id, v_sql),
                    VectorChunkInput("c-a2", "doc-a2", self.user_a.id, v_auth),
                    VectorChunkInput("c-b1", "doc-b1", self.user_b.id, v_sql),
                ],
            )
            self.assertEqual(inserted, 3)

            # Re-inserting same chunk_id replaces rather than failing/duplicating
            self.store.insert_chunk(
                db,
                chunk_id="c-a1",
                document_id="doc-a1",
                user_id=self.user_a.id,
                embedding=v_sql,
            )
            db.commit()
            self.assertEqual(self.store.count_for_document(db, document_id="doc-a1"), 1)

            # User A query only ever sees User A chunks (never c-b1)
            results_a = self.store.search(
                db,
                query_embedding=v_sql,
                user_id=self.user_a.id,
                top_k=5,
            )
            self.assertEqual([r.chunk_id for r in results_a], ["c-a1", "c-a2"])
            self.assertTrue(all(r.user_id == self.user_a.id for r in results_a))
            self.assertAlmostEqual(results_a[0].similarity, 1.0, places=5)

            # Scoping to doc-a2 excludes doc-a1 and never leaks doc-b1
            scoped_a2 = self.store.search(
                db,
                query_embedding=v_sql,
                user_id=self.user_a.id,
                document_ids=["doc-a2", "doc-b1"],
                top_k=5,
            )
            self.assertEqual([r.chunk_id for r in scoped_a2], ["c-a2"])

            # Empty document_ids scope returns []
            self.assertEqual(
                self.store.search(
                    db,
                    query_embedding=v_sql,
                    user_id=self.user_a.id,
                    document_ids=[],
                    top_k=5,
                ),
                [],
            )

            # Missing user_id raises ValueError
            with self.assertRaises(ValueError):
                self.store.search(db, query_embedding=v_sql, user_id="  ")

            # Delete by document
            self.store.delete_by_document(db, document_id="doc-a1", user_id=self.user_a.id)
            db.commit()
            self.assertEqual(self.store.count_for_document(db, document_id="doc-a1"), 0)
            self.assertEqual(self.store.count_for_document(db, document_id="doc-b1"), 1)

    def test_worker_indexing_failure_and_retry_without_duplicates(self) -> None:
        doc, job = self._create_queued_doc(
            user_id=self.user_a.id,
            pages_text=[
                "Page one explains DocuMind AI SQLite WAL mode.",
                "Page two explains sequential worker indexing.",
            ],
            filename="worker_test.pdf",
        )

        # First attempt fails during embedding: document MUST NOT be marked COMPLETED
        failing_embedder = DeterministicTestEmbeddingProvider(fail=True)
        processed = process_next_queued_job(embedder=failing_embedder, store=self.store)
        self.assertTrue(processed)

        with self.SessionLocal() as db:
            failed_doc = db.get(Document, doc.id)
            failed_job = db.get(ProcessingJob, job.id)
            assert failed_doc is not None and failed_job is not None
            self.assertEqual(failed_doc.processing_status, "FAILED")
            self.assertIn("Vector indexing failed", failed_doc.processing_error or "")
            self.assertEqual(failed_job.status, "FAILED")
            self.assertEqual(self.store.count_for_document(db, document_id=doc.id), 0)

            # Re-queue job for retry
            failed_doc.processing_status = "QUEUED"
            failed_doc.processing_error = None
            failed_job.status = "QUEUED"
            failed_job.error_message = None
            db.commit()

        # Retry succeeds and indexes exact chunk count with zero duplicates
        ok_embedder = DeterministicTestEmbeddingProvider(fail=False)
        self.assertTrue(process_next_queued_job(embedder=ok_embedder, store=self.store))

        with self.SessionLocal() as db:
            completed_doc = db.get(Document, doc.id)
            completed_job = db.get(ProcessingJob, job.id)
            chunks = list(
                db.scalars(select(DocumentChunk).where(DocumentChunk.document_id == doc.id)).all()
            )
            assert completed_doc is not None and completed_job is not None
            self.assertEqual(completed_doc.processing_status, "COMPLETED")
            self.assertEqual(completed_job.status, "COMPLETED")
            self.assertEqual(self.store.count_for_document(db, document_id=doc.id), len(chunks))
            self.assertGreaterEqual(len(chunks), 2)

    def test_backfill_indexes_legacy_completed_docs_idempotently(self) -> None:
        # Simulate a Phase 4 COMPLETED document with chunks but zero vec_chunks rows
        with self.SessionLocal() as db:
            legacy_doc = Document(
                user_id=self.user_a.id,
                original_name="legacy_phase4.pdf",
                stored_name="legacy_phase4.pdf",
                storage_path=f"{self.user_a.id}/legacy_phase4.pdf",
                mime_type="application/pdf",
                file_size=1234,
                page_count=1,
                processing_status="COMPLETED",
            )
            db.add(legacy_doc)
            db.flush()
            page = DocumentPage(
                document_id=legacy_doc.id,
                page_number=1,
                extracted_text="Legacy Phase 4 text needing backfill.",
                extraction_method="TEXT",
                extraction_status="COMPLETED",
            )
            db.add(page)
            db.flush()
            chunk = DocumentChunk(
                document_id=legacy_doc.id,
                page_id=page.id,
                chunk_index=0,
                chunk_text="Legacy Phase 4 text needing backfill.",
                token_count=6,
                chunk_metadata={"page_number": 1},
            )
            db.add(chunk)
            db.commit()
            legacy_doc_id = legacy_doc.id

        embedder = DeterministicTestEmbeddingProvider()
        run1 = backfill_missing_document_embeddings(
            session_factory=self.SessionLocal,
            embedder=embedder,
            store=self.store,
        )
        self.assertEqual(run1.scanned_completed_documents, 1)
        self.assertEqual(run1.indexed_documents, 1)
        self.assertEqual(run1.indexed_chunks, 1)
        self.assertEqual(run1.skipped_already_indexed, 0)
        self.assertEqual(len(embedder.calls), 1)

        # Second run must skip already-indexed document without re-embedding or overwriting
        run2 = backfill_missing_document_embeddings(
            session_factory=self.SessionLocal,
            embedder=embedder,
            store=self.store,
        )
        self.assertEqual(run2.scanned_completed_documents, 1)
        self.assertEqual(run2.indexed_documents, 0)
        self.assertEqual(run2.indexed_chunks, 0)
        self.assertEqual(run2.skipped_already_indexed, 1)
        self.assertEqual(len(embedder.calls), 1)

        with self.SessionLocal() as db:
            self.assertEqual(self.store.count_for_document(db, document_id=legacy_doc_id), 1)

    def test_document_deletion_cleans_vectors_and_preserves_source_deleted_citations(self) -> None:
        doc, _ = self._create_queued_doc(
            user_id=self.user_a.id,
            pages_text=["Important contract clause on page one."],
            filename="contract.pdf",
        )
        embedder = DeterministicTestEmbeddingProvider()
        self.assertTrue(process_next_queued_job(embedder=embedder, store=self.store))

        with self.SessionLocal() as db:
            chunk = db.scalar(select(DocumentChunk).where(DocumentChunk.document_id == doc.id))
            assert chunk is not None
            self.assertEqual(self.store.count_for_document(db, document_id=doc.id), 1)

            conv = Conversation(user_id=self.user_a.id, title="Contract Review")
            msg = Message(
                conversation=conv,
                role="ASSISTANT",
                content="The clause appears on page 1.",
                insufficient_evidence=False,
            )
            citation = Citation(
                message=msg,
                chunk_id=chunk.id,
                document_id=doc.id,
                document_name="contract.pdf",
                page_number=1,
                quoted_text="Important contract clause on page one.",
                verification_status="VERIFIED",
            )
            db.add_all([conv, msg, citation])
            db.commit()
            citation_id = citation.id

            # Delete via DocumentService
            DocumentService.delete_document(
                db,
                document_id=doc.id,
                current_user=self.user_a,
            )

        with self.SessionLocal() as verify_db:
            self.assertEqual(self.store.count_for_document(verify_db, document_id=doc.id), 0)
            self.assertEqual(
                verify_db.execute(text("SELECT COUNT(*) FROM vec_chunks")).scalar(),
                0,
            )
            preserved = verify_db.get(Citation, citation_id)
            assert preserved is not None
            self.assertIsNone(preserved.document_id)
            self.assertIsNone(preserved.chunk_id)
            self.assertEqual(preserved.document_name, "contract.pdf")
            self.assertEqual(preserved.page_number, 1)
            self.assertIsNone(preserved.quoted_text)
            self.assertEqual(preserved.verification_status, "SOURCE_DELETED")
