"""Automated tests for Phase 5 Substep 5.2 SemanticRetrievalService."""

from collections.abc import Sequence
import math
import sqlite3
import tempfile
import unittest
import uuid
from pathlib import Path

import sqlite_vec
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.exceptions import AppException
from app.db.base import Base
from app.models import Document, DocumentChunk, DocumentPage
from app.schemas.auth import RegisterRequest
from app.services.auth_service import AuthService
from app.services.embedding_service import EmbeddingError, FastEmbedEmbeddingProvider
from app.services.retrieval_service import (
    RetrievalError,
    RetrievalResult,
    SemanticRetrievalService,
)
from app.services.vector_store import (
    VectorChunkInput,
    VectorStore,
    ensure_vec_chunks_schema,
)


class _KeywordVectorTestEmbedder:
    """Deterministic 384-d unit-vector embedder grouping topic keywords orthogonally."""

    model_name = "test-topic-embedder"
    dimensions = 384

    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail

    def _encode_one(self, text: str) -> list[float]:
        if self.fail:
            raise EmbeddingError("Embedding model unavailable in test")
        lower = text.lower()
        vec = [0.0] * self.dimensions
        if "sqlite" in lower or "database" in lower:
            vec[0] = 1.0
        if "ram" in lower or "memory" in lower or "hardware" in lower:
            vec[1] = 1.0
        if "auth" in lower or "cookie" in lower or "session" in lower:
            vec[2] = 1.0
        if sum(vec) == 0.0:
            vec[3] = 1.0
        norm = math.sqrt(sum(v * v for v in vec))
        return [v / norm for v in vec]

    def embed_texts(self, texts: Sequence[str], batch_size: int | None = None) -> list[list[float]]:
        return [self._encode_one(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        cleaned = (text or "").strip()
        if not cleaned:
            raise ValueError("Query must not be empty")
        return self._encode_one(cleaned)


class Phase5RetrievalServiceTests(unittest.TestCase):
    """Covers RetrievalService isolation, hydration, threshold filtering, limits, and failures."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test_retrieval.db"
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
        self.embedder = _KeywordVectorTestEmbedder()
        self.store = VectorStore()
        self.service = SemanticRetrievalService(embedder=self.embedder, store=self.store)

        with self.SessionLocal() as db:
            self.alice = AuthService.register_user(
                db,
                RegisterRequest(
                    full_name="Alice Retriever",
                    email=f"alice.{uuid.uuid4().hex[:8]}@example.com",
                    password="StrongPassword123",
                ),
            )
            self.bob = AuthService.register_user(
                db,
                RegisterRequest(
                    full_name="Bob Retriever",
                    email=f"bob.{uuid.uuid4().hex[:8]}@example.com",
                    password="StrongPassword123",
                ),
            )

    def tearDown(self) -> None:
        self.engine.dispose()
        self.tmp_dir.cleanup()

    def _seed_document(
        self,
        *,
        user_id: str,
        name: str,
        pages_chunks: list[tuple[int, str]],
        status_value: str = "COMPLETED",
        index_vectors: bool = True,
    ) -> tuple[Document, list[DocumentChunk]]:
        with self.SessionLocal() as db:
            doc = Document(
                user_id=user_id,
                original_name=name,
                stored_name=f"{uuid.uuid4().hex}.pdf",
                storage_path=f"{user_id}/{uuid.uuid4().hex}.pdf",
                mime_type="application/pdf",
                file_size=1024,
                page_count=max((p for p, _ in pages_chunks), default=1),
                processing_status=status_value,
            )
            db.add(doc)
            db.flush()

            pages_by_num: dict[int, DocumentPage] = {}
            created_chunks: list[DocumentChunk] = []
            for idx, (page_num, chunk_text) in enumerate(pages_chunks):
                if page_num not in pages_by_num:
                    page_row = DocumentPage(
                        document_id=doc.id,
                        page_number=page_num,
                        extracted_text=chunk_text,
                        extraction_method="TEXT",
                        extraction_status="COMPLETED",
                    )
                    db.add(page_row)
                    db.flush()
                    pages_by_num[page_num] = page_row

                chunk = DocumentChunk(
                    document_id=doc.id,
                    page_id=pages_by_num[page_num].id,
                    chunk_index=idx,
                    chunk_text=chunk_text,
                    token_count=len(chunk_text.split()),
                    chunk_metadata={"page_number": page_num},
                )
                db.add(chunk)
                created_chunks.append(chunk)

            db.flush()
            if index_vectors and created_chunks:
                vectors = self.embedder.embed_texts([c.chunk_text for c in created_chunks])
                self.store.insert_chunks_batch(
                    db,
                    [
                        VectorChunkInput(
                            chunk_id=chunk.id,
                            document_id=doc.id,
                            user_id=user_id,
                            embedding=vec,
                        )
                        for chunk, vec in zip(created_chunks, vectors)
                    ],
                )
            db.commit()
            return doc, created_chunks

    def test_successful_retrieval_hydration_and_multi_document_search(self) -> None:
        doc1, doc1_chunks = self._seed_document(
            user_id=self.alice.id,
            name="architecture.pdf",
            pages_chunks=[
                (1, "SQLite WAL mode is the permanent database design."),
                (3, "Hardware baseline uses 16 GB RAM without GPU assumptions."),
            ],
        )
        doc2, doc2_chunks = self._seed_document(
            user_id=self.alice.id,
            name="database_notes.pdf",
            pages_chunks=[
                (2, "SQLite database queries use SQLAlchemy repositories."),
            ],
        )

        with self.SessionLocal() as db:
            result = self.service.retrieve(
                db,
                user_id=self.alice.id,
                query="Which database does SQLite architecture use?",
                similarity_threshold=0.5,
            )

        self.assertIsInstance(result, RetrievalResult)
        self.assertTrue(result.has_results)
        self.assertIsNone(result.empty_reason)
        self.assertEqual(len(result.chunks), 2)
        returned_doc_ids = {chunk.document_id for chunk in result.chunks}
        self.assertEqual(returned_doc_ids, {doc1.id, doc2.id})

        by_chunk_id = {chunk.chunk_id: chunk for chunk in result.chunks}
        self.assertIn(doc1_chunks[0].id, by_chunk_id)
        self.assertIn(doc2_chunks[0].id, by_chunk_id)

        c1 = by_chunk_id[doc1_chunks[0].id]
        self.assertEqual(c1.document_name, "architecture.pdf")
        self.assertEqual(c1.page_number, 1)
        self.assertEqual(c1.chunk_text, "SQLite WAL mode is the permanent database design.")
        self.assertAlmostEqual(c1.similarity, 1.0, places=4)

        c2 = by_chunk_id[doc2_chunks[0].id]
        self.assertEqual(c2.document_name, "database_notes.pdf")
        self.assertEqual(c2.page_number, 2)

    def test_strict_user_isolation_and_document_id_filtering(self) -> None:
        alice_doc1, alice_c1 = self._seed_document(
            user_id=self.alice.id,
            name="alice_db.pdf",
            pages_chunks=[(1, "SQLite database belonging to Alice.")],
        )
        alice_doc2, _ = self._seed_document(
            user_id=self.alice.id,
            name="alice_auth.pdf",
            pages_chunks=[(4, "Cookie session authentication for Alice.")],
        )
        bob_doc, _ = self._seed_document(
            user_id=self.bob.id,
            name="bob_db.pdf",
            pages_chunks=[(1, "SQLite database secret belonging to Bob.")],
        )

        with self.SessionLocal() as db:
            # Unscoped query as Alice must never leak Bob's chunk
            alice_all = self.service.retrieve(
                db,
                user_id=self.alice.id,
                query="SQLite database",
                similarity_threshold=0.5,
            )
            self.assertEqual([c.chunk_id for c in alice_all.chunks], [alice_c1[0].id])
            self.assertTrue(all(c.document_id != bob_doc.id for c in alice_all.chunks))

            # Filtering explicitly to alice_doc2 excludes alice_doc1
            scoped_auth = self.service.retrieve(
                db,
                user_id=self.alice.id,
                query="Cookie authentication",
                document_ids=[alice_doc2.id],
                similarity_threshold=0.5,
            )
            self.assertEqual(len(scoped_auth.chunks), 1)
            self.assertEqual(scoped_auth.chunks[0].document_id, alice_doc2.id)

            # Mixing Alice's doc with Bob's doc MUST reject with 403 FORBIDDEN (never silently ignore)
            with self.assertRaises(AppException) as forbidden_ctx:
                self.service.retrieve(
                    db,
                    user_id=self.alice.id,
                    query="SQLite database",
                    document_ids=[alice_doc1.id, bob_doc.id],
                )
            self.assertEqual(forbidden_ctx.exception.status_code, 403)
            self.assertEqual(forbidden_ctx.exception.error_code, "FORBIDDEN")

            # Missing document ID rejects with 404 RESOURCE_NOT_FOUND
            with self.assertRaises(AppException) as missing_ctx:
                self.service.retrieve(
                    db,
                    user_id=self.alice.id,
                    query="SQLite database",
                    document_ids=[str(uuid.uuid4())],
                )
            self.assertEqual(missing_ctx.exception.status_code, 404)
            self.assertEqual(missing_ctx.exception.error_code, "RESOURCE_NOT_FOUND")

    def test_non_completed_documents_excluded_and_explicit_request_rejected(self) -> None:
        ready_doc, ready_chunks = self._seed_document(
            user_id=self.alice.id,
            name="ready.pdf",
            pages_chunks=[(1, "SQLite completed document.")],
            status_value="COMPLETED",
        )
        processing_doc, _ = self._seed_document(
            user_id=self.alice.id,
            name="processing.pdf",
            pages_chunks=[(1, "SQLite processing document.")],
            status_value="PROCESSING",
        )
        failed_doc, _ = self._seed_document(
            user_id=self.alice.id,
            name="failed.pdf",
            pages_chunks=[(1, "SQLite failed document.")],
            status_value="FAILED",
        )
        deleting_doc, _ = self._seed_document(
            user_id=self.alice.id,
            name="deleting.pdf",
            pages_chunks=[(1, "SQLite deleting document.")],
            status_value="DELETING",
        )

        with self.SessionLocal() as db:
            # Unscoped query retrieves only COMPLETED document chunks
            result = self.service.retrieve(
                db,
                user_id=self.alice.id,
                query="SQLite",
                similarity_threshold=0.5,
            )
            self.assertEqual([c.chunk_id for c in result.chunks], [ready_chunks[0].id])
            self.assertEqual(result.chunks[0].document_id, ready_doc.id)

            # Requesting PROCESSING or FAILED document explicitly rejects with 409 DOCUMENT_NOT_READY
            for bad_doc in (processing_doc, failed_doc):
                with self.assertRaises(AppException) as not_ready_ctx:
                    self.service.retrieve(
                        db,
                        user_id=self.alice.id,
                        query="SQLite",
                        document_ids=[bad_doc.id],
                    )
                self.assertEqual(not_ready_ctx.exception.status_code, 409)
                self.assertEqual(not_ready_ctx.exception.error_code, "DOCUMENT_NOT_READY")

            # Requesting DELETING document rejects with 404 RESOURCE_NOT_FOUND
            with self.assertRaises(AppException) as deleting_ctx:
                self.service.retrieve(
                    db,
                    user_id=self.alice.id,
                    query="SQLite",
                    document_ids=[deleting_doc.id],
                )
            self.assertEqual(deleting_ctx.exception.status_code, 404)

    def test_similarity_threshold_top_k_and_max_context_limits(self) -> None:
        self._seed_document(
            user_id=self.alice.id,
            name="multi_chunks.pdf",
            pages_chunks=[
                (1, "SQLite database first chunk."),
                (2, "SQLite database second chunk."),
                (3, "SQLite database third chunk."),
                (4, "Hardware memory RAM chunk."),
            ],
        )

        with self.SessionLocal() as db:
            # High threshold filters out unrelated RAM chunk (similarity=0.0)
            filtered = self.service.retrieve(
                db,
                user_id=self.alice.id,
                query="SQLite database",
                top_k=4,
                similarity_threshold=0.7,
                max_context_chunks=6,
            )
            self.assertEqual(len(filtered.chunks), 3)
            self.assertEqual(filtered.total_candidates, 4)
            self.assertEqual(filtered.filtered_below_threshold, 1)

            # max_context_chunks caps returned chunks below top_k
            capped_by_context = self.service.retrieve(
                db,
                user_id=self.alice.id,
                query="SQLite database",
                top_k=4,
                similarity_threshold=0.5,
                max_context_chunks=2,
            )
            self.assertEqual(len(capped_by_context.chunks), 2)

            # top_k caps candidates even if max_context_chunks is higher
            capped_by_top_k = self.service.retrieve(
                db,
                user_id=self.alice.id,
                query="SQLite database",
                top_k=1,
                similarity_threshold=0.5,
                max_context_chunks=6,
            )
            self.assertEqual(len(capped_by_top_k.chunks), 1)

            # Query matching zero chunks above threshold yields clean empty RetrievalResult
            no_hits = self.service.retrieve(
                db,
                user_id=self.alice.id,
                query="Cookie session authentication",
                top_k=4,
                similarity_threshold=0.5,
            )
            self.assertFalse(no_hits.has_results)
            self.assertEqual(no_hits.chunks, [])
            self.assertEqual(no_hits.empty_reason, "BELOW_SIMILARITY_THRESHOLD")
            self.assertEqual(no_hits.filtered_below_threshold, 4)

    def test_empty_scenarios_and_input_validation(self) -> None:
        with self.SessionLocal() as db:
            # No completed documents returns clean empty result
            no_docs = self.service.retrieve(db, user_id=self.alice.id, query="SQLite?")
            self.assertFalse(no_docs.has_results)
            self.assertEqual(no_docs.empty_reason, "NO_COMPLETED_DOCUMENTS")

            # Explicit empty document list returns clean empty result
            empty_scope = self.service.retrieve(
                db,
                user_id=self.alice.id,
                query="SQLite?",
                document_ids=[],
            )
            self.assertFalse(empty_scope.has_results)
            self.assertEqual(empty_scope.empty_reason, "NO_SELECTED_DOCUMENTS")

            # Empty question rejected with 422 VALIDATION_ERROR
            with self.assertRaises(AppException) as empty_q_ctx:
                self.service.retrieve(db, user_id=self.alice.id, query="   ")
            self.assertEqual(empty_q_ctx.exception.status_code, 422)
            self.assertEqual(empty_q_ctx.exception.error_code, "VALIDATION_ERROR")

            # Blank document ID inside list rejected cleanly
            with self.assertRaises(AppException) as blank_id_ctx:
                self.service.retrieve(
                    db,
                    user_id=self.alice.id,
                    query="SQLite?",
                    document_ids=["  "],
                )
            self.assertEqual(blank_id_ctx.exception.status_code, 422)

        # Completed document with no indexed vectors yields NO_MATCHING_VECTORS cleanly
        self._seed_document(
            user_id=self.alice.id,
            name="unindexed.pdf",
            pages_chunks=[(1, "SQLite text without vector row.")],
            status_value="COMPLETED",
            index_vectors=False,
        )
        with self.SessionLocal() as db:
            no_vecs = self.service.retrieve(db, user_id=self.alice.id, query="SQLite")
            self.assertFalse(no_vecs.has_results)
            self.assertEqual(no_vecs.empty_reason, "NO_MATCHING_VECTORS")

    def test_embedding_failure_and_vector_store_db_error_handling(self) -> None:
        self._seed_document(
            user_id=self.alice.id,
            name="valid.pdf",
            pages_chunks=[(1, "SQLite text.")],
        )

        failing_embedder = _KeywordVectorTestEmbedder(fail=True)
        failing_embed_service = SemanticRetrievalService(embedder=failing_embedder, store=self.store)
        with self.SessionLocal() as db:
            with self.assertRaises(EmbeddingError) as emb_ctx:
                failing_embed_service.retrieve(db, user_id=self.alice.id, query="SQLite")
            self.assertEqual(emb_ctx.exception.error_code, "EMBEDDING_UNAVAILABLE")

        class _BrokenVectorStore:
            def search(self, *_args, **_kwargs):
                raise sqlite3.OperationalError("simulated vec_chunks read failure")

        broken_store_service = SemanticRetrievalService(
            embedder=self.embedder,
            store=_BrokenVectorStore(),
        )
        with self.SessionLocal() as db:
            with self.assertRaises(RetrievalError) as ret_ctx:
                broken_store_service.retrieve(db, user_id=self.alice.id, query="SQLite")
            self.assertEqual(ret_ctx.exception.status_code, 503)
            self.assertEqual(ret_ctx.exception.error_code, "RETRIEVAL_UNAVAILABLE")

    def test_real_fastembed_offline_retrieval_integration(self) -> None:
        cache_dir = settings.resolved_embedding_cache_dir
        assert cache_dir is not None
        self.assertTrue(
            (Path(cache_dir) / "models--Qdrant--bge-small-en-v1.5-onnx-Q").exists()
        )
        real_embedder = FastEmbedEmbeddingProvider(
            model_name="BAAI/bge-small-en-v1.5",
            dimensions=384,
            cache_dir=cache_dir,
            local_files_only=True,
        )
        real_service = SemanticRetrievalService(embedder=real_embedder, store=self.store)

        with self.SessionLocal() as db:
            doc = Document(
                user_id=self.alice.id,
                original_name="real_guide.pdf",
                stored_name="real_guide.pdf",
                storage_path=f"{self.alice.id}/real_guide.pdf",
                mime_type="application/pdf",
                file_size=512,
                page_count=2,
                processing_status="COMPLETED",
            )
            db.add(doc)
            db.flush()
            p1 = DocumentPage(
                document_id=doc.id,
                page_number=1,
                extracted_text="DocuMind AI stores relational records permanently in SQLite with WAL mode.",
                extraction_method="TEXT",
                extraction_status="COMPLETED",
            )
            p2 = DocumentPage(
                document_id=doc.id,
                page_number=2,
                extracted_text="The user interface uses Tailwind CSS and Lucide icons.",
                extraction_method="TEXT",
                extraction_status="COMPLETED",
            )
            db.add_all([p1, p2])
            db.flush()
            c1 = DocumentChunk(
                document_id=doc.id,
                page_id=p1.id,
                chunk_index=0,
                chunk_text=p1.extracted_text,
                token_count=12,
                chunk_metadata={"page_number": 1},
            )
            c2 = DocumentChunk(
                document_id=doc.id,
                page_id=p2.id,
                chunk_index=1,
                chunk_text=p2.extracted_text,
                token_count=9,
                chunk_metadata={"page_number": 2},
            )
            db.add_all([c1, c2])
            db.flush()
            vecs = real_embedder.embed_texts([c1.chunk_text, c2.chunk_text])
            self.store.insert_chunks_batch(
                db,
                [
                    VectorChunkInput(c1.id, doc.id, self.alice.id, vecs[0]),
                    VectorChunkInput(c2.id, doc.id, self.alice.id, vecs[1]),
                ],
            )
            db.commit()

            res = real_service.retrieve(
                db,
                user_id=self.alice.id,
                query="Which database does DocuMind AI use?",
                top_k=2,
                similarity_threshold=0.35,
            )
            self.assertTrue(res.has_results)
            self.assertEqual(res.chunks[0].chunk_id, c1.id)
            self.assertEqual(res.chunks[0].document_name, "real_guide.pdf")
            self.assertEqual(res.chunks[0].page_number, 1)
