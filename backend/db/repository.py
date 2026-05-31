"""Small, focused repository helpers for common DB operations.

Each function takes an explicit SQLModel ``Session`` (obtain one via
``backend.db.get_session`` as a FastAPI dependency, or ``Session(get_engine())``
for scripts). Callers are responsible for the session lifecycle; these helpers
``commit`` and ``refresh`` writes so returned objects carry their generated ids.

JSON fields are stored as serialized strings via ``dumps_json`` and read back
with ``loads_json``.
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List, Optional, Union

from sqlmodel import Session, select

from .models import (
    ChannelDNA,
    CompetitorChannel,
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
    Setting,
)


# --------------------------------------------------------------------------- #
# JSON (de)serialization helpers
# --------------------------------------------------------------------------- #
def dumps_json(value: Any) -> Optional[str]:
    """Serialize a Python value to a compact JSON string, or ``None``.

    If ``value`` is already a ``str`` it is returned unchanged (assumed to be a
    pre-serialized JSON payload).
    """
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, default=str)


def loads_json(value: Optional[str]) -> Any:
    """Deserialize a JSON string back to Python; ``None``/empty -> ``None``."""
    if value is None or value == "":
        return None
    return json.loads(value)


def _touch_updated_at(obj: Any) -> None:
    """Refresh an object's ``updated_at`` timestamp if it has one."""
    if hasattr(obj, "updated_at"):
        obj.updated_at = datetime.utcnow()


def _persist(session: Session, obj: Any) -> Any:
    """Add, commit, and refresh a single object."""
    session.add(obj)
    session.commit()
    session.refresh(obj)
    return obj


# --------------------------------------------------------------------------- #
# Projects
# --------------------------------------------------------------------------- #
def create_project(
    session: Session,
    *,
    title: str,
    niche: Optional[str] = None,
    status: ProjectStatus = ProjectStatus.idea,
    notes: Optional[str] = None,
) -> Project:
    """Create and persist a new :class:`Project`."""
    project = Project(title=title, niche=niche, status=status, notes=notes)
    return _persist(session, project)


def list_projects(session: Session) -> List[Project]:
    """Return all projects, newest first."""
    statement = select(Project).order_by(Project.created_at.desc())
    return list(session.exec(statement).all())


def get_project(session: Session, project_id: int) -> Optional[Project]:
    """Return a project by id, or ``None`` if it does not exist."""
    return session.get(Project, project_id)


def set_project_status(
    session: Session, project_id: int, status: Union[ProjectStatus, str]
) -> Optional[Project]:
    """Advance a project's lifecycle status; returns the updated project."""
    project = session.get(Project, project_id)
    if project is None:
        return None
    project.status = ProjectStatus(status)
    _touch_updated_at(project)
    return _persist(session, project)


# --------------------------------------------------------------------------- #
# Idea chat
# --------------------------------------------------------------------------- #
def add_idea_message(
    session: Session,
    *,
    project_id: int,
    role: Union[MessageRole, str],
    content: str,
) -> IdeaMessage:
    """Append a message to a project's idea-chat transcript."""
    message = IdeaMessage(
        project_id=project_id,
        role=MessageRole(role),
        content=content,
    )
    return _persist(session, message)


def list_idea_messages(session: Session, project_id: int) -> List[IdeaMessage]:
    """Return a project's idea-chat messages in chronological order."""
    statement = (
        select(IdeaMessage)
        .where(IdeaMessage.project_id == project_id)
        .order_by(IdeaMessage.created_at.asc(), IdeaMessage.id.asc())
    )
    return list(session.exec(statement).all())


# --------------------------------------------------------------------------- #
# Channel DNA (single row per project)
# --------------------------------------------------------------------------- #
_DNA_SCALAR_FIELDS = ("niche", "angle", "audience", "tone", "summary")
_DNA_LIST_FIELDS = {
    "hooks_that_work": "hooks_that_work_json",
    "gaps_to_exploit": "gaps_to_exploit_json",
    "audience_promises": "audience_promises_json",
    "recurring_beats": "recurring_beats_json",
    "pacing": "pacing_json",
    "competitor_titles": "competitor_titles_json",
    "competitor_handles": "competitor_handles_json",
}


def get_channel_dna(session: Session, project_id: int) -> Optional[ChannelDNA]:
    """Return the project's :class:`ChannelDNA`, or ``None`` if unset."""
    statement = select(ChannelDNA).where(ChannelDNA.project_id == project_id)
    return session.exec(statement).first()


def upsert_channel_dna(session: Session, *, project_id: int, **fields: Any) -> ChannelDNA:
    """Create or update the project's Channel DNA.

    Scalar fields (``niche``, ``angle``, ``audience``, ``tone``, ``summary``)
    are set directly. List fields (e.g. ``hooks_that_work``) are JSON-encoded
    into their ``*_json`` columns. ``None`` values are ignored (no clobber).
    """
    dna = get_channel_dna(session, project_id)
    if dna is None:
        dna = ChannelDNA(project_id=project_id)
    for key in _DNA_SCALAR_FIELDS:
        if fields.get(key) is not None:
            setattr(dna, key, fields[key])
    for key, column in _DNA_LIST_FIELDS.items():
        if fields.get(key) is not None:
            setattr(dna, column, dumps_json(fields[key]))
    _touch_updated_at(dna)
    return _persist(session, dna)


