"""SQLModel engine + session management for YouTube Script Studio.

The engine is created lazily so this module imports without network access,
API keys, or even a present ``backend.config`` (it falls back to the
``DATABASE_URL`` env var or a local SQLite default). The SQLite parent
directory (e.g. ``./data``) is created automatically before the engine is
built.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Iterator, Optional

from sqlmodel import Session, SQLModel, create_engine

_DEFAULT_DATABASE_URL = "sqlite:///./data/app.db"

# Module-level singleton engine; built on first use via ``get_engine()``.
_engine: Optional[Any] = None


def _resolve_database_url() -> str:
    """Resolve the database URL from config, env, or the local default.

    Order of precedence:
    1. ``backend.config.get_settings().DATABASE_URL`` (imported lazily).
    2. ``DATABASE_URL`` environment variable.
    3. A local SQLite default (``sqlite:///./data/app.db``).
    """
    try:  # Lazy import: keeps this module importable before config exists.
        from backend.config import get_settings

        url = getattr(get_settings(), "DATABASE_URL", None)
        if url:
            return str(url)
    except Exception:
        # Config not available yet (another agent owns it) or misconfigured;
        # fall through to env / default so imports never fail.
        pass
    return os.getenv("DATABASE_URL", _DEFAULT_DATABASE_URL)


def _ensure_sqlite_parent_dir(url: str) -> None:
    """Ensure the parent directory of a SQLite file-backed URL exists."""
    prefix = "sqlite:///"
    if not url.startswith(prefix):
        return
    db_path = url[len(prefix):]
    if not db_path or db_path == ":memory:":
        return
    parent = Path(db_path).expanduser().parent
    if str(parent):
        parent.mkdir(parents=True, exist_ok=True)


def get_engine() -> Any:
    """Return the process-wide SQLModel engine, creating it on first call."""
    global _engine
    if _engine is None:
        url = _resolve_database_url()
        _ensure_sqlite_parent_dir(url)
        connect_args = (
            {"check_same_thread": False} if url.startswith("sqlite") else {}
        )
        _engine = create_engine(url, echo=False, connect_args=connect_args)
    return _engine


def init_db() -> None:
    """Create all tables. Safe to call repeatedly (idempotent)."""
    # Import models so their tables are registered on SQLModel.metadata.
    from . import models  # noqa: F401

    SQLModel.metadata.create_all(get_engine())


def get_session() -> Iterator[Session]:
    """FastAPI dependency yielding a database Session.

    Usage::

        from fastapi import Depends
        from backend.db import get_session

        @app.get("/projects")
        def list_projects(session: Session = Depends(get_session)):
            ...
    """
    with Session(get_engine()) as session:
        yield session


def __getattr__(name: str) -> Any:
    """Lazily expose ``engine`` as a module attribute without eager creation."""
    if name == "engine":
        return get_engine()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


if __name__ == "__main__":  # pragma: no cover - manual smoke test
    init_db()
    print(f"Initialized DB at: {_resolve_database_url()}")
