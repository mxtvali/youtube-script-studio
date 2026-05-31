"""Competitor analysis route.

``POST /projects/{id}/analyze`` takes a list of competitor YouTube URLs, runs the
two-pass analysis pipeline (``run_pass1`` -> ``run_pass2``) per video, synthesizes
a niche profile (``build_niche_profile``), persists a ``CompetitorVideo`` row per
URL, and returns the niche profile plus the saved rows.

All heavy / network-touching imports happen *inside* the handler and are fully
guarded, so importing this module never requires API keys or a network. When a
video cannot be analyzed offline, its pass data is empty but the row is still
saved and the niche profile is still synthesized (the synthesizer has an offline
fallback).
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from backend.db import (
    ProjectStatus,
    dumps_json,
    get_project,
    get_session,
    save_competitor_video,
)

from .schemas import AnalyzeRequest, AnalyzeResponse, CompetitorVideoOut

logger = logging.getLogger("yss.api.analysis")

router = APIRouter(prefix="/projects", tags=["analysis"])


@router.post("/{project_id}/analyze", response_model=AnalyzeResponse)
def analyze_competitors(
    project_id: int,
    body: AnalyzeRequest,
    session: Session = Depends(get_session),
) -> AnalyzeResponse:
    """Analyze competitor videos and synthesize a niche profile for the project."""
    project = get_project(session, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    # Heavy / optional imports are guarded so the module stays import-safe offline.
    try:
        from backend.analysis.pass1_map import VideoMap, run_pass1
        from backend.analysis.pass2_zoom import run_pass2
        from backend.analysis.niche_profile import VideoAnalysis, build_niche_profile
    except Exception as exc:  # pragma: no cover - dependency guard
        logger.exception("analysis pipeline unavailable")
        raise HTTPException(
            status_code=503, detail=f"Analysis pipeline unavailable: {exc}"
        ) from exc

    duration_s: Optional[int] = int(body.seconds) if body.seconds else None
    analyses: List[Any] = []
    saved_rows: List[Any] = []

    for url in body.urls:
        video_map = VideoMap()
        moments: List[Any] = []
        try:
            video_map = run_pass1(youtube_url=url, seconds=body.seconds)
            if getattr(video_map, "hot_moments", None):
                moments = run_pass2(video_map.hot_moments, youtube_url=url)
        except Exception:
            # Offline / missing keys / unreachable video: keep empty pass data.
            logger.warning("pass analysis failed for %s; using empty maps", url, exc_info=True)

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
    except Exception as exc:
        logger.exception("niche profile synthesis failed")
        raise HTTPException(
            status_code=502, detail=f"Could not synthesize niche profile: {exc}"
        ) from exc

    # Persist the (project-level) profile onto every saved row so the script
    # pipeline can later recover the latest niche profile for this project.
    profile_json = dumps_json(profile_dict)
    for row in saved_rows:
        row.niche_profile_json = profile_json
        session.add(row)

    project.status = ProjectStatus.analyzing
    session.add(project)
    session.commit()
    for row in saved_rows:
        session.refresh(row)

    return AnalyzeResponse(
        niche_profile=profile_dict,
        videos=[CompetitorVideoOut.model_validate(row) for row in saved_rows],
    )
