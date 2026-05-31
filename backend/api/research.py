"""Flexible research route.

``POST /projects/{id}/research`` runs :class:`backend.research.engine.ResearchEngine`
over a brief (explicit, or derived from the project's notes/title), persists the
result as a :class:`ResearchDoc`, advances the project status, and returns the
full structured result.

The engine import is guarded inside the handler so this module imports offline.
The engine itself degrades gracefully without keys, but a hard import/run error
is mapped to a 503/502 so the client gets a clear signal.
"""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from backend.db import (
    ProjectStatus,
    get_project,
    get_session,
    save_research_doc,
)

from .schemas import ResearchRequest, ResearchResponse

router = APIRouter(prefix="/projects", tags=["research"])


@router.post("/{project_id}/research", response_model=ResearchResponse)
def run_research(
    project_id: int,
    body: ResearchRequest,
    session: Session = Depends(get_session),
) -> ResearchResponse:
    """Run the research pipeline and persist a research document."""
    project = get_project(session, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    brief = (body.brief or project.notes or project.title or "").strip()
    if not brief:
        raise HTTPException(
            status_code=422, detail="No brief available to research"
        )

    try:
        from backend.research.engine import ResearchEngine
    except Exception as exc:  # pragma: no cover - depends on env
        raise HTTPException(
            status_code=503, detail=f"Research engine unavailable: {exc}"
        )

    try:
        result = ResearchEngine().run(brief, depth=body.depth)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Research run failed: {exc}")

    payload: Dict[str, Any] = (
        result.model_dump() if hasattr(result, "model_dump") else dict(result)
    )

    doc = save_research_doc(
        session,
        project_id=project_id,
        query=brief,
        content=str(payload.get("summary", "")),
        provider="research-engine",
        sources=payload.get("sources", []),
    )

    project.status = ProjectStatus.researching
    session.add(project)
    session.commit()

    return ResearchResponse(doc_id=doc.id, result=payload)
