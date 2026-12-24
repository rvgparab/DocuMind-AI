"""SQLite vector storage service using sqlite-vec (vec_chunks virtual table)."""

from collections.abc import Sequence
from dataclasses import dataclass
import math
from typing import Any

import sqlite_vec
from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session

from app.core.config import settings

_DELETE_BATCH_SIZE = 200


@dataclass(frozen=True)
class VectorChunkInput:
    """Chunk embedding payload prepared for vec_chunks storage."""

    chunk_id: str
    document_id: str
    user_id: str
    embedding: Sequence[float]


@dataclass(frozen=True)
class VectorSearchResult:
    """Similarity search match returned by VectorStore."""

    chunk_id: str
    document_id: str
    user_id: str
    distance: float
    similarity: float


def ensure_vec_chunks_schema(target: Session | Connection, dimensions: int | None = None) -> None:
    """Create vec_chunks virtual table and deletion sync triggers if missing.

    Primarily useful for isolated unit test databases built via Base.metadata.create_all();
    production and development databases manage these objects through Alembic migrations.
    """
    dims = int(dimensions or settings.embedding_dimensions)
    target.execute(
        text(
            f"""
            CREATE VIRTUAL TABLE IF NOT EXISTS vec_chunks USING vec0(
                chunk_id TEXT PRIMARY KEY,
                document_id TEXT,
                user_id TEXT partition key,
                embedding float[{dims}]
            )
            """
        )
    )
    target.execute(
        text(
            """
            CREATE TRIGGER IF NOT EXISTS trg_users_delete_vec_chunks
            AFTER DELETE ON users
            BEGIN
                DELETE FROM vec_chunks WHERE user_id = OLD.id;
            END
            """
        )
    )
    target.execute(
        text(
            """
            CREATE TRIGGER IF NOT EXISTS trg_documents_delete_vec_chunks
            AFTER DELETE ON documents
            BEGIN
                DELETE FROM vec_chunks WHERE document_id = OLD.id;
            END
            """
        )
    )
    target.execute(
        text(
            """
            CREATE TRIGGER IF NOT EXISTS trg_document_chunks_delete_vec_chunks
            AFTER DELETE ON document_chunks
            BEGIN
                DELETE FROM vec_chunks WHERE chunk_id = OLD.id;
            END
            """
        )
    )


