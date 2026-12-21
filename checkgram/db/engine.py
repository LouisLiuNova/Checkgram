"""SQLite engine configuration with WAL mode and idempotent schema initialization."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, event
from sqlmodel import Session, SQLModel, create_engine, select

from .models import AppSettings, SchemaMigration, utc_now

CURRENT_SCHEMA_VERSION = 1
DB_FILENAME = "checkgram.db"


def create_db_engine(data_dir: Path) -> Engine:
    """Create a SQLite engine stored inside data_dir with WAL and foreign keys enabled."""
    data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        os.chmod(data_dir, 0o700)
    except OSError:
        pass
    db_path = data_dir / DB_FILENAME
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection: Any, _connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=5000")
        finally:
            cursor.close()

    return engine


def init_db(engine: Engine) -> None:
    """Create tables idempotently, record schema version, and ensure singleton settings."""
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        existing_version = session.exec(
            select(SchemaMigration).where(SchemaMigration.version == CURRENT_SCHEMA_VERSION)
        ).first()
        if existing_version is None:
            session.add(SchemaMigration(version=CURRENT_SCHEMA_VERSION, applied_at=utc_now()))
        settings = session.get(AppSettings, 1)
        if settings is None:
            session.add(AppSettings(id=1, updated_at=utc_now()))
        session.commit()

    db_url_path = engine.url.database
    if db_url_path and db_url_path != ":memory:":
        path = Path(db_url_path)
        for candidate in (path, Path(f"{path}-wal"), Path(f"{path}-shm")):
            if candidate.exists():
                try:
                    os.chmod(candidate, 0o600)
                except OSError:
                    pass
