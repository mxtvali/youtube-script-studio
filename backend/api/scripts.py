"""Script generation routes.

* ``POST /projects/{id}/script`` (and its ``/script/run`` alias) run the
  :class:`ScriptPipeline`, streaming a Server-Sent Event per stage and
  persisting a ``ScriptVersion`` for each one.
* ``GET /projects/{id}/script`` returns the latest script + all its versions.
* ``PATCH /projects/{id}/script`` saves an edited draft as a new final version.
* ``GET /projects/{id}/scripts`` lists the project's scripts.
* ``GET /scripts/{id}/versions`` returns every version plus the latest scorecard.

The streaming generator opens its own DB session (the request-scoped dependency
is closed once the handler returns the ``StreamingResponse``). Heavy imports
(the pipeline) happen inside the generator so this module imports cleanly
offline.

The project's Channel DNA (filled by the Idea Director and enriched by niche
analysis) is folded into the brief so every pipeline stage honors the chosen
direction, hooks, promises, and pacing.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Iterator, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlmodel import Session, select

from backend.db import (
    ProjectStatus,
    ScriptStage,
    ScriptStatus,
    add_script_version,
    create_script,
    get_engine,
    get_project,
    get_session,
    list_script_versions,
    loads_json,
)

from ._sse import sse_event
from .schemas import (
    ScriptOut,
    ScriptRequest,
    ScriptSaveRequest,
    ScriptVersionOut,
    ScriptVersionsResponse,
    ScriptWithVersionsOut,
)

logger = logging.getLogger("yss.api.scripts")

router = APIRouter(tags=["scripts"])


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _latest_dna(session: Session, project_id: int) -> Optional[Any]:
    """Best-effort: load the project's Channel DNA row, or None."""
    try:
        from backend.db import get_channel_dna

        return get_channel_dna(session, project_id)
    except Exception:
        logger.warning("could not load DNA for project %s", project_id, exc_info=True)
        return None


def _dna_list(dna: Any, attr: str) -> List[str]:
    """Decode a JSON list field off a DNA row, tolerating missing/garbled data."""
    value = loads_json(getattr(dna, attr, None))
    return [str(v).strip() for v in value if str(v).strip()] if isinstance(value, list) else []


def _dna_block(dna: Any) -> str:
    """Render the Channel DNA as a compact instruction block for the brief."""
    lines: List[str] = []
    if getattr(dna, "niche", None):
        lines.append(f"Niche: {dna.niche}")
    if getattr(dna, "angle", None):
        lines.append(f"Angle: {dna.angle}")
    if getattr(dna, "audience", None):
        lines.append(f"Audience: {dna.audience}")
    if getattr(dna, "tone", None):
        lines.append(f"Tone: {dna.tone}")
    if getattr(dna, "summary", None):
        lines.append(f"Direction: {dna.summary}")
    field_labels = [
        ("hooks_that_work_json", "Hooks that work"),
        ("audience_promises_json", "Audience promises"),
        ("recurring_beats_json", "Recurring beats"),
        ("pacing_json", "Pacing"),
        ("gaps_to_exploit_json", "Gaps to exploit"),
        ("competitor_titles_json", "Recent competitor titles"),
    ]
    for attr, label in field_labels:
        values = _dna_list(dna, attr)
        if values:
            lines.append(f"{label}: " + "; ".join(values[:10]))
    if not lines:
        return ""
    return "CHANNEL DNA (honor this):\n- " + "\n- ".join(lines)


def _niche_from_dna(dna: Any) -> Optional[Dict[str, Any]]:
    """Synthesize a niche-profile dict from DNA when no analysis exists yet."""
    hooks = _dna_list(dna, "hooks_that_work_json")
    pacing = _dna_list(dna, "pacing_json")
    beats = _dna_list(dna, "recurring_beats_json")
    summary = getattr(dna, "summary", None) or ""
    if not (hooks or pacing or beats or summary):
        return None
    return {
        "summary": summary,
        "hooks": hooks,
        "pacing_notes": pacing,
        "structure": beats,
        "hot_moments": [],
    }


