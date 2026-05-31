"""Database layer for YouTube Script Studio.

Exposes the SQLModel engine/session utilities, the table models, and the
repository helpers. Imports are safe without network access, API keys, or a
present ``backend.config`` (the engine resolves its URL lazily).

Typical usage::

    from backend.db import init_db, get_session, Project

    init_db()  # create tables on startup

The ``engine`` is exposed lazily as a module attribute (``backend.db.engine``)
to avoid building it at import time.
"""
from __future__ import annotations

from typing import Any

from .engine import get_engine, get_session, init_db
from .models import (
    CompetitorVideo,
    IdeaMessage,
    MessageRole,
    Project,
    ProjectStatus,
    ResearchDoc,
    Script,
    ScriptStage,
    ScriptStatus,
    ScriptVersion,
)
from .repository import (
    add_idea_message,
    add_script_version,
    create_project,
    create_script,
    dumps_json,
    get_project,
    list_idea_messages,
    list_projects,
    list_script_versions,
    loads_json,
    save_competitor_video,
    save_research_doc,
)


def __getattr__(name: str) -> Any:
    """Lazily expose the singleton ``engine`` without eager construction."""
    if name == "engine":
        return get_engine()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    # engine / session
    "get_engine",
    "get_session",
    "init_db",
    "engine",
    # models
    "Project",
    "IdeaMessage",
    "ResearchDoc",
    "CompetitorVideo",
    "Script",
    "ScriptVersion",
    "ProjectStatus",
    "MessageRole",
    "ScriptStatus",
    "ScriptStage",
    # repository helpers
    "create_project",
    "list_projects",
    "get_project",
    "add_idea_message",
    "list_idea_messages",
    "save_research_doc",
    "save_competitor_video",
    "create_script",
    "add_script_version",
    "list_script_versions",
    "dumps_json",
    "loads_json",
]
