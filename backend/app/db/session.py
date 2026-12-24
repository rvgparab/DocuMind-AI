"""SQLAlchemy engine, SQLite PRAGMA configuration, and session management."""

from collections.abc import Generator
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings


def _prepare_sqlite_directory(database_url: str) -> None:
    """Create the parent directory for a file-backed SQLite database if needed."""
    url = make_url(database_url)
    if url.drivername.startswith("sqlite") and url.database and url.database != ":memory:":
        db_path = Path(url.database)
        db_path.parent.mkdir(parents=True, exist_ok=True)


def _create_database_engine():
    """Create the SQLAlchemy engine with SQLite-safe settings."""
    if not settings.is_sqlite:
        raise ValueError(
            "DocuMind AI requires SQLite as its relational database. "
            "Check DATABASE_URL in your environment configuration."
        )

    _prepare_sqlite_directory(settings.database_url)

    # check_same_thread=False lets FastAPI request threads use SQLAlchemy's pool safely.
    db_engine = create_engine(
        settings.database_url,
        connect_args={"check_same_thread": False},
        echo=False,
        future=True,
    )

    @event.listens_for(db_engine, "connect")
    def _configure_sqlite_connection(dbapi_connection, _connection_record) -> None:
        """Enforce required SQLite PRAGMAs on every newly opened connection."""
        cursor = dbapi_connection.cursor()
        try:
            # Set busy timeout first so brief concurrent reads/writes do not fail immediately.
            cursor.execute(f"PRAGMA busy_timeout = {int(settings.sqlite_busy_timeout_ms)}")
            # SQLite disables foreign-key checks per connection by default.
            cursor.execute("PRAGMA foreign_keys = ON")
            # WAL mode allows concurrent readers alongside a single writer.
            cursor.execute("PRAGMA journal_mode = WAL")
            # NORMAL sync pairs safely and efficiently with WAL mode.
            cursor.execute("PRAGMA synchronous = NORMAL")
        finally:
            cursor.close()

        # Load sqlite-vec only when configured, and always disable extension loading immediately after.
        if settings.vector_backend.strip().lower() == "sqlite-vec":
            import sqlite_vec

            dbapi_connection.enable_load_extension(True)
            try:
                sqlite_vec.load(dbapi_connection)
            finally:
                dbapi_connection.enable_load_extension(False)

    return db_engine


engine = _create_database_engine()

SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


def get_db() -> Generator[Session, None, None]:
    """Yield a short-lived SQLAlchemy session per FastAPI request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_connection() -> dict[str, Any]:
    """Run a lightweight SQLite connectivity and configuration check."""
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
        foreign_keys_enabled = bool(connection.execute(text("PRAGMA foreign_keys")).scalar())
        journal_mode = str(connection.execute(text("PRAGMA journal_mode")).scalar() or "").lower()

    return {
        "connected": True,
        "dialect": engine.dialect.name,
        "foreign_keys_enabled": foreign_keys_enabled,
        "journal_mode": journal_mode,
    }


def check_vector_table_ready() -> dict[str, Any]:
    """Verify the configured SQLite vector table exists and responds to queries."""
    backend_name = settings.vector_backend.strip().lower()
    target_table = "vec_chunks" if backend_name == "sqlite-vec" else "chunk_embeddings"
    with engine.connect() as connection:
        found = connection.execute(
            text(
                "SELECT name FROM sqlite_master "
                "WHERE type IN ('table', 'view') AND name = :table_name"
            ),
            {"table_name": target_table},
        ).scalar()
        if found != target_table:
            return {"ready": False, "backend": backend_name}
        # Probe virtual/regular table access cleanly inside sqlite_vec context.
        connection.execute(text(f"SELECT count(*) FROM {target_table} LIMIT 1")).scalar()

    return {"ready": True, "backend": backend_name}