def _build_brief(
    project: Any, req: ScriptRequest, dna: Any = None
) -> Dict[str, Any]:
    """Construct the pipeline brief from the project + request, folding in DNA."""
    topic = (req.brief or getattr(project, "notes", None) or project.title or "").strip()
    extra = (req.extra_instructions or "").strip()
    if dna is not None:
        block = _dna_block(dna)
        if block:
            extra = f"{extra}\n\n{block}".strip() if extra else block
    return {
        "topic": topic,
        "title": req.title or project.title,
        "extra_instructions": extra,
    }


def _latest_research(session: Session, project_id: int) -> Optional[Dict[str, Any]]:
    """Best-effort: load the most recent research doc for the project."""
    try:
        from backend.db import ResearchDoc

        stmt = (
            select(ResearchDoc)
            .where(ResearchDoc.project_id == project_id)
            .order_by(ResearchDoc.created_at.desc())
        )
        doc = session.exec(stmt).first()
    except Exception:
        logger.warning("could not load research for project %s", project_id, exc_info=True)
        return None
    if doc is None:
        return None
    payload = loads_json(doc.sources_json)
    sources: List[Any] = []
    summary = getattr(doc, "content", "") or ""
    if isinstance(payload, dict):
        sources = payload.get("sources", []) or []
        summary = payload.get("summary", summary) or summary
    elif isinstance(payload, list):
        sources = payload
    return {
        "brief": getattr(doc, "query", "") or "",
        "summary": summary,
        "sources": sources if isinstance(sources, list) else [],
    }


def _latest_niche(session: Session, project_id: int) -> Optional[Dict[str, Any]]:
    """Best-effort: recover the latest synthesized niche profile for the project."""
    try:
        from backend.db import CompetitorVideo

        stmt = (
            select(CompetitorVideo)
            .where(CompetitorVideo.project_id == project_id)
            .order_by(CompetitorVideo.created_at.desc())
        )
        rows = session.exec(stmt).all()
    except Exception:
        logger.warning("could not load niche profile for project %s", project_id, exc_info=True)
        return None
    for row in rows:
        data = loads_json(getattr(row, "niche_profile_json", None))
        if data:
            return data
    return None


def _script_with_versions(session: Session, script: Any) -> ScriptWithVersionsOut:
    """Assemble a script + all its stage versions + the latest scorecard."""
    versions: List[ScriptVersionOut] = []
    latest_card: Optional[Dict[str, Any]] = None
    for version in list_script_versions(session, script.id):
        card = loads_json(getattr(version, "scorecard_json", None))
        if card:
            latest_card = card
        versions.append(
            ScriptVersionOut(
                id=version.id,
                script_id=version.script_id,
                stage=version.stage,
                content=version.content,
                scorecard=card,
                created_at=version.created_at,
            )
        )
    return ScriptWithVersionsOut(
        id=script.id,
        project_id=script.project_id,
        title=script.title,
        status=script.status,
        versions=versions,
        scorecard=latest_card,
        created_at=script.created_at,
        updated_at=script.updated_at,
    )


def _latest_script(session: Session, project_id: int) -> Optional[Any]:
    """Return the most recent script row for a project, or None."""
    from backend.db import Script

    stmt = (
        select(Script)
        .where(Script.project_id == project_id)
        .order_by(Script.created_at.desc(), Script.id.desc())
    )
    return session.exec(stmt).first()


