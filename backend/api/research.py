"""Research routes: run + fetch latest, grounded in Channel DNA."""
from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from backend.db import (
    ProjectStatus,
    ResearchDoc,
    get_channel_dna,
    get_project,
    get_session,
    loads_json,
    save_research_doc,
)

from .schemas import ResearchRequest, ResearchResultOut, ResearchSourceOut

router = APIRouter(prefix="/projects", tags=["research"])


def _augment_brief(session: Session, project_id: int, brief: str) -> str:
    """Fold Channel DNA (angle, audience, competitor gaps) into the brief."""
    try:
        dna = get_channel_dna(session, project_id)
    except Exception:
        dna = None
    if dna is None:
        return brief
    extras: List[str] = []
    if getattr(dna, "niche", None):
        extras.append(f"Niche: {dna.niche}")
    if getattr(dna, "angle", None):
        extras.append(f"Angle: {dna.angle}")
    if getattr(dna, "audience", None):
        extras.append(f"Audience: {dna.audience}")
    try:
        gaps = loads_json(getattr(dna, "gaps_to_exploit_json", None)) or []
    except Exception:
        gaps = []
    if isinstance(gaps, list) and gaps:
        extras.append("Gaps to explore: " + "; ".join(str(g) for g in gaps[:6]))
    if not extras:
        return brief
    return brief + "\n\nCreative direction (from Channel DNA):\n- " + "\n- ".join(extras)


def _sources_out(raw: Any) -> List[ResearchSourceOut]:
    out: List[ResearchSourceOut] = []
    for item in raw or []:
        if isinstance(item, str) and item.strip():
            out.append(ResearchSourceOut(url=item.strip()))
        elif isinstance(item, dict):
            url = item.get("url")
            if url:
                out.append(ResearchSourceOut(url=str(url), title=item.get("title")))
    return out


def _doc_to_out(doc: ResearchDoc) -> ResearchResultOut:
    payload: Dict[str, Any] = {}
    try:
        data = loads_json(doc.sources_json)
        if isinstance(data, dict):
            payload = data
        elif isinstance(data, list):
            payload = {"sources": data}
    except Exception:
        payload = {}
    summary = payload.get("summary") or doc.content or ""
    key_facts = payload.get("key_facts") or []
    angles = payload.get("angles") or []
    sources = payload.get("sources") or []
    return ResearchResultOut(
        id=doc.id,
        project_id=doc.project_id,
        query=doc.query,
        provider=doc.provider,
        summary=str(summary),
        key_facts=[str(x) for x in key_facts if str(x).strip()],
        angles=[str(x) for x in angles if str(x).strip()],
        sources=_sources_out(sources),
        created_at=doc.created_at,
    )


@router.get("/{project_id}/research", response_model=ResearchResultOut)
def get_latest_research(
    project_id: int, session: Session = Depends(get_session)
) -> ResearchResultOut:
    """Return the most recent research doc for the project (404 if none yet)."""
    if get_project(session, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    stmt = (
        select(ResearchDoc)
        .where(ResearchDoc.project_id == project_id)
        .order_by(ResearchDoc.created_at.desc(), ResearchDoc.id.desc())
    )
    doc = session.exec(stmt).first()
    if doc is None:
        raise HTTPException(status_code=404, detail="No research yet")
    return _doc_to_out(doc)


@router.post("/{project_id}/research", response_model=ResearchResultOut)
def run_research(
    project_id: int,
    body: ResearchRequest,
    session: Session = Depends(get_session),
) -> ResearchResultOut:
    """Run research for the project, grounded in its Channel DNA."""
    project = get_project(session, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    brief = (body.brief or getattr(project, "notes", None) or project.title or "").strip()
    if not brief:
        raise HTTPException(status_code=422, detail="No brief available to research")
    augmented = _augment_brief(session, project_id, brief)
    try:
        from backend.research.engine import ResearchEngine
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"Research engine unavailable: {exc}")
    try:
        result = ResearchEngine().run(augmented, depth=body.depth)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Research run failed: {exc}")
    payload: Dict[str, Any] = (
        result.model_dump() if hasattr(result, "model_dump") else dict(result)
    )
    structured = {
        "summary": payload.get("summary", "") or "",
        "key_facts": payload.get("key_facts", []) or [],
        "angles": payload.get("angles", []) or [],
        "sources": [{"url": s} for s in (payload.get("sources", []) or []) if s],
    }
    doc = save_research_doc(
        session,
        project_id=project_id,
        query=brief,
        content=str(structured["summary"]),
        provider="research-engine",
        sources=structured,
    )
    project.status = ProjectStatus.researching
    session.add(project)
    session.commit()
    session.refresh(doc)
    return _doc_to_out(doc)
