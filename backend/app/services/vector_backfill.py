"""Explicit, idempotent vector backfill utility for existing COMPLETED documents."""

from dataclasses import asdict, dataclass, field
import json
import logging

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.db.session import SessionLocal
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.services.embedding_service import EmbeddingProvider, embedding_provider
from app.services.vector_store import VectorChunkInput, VectorStore, vector_store

logger = logging.getLogger(__name__)


@dataclass
class BackfillSummary:
    """Summary counters produced by an explicit vector backfill run."""

    scanned_completed_documents: int = 0
    indexed_documents: int = 0
    indexed_chunks: int = 0
    skipped_already_indexed: int = 0
    skipped_no_chunks: int = 0
    failed_documents: dict[str, str] = field(default_factory=dict)


def backfill_missing_document_embeddings(
    *,
    session_factory: sessionmaker = SessionLocal,
    embedder: EmbeddingProvider | None = None,
    store: VectorStore | None = None,
) -> BackfillSummary:
    """Embed and index COMPLETED documents missing entries in vec_chunks.

    Safe to run repeatedly: already indexed chunks/documents are never overwritten
    or re-embedded, and embeddings are generated outside SQLite write locks.
    """
    active_embedder = embedder or embedding_provider
    active_store = store or vector_store
    summary = BackfillSummary()

    # Step 1: Read the list of candidate COMPLETED document IDs in a short read transaction.
    with session_factory() as db:
        completed_doc_ids = list(
            db.scalars(
                select(Document.id)
                .where(Document.processing_status == "COMPLETED")
                .order_by(Document.created_at.asc())
            ).all()
        )

    summary.scanned_completed_documents = len(completed_doc_ids)

    for doc_id in completed_doc_ids:
        # Step 2: Inspect existing chunks and existing vec_chunks rows without holding locks.
        with session_factory() as db:
            document = db.scalar(select(Document).where(Document.id == doc_id))
            if document is None or document.processing_status != "COMPLETED":
                continue

            chunks = list(
                db.scalars(
                    select(DocumentChunk)
                    .where(DocumentChunk.document_id == doc_id)
                    .order_by(DocumentChunk.chunk_index.asc())
                ).all()
            )
            if not chunks:
                summary.skipped_no_chunks += 1
                continue

            existing_vec_ids = active_store.indexed_chunk_ids_for_document(
                db,
                document_id=doc_id,
            )
            missing_chunks = [c for c in chunks if c.id not in existing_vec_ids]
            if not missing_chunks:
                summary.skipped_already_indexed += 1
                continue

            owner_user_id = document.user_id
            missing_payload = [(c.id, c.chunk_text) for c in missing_chunks]

        # Step 3: Compute embeddings for missing chunks outside any SQLite transaction.
        try:
            vectors = active_embedder.embed_texts([text for _cid, text in missing_payload])
            if len(vectors) != len(missing_payload):
                raise RuntimeError(
                    f"Embedding count mismatch for document {doc_id}: "
                    f"expected {len(missing_payload)}, got {len(vectors)}"
                )
        except Exception as exc:
            logger.exception("Backfill embedding failed for document %s", doc_id)
            summary.failed_documents[doc_id] = str(exc)
            continue

        # Step 4: Insert missing vector rows in a short atomic SQLite transaction.
        try:
            with session_factory() as db:
                current_doc = db.scalar(select(Document).where(Document.id == doc_id))
                if current_doc is None or current_doc.processing_status != "COMPLETED":
                    continue

                # Re-check inside transaction in case another run indexed it meanwhile.
                already_indexed = active_store.indexed_chunk_ids_for_document(
                    db,
                    document_id=doc_id,
                )
                vector_items = [
                    VectorChunkInput(
                        chunk_id=chunk_id,
                        document_id=doc_id,
                        user_id=owner_user_id,
                        embedding=vec,
                    )
                    for (chunk_id, _text), vec in zip(missing_payload, vectors)
                    if chunk_id not in already_indexed
                ]
                if not vector_items:
                    summary.skipped_already_indexed += 1
                    continue

                inserted = active_store.insert_chunks_batch(
                    db,
                    vector_items,
                    replace_existing=False,
                )
                db.commit()
                summary.indexed_documents += 1
                summary.indexed_chunks += inserted
        except Exception as exc:
            logger.exception("Backfill vector persistence failed for document %s", doc_id)
            summary.failed_documents[doc_id] = str(exc)

    return summary


if __name__ == "__main__":
    result = backfill_missing_document_embeddings()
    print(json.dumps(asdict(result), indent=2))
