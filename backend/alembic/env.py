"""Alembic migration environment configured for SQLite and SQLAlchemy Base."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, event, pool

from app import models  # noqa: F401 - ensures future ORM models register on Base.metadata
from app.core.config import settings
from app.db.base import Base
from app.db.session import _prepare_sqlite_directory

# Alembic Config object providing access to values in alembic.ini.
config = context.config

# Interpret the config file for Python logging.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Always use the configured application database URL instead of a hardcoded ini value.
config.set_main_option("sqlalchemy.url", settings.database_url)

target_metadata = Base.metadata


def include_object(_object, name, type_, reflected, _compare_to):
    """Exclude sqlite-vec virtual and shadow tables from Alembic autogenerate diffs."""
    if type_ == "table" and reflected and name and (name == "vec_chunks" or name.startswith("vec_chunks_")):
        return False
    return True


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode using SQLite batch rendering."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
        compare_type=True,
        include_object=include_object,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode with SQLite batch mode and PRAGMA settings."""
    _prepare_sqlite_directory(settings.database_url)

    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    @event.listens_for(connectable, "connect")
    def _configure_sqlite_migration_connection(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute(f"PRAGMA busy_timeout = {int(settings.sqlite_busy_timeout_ms)}")
            cursor.execute("PRAGMA foreign_keys = ON")
        finally:
            cursor.close()

        # Load sqlite-vec securely during migrations and disable extension loading right after.
        if settings.vector_backend.strip().lower() == "sqlite-vec":
            import sqlite_vec

            dbapi_connection.enable_load_extension(True)
            try:
                sqlite_vec.load(dbapi_connection)
            finally:
                dbapi_connection.enable_load_extension(False)

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
            compare_type=True,
            include_object=include_object,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
