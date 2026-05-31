"""Pass 2 — deep-dive each hot moment at HIGH detail / high fps.

For every :class:`~backend.analysis.pass1_map.HotMoment` returned by pass 1, we
zoom in: either by extracting local keyframes from a downloaded copy of the
video (HIGH detail, ~5 fps, clamped to budget) or by re-using native YouTube
ingestion with the moment window described in the prompt.

Lazy throughout: no Gemini call, ffmpeg call, or key access happens at import.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any, List, Optional, Sequence

from backend.analysis import config
from backend.analysis.gemini_client import GeminiClient, get_client, youtube_part
from backend.analysis.pass1_map import HotMoment

_TS_PARTS = re.compile(r"^(?:(\d{1,2}):)?(\d{1,2}):(\d{2})$")


@dataclass
class MomentAnalysis:
    """Fine-grained analysis of a single hot moment.

    Attributes:
        moment: The originating hot moment from pass 1.
        techniques: Concrete craft techniques observed (cuts, framing, audio).
        transcript_excerpt: What is said/shown, paraphrased.
        why_it_works: Why this lands with the audience.
        reusable_pattern: A pattern the scriptwriter could reuse.
        raw_text: Raw model output for debugging.
    """

    moment: HotMoment
    techniques: List[str] = field(default_factory=list)
    transcript_excerpt: str = ""
    why_it_works: str = ""
    reusable_pattern: str = ""
    raw_text: str = ""

    def to_dict(self) -> dict:
        """Return a JSON-serialisable dict representation."""
        data = asdict(self)
        return data


PASS2_SYSTEM_PROMPT = (
    "You are a YouTube craft analyst doing a frame-level deep dive on a single "
    "short moment of a competitor video. Be concrete and tactical."
)

PASS2_INSTRUCTIONS = (
    "Study only the provided moment and respond with STRICT JSON matching:\n"
    "{\n"
    '  "techniques": [str, ...],\n'
    '  "transcript_excerpt": str,\n'
    '  "why_it_works": str,\n'
    '  "reusable_pattern": str\n'
    "}\n"
    "Focus on editing, framing, pacing, audio, on-screen text and the exact "
    "hook/payoff mechanics. Output JSON only."
)


def timestamp_to_seconds(timestamp: str) -> float:
    """Convert an ``MM:SS`` or ``HH:MM:SS`` timestamp to seconds.

    Args:
        timestamp: The timestamp string.

    Returns:
        The number of seconds as a float.

    Raises:
        ValueError: If the timestamp is malformed.
    """
    match = _TS_PARTS.match(timestamp.strip())
    if not match:
        raise ValueError(f"invalid timestamp: {timestamp!r}")
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2))
    seconds = int(match.group(3))
    return hours * 3600 + minutes * 60 + seconds


def moment_window(
    moment: HotMoment,
    *,
    pad_before: float = 1.0,
    pad_after: float = 4.0,
) -> tuple[float, float]:
    """Return a ``(start, end)`` seconds window for a hot moment.

    When the moment has no explicit ``end``, a short window padded around the
    timestamp is used.

    Args:
        moment: The hot moment.
        pad_before: Seconds to include before the timestamp.
        pad_after: Seconds to include after the timestamp when no end is set.

    Returns:
        A ``(start, end)`` tuple in seconds, with ``start`` clamped at 0.
    """
    start_s = timestamp_to_seconds(moment.timestamp)
    if moment.end:
        end_s = timestamp_to_seconds(moment.end)
    else:
        end_s = start_s + pad_after
    start = max(0.0, start_s - pad_before)
    return start, max(end_s, start + 0.5)


def build_pass2_request(
    moment: HotMoment,
    *,
    youtube_url: Optional[str] = None,
    frame_files: Optional[Sequence[Any]] = None,
) -> List[Any]:
    """Build the parts list for a single moment deep-dive.

    Provide either a ``youtube_url`` (the moment window is described in the
    prompt) or a sequence of uploaded ``frame_files`` extracted for the window.

    Args:
        moment: The hot moment under analysis.
        youtube_url: Optional YouTube URL for native ingestion.
        frame_files: Optional uploaded keyframe handles.

    Returns:
        A parts list for :meth:`GeminiClient.generate`.

    Raises:
        ValueError: If neither or both sources are supplied.
    """
    if (youtube_url is None) == (frame_files is None):
        raise ValueError("provide exactly one of youtube_url or frame_files")

    start, end = moment_window(moment)
    context = (
        f"Moment: {moment.timestamp}"
        + (f"-{moment.end}" if moment.end else "")
        + (f" [{moment.label}]" if moment.label else "")
        + f". Window ~{start:.1f}s-{end:.1f}s. Reason flagged: {moment.why}"
    )
    parts: List[Any] = [PASS2_SYSTEM_PROMPT, PASS2_INSTRUCTIONS, context]
    if youtube_url:
        parts.append(youtube_part(youtube_url))
    else:
        parts.extend(frame_files or [])
    return parts


def _strip_code_fence(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```[a-zA-Z0-9]*\n?", "", stripped)
        stripped = re.sub(r"\n?```$", "", stripped)
    return stripped.strip()


def parse_pass2_output(moment: HotMoment, text: str) -> MomentAnalysis:
    """Parse model text into a :class:`MomentAnalysis`.

    Args:
        moment: The originating hot moment.
        text: Raw model output.

    Returns:
        A populated :class:`MomentAnalysis` (empty fields on parse failure).
    """
    analysis = MomentAnalysis(moment=moment, raw_text=text)
    try:
        data = json.loads(_strip_code_fence(text))
    except json.JSONDecodeError:
        return analysis
    if not isinstance(data, dict):
        return analysis
    techniques = data.get("techniques", [])
    if isinstance(techniques, list):
        analysis.techniques = [str(t) for t in techniques]
    analysis.transcript_excerpt = str(data.get("transcript_excerpt", "") or "")
    analysis.why_it_works = str(data.get("why_it_works", "") or "")
    analysis.reusable_pattern = str(data.get("reusable_pattern", "") or "")
    return analysis


def run_pass2(
    moments: Sequence[HotMoment],
    *,
    youtube_url: Optional[str] = None,
    frame_files_by_moment: Optional[Sequence[Sequence[Any]]] = None,
    client: Optional[GeminiClient] = None,
    model: str = config.MODEL_PASS2,
) -> List[MomentAnalysis]:
    """Deep-dive each hot moment and return per-moment analyses.

    Args:
        moments: Hot moments from pass 1.
        youtube_url: Optional YouTube URL used for every moment (native ingest).
        frame_files_by_moment: Optional list aligned with ``moments`` giving the
            uploaded keyframe handles for each moment.
        client: Optional pre-built client; defaults to the shared singleton.
        model: Override the pass-2 model id.

    Returns:
        A list of :class:`MomentAnalysis`, one per input moment.

    Raises:
        ValueError: If neither or both frame/url sources are supplied, or if
            ``frame_files_by_moment`` length does not match ``moments``.
    """
    if (youtube_url is None) == (frame_files_by_moment is None):
        raise ValueError(
            "provide exactly one of youtube_url or frame_files_by_moment"
        )
    if frame_files_by_moment is not None and len(frame_files_by_moment) != len(
        moments
    ):
        raise ValueError("frame_files_by_moment must align with moments")

    gemini = client or get_client()
    results: List[MomentAnalysis] = []
    for i, moment in enumerate(moments):
        frames = None if frame_files_by_moment is None else frame_files_by_moment[i]
        parts = build_pass2_request(
            moment, youtube_url=youtube_url, frame_files=frames
        )
        response = gemini.generate(model, parts)
        results.append(parse_pass2_output(moment, response.text))
    return results


if __name__ == "__main__":  # pragma: no cover - smoke test
    demo = HotMoment(timestamp="01:23", why="retention spike", label="twist")
    print("window seconds:", moment_window(demo))
    print("seconds for 01:23 =", timestamp_to_seconds("01:23"))
