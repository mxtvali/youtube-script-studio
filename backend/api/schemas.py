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
# Channel DNA
# --------------------------------------------------------------------------- #
class ChannelDNAOut(BaseModel):
    """The distilled creative DNA for a project (list fields default empty)."""

    project_id: int
    niche: Optional[str] = None
    angle: Optional[str] = None
    audience: Optional[str] = None
    tone: Optional[str] = None
    summary: Optional[str] = None
    hooks_that_work: List[str] = Field(default_factory=list)
    gaps_to_exploit: List[str] = Field(default_factory=list)
    audience_promises: List[str] = Field(default_factory=list)
    recurring_beats: List[str] = Field(default_factory=list)
    pacing: List[str] = Field(default_factory=list)
    competitor_titles: List[str] = Field(default_factory=list)
    competitor_handles: List[str] = Field(default_factory=list)
    updated_at: Optional[datetime] = None


class ChannelDNAPatch(BaseModel):
    """Partial update for a project's Channel DNA (all fields optional)."""

    niche: Optional[str] = None
    angle: Optional[str] = None
    audience: Optional[str] = None
    tone: Optional[str] = None
    summary: Optional[str] = None
    hooks_that_work: Optional[List[str]] = None
    gaps_to_exploit: Optional[List[str]] = None
    audience_promises: Optional[List[str]] = None
    recurring_beats: Optional[List[str]] = None
    pacing: Optional[List[str]] = None
    competitor_titles: Optional[List[str]] = None
    competitor_handles: Optional[List[str]] = None


class IdeaFinalizeResult(BaseModel):
    """Result of locking in the idea: the auto-filled DNA + advanced project."""

    dna: ChannelDNAOut
    project: ProjectOut
    llm_used: bool = False
    note: Optional[str] = None


# --------------------------------------------------------------------------- #
# Settings / router configuration
# --------------------------------------------------------------------------- #
class ProviderSetting(BaseModel):
    """Inbound provider config (base URL + optional API key)."""

    base_url: Optional[str] = None
    api_key: Optional[str] = None


class ProviderView(BaseModel):
    """Outbound provider config (key is masked to a boolean)."""

    base_url: Optional[str] = None
    has_key: bool = False


class SettingsPayload(BaseModel):
    """Inbound settings update from the Settings page."""

    default_provider: Optional[str] = None
    default_model: Optional[str] = None
    roles: Dict[str, str] = Field(default_factory=dict)
    providers: Dict[str, ProviderSetting] = Field(default_factory=dict)


class SettingsView(BaseModel):
    """Outbound effective settings (API keys masked)."""

    default_provider: Optional[str] = None
    default_model: Optional[str] = None
    roles: Dict[str, str] = Field(default_factory=dict)
    providers: Dict[str, ProviderView] = Field(default_factory=dict)
    available_roles: List[str] = Field(default_factory=list)


class RoleTestRequest(BaseModel):
    """Request to ping a role (or an explicit model ref) for reachability."""

    role: str = "idea"
    model_ref: Optional[str] = None


class RoleTestResult(BaseModel):
    """Outcome of a role connectivity probe."""

    ok: bool
    role: str
    model_ref: Optional[str] = None
    provider: Optional[str] = None
    model: Optional[str] = None
    latency_ms: Optional[int] = None
    sample: Optional[str] = None
    error: Optional[str] = None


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


class ResearchSourceOut(BaseModel):
    """A single research source (a URL with an optional title)."""

    url: str
    title: Optional[str] = None


class ResearchResultOut(BaseModel):
    """Structured research result rendered by the Research stage."""

    id: int
    project_id: int
    query: str
    provider: Optional[str] = None
    summary: str = ""
    key_facts: List[str] = Field(default_factory=list)
    angles: List[str] = Field(default_factory=list)
    sources: List[ResearchSourceOut] = Field(default_factory=list)
    created_at: datetime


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


class NicheProfileOut(BaseModel):
    """The synthesized competitor / niche DNA (all list fields default empty)."""

    hooks_that_work: List[str] = Field(default_factory=list)
    pacing: List[str] = Field(default_factory=list)
    recurring_beats: List[str] = Field(default_factory=list)
    visual_patterns: List[str] = Field(default_factory=list)
    audience_promises: List[str] = Field(default_factory=list)
    gaps_to_exploit: List[str] = Field(default_factory=list)


class NicheAnalyzeOut(BaseModel):
    """Competitor stage payload: the niche profile + the analyzed videos."""

    niche_profile: Optional[NicheProfileOut] = None
    videos: List[CompetitorVideoOut] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# Competitor channel title parsing
# --------------------------------------------------------------------------- #
class CompetitorTitlesRequest(BaseModel):
    """Request to parse recent video titles from competitor channels."""

    handles: List[str] = Field(
        min_length=1,
        description="Channel handles (@name) or full channel/video URLs.",
    )
    limit: int = Field(default=15, ge=1, le=60)
    save_to_dna: bool = True


class CompetitorTitleItem(BaseModel):
    """A single parsed video title."""

    title: str
    url: Optional[str] = None
    views: Optional[int] = None


class CompetitorChannelOut(BaseModel):
    """Parsed titles (or an error) for one competitor channel."""

    handle: str
    url: Optional[str] = None
    titles: List[CompetitorTitleItem] = Field(default_factory=list)
    error: Optional[str] = None


class CompetitorTitlesResponse(BaseModel):
    """Aggregate response for a competitor-titles request."""

    channels: List[CompetitorChannelOut] = Field(default_factory=list)
    all_titles: List[str] = Field(default_factory=list)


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


class ScriptSaveRequest(BaseModel):
    """Payload to save an edited script as a new final version."""

    content: str = ""


class ScriptWithVersionsOut(ORMModel):
    """A script plus all of its stage versions and the latest scorecard."""

    id: int
    project_id: int
    title: str
    status: ScriptStatus
    versions: List[ScriptVersionOut] = Field(default_factory=list)
    scorecard: Optional[Dict[str, Any]] = None
    created_at: datetime
    updated_at: datetime


__all__ = [
    "ProjectIn",
    "ProjectUpdate",
    "ProjectOut",
    "IdeaMessageIn",
    "IdeaMessageOut",
    "ChannelDNAOut",
    "ChannelDNAPatch",
    "IdeaFinalizeResult",
    "ProviderSetting",
    "ProviderView",
    "SettingsPayload",
    "SettingsView",
    "RoleTestRequest",
    "RoleTestResult",
    "ResearchRequest",
    "ResearchDocOut",
    "ResearchResponse",
    "ResearchSourceOut",
    "ResearchResultOut",
    "AnalyzeRequest",
    "CompetitorVideoOut",
    "AnalyzeResponse",
    "NicheProfileOut",
    "NicheAnalyzeOut",
    "CompetitorTitlesRequest",
    "CompetitorTitleItem",
    "CompetitorChannelOut",
    "CompetitorTitlesResponse",
    "ScriptRequest",
    "ScriptOut",
    "ScriptVersionOut",
    "ScriptVersionsResponse",
    "ScriptSaveRequest",
    "ScriptWithVersionsOut",
]
