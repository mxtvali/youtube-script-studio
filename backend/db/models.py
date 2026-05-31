"""SQLModel table models for YouTube Script Studio.

Every model in this module imports without network access or API keys. JSON
payloads are persisted as TEXT columns suffixed with ``_json`` (each stores a
JSON *string*); use the ``dumps_json`` / ``loads_json`` helpers in
``backend.db.repository`` to (de)serialize them.

Status / stage fields use ``str`` enums so the stored value equals the enum
value (human-readable in the SQLite file).
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from sqlmodel import Field, SQLModel


def _utcnow() -> datetime:
    """Return the current naive UTC timestamp (used for column defaults)."""
    return datetime.utcnow()


class ProjectStatus(str, Enum):
    """Lifecycle stage of a project, mirroring the product flow."""

    idea = "idea"
    researching = "researching"
    analyzing = "analyzing"
    writing = "writing"
    done = "done"


class MessageRole(str, Enum):
    """Author role for a single idea-chat message."""

    user = "user"
    assistant = "assistant"


class ScriptStatus(str, Enum):
    """Lifecycle stage of a script."""

    draft = "draft"
    in_progress = "in_progress"
    final = "final"


class ScriptStage(str, Enum):
    """Scriptwriter pipeline stage for a single script version.

    Mirrors the pipeline: Архитектор → Сценарист → Линтер → Критик, plus a final polished stage.
    """

    architect = "architect"
    writer = "writer"
    linter = "linter"
    critic = "critic"
    final = "final"


class Project(SQLModel, table=True):
    """A single YouTube script project (the top-level unit of work)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    title: str = Field(index=True)
    niche: Optional[str] = Field(default=None)
    status: ProjectStatus = Field(default=ProjectStatus.idea)
    notes: Optional[str] = Field(default=None)
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)


class IdeaMessage(SQLModel, table=True):
    """A single message in a project's idea-chat transcript."""

    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    role: MessageRole = Field(default=MessageRole.user)
    content: str
    created_at: datetime = Field(default_factory=_utcnow)


class ResearchDoc(SQLModel, table=True):
    """Flexible research output (Gemini / Perplexity / etc.) for a project."""

    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    query: str
    provider: Optional[str] = Field(default=None)
    content: str = ""
    sources_json: Optional[str] = Field(default=None)
    created_at: datetime = Field(default_factory=_utcnow)


class CompetitorVideo(SQLModel, table=True):
    """A competitor YouTube video analyzed via two-pass Gemini multimodal."""

    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    url: str
    title: Optional[str] = Field(default=None)
    duration_s: Optional[int] = Field(default=None)
    pass1_json: Optional[str] = Field(default=None)
    pass2_json: Optional[str] = Field(default=None)
    niche_profile_json: Optional[str] = Field(default=None)
    created_at: datetime = Field(default_factory=_utcnow)


class Script(SQLModel, table=True):
    """A script belonging to a project; owns one or more versions."""

    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    title: str
    status: ScriptStatus = Field(default=ScriptStatus.draft)
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)


class ScriptVersion(SQLModel, table=True):
    """A single pipeline-stage version of a script."""

    id: Optional[int] = Field(default=None, primary_key=True)
    script_id: int = Field(foreign_key="script.id", index=True)
    stage: ScriptStage = Field(default=ScriptStage.architect)
    content: str = ""
    scorecard_json: Optional[str] = Field(default=None)
    created_at: datetime = Field(default_factory=_utcnow)


__all__ = [
    "ProjectStatus",
    "MessageRole",
    "ScriptStatus",
    "ScriptStage",
    "Project",
    "IdeaMessage",
    "ResearchDoc",
    "CompetitorVideo",
    "Script",
    "ScriptVersion",
]
