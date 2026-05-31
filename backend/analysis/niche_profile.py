"""Synthesize pass-1 + pass-2 analyses into a structured niche profile.

Given one or more analyzed competitor videos (each a :class:`VideoAnalysis`
bundling the pass-1 map and the pass-2 moment deep-dives), this module asks the
LLM router (role ``vision``, falling back to ``research``) to produce a single
structured "niche profile": the hooks that work, pacing, recurring beats,
visual/edit patterns, audience promises, and — most importantly — the gaps the
user can exploit.

The router import is local to the synthesis function so this module stays
importable without the router, network, or any API keys.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, List, Optional, Sequence

from backend.analysis.pass1_map import VideoMap
from backend.analysis.pass2_zoom import MomentAnalysis


@dataclass
class VideoAnalysis:
    """All analysis for a single competitor video.

    Attributes:
        video_map: The pass-1 structural map.
        moments: The pass-2 per-moment deep dives.
        source: Optional human label or URL for provenance.
    """

    video_map: VideoMap
    moments: List[MomentAnalysis] = field(default_factory=list)
    source: Optional[str] = None

    def to_dict(self) -> dict:
        """Return a JSON-serialisable dict representation."""
        return {
            "source": self.source,
            "video_map": self.video_map.to_dict(),
            "moments": [m.to_dict() for m in self.moments],
        }


@dataclass
class NicheProfile:
    """Synthesized cross-video profile of a content niche.

    Attributes:
        hooks_that_work: Hook patterns observed to perform.
        pacing: Notes on pacing and rhythm.
        recurring_beats: Narrative beats that recur across videos.
        visual_patterns: Editing / framing / on-screen-text patterns.
        audience_promises: Implicit/explicit promises made to viewers.
        gaps_to_exploit: Underserved angles the user can win with.
        raw_text: Raw synthesis model output for debugging.
    """

    hooks_that_work: List[str] = field(default_factory=list)
    pacing: List[str] = field(default_factory=list)
    recurring_beats: List[str] = field(default_factory=list)
    visual_patterns: List[str] = field(default_factory=list)
    audience_promises: List[str] = field(default_factory=list)
    gaps_to_exploit: List[str] = field(default_factory=list)
    raw_text: str = ""

    def to_dict(self) -> dict:
        """Return a JSON-serialisable dict representation."""
        return asdict(self)


NICHE_SYSTEM_PROMPT = (
    "You are a YouTube niche strategist. You receive structured analyses of "
    "several competitor videos and must distil what reliably works and where "
    "the opportunities are. Be specific and actionable, never generic."
)

NICHE_INSTRUCTIONS = (
    "Synthesize the analyses and respond with STRICT JSON matching:\n"
    "{\n"
    '  "hooks_that_work": [str, ...],\n'
    '  "pacing": [str, ...],\n'
    '  "recurring_beats": [str, ...],\n'
    '  "visual_patterns": [str, ...],\n'
    '  "audience_promises": [str, ...],\n'
    '  "gaps_to_exploit": [str, ...]\n'
    "}\n"
    "Ground every point in the supplied evidence. Output JSON only."
)


class _StubLLM:
    """Fallback LLM used when the router cannot be imported.

    It performs a deterministic, offline synthesis so callers (and tests) get a
    usable :class:`NicheProfile` without network access.
    """

    def __init__(self, payload: dict) -> None:
        self._payload = payload

    def chat(self, messages: Sequence[dict]) -> str:  # noqa: D401 - interface shim
        """Return a JSON synthesis derived from the supplied analyses."""
        return json.dumps(self._payload)


def _offline_payload(analyses: Sequence[VideoAnalysis]) -> dict:
    """Build a best-effort offline synthesis payload from raw analyses."""
    hooks: List[str] = []
    beats: List[str] = []
    visuals: List[str] = []
    for analysis in analyses:
        for moment in analysis.moments:
            if moment.moment.label and "hook" in moment.moment.label.lower():
                if moment.reusable_pattern:
                    hooks.append(moment.reusable_pattern)
            visuals.extend(moment.techniques)
        beats.extend(analysis.video_map.structure)
    return {
        "hooks_that_work": sorted(set(h for h in hooks if h)),
        "pacing": [],
        "recurring_beats": sorted(set(b for b in beats if b)),
        "visual_patterns": sorted(set(v for v in visuals if v)),
        "audience_promises": [],
        "gaps_to_exploit": [],
    }


def _resolve_llm(analyses: Sequence[VideoAnalysis]) -> Any:
    """Resolve an LLM for synthesis via the router, with an offline fallback."""
    try:
        from backend.llm.router import for_role  # type: ignore
    except Exception:  # noqa: BLE001 - router not present at build time
        return _StubLLM(_offline_payload(analyses))
    try:
        return for_role("vision")
    except Exception:  # noqa: BLE001 - vision role unconfigured
        try:
            return for_role("research")
        except Exception:  # noqa: BLE001
            return _StubLLM(_offline_payload(analyses))


def build_synthesis_messages(analyses: Sequence[VideoAnalysis]) -> List[dict]:
    """Build chat messages for the synthesis call.

    Args:
        analyses: The per-video analyses to synthesize.

    Returns:
        A list of OpenAI-style ``{"role", "content"}`` messages.
    """
    evidence = json.dumps([a.to_dict() for a in analyses], ensure_ascii=False)
    return [
        {"role": "system", "content": NICHE_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"{NICHE_INSTRUCTIONS}\n\nANALYSES:\n{evidence}",
        },
    ]


def _strip_code_fence(text: str) -> str:
    import re

    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```[a-zA-Z0-9]*\n?", "", stripped)
        stripped = re.sub(r"\n?```$", "", stripped)
    return stripped.strip()


def parse_niche_output(text: str) -> NicheProfile:
    """Parse synthesis model output into a :class:`NicheProfile`.

    Args:
        text: Raw model output.

    Returns:
        A populated :class:`NicheProfile` (empty lists on parse failure).
    """
    profile = NicheProfile(raw_text=text)
    try:
        data = json.loads(_strip_code_fence(text))
    except json.JSONDecodeError:
        return profile
    if not isinstance(data, dict):
        return profile

    def _string_list(key: str) -> List[str]:
        value = data.get(key, [])
        if isinstance(value, list):
            return [str(item) for item in value]
        return []

    profile.hooks_that_work = _string_list("hooks_that_work")
    profile.pacing = _string_list("pacing")
    profile.recurring_beats = _string_list("recurring_beats")
    profile.visual_patterns = _string_list("visual_patterns")
    profile.audience_promises = _string_list("audience_promises")
    profile.gaps_to_exploit = _string_list("gaps_to_exploit")
    return profile


def build_niche_profile(
    analyses: Sequence[VideoAnalysis],
    *,
    llm: Optional[Any] = None,
) -> NicheProfile:
    """Synthesize analyses into a :class:`NicheProfile`.

    Args:
        analyses: One or more :class:`VideoAnalysis` bundles.
        llm: Optional LLM with a ``chat(messages) -> str`` method. When omitted
            the router is used (role ``vision`` then ``research``), falling back
            to a deterministic offline synthesis if the router is unavailable.

    Returns:
        The synthesized :class:`NicheProfile`.

    Raises:
        ValueError: If ``analyses`` is empty.
    """
    if not analyses:
        raise ValueError("at least one VideoAnalysis is required")
    engine = llm or _resolve_llm(analyses)
    messages = build_synthesis_messages(analyses)
    text = engine.chat(messages)
    return parse_niche_output(text)


if __name__ == "__main__":  # pragma: no cover - smoke test
    demo_map = VideoMap(summary="demo", structure=["cold open", "payoff"])
    demo = VideoAnalysis(video_map=demo_map, moments=[], source="demo")
    profile = build_niche_profile([demo])
    print(json.dumps(profile.to_dict(), indent=2))
