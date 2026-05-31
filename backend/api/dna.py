"""Channel DNA routes.

``GET /projects/{id}/dna`` returns the project's distilled creative DNA (an
empty shell when unset, so the frontend always gets a 200). ``PATCH`` upserts
any provided fields. The DNA is the single source of truth that the Idea
Director fills, the niche analysis enriches, and the scriptwriter consumes.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from backend.db import get_project, get_session

from .schemas import ChannelDNAOut, ChannelDNAPatch

router = APIRouter(prefix="/projects", tags=["dna"])


def dna_to_out(dna) -> ChannelDNAOut:
    """Convert a :class:`ChannelDNA` ORM row into its API view."""
    from backend.db import loads_json

    def _list(raw):
        value = loads_json(raw)
        return value if isinstance(value, list) else []

    return ChannelDNAOut(
        project_id=dna.project_id,
        niche=dna.niche,
        angle=dna.angle,
        audience=dna.audience,
        tone=dna.tone,
        summary=dna.summary,
        hooks_that_work=_list(dna.hooks_that_work_json),
        gaps_to_exploit=_list(dna.gaps_to_exploit_json),
        audience_promises=_list(dna.audience_promises_json),
        recurring_beats=_list(dna.recurring_beats_json),
        pacing=_list(dna.pacing_json),
        competitor_titles=_list(dna.competitor_titles_json),
        competitor_handles=_list(dna.competitor_handles_json),
        updated_at=dna.updated_at,
    )


@router.get("/{project_id}/dna", response_model=ChannelDNAOut)
def get_dna(
    project_id: int, session: Session = Depends(get_session)
) -> ChannelDNAOut:
    """Return the project's Channel DNA (empty shell if not yet set)."""
    if get_project(session, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    from backend.db import get_channel_dna

    dna = get_channel_dna(session, project_id)
    if dna is None:
        return ChannelDNAOut(project_id=project_id)
    return dna_to_out(dna)


@router.patch("/{project_id}/dna", response_model=ChannelDNAOut)
def patch_dna(
    project_id: int,
    body: ChannelDNAPatch,
    session: Session = Depends(get_session),
) -> ChannelDNAOut:
    """Upsert any provided Channel DNA fields and return the merged result."""
    if get_project(session, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    from backend.db import upsert_channel_dna

    fields = body.model_dump(exclude_none=True)
    dna = upsert_channel_dna(session, project_id=project_id, **fields)
    return dna_to_out(dna)