# --------------------------------------------------------------------------- #
# Settings (key/value)
# --------------------------------------------------------------------------- #
def get_setting(session: Session, key: str) -> Optional[str]:
    """Return a single setting value by key, or ``None``."""
    obj = session.get(Setting, key)
    return obj.value if obj is not None else None


def get_all_settings(session: Session) -> Dict[str, str]:
    """Return all settings as a flat ``{key: value}`` mapping."""
    rows = session.exec(select(Setting)).all()
    return {row.key: row.value for row in rows}


def set_setting(session: Session, key: str, value: Optional[str]) -> Setting:
    """Create or update a single key/value setting."""
    obj = session.get(Setting, key)
    if obj is None:
        obj = Setting(key=key, value=value or "")
    else:
        obj.value = value or ""
        _touch_updated_at(obj)
    return _persist(session, obj)


def set_settings(session: Session, mapping: Dict[str, Optional[str]]) -> Dict[str, str]:
    """Bulk upsert settings; returns the full settings map afterwards."""
    for key, value in mapping.items():
        obj = session.get(Setting, key)
        if obj is None:
            obj = Setting(key=key, value=value or "")
        else:
            obj.value = value or ""
            _touch_updated_at(obj)
        session.add(obj)
    session.commit()
    return get_all_settings(session)


# --------------------------------------------------------------------------- #
# Research
# --------------------------------------------------------------------------- #
def save_research_doc(
    session: Session,
    *,
    project_id: int,
    query: str,
    content: str = "",
    provider: Optional[str] = None,
    sources: Any = None,
) -> ResearchDoc:
    """Persist a research document. ``sources`` is JSON-serialized for storage."""
    doc = ResearchDoc(
        project_id=project_id,
        query=query,
        provider=provider,
        content=content,
        sources_json=dumps_json(sources),
    )
    return _persist(session, doc)


# --------------------------------------------------------------------------- #
# Competitor videos
# --------------------------------------------------------------------------- #
def save_competitor_video(
    session: Session,
    *,
    project_id: int,
    url: str,
    title: Optional[str] = None,
    duration_s: Optional[int] = None,
    pass1: Any = None,
    pass2: Any = None,
    niche_profile: Any = None,
) -> CompetitorVideo:
    """Persist a competitor video analysis; JSON payloads are serialized."""
    video = CompetitorVideo(
        project_id=project_id,
        url=url,
        title=title,
        duration_s=duration_s,
        pass1_json=dumps_json(pass1),
        pass2_json=dumps_json(pass2),
        niche_profile_json=dumps_json(niche_profile),
    )
    return _persist(session, video)


def save_competitor_channel(
    session: Session,
    *,
    project_id: int,
    handle: str,
    url: Optional[str] = None,
    titles: Any = None,
) -> CompetitorChannel:
    """Create or update a parsed competitor channel for a project."""
    statement = (
        select(CompetitorChannel)
        .where(CompetitorChannel.project_id == project_id)
        .where(CompetitorChannel.handle == handle)
    )
    obj = session.exec(statement).first()
    if obj is None:
        obj = CompetitorChannel(project_id=project_id, handle=handle, url=url)
    else:
        if url:
            obj.url = url
        _touch_updated_at(obj)
    obj.last_titles_json = dumps_json(titles)
    return _persist(session, obj)


def list_competitor_channels(
    session: Session, project_id: int
) -> List[CompetitorChannel]:
    """Return a project's parsed competitor channels."""
    statement = (
        select(CompetitorChannel)
        .where(CompetitorChannel.project_id == project_id)
        .order_by(CompetitorChannel.id.asc())
    )
    return list(session.exec(statement).all())


# --------------------------------------------------------------------------- #
# Scripts + versions
# --------------------------------------------------------------------------- #
def create_script(
    session: Session,
    *,
    project_id: int,
    title: str,
    status: ScriptStatus = ScriptStatus.draft,
) -> Script:
    """Create and persist a new :class:`Script` for a project."""
    script = Script(project_id=project_id, title=title, status=status)
    return _persist(session, script)


def add_script_version(
    session: Session,
    *,
    script_id: int,
    stage: Union[ScriptStage, str],
    content: str = "",
    scorecard: Any = None,
) -> ScriptVersion:
    """Append a pipeline-stage version to a script.

    Also bumps the parent script's ``updated_at`` timestamp when present.
    """
    version = ScriptVersion(
        script_id=script_id,
        stage=ScriptStage(stage),
        content=content,
        scorecard_json=dumps_json(scorecard),
    )
    session.add(version)

    script = session.get(Script, script_id)
    if script is not None:
        _touch_updated_at(script)
        session.add(script)

    session.commit()
    session.refresh(version)
    return version


def list_script_versions(session: Session, script_id: int) -> List[ScriptVersion]:
    """Return a script's versions in chronological order."""
    statement = (
        select(ScriptVersion)
        .where(ScriptVersion.script_id == script_id)
        .order_by(ScriptVersion.created_at.asc(), ScriptVersion.id.asc())
    )
    return list(session.exec(statement).all())


__all__ = [
    "dumps_json",
    "loads_json",
    "create_project",
    "list_projects",
    "get_project",
    "set_project_status",
    "add_idea_message",
    "list_idea_messages",
    "get_channel_dna",
    "upsert_channel_dna",
    "get_setting",
    "get_all_settings",
    "set_setting",
    "set_settings",
    "save_research_doc",
    "save_competitor_video",
    "save_competitor_channel",
    "list_competitor_channels",
    "create_script",
    "add_script_version",
    "list_script_versions",
]
