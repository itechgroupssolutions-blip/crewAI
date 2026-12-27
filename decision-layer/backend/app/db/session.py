"""Database session management.

A single engine per process (SQLite for local/dev/tests, Postgres in
production). The FastAPI dependency yields a per-request session.
"""

from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

_settings = get_settings()

_url = _settings.database_url
_is_sqlite = _url.startswith("sqlite")
_engine = create_engine(
    _url,
    connect_args={"check_same_thread": False} if _is_sqlite else {},
    pool_pre_ping=True,
)

if _is_sqlite:
    # Enforce foreign keys in SQLite (Postgres enforces them natively)
    @event.listens_for(_engine, "connect")
    def _enable_sqlite_fks(dbapi_conn, _record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        # Generous busy timeout so parallel task execution does not lock out
        cursor.execute("PRAGMA busy_timeout=10000")
        cursor.close()

_SessionFactory = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = _SessionFactory()
    try:
        yield db
        db.commit()
    finally:
        db.close()


def init_db() -> None:
    """Create tables for local/dev/test databases.

    In production the Supabase migration (database/migrations/0001_foundation.sql)
    is the canonical schema; this is only a convenience for SQLite.
    """
    from app.db.models import Base

    Base.metadata.create_all(_engine)
