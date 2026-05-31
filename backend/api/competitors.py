"""Competitor channel title parsing via yt-dlp (flat playlist).

``POST /projects/{id}/competitors/titles`` fetches the most recent N video
titles for one or more competitor channels using yt-dlp's flat-playlist mode
(no downloads), persists them, and optionally merges them into the project's
Channel DNA so the Idea Director and scriptwriter can react to what the niche
is publishing right now.

yt-dlp is imported lazily and guarded: if it is not installed, the endpoint
still returns 200 with a per-channel ``error`` explaining how to install it.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from backend.db import get_project, get_session

from .schemas import (
    CompetitorChannelOut,
    CompetitorTitleItem,
    CompetitorTitlesRequest,
    CompetitorTitlesResponse,
)

router = APIRouter(prefix="/projects", tags=["competitors"])


def _normalize_channel_url(handle: str) -> str:
    """Turn a handle / URL into a channel ``/videos`` listing URL."""
    raw = (handle or "").strip()
    if raw.startswith("http://") or raw.startswith("https://"):
        url = raw.rstrip("/")
        if not url.endswith("/videos") and "/watch" not in url and "list=" not in url:
            url = f"{url}/videos"
        return url
    handle_only = raw.lstrip("@")
    return f"https://www.youtube.com/@{handle_only}/videos"


def _fetch_titles(
    handle: str, limit: int
) -> Tuple[Optional[str], List[dict], Optional[str]]:
    """Return ``(url, items, error)`` for one channel handle."""
    url = _normalize_channel_url(handle)
    try:
        import yt_dlp  # type: ignore import-not-found
    except Exception:
        return (
            url,
            [],
            "yt-dlp is not installed in the backend env. Run: pip install yt-dlp",
        )
    opts = {
        "quiet": True,
        "skip_download": True,
        "extract_flat": True,
        "playlistend": max(1, int(limit)),
        "no_warnings": True,
        "ignoreerrors": True,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as exc:  # network / parsing error
        return url, [], str(exc)
    entries = (info or {}).get("entries") or []
    items: List[dict] = []
    for entry in entries[: max(1, int(limit))]:
        if not entry:
            continue
        title = entry.get("title") or ""
        if not title:
            continue
        items.append(
            {
                "title": title,
                "url": entry.get("url") or entry.get("webpage_url"),
                "views": entry.get("view_count"),
            }
        )
    return url, items, None


def _dedupe(items: List[str]) -> List[str]:
    """Stable de-duplication preserving first-seen order."""
    seen = set()
    out: List[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


@router.post(
    "/{project_id}/competitors/titles", response_model=CompetitorTitlesResponse
)
def fetch_competitor_titles(
    project_id: int,
    body: CompetitorTitlesRequest,
    session: Session = Depends(get_session),
) -> CompetitorTitlesResponse:
    """Parse recent titles for competitor channels and merge them into DNA."""
    if get_project(session, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    from backend.db import (
        get_channel_dna,
        loads_json,
        save_competitor_channel,
        upsert_channel_dna,
    )

    limit = body.limit or 15
    channels_out: List[CompetitorChannelOut] = []
    all_titles: List[str] = []

    for handle in body.handles:
        if not handle or not handle.strip():
            continue
        clean = handle.strip()
        url, items, error = _fetch_titles(clean, limit)
        titles = [CompetitorTitleItem(**item) for item in items]
        channels_out.append(
            CompetitorChannelOut(handle=clean, url=url, titles=titles, error=error)
        )
        all_titles.extend([item["title"] for item in items])
        if not error:
            try:
                save_competitor_channel(
                    session,
                    project_id=project_id,
                    handle=clean,
                    url=url,
                    titles=[item["title"] for item in items],
                )
            except Exception:
                pass

    if body.save_to_dna and all_titles:
        try:
            existing = get_channel_dna(session, project_id)
            prev_titles = []
            prev_handles = []
            if existing is not None:
                prev_titles = loads_json(existing.competitor_titles_json) or []
                prev_handles = loads_json(existing.competitor_handles_json) or []
            merged_titles = _dedupe(list(prev_titles) + all_titles)
            merged_handles = _dedupe(
                list(prev_handles)
                + [h.strip() for h in body.handles if h and h.strip()]
            )
            upsert_channel_dna(
                session,
                project_id=project_id,
                competitor_titles=merged_titles,
                competitor_handles=merged_handles,
            )
        except Exception:
            pass

    return CompetitorTitlesResponse(channels=channels_out, all_titles=all_titles)
