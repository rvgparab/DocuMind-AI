"""CPU-friendly embedding provider backed by fastembed (BAAI/bge-small-en-v1.5)."""

from collections.abc import Sequence
import logging
from pathlib import Path
import threading
from typing import Any, Protocol

from fastapi import status
import numpy as np

from app.core.config import settings
from app.core.exceptions import AppException

logger = logging.getLogger(__name__)


class EmbeddingError(AppException):
    """Raised when embedding model loading or inference fails."""

    def __init__(self, message: str) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="EMBEDDING_UNAVAILABLE",
            message=message,
        )


class EmbeddingProvider(Protocol):
    """Protocol implemented by embedding providers for indexing and query encoding."""

    @property
    def model_name(self) -> str: ...

    @property
    def dimensions(self) -> int: ...

    def embed_texts(self, texts: Sequence[str], batch_size: int | None = None) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class FastEmbedEmbeddingProvider:
    """Lazy-loading fastembed ONNX embedding provider calibrated for 8 GB DDR4 RAM CPU execution."""

    def __init__(
        self,
        *,
        model_name: str | None = None,
        dimensions: int | None = None,
        batch_size: int | None = None,
        cache_dir: str | None = None,
        local_files_only: bool | None = None,
    ) -> None:
        self._model_name = model_name or settings.embedding_model
        self._dimensions = dimensions or settings.embedding_dimensions
        self._batch_size = max(1, batch_size or settings.embedding_batch_size)
        self._cache_dir = (
            cache_dir if cache_dir is not None else settings.resolved_embedding_cache_dir
        )
        self._local_files_only = (
            local_files_only if local_files_only is not None else settings.hf_hub_offline
        )
        self._lock = threading.Lock()
        self._model: Any = None

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def _get_model(self) -> Any:
        """Lazily load and cache the fastembed TextEmbedding model instance."""
        if self._model is not None:
            return self._model

        with self._lock:
            if self._model is not None:
                return self._model
            try:
                from fastembed import TextEmbedding

                init_kwargs: dict[str, Any] = {"model_name": self._model_name}
                if self._cache_dir:
                    Path(self._cache_dir).mkdir(parents=True, exist_ok=True)
                    init_kwargs["cache_dir"] = self._cache_dir
                if self._local_files_only:
                    init_kwargs["local_files_only"] = True
                logger.info("Lazily loading fastembed embedding model '%s'", self._model_name)
                self._model = TextEmbedding(**init_kwargs)
                return self._model
            except Exception as exc:
                logger.exception("Failed to load fastembed model '%s'", self._model_name)
                raise EmbeddingError(
                    f"Unable to load embedding model '{self._model_name}': {exc}"
                ) from exc

    def _normalize_vector(self, raw_vector: Any) -> list[float]:
        """Validate dimensions and return an L2-normalized float list."""
        arr = np.asarray(raw_vector, dtype=np.float32)
        if arr.ndim != 1 or arr.shape[0] != self._dimensions:
            raise EmbeddingError(
                f"Expected {self._dimensions}-dimensional embedding, got shape {arr.shape}"
            )
        if not np.all(np.isfinite(arr)):
            raise EmbeddingError("Embedding output contained non-finite values")

        norm = float(np.linalg.norm(arr))
        if norm <= 0.0:
            raise EmbeddingError("Embedding output had zero L2 norm")

        normalized = arr / norm
        return [float(value) for value in normalized.tolist()]

    def embed_texts(self, texts: Sequence[str], batch_size: int | None = None) -> list[list[float]]:
        """Generate normalized 384-d embeddings for a sequence of texts in bounded batches."""
        text_list = list(texts)
        if not text_list:
            return []

        effective_batch = max(1, batch_size or self._batch_size)
        model = self._get_model()
        try:
            raw_vectors = list(model.embed(text_list, batch_size=effective_batch))
        except EmbeddingError:
            raise
        except Exception as exc:
            logger.exception("Embedding generation failed for %d text(s)", len(text_list))
            raise EmbeddingError(f"Embedding generation failed: {exc}") from exc

        if len(raw_vectors) != len(text_list):
            raise EmbeddingError(
                f"Embedding count mismatch: expected {len(text_list)}, got {len(raw_vectors)}"
            )

        return [self._normalize_vector(vec) for vec in raw_vectors]

    def embed_query(self, text: str) -> list[float]:
        """Generate a normalized 384-d embedding for a single non-empty search query."""
        cleaned = (text or "").strip()
        if not cleaned:
            raise ValueError("Query text must not be empty")
        return self.embed_texts([cleaned], batch_size=1)[0]


embedding_provider = FastEmbedEmbeddingProvider()


def get_embedding_provider() -> FastEmbedEmbeddingProvider:
    """Return the shared lazy-loading embedding provider instance."""
    return embedding_provider
