"""WAL-safe SQLite maintenance, integrity verification, statistics, and online backup CLI."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import sys

from sqlalchemy.engine import make_url

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings  # noqa: E402

_TRACKED_TABLES = (
    "users",
    "auth_sessions",
    "documents",
    "document_pages",
    "document_chunks",
    "conversations",
    "conversation_documents",
    "messages",
    "citations",
    "processing_jobs",
    "vec_chunks",
)


@dataclass(frozen=True)
class DatabaseVerificationReport:
    """Structured result of verifying SQLite PRAGMAs, integrity, foreign keys, and stats."""

    db_path: Path
    journal_mode: str
    foreign_keys_enabled: bool
    integrity_ok: bool
    integrity_messages: list[str]
    foreign_key_violations: int
    db_size_bytes: int
    wal_size_bytes: int
    table_counts: dict[str, int]
    active_sessions: int


def resolve_sqlite_db_path(database_url: str | None = None) -> Path:
    """Resolve the filesystem path for a file-backed SQLite URL relative to backend/."""
    raw_url = database_url or settings.database_url
    parsed = make_url(raw_url)
    if not parsed.drivername.startswith("sqlite") or not parsed.database or parsed.database == ":memory:":
        raise ValueError("SQLite maintenance requires a file-backed SQLite DATABASE_URL")

    db_path = Path(parsed.database)
    if not db_path.is_absolute():
        db_path = (BACKEND_DIR / db_path).resolve()
    return db_path


def _open_sqlite_connection(db_path: Path, *, busy_timeout_ms: int | None = None) -> sqlite3.Connection:
    """Open sqlite3 connection with foreign keys, busy_timeout, and sqlite_vec loaded safely."""
    conn = sqlite3.connect(str(db_path), timeout=max(1.0, (busy_timeout_ms or settings.sqlite_busy_timeout_ms) / 1000.0))
    conn.execute(f"PRAGMA busy_timeout = {int(busy_timeout_ms or settings.sqlite_busy_timeout_ms)}")
    conn.execute("PRAGMA foreign_keys = ON")

    if settings.vector_backend.strip().lower() == "sqlite-vec":
        import sqlite_vec

        conn.enable_load_extension(True)
        try:
            sqlite_vec.load(conn)
        finally:
            conn.enable_load_extension(False)

    return conn


def verify_database(db_path: Path) -> DatabaseVerificationReport:
    """Run PRAGMA integrity_check, PRAGMA foreign_key_check, and gather table statistics."""
    if not db_path.exists() or not db_path.is_file():
        raise FileNotFoundError(f"SQLite database file not found: {db_path}")

    conn = _open_sqlite_connection(db_path)
    try:
        journal_mode = str(conn.execute("PRAGMA journal_mode").fetchone()[0] or "").lower()
        foreign_keys_enabled = bool(conn.execute("PRAGMA foreign_keys").fetchone()[0])

        integrity_rows = [str(row[0]) for row in conn.execute("PRAGMA integrity_check").fetchall()]
        integrity_ok = len(integrity_rows) == 1 and integrity_rows[0].lower() == "ok"

        fk_rows = conn.execute("PRAGMA foreign_key_check").fetchall()
        foreign_key_violations = len(fk_rows)

        existing_objects = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"
            ).fetchall()
        }

        table_counts: dict[str, int] = {}
        for table_name in _TRACKED_TABLES:
            if table_name in existing_objects:
                count = conn.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
                table_counts[table_name] = int(count)

        active_sessions = 0
        if "auth_sessions" in existing_objects:
            now_utc_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")
            row = conn.execute(
                "SELECT COUNT(*) FROM auth_sessions WHERE revoked_at IS NULL AND expires_at > ?",
                (now_utc_str,),
            ).fetchone()
            active_sessions = int(row[0]) if row else 0
    finally:
        conn.close()

    wal_path = Path(f"{db_path}-wal")
    return DatabaseVerificationReport(
        db_path=db_path,
        journal_mode=journal_mode,
        foreign_keys_enabled=foreign_keys_enabled,
        integrity_ok=integrity_ok,
        integrity_messages=integrity_rows,
        foreign_key_violations=foreign_key_violations,
        db_size_bytes=db_path.stat().st_size,
        wal_size_bytes=wal_path.stat().st_size if wal_path.exists() else 0,
        table_counts=table_counts,
        active_sessions=active_sessions,
    )


def create_hot_backup(
    source_db_path: Path,
    destination_path: Path,
    *,
    overwrite: bool = False,
) -> DatabaseVerificationReport:
    """Create a consistent WAL-safe SQLite backup using sqlite3.Connection.backup()."""
    if not source_db_path.exists() or not source_db_path.is_file():
        raise FileNotFoundError(f"Source SQLite database not found: {source_db_path}")

    resolved_source = source_db_path.resolve()
    resolved_dest = destination_path.resolve()
    if resolved_source == resolved_dest:
        raise ValueError("Backup destination must not be the same file as the source database")

    if resolved_dest.exists():
        if not overwrite:
            raise FileExistsError(
                f"Backup destination already exists (use --overwrite to replace): {resolved_dest}"
            )
        resolved_dest.unlink()

    resolved_dest.parent.mkdir(parents=True, exist_ok=True)

    source_conn = _open_sqlite_connection(resolved_source)
    dest_conn = sqlite3.connect(str(resolved_dest))
    try:
        # WAL-safe consistent snapshot including committed WAL frames.
        source_conn.backup(dest_conn)
    finally:
        dest_conn.close()
        source_conn.close()

    # Verify the backup itself passes integrity and foreign-key checks cleanly.
    return verify_database(resolved_dest)


def _default_backup_path() -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")
    return BACKEND_DIR / "backups" / f"documind_backup_{stamp}.db"


def _print_report(title: str, report: DatabaseVerificationReport) -> None:
    print(f"=== {title} ===")
    print(f"Database file     : {report.db_path}")
    print(f"Database size     : {report.db_size_bytes:,} bytes (WAL: {report.wal_size_bytes:,} bytes)")
    print(f"Journal mode      : {report.journal_mode}")
    print(f"Foreign keys      : {'ON' if report.foreign_keys_enabled else 'OFF'}")
    print(f"Integrity check   : {'OK' if report.integrity_ok else 'FAILED'} ({', '.join(report.integrity_messages)})")
    print(f"FK violations     : {report.foreign_key_violations}")
    if report.table_counts:
        print("Table counts      :")
        for table_name, count in report.table_counts.items():
            extra = f" (active: {report.active_sessions})" if table_name == "auth_sessions" else ""
            print(f"  - {table_name:<22} {count}{extra}")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="DocuMind AI WAL-safe SQLite verification and online backup utility."
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=None,
        help="Optional path to a SQLite database file (defaults to DATABASE_URL).",
    )
    mode_group = parser.add_mutually_exclusive_group(required=True)
    mode_group.add_argument(
        "--verify-only",
        action="store_true",
        help="Verify integrity, foreign keys, PRAGMAs, and print database statistics.",
    )
    mode_group.add_argument(
        "--backup",
        nargs="?",
        const="__AUTO__",
        default=None,
        metavar="OUTPUT_PATH",
        help="Create a WAL-safe online backup (defaults to backend/backups/documind_backup_<utc>.db).",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Allow overwriting an existing backup file when explicitly requested.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        db_path = args.db.resolve() if args.db is not None else resolve_sqlite_db_path()
        report = verify_database(db_path)
        _print_report("SQLite Database Verification", report)

        if not report.integrity_ok or report.foreign_key_violations > 0:
            print("ERROR: Database integrity or foreign-key verification failed.", file=sys.stderr)
            return 1

        if args.verify_only:
            return 0

        dest_path = _default_backup_path() if args.backup == "__AUTO__" else Path(args.backup)
        backup_report = create_hot_backup(db_path, dest_path, overwrite=args.overwrite)
        _print_report("Verified WAL-Safe Hot Backup", backup_report)

        if not backup_report.integrity_ok or backup_report.foreign_key_violations > 0:
            print("ERROR: Backup verification failed.", file=sys.stderr)
            return 1

        return 0
    except (FileNotFoundError, FileExistsError, ValueError, sqlite3.Error, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
