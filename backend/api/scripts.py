"""Script generation routes.

* ``POST /projects/{id}/script`` runs the :class:`ScriptPipeline`, streaming a
  Server-Sent Event per stage and persisting a ``ScriptVersion`` for each one.
* ``GET /projects/{id}/scripts`` lists the project's scripts.
* ``GET /scripts/{id}/versions`` returns every version plus the latest scorecard.

The streaming generator opens its own DB session (the request-scoped dependency
is closed once the handler returns the ``StreamingResponse``). Heavy imports
(the pipeline) happen inside the generator so this module imports cleanly
offline.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Iterator, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlmodel import Session, select

from backend.db import (
    ProjectStatus,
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
    ScriptVersionOut,
    ScriptVersionsResponse,
)

logger = logging.getLogger("yss.api.scripts")

router = APIRouter(tags=["scripts"])


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _build_brief(project: Any, req: ScriptRequest) -> Dict[str, Any]:
    """Construct the pipeline brief from the project + request."""
    topic = (req.brief or getattr(project, "notes", None) or project.title or "").strip()
    return {
        "topic": topic,
        "title": req.title or project.title,
        "extra_instructions": req.extra_instructions or "",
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
    sources = loads_json(doc.sources_json) or []
    return {
        "brief": getattr(doc, "query", "") or "",
        "summary": getattr(doc, "content", "") or "",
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

        research = _latest_research(session, project_id)
        niche = _latest_niche(session, project_id)
        brief = _build_brief(project, req)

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
