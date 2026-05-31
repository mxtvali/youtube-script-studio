"""Pass 1 — map the whole competitor video and surface hot moments.

This pass sends the entire video to the cheaper :data:`config.MODEL_PASS1`
model at MEDIUM detail and ~1 fps (clamped to the token budget). The model is
asked to return a structured map of the video plus a list of "hot moments" —
timestamps worth a HIGH-detail second pass.

The module imports without network/keys: the Gemini client is created lazily
and only touched inside :func:`run_pass1`.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any, List, Optional

from backend.analysis import config
from backend.analysis.gemini_client import GeminiClient, get_client, youtube_part

_TIMESTAMP_RE = re.compile(r"^\d{1,2}:\d{2}(?::\d{2})?$")


@dataclass
class HotMoment:
    """A timestamped span the map pass flagged as worth zooming into.

    Attributes:
        timestamp: Start time as ``MM:SS`` (or ``HH:MM:SS``).
        why: Short reason this moment matters (hook, twist, payoff, etc.).
        end: Optional end timestamp for the span.
        label: Optional short category label.
    """

    timestamp: str
    why: str
    end: Optional[str] = None
    label: Optional[str] = None


@dataclass
class VideoMap:
    """Structured output of the mapping pass.

    Attributes:
        summary: One-paragraph synopsis of the video.
        structure: Ordered list of beat descriptions (intro, body beats, CTA).
        hot_moments: Moments to deep-dive in pass 2.
        raw_text: The raw model text, kept for debugging / re-parsing.
    """

    summary: str = ""
    structure: List[str] = field(default_factory=list)
    hot_moments: List[HotMoment] = field(default_factory=list)
    raw_text: str = ""

    def to_dict(self) -> dict:
        """Return a JSON-serialisable dict representation."""
        data = asdict(self)
        return data


PASS1_SYSTEM_PROMPT = (
    "You are a YouTube competitor analyst. You are given ONE video sampled at "
    "low frame rate. Map it objectively, then flag the moments a scriptwriter "
    "must study closely."
)

PASS1_INSTRUCTIONS = (
    "Analyse the whole video and respond with STRICT JSON only, matching:\n"
    "{\n"
    '  "summary": str,  // one paragraph\n'
    '  "structure": [str, ...],  // ordered narrative beats\n'
    '  "hot_moments": [\n'
    '    {"timestamp": "MM:SS", "end": "MM:SS"|null, "label": str, "why": str}\n'
    "  ]\n"
    "}\n"
    "Hot moments = hooks, pattern interrupts, retention spikes, emotional "
    "peaks, strong visual edits, or the value payoff. Use MM:SS timestamps "
    "relative to the start. Return 4-10 hot moments. Output JSON only."
)


def build_pass1_request(
    *,
    youtube_url: Optional[str] = None,
    video_file: Any = None,
    seconds: Optional[float] = None,
) -> List[Any]:
    """Build the ordered list of parts for the map request.

    Exactly one video source must be provided: either a ``youtube_url`` (native
    ingestion) or an already-uploaded ``video_file`` handle.

    Args:
        youtube_url: A YouTube URL for native multimodal ingestion.
        video_file: An uploaded-file handle from :meth:`GeminiClient.upload_video`.
        seconds: Optional known duration; when given, the clamped fps is added
            to the prompt as context (purely informational for the model).

    Returns:
        A list of parts suitable for :meth:`GeminiClient.generate`.

    Raises:
        ValueError: If zero or both video sources are supplied.
    """
    if (youtube_url is None) == (video_file is None):
        raise ValueError("provide exactly one of youtube_url or video_file")

    parts: List[Any] = [PASS1_SYSTEM_PROMPT, PASS1_INSTRUCTIONS]
    if seconds is not None:
        fps = config.clamp_fps(config.PASS1_FPS, seconds, config.PASS1_DETAIL)
        parts.append(
            f"(sampling context: ~{fps:.2f} fps, detail={config.PASS1_DETAIL}, "
            f"duration={seconds:.0f}s)"
        )
    parts.append(youtube_part(youtube_url) if youtube_url else video_file)
    return parts


def _strip_code_fence(text: str) -> str:
    """Remove a leading/trailing markdown code fence if present."""
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```[a-zA-Z0-9]*\n?", "", stripped)
        stripped = re.sub(r"\n?```$", "", stripped)
    return stripped.strip()


def parse_pass1_output(text: str) -> VideoMap:
    """Parse model text into a :class:`VideoMap`.

    Tolerant of code fences and of partial/invalid JSON: anything that cannot be
    parsed is preserved in ``raw_text`` and the structured fields are left empty.

    Args:
        text: Raw model output.

    Returns:
        A populated :class:`VideoMap`.
    """
    video_map = VideoMap(raw_text=text)
    candidate = _strip_code_fence(text)
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError:
        return video_map
    if not isinstance(data, dict):
        return video_map

    video_map.summary = str(data.get("summary", "") or "")
    structure = data.get("structure", [])
    if isinstance(structure, list):
        video_map.structure = [str(item) for item in structure]

    moments: List[HotMoment] = []
    for item in data.get("hot_moments", []) or []:
        if not isinstance(item, dict):
            continue
        ts = str(item.get("timestamp", "")).strip()
        if not _TIMESTAMP_RE.match(ts):
            continue
        end = item.get("end")
        end_str = str(end).strip() if end else None
        if end_str and not _TIMESTAMP_RE.match(end_str):
            end_str = None
        moments.append(
            HotMoment(
                timestamp=ts,
                why=str(item.get("why", "") or ""),
                end=end_str,
                label=(str(item["label"]) if item.get("label") else None),
            )
        )
    video_map.hot_moments = moments
    return video_map


def run_pass1(
    *,
    youtube_url: Optional[str] = None,
    video_file: Any = None,
    seconds: Optional[float] = None,
    client: Optional[GeminiClient] = None,
    model: str = config.MODEL_PASS1,
) -> VideoMap:
    """Execute the map pass end-to-end and return a :class:`VideoMap`.

    Args:
        youtube_url: YouTube URL for native ingestion (mutually exclusive with
            ``video_file``).
        video_file: Uploaded-file handle (mutually exclusive with ``youtube_url``).
        seconds: Optional known duration for fps context.
        client: Optional pre-built client; defaults to the shared singleton.
        model: Override the pass-1 model id.

    Returns:
        The parsed :class:`VideoMap`.
    """
    gemini = client or get_client()
    parts = build_pass1_request(
        youtube_url=youtube_url, video_file=video_file, seconds=seconds
    )
    response = gemini.generate(model, parts)
    return parse_pass1_output(response.text)


if __name__ == "__main__":  # pragma: no cover - smoke test
    sample = (
        '```json\n{"summary": "demo", "structure": ["hook", "body"], '
        '"hot_moments": [{"timestamp": "00:03", "label": "hook", '
        '"why": "strong cold open"}]}\n```'
    )
    parsed = parse_pass1_output(sample)
    print(json.dumps(parsed.to_dict(), indent=2))
