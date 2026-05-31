"""Competitor analysis (niche DNA) routes.

The niche stage runs first as the upstream "competitor DNA" input: it analyzes
competitor videos, synthesizes a cross-video niche profile, and merges that
profile into the project's Channel DNA so every later stage inherits it.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from backend.db import (
    CompetitorVideo,
    ProjectStatus,
    dumps_json,
    get_project,
    get_session,
    loads_json,
    save_competitor_video,
    upsert_channel_dna,
)

from .schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    CompetitorVideoOut,
    NicheAnalyzeOut,
    NicheProfileOut,
)

logger = logging.getLogger("yss.api.analysis")
router = APIRouter(prefix="/projects", tags=["analysis"])

_PROFILE_KEYS = (
    "hooks_that_work",
    "pacing",
    "recurring_beats",
    "visual_patterns",
    "audience_promises",
    "gaps_to_exploit",
)
_DNA_FROM_PROFILE = (
    "hooks_that_work",
    "pacing",
    "recurring_beats",
    "audience_promises",
    "gaps_to_exploit",
)


def _profile_list(profile: Dict[str, Any], key: str) -> List[str]:
    value = profile.get(key)
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]
    return []


def _profile_out(profile: Optional[Dict[str, Any]]) -> Optional[NicheProfileOut]:
    if not profile:
        return None
    return NicheProfileOut(**{key: _profile_list(profile, key) for key in _PROFILE_KEYS})


def _merge_profile_into_dna(
    session: Session, project_id: int, profile: Dict[str, Any]
) -> None:
    fields: Dict[str, List[str]] = {}
    for key in _DNA_FROM_PROFILE:
        values = _profile_list(profile, key)
        if values:
            fields[key] = values
    if not fields:
        return
    try:
        upsert_channel_dna(session, project_id=project_id, **fields)
    except Exception:  # noqa: BLE001
        logger.warning(
            "could not merge niche profile into DNA for project %s",
            project_id,
            exc_info=True,
        )


def _run_analysis(
    session: Session,
    project_id: int,
    urls: List[str],
    seconds: Optional[float],
) -> Tuple[Dict[str, Any], List[Any]]:
    """Analyze competitor videos, persist them, and synthesize a niche profile."""
    try:
        from backend.analysis.pass1_map import VideoMap, run_pass1
        from backend.analysis.pass2_zoom import run_pass2
        from backend.analysis.niche_profile import VideoAnalysis, build_niche_profile
    except Exception as exc:  # noqa: BLE001
        logger.exception("analysis pipeline unavailable")
        raise HTTPException(
            status_code=503, detail=f"Analysis pipeline unavailable: {exc}"
        ) from exc

    duration_s: Optional[int] = int(seconds) if seconds else None
    analyses: List[Any] = []
    saved_rows: List[Any] = []
    for url in urls:
        video_map = VideoMap()
        moments: List[Any] = []
        try:
            video_map = run_pass1(youtube_url=url, seconds=seconds)
            if getattr(video_map, "hot_moments", None):
                moments = run_pass2(video_map.hot_moments, youtube_url=url)
        except Exception:  # noqa: BLE001
            logger.warning(
                "pass analysis failed for %s; using empty maps", url, exc_info=True
            )
        analyses.append(VideoAnalysis(video_map=video_map, moments=moments, source=url))
        row = save_competitor_video(
            session,
            project_id=project_id,
            url=url,
            title=None,
            duration_s=duration_s,
            pass1=video_map.to_dict(),
            pass2=[m.to_dict() for m in moments],
            niche_profile=None,
        )
        saved_rows.append(row)

    try:
        profile = build_niche_profile(analyses)
        profile_dict: Dict[str, Any] = profile.to_dict()
    except Exception as exc:  # noqa: BLE001
        logger.exception("niche profile synthesis failed")
        raise HTTPException(
            status_code=502, detail=f"Could not synthesize niche profile: {exc}"
        ) from exc

    profile_json = dumps_json(profile_dict)
    for row in saved_rows:
        row.niche_profile_json = profile_json
        session.add(row)
    _merge_profile_into_dna(session, project_id, profile_dict)

    project = get_project(session, project_id)
    if project is not None:
        project.status = ProjectStatus.analyzing
        session.add(project)
    session.commit()
    for row in saved_rows:
        session.refresh(row)
    return profile_dict, saved_rows


@router.post("/{project_id}/analyze", response_model=AnalyzeResponse)
def analyze_competitors(
    project_id: int, body: AnalyzeRequest, session: Session = Depends(get_session)
) -> AnalyzeResponse:
    """Legacy analyze endpoint (kept for back-compat)."""
    if get_project(session, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    profile_dict, saved_rows = _run_analysis(
        session, project_id, body.urls, body.seconds
    )
    return AnalyzeResponse(
        niche_profile=profile_dict,
        videos=[CompetitorVideoOut.model_validate(row) for row in saved_rows],
    )


@router.post("/{project_id}/niche/analyze", response_model=NicheAnalyzeOut)
def niche_analyze(
    project_id: int, body: AnalyzeRequest, session: Session = Depends(get_session)
) -> NicheAnalyzeOut:
    """Analyze competitor videos and return the synthesized niche profile."""
    if get_project(session, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    profile_dict, saved_rows = _run_analysis(
        session, project_id, body.urls, body.seconds
    )
    return NicheAnalyzeOut(
        niche_profile=_profile_out(profile_dict),
        videos=[CompetitorVideoOut.model_validate(row) for row in saved_rows],
    )


@router.get("/{project_id}/niche", response_model=NicheAnalyzeOut)
def get_niche(
    project_id: int, session: Session = Depends(get_session)
) -> NicheAnalyzeOut:
    """Return the latest analyzed competitor videos + synthesized niche profile."""
    if get_project(session, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    stmt = (
        select(CompetitorVideo)
        .where(CompetitorVideo.project_id == project_id)
        .order_by(CompetitorVideo.created_at.desc(), CompetitorVideo.id.desc())
    )
    rows = list(session.exec(stmt).all())
    profile_dict: Optional[Dict[str, Any]] = None
    for row in rows:
        data = loads_json(getattr(row, "niche_profile_json", None))
        if data:
            profile_dict = data
            break
    return NicheAnalyzeOut(
        niche_profile=_profile_out(profile_dict),
        videos=[CompetitorVideoOut.model_validate(row) for row in rows],
    )