class SQLiteVecVectorStore:
    """Encapsulates vector CRUD and strictly isolated KNN queries on vec_chunks."""

    def __init__(self, *, dimensions: int | None = None) -> None:
        self._dimensions = int(dimensions or settings.embedding_dimensions)

    def _serialize_vector(self, embedding: Sequence[float]) -> bytes:
        values = [float(x) for x in embedding]
        if len(values) != self._dimensions:
            raise ValueError(
                f"Expected {self._dimensions}-dimensional vector, got {len(values)}"
            )
        if not all(math.isfinite(x) for x in values):
            raise ValueError("Vector contains non-finite float values")
        return sqlite_vec.serialize_float32(values)

    @staticmethod
    def _require_non_empty_id(value: str, field_name: str) -> str:
        cleaned = (value or "").strip()
        if not cleaned:
            raise ValueError(f"{field_name} must be a non-empty identifier")
        return cleaned

    def insert_chunk(
        self,
        db: Session,
        *,
        chunk_id: str,
        document_id: str,
        user_id: str,
        embedding: Sequence[float],
        replace_existing: bool = True,
    ) -> None:
        """Insert a single chunk embedding into vec_chunks."""
        self.insert_chunks_batch(
            db,
            [
                VectorChunkInput(
                    chunk_id=chunk_id,
                    document_id=document_id,
                    user_id=user_id,
                    embedding=embedding,
                )
            ],
            replace_existing=replace_existing,
        )

    def insert_chunks_batch(
        self,
        db: Session,
        items: Sequence[VectorChunkInput],
        *,
        replace_existing: bool = True,
    ) -> int:
        """Insert chunk embeddings in batch, optionally deleting duplicates first."""
        if not items:
            return 0

        params: list[dict[str, Any]] = []
        chunk_ids: list[str] = []
        for item in items:
            cid = self._require_non_empty_id(item.chunk_id, "chunk_id")
            did = self._require_non_empty_id(item.document_id, "document_id")
            uid = self._require_non_empty_id(item.user_id, "user_id")
            blob = self._serialize_vector(item.embedding)
            chunk_ids.append(cid)
            params.append(
                {
                    "chunk_id": cid,
                    "document_id": did,
                    "user_id": uid,
                    "embedding": blob,
                }
            )

        if replace_existing:
            self.delete_by_chunk_ids(db, chunk_ids=chunk_ids)

        db.execute(
            text(
                "INSERT INTO vec_chunks(chunk_id, document_id, user_id, embedding) "
                "VALUES (:chunk_id, :document_id, :user_id, :embedding)"
            ),
            params,
        )
        return len(params)

    def search(
        self,
        db: Session,
        *,
        query_embedding: Sequence[float],
        user_id: str,
        document_ids: Sequence[str] | None = None,
        top_k: int = 5,
    ) -> list[VectorSearchResult]:
        """Run a user-isolated KNN similarity search over vec_chunks."""
        uid = self._require_non_empty_id(user_id, "user_id")
        if top_k < 1:
            raise ValueError("top_k must be at least 1")

        query_blob = self._serialize_vector(query_embedding)
        bind_params: dict[str, Any] = {
            "query_vec": query_blob,
            "user_id": uid,
            "top_k": int(top_k),
        }

        doc_filter_sql = ""
        if document_ids is not None:
            unique_doc_ids = list(
                dict.fromkeys(d.strip() for d in document_ids if d and d.strip())
            )
            if not unique_doc_ids:
                return []
            placeholders = []
            for idx, doc_id in enumerate(unique_doc_ids):
                key = f"doc_id_{idx}"
                placeholders.append(f":{key}")
                bind_params[key] = doc_id
            doc_filter_sql = f" AND document_id IN ({', '.join(placeholders)})"

        rows = db.execute(
            text(
                f"""
                SELECT chunk_id, document_id, user_id, distance
                FROM vec_chunks
                WHERE embedding MATCH :query_vec
                  AND user_id = :user_id{doc_filter_sql}
                  AND k = :top_k
                ORDER BY distance ASC
                """
            ),
            bind_params,
        ).fetchall()

        results: list[VectorSearchResult] = []
        for chunk_id, document_id, row_user_id, distance in rows:
            dist = float(distance)
            # For unit-length L2-normalized vectors: cos_sim = 1 - (L2_distance^2 / 2).
            similarity = max(0.0, min(1.0, 1.0 - (dist * dist) / 2.0))
            results.append(
                VectorSearchResult(
                    chunk_id=str(chunk_id),
                    document_id=str(document_id),
                    user_id=str(row_user_id),
                    distance=dist,
                    similarity=similarity,
                )
            )
        return results

    def delete_by_document(
        self,
        db: Session,
        *,
        document_id: str,
        user_id: str | None = None,
    ) -> int:
        """Delete all vector rows belonging to a document (optionally scoped by user_id)."""
        did = self._require_non_empty_id(document_id, "document_id")
        if user_id is not None:
            uid = self._require_non_empty_id(user_id, "user_id")
            result = db.execute(
                text("DELETE FROM vec_chunks WHERE document_id = :document_id AND user_id = :user_id"),
                {"document_id": did, "user_id": uid},
            )
        else:
            result = db.execute(
                text("DELETE FROM vec_chunks WHERE document_id = :document_id"),
                {"document_id": did},
            )
        return int(result.rowcount or 0)

    def delete_by_chunk_ids(
        self,
        db: Session,
        *,
        chunk_ids: Sequence[str],
    ) -> int:
        """Delete vector rows for specific chunk IDs in SQLite-safe parameter batches."""
        cleaned_ids = list(dict.fromkeys(c.strip() for c in chunk_ids if c and c.strip()))
        if not cleaned_ids:
            return 0

        deleted = 0
        for start in range(0, len(cleaned_ids), _DELETE_BATCH_SIZE):
            batch = cleaned_ids[start : start + _DELETE_BATCH_SIZE]
            placeholders = [f":cid_{idx}" for idx in range(len(batch))]
            params = {f"cid_{idx}": cid for idx, cid in enumerate(batch)}
            result = db.execute(
                text(f"DELETE FROM vec_chunks WHERE chunk_id IN ({', '.join(placeholders)})"),
                params,
            )
            deleted += int(result.rowcount or 0)
        return deleted

    def count_for_document(self, db: Session, *, document_id: str) -> int:
        """Return the number of indexed vector rows currently stored for a document."""
        did = self._require_non_empty_id(document_id, "document_id")
        count = db.execute(
            text("SELECT COUNT(*) FROM vec_chunks WHERE document_id = :document_id"),
            {"document_id": did},
        ).scalar()
        return int(count or 0)

    def indexed_chunk_ids_for_document(self, db: Session, *, document_id: str) -> set[str]:
        """Return all chunk_ids currently indexed in vec_chunks for a document."""
        did = self._require_non_empty_id(document_id, "document_id")
        rows = db.execute(
            text("SELECT chunk_id FROM vec_chunks WHERE document_id = :document_id"),
            {"document_id": did},
        ).fetchall()
        return {str(row[0]) for row in rows}


VectorStore = SQLiteVecVectorStore
vector_store = SQLiteVecVectorStore()


def get_vector_store() -> SQLiteVecVectorStore:
    """Return the shared sqlite-vec VectorStore instance."""
    return vector_store
