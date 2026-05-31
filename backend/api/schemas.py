"""Pydantic request/response models for the YouTube Script Studio API.

These schemas form the HTTP contract between the Next.js frontend and the
FastAPI backend. They intentionally depend only on light modules
(:mod:`backend.db` enums) so importing this module never touches the network
or any API keys.

JSON columns persisted as strings in the DB (e.g. research sources, script
scorecards) are surfaced here as parsed ``list`` / ``dict`` structures; the
routers do the (de)serialization via ``backend.db.loads_json``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from backend.db import MessageRole, ProjectStatus, ScriptStage, ScriptStatus


class ORMModel(BaseModel):
    """Base for response models read directly from SQLModel ORM objects."""

    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------- #
# Projects
# --------------------------------------------------------------------------- #
class ProjectIn(BaseModel):
    """Payload to create a project."""

    title: str = Field(min_length=1)
    niche: Optional[str] = None
    notes: Optional[str] = None
    status: Optional[ProjectStatus] = None


class ProjectUpdate(BaseModel):
    """Partial update payload for a project (all fields optional)."""

    title: Optional[str] = None
    niche: Optional[str] = None
    notes: Optional[str] = None
    status: Optional[ProjectStatus] = None


class ProjectOut(ORMModel):
    """Project as returned by the API."""

    id: int
    title: str
    niche: Optional[str] = None
    status: ProjectStatus
    notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime


# --------------------------------------------------------------------------- #
# Idea chat
# --------------------------------------------------------------------------- #
class IdeaMessageIn(BaseModel):
    """A single user message posted to the idea chat."""

    content: str = Field(min_length=1)


class IdeaMessageOut(ORMModel):
    """A persisted idea-chat message."""

    id: int
    project_id: int
    role: MessageRole
    content: str
    created_at: datetime


# --------------------------------------------------------------------------- #
# Research
# --------------------------------------------------------------------------- #
class ResearchRequest(BaseModel):
    """Request to run the research pipeline for a project."""

    brief: Optional[str] = Field(
        default=None,
        description="Override brief; defaults to the project's notes/title.",
    )
    depth: Literal["quick", "full", "deep"] = "full"


class ResearchDocOut(ORMModel):
    """A persisted research document (metadata view)."""

    id: int
    project_id: int
    query: str
    provider: Optional[str] = None
    content: str = ""
    created_at: datetime


class ResearchResponse(BaseModel):
    """Response after running research: the saved doc id + full result."""

    doc_id: int
    result: Dict[str, Any]


# --------------------------------------------------------------------------- #
# Competitor analysis
# --------------------------------------------------------------------------- #
class AnalyzeRequest(BaseModel):
    """Request to analyse one or more competitor YouTube videos."""

    urls: List[str] = Field(min_length=1, description="Competitor video URLs.")
    seconds: Optional[float] = Field(
        default=None,
        description="Optional known duration (s) used for fps-budget context.",
    )


class CompetitorVideoOut(ORMModel):
    """A persisted competitor-video analysis (metadata view)."""

    id: int
    project_id: int
    url: str
    title: Optional[str] = None
    duration_s: Optional[int] = None
    created_at: datetime


class AnalyzeResponse(BaseModel):
    """Response after analysis: the synthesised niche profile + saved rows."""

    niche_profile: Dict[str, Any]
    videos: List[CompetitorVideoOut]


# --------------------------------------------------------------------------- #
# Scripts
# --------------------------------------------------------------------------- #
class ScriptRequest(BaseModel):
    """Request to run the scriptwriter pipeline for a project."""

    title: Optional[str] = None
    brief: Optional[str] = Field(
        default=None,
        description="Override topic; defaults to the project's title.",
    )
    extra_instructions: Optional[str] = None


class ScriptOut(ORMModel):
    """A script belonging to a project."""

    id: int
    project_id: int
    title: str
    status: ScriptStatus
    created_at: datetime
    updated_at: datetime


class ScriptVersionOut(BaseModel):
    """A single pipeline-stage version of a script."""

    id: int
    script_id: int
    stage: ScriptStage
    content: str = ""
    scorecard: Optional[Dict[str, Any]] = None
    created_at: datetime


class ScriptVersionsResponse(BaseModel):
    """All versions of a script plus the latest scorecard."""

    script_id: int
    versions: List[ScriptVersionOut]
    scorecard: Optional[Dict[str, Any]] = None


__all__ = [
    "ProjectIn",
    "ProjectUpdate",
    "ProjectOut",
    "IdeaMessageIn",
    "IdeaMessageOut",
    "ResearchRequest",
    "ResearchDocOut",
    "ResearchResponse",
    "AnalyzeRequest",
    "CompetitorVideoOut",
    "AnalyzeResponse",
    "ScriptRequest",
    "ScriptOut",
    "ScriptVersionOut",
    "ScriptVersionsResponse",
]