def _script_event_stream(project_id: int, req: ScriptRequest) -> Iterator[str]:
    """Run the pipeline, persisting a ScriptVersion per stage and emitting SSE."""
    with Session(get_engine()) as session:
        project = get_project(session, project_id)
        if project is None:
            yield sse_event({"error": "Project not found"}, event="error")
            return

        title = req.title or f"Script for {project.title}"
        script = create_script(session, project_id=project_id, title=title)
        yield sse_event({"script_id": script.id, "title": script.title}, event="start")

        dna = _latest_dna(session, project_id)
        research = _latest_research(session, project_id)
        niche = _latest_niche(session, project_id)
        if niche is None and dna is not None:
            niche = _niche_from_dna(dna)
        brief = _build_brief(project, req, dna)

        try:
            from backend.scriptwriter import ScriptPipeline

            pipeline = ScriptPipeline()
            for stage in pipeline.run_iter(brief, niche_profile=niche, research=research):
                version = add_script_version(
                    session,
                    script_id=script.id,
                    stage=stage.stage,
                    content=stage.content,
                    scorecard=stage.scorecard,
                )
                yield sse_event(
                    {
                        "stage": stage.stage,
                        "version_id": version.id,
                        "note": stage.note,
                        "llm_used": stage.llm_used,
                        "scorecard": stage.scorecard,
                        "content": stage.content,
                    },
                    event="stage",
                )

            script.status = ScriptStatus.final
            session.add(script)
            project.status = ProjectStatus.writing
            session.add(project)
            session.commit()

            latest_card: Optional[Dict[str, Any]] = None
            for version in reversed(list_script_versions(session, script.id)):
                card = loads_json(getattr(version, "scorecard_json", None))
                if card:
                    latest_card = card
                    break
            yield sse_event(
                {"done": True, "script_id": script.id, "scorecard": latest_card},
                event="done",
            )
        except Exception as exc:  # pragma: no cover - surfaced to the client
            logger.exception("script pipeline failed for project %s", project_id)
            yield sse_event({"error": str(exc), "script_id": script.id}, event="error")


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #
@router.post("/projects/{project_id}/script")
def create_project_script(
    project_id: int,
    body: ScriptRequest,
    session: Session = Depends(get_session),
) -> StreamingResponse:
    """Kick off the script pipeline and stream stage updates as SSE."""
    if get_project(session, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return StreamingResponse(
        _script_event_stream(project_id, body),
        media_type="text/event-stream",
    )


@router.post("/projects/{project_id}/script/run")
def run_project_script(
    project_id: int,
    body: ScriptRequest,
    session: Session = Depends(get_session),
) -> StreamingResponse:
    """Alias of the script pipeline stream (matches the frontend route)."""
    if get_project(session, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return StreamingResponse(
        _script_event_stream(project_id, body),
        media_type="text/event-stream",
    )


@router.get("/projects/{project_id}/script", response_model=ScriptWithVersionsOut)
def get_latest_project_script(
    project_id: int,
    session: Session = Depends(get_session),
) -> ScriptWithVersionsOut:
    """Return the latest script for a project plus all its versions (404 if none)."""
    if get_project(session, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    script = _latest_script(session, project_id)
    if script is None:
        raise HTTPException(status_code=404, detail="No script yet")
    return _script_with_versions(session, script)


@router.patch("/projects/{project_id}/script", response_model=ScriptWithVersionsOut)
def save_project_script(
    project_id: int,
    body: ScriptSaveRequest,
    session: Session = Depends(get_session),
) -> ScriptWithVersionsOut:
    """Save an edited draft as a new final version of the latest script."""
    project = get_project(session, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    script = _latest_script(session, project_id)
    if script is None:
        script = create_script(
            session, project_id=project_id, title=f"Script for {project.title}"
        )
    add_script_version(
        session,
        script_id=script.id,
        stage=ScriptStage.final,
        content=body.content,
        scorecard=None,
    )
    script.status = ScriptStatus.final
    session.add(script)
    session.commit()
    session.refresh(script)
    return _script_with_versions(session, script)


@router.get("/projects/{project_id}/scripts", response_model=List[ScriptOut])
def list_project_scripts(
    project_id: int,
    session: Session = Depends(get_session),
) -> List[Any]:
    """List every script for a project, newest first."""
    if get_project(session, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    from backend.db import Script

    stmt = (
        select(Script)
        .where(Script.project_id == project_id)
        .order_by(Script.created_at.desc())
    )
    return list(session.exec(stmt).all())


@router.get("/scripts/{script_id}/versions", response_model=ScriptVersionsResponse)
def get_script_versions(
    script_id: int,
    session: Session = Depends(get_session),
) -> ScriptVersionsResponse:
    """Return all versions of a script plus the latest available scorecard."""
    from backend.db import Script

    script = session.get(Script, script_id)
    if script is None:
        raise HTTPException(status_code=404, detail="Script not found")

    versions: List[ScriptVersionOut] = []
    latest_card: Optional[Dict[str, Any]] = None
    for version in list_script_versions(session, script_id):
        card = loads_json(getattr(version, "scorecard_json", None))
        if card:
            latest_card = card
        versions.append(
            ScriptVersionOut(
                id=version.id,
                script_id=version.script_id,
                stage=version.stage,
                content=version.content,
                scorecard=card,
                created_at=version.created_at,
            )
        )

    return ScriptVersionsResponse(
        script_id=script_id,
        versions=versions,
        scorecard=latest_card,
    )
