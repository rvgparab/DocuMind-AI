"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Central configuration for the DocuMind AI backend.

    Values are read from environment variables or a local `.env` file
    inside the `backend/` directory.
    """

    app_name: str = "DocuMind AI"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"

    # Permanent primary relational database (SQLite)
    database_url: str = "sqlite:///./data/documind.db"
    sqlite_busy_timeout_ms: int = 5000

    # Comma-separated list of frontend origins allowed to call the API (no wildcards with credentials)
    cors_origins: str = (
        "http://localhost:5173,http://localhost:5174,"
        "http://127.0.0.1:5173,http://127.0.0.1:5174"
    )

    # Cookie-based session and CSRF protection settings
    session_cookie_name: str = "documind_session"
    csrf_cookie_name: str = "documind_csrf"
    csrf_header_name: str = "X-CSRF-Token"
    session_expire_hours: int = 24
    cookie_secure: bool | None = None
    cookie_samesite: str = "lax"

    # Thread-safe in-memory rate limiting (single-process Windows deployment)
    rate_limit_enabled: bool = True
    rate_limit_window_seconds: int = 60
    rate_limit_auth_requests: int = 20
    rate_limit_upload_requests: int = 20
    rate_limit_chat_requests: int = 20
    rate_limit_reports_requests: int = 10

    # Local filesystem storage and document processing limits (8 GB DDR4 RAM CPU-first budget)
    storage_path: str = "../storage"
    max_upload_size_mb: int = 25
    max_pdf_pages: int = 500
    max_extracted_chars_per_doc: int = 2_000_000
    chunk_size_chars: int = 1000
    chunk_overlap_chars: int = 150
    processing_max_attempts: int = 2
    processing_poll_interval_seconds: float = 0.5

    # Phase 5 local RAG, embedding, vector storage, and LLM settings (8 GB DDR4 RAM CPU-first budget)
    model_provider: str = "ollama"
    model_name: str = "qwen2.5:1.5b"
    ollama_base_url: str = "http://localhost:11434"
    llm_timeout_seconds: float = 60.0
    llm_temperature: float = 0.1
    llm_max_tokens: int = 384
    llm_num_ctx: int = 2048
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dimensions: int = 384
    embedding_batch_size: int = 16
    embedding_cache_dir: str | None = "./model_cache"
    hf_hub_offline: bool = False
    vector_backend: str = "sqlite-vec"
    rag_top_k: int = 5
    rag_similarity_threshold: float = 0.35
    rag_max_context_chunks: int = 4

    # Phase 9 research report limits (8 GB DDR4 RAM CPU-first budget)
    report_max_documents: int = 10
    report_max_sections: int = 3
    report_max_attempts: int = 2

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins cleanly and forbid wildcard origins."""
        origins: list[str] = []
        for raw_origin in self.cors_origins.split(","):
            origin = raw_origin.strip().rstrip("/")
            if not origin:
                continue
            if origin == "*":
                raise ValueError(
                    "Wildcard CORS origin '*' cannot be used when allow_credentials=True"
                )
            if origin not in origins:
                origins.append(origin)
        return origins

    @property
    def is_sqlite(self) -> bool:
        """Confirm whether the configured database URL targets SQLite."""
        return self.database_url.startswith("sqlite")

    @property
    def is_production(self) -> bool:
        """Return True when running in production mode."""
        return self.app_env.strip().lower() == "production"

    @property
    def cookie_secure_effective(self) -> bool:
        """Use Secure cookies in production by default; allow HTTP localhost in dev/test."""
        if self.cookie_secure is not None:
            return self.cookie_secure
        return self.is_production

    def validate_production_readiness(self) -> None:
        """Fail fast if unsafe development settings are active under APP_ENV=production."""
        if not self.is_sqlite:
            raise ValueError("DocuMind AI requires SQLite as its permanent primary database")

        samesite = self.cookie_samesite.strip().lower()
        if samesite not in {"lax", "strict", "none"}:
            raise ValueError("COOKIE_SAMESITE must be one of: lax, strict, none")

        if samesite == "none" and not self.cookie_secure_effective:
            raise ValueError("COOKIE_SAMESITE=none requires Secure cookies")

        if not self.is_production:
            return

        origins = self.cors_origins_list
        if not origins:
            raise ValueError(
                "CORS_ORIGINS must define at least one explicit HTTPS origin in production"
            )
        for origin in origins:
            parsed = urlparse(origin)
            if parsed.scheme != "https":
                raise ValueError(
                    f"Production CORS origin '{origin}' must use https://"
                )
            if (parsed.hostname or "").lower() in {"localhost", "127.0.0.1", "::1"}:
                raise ValueError(
                    f"Localhost CORS origin '{origin}' is not permitted in production"
                )

        if not self.cookie_secure_effective:
            raise ValueError("COOKIE_SECURE cannot be false when APP_ENV=production")

        if self.model_provider.strip().lower() == "mock":
            raise ValueError("MODEL_PROVIDER=mock cannot be used when APP_ENV=production")

        if not self.rate_limit_enabled:
            raise ValueError("RATE_LIMIT_ENABLED must be true when APP_ENV=production")

        if self.session_expire_hours < 1:
            raise ValueError("SESSION_EXPIRE_HOURS must be at least 1 in production")

        if self.sqlite_busy_timeout_ms < 1000:
            raise ValueError("SQLITE_BUSY_TIMEOUT_MS must be at least 1000 ms in production")

    @property
    def session_max_age_seconds(self) -> int:
        """Session lifetime in seconds for cookie Max-Age."""
        return max(60, self.session_expire_hours * 3600)

    @property
    def max_upload_size_bytes(self) -> int:
        """Maximum allowed PDF upload size in bytes."""
        return max(1, self.max_upload_size_mb) * 1024 * 1024

    @property
    def resolved_embedding_cache_dir(self) -> str | None:
        """Resolve EMBEDDING_CACHE_DIR reliably relative to the backend root."""
        if not self.embedding_cache_dir:
            return None
        path = Path(self.embedding_cache_dir)
        if not path.is_absolute():
            path = (BACKEND_DIR / path).resolve()
        return str(path)


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance so `.env` is read once at startup."""
    return Settings()


settings = get_settings()
