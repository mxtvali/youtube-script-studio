"""Configuration constants for the two-pass Gemini video analysis.

All values come from the shared build spec. Keeping them in one place lets the
map/zoom passes share a single source of truth and makes the token-budget math
testable in isolation.

The module is pure: it has no side effects, performs no network calls, and is
safe to import anywhere.
"""

from __future__ import annotations

from typing import Dict, Literal

# --- Models -----------------------------------------------------------------

#: Cheap, fast model used for the whole-video mapping pass.
MODEL_PASS1: str = "gemini-3.5-flash"

#: Higher-quality model used for deep-diving individual hot moments.
MODEL_PASS2: str = "gemini-3.1-pro"


# --- Detail levels ----------------------------------------------------------

DetailLevel = Literal["HIGH", "MEDIUM", "LOW"]

#: Approximate token cost of a single sampled frame at each detail level.
TOKENS_PER_FRAME: Dict[str, int] = {
    "HIGH": 280,
    "MEDIUM": 70,
    "LOW": 70,
}

#: Approximate token cost of one second of audio.
AUDIO_TOKENS_PER_SEC: int = 32

#: Total multimodal token budget for a single request.
TOKEN_BUDGET: int = 900_000


# --- Per-pass sampling defaults --------------------------------------------

#: Pass 1 maps the whole video: MEDIUM detail, ~1 frame/sec.
PASS1_DETAIL: DetailLevel = "MEDIUM"
PASS1_FPS: float = 1.0

#: Pass 2 zooms into hot moments: HIGH detail, ~5 frames/sec.
PASS2_DETAIL: DetailLevel = "HIGH"
PASS2_FPS: float = 5.0


def tokens_per_frame(detail: str) -> int:
    """Return the token cost per frame for a detail level.

    Args:
        detail: One of ``"HIGH"``, ``"MEDIUM"`` or ``"LOW"`` (case-insensitive).

    Returns:
        The per-frame token cost.

    Raises:
        KeyError: If ``detail`` is not a known level.
    """
    return TOKENS_PER_FRAME[detail.upper()]


def fps_max(
    seconds: float,
    tokens_per_frame: int,
    budget: int = TOKEN_BUDGET,
    audio_tokens_per_sec: int = AUDIO_TOKENS_PER_SEC,
) -> float:
    """Compute the maximum sustainable sampling fps for a video.

    Implements the spec formula::

        fps_max = (TOKEN_BUDGET / seconds - AUDIO_TOKENS_PER_SEC) / tokens_per_frame

    The audio track is assumed to be sent alongside the frames, so its cost is
    subtracted from the per-second budget before dividing by the per-frame cost.

    Args:
        seconds: Duration of the video in seconds. Must be > 0.
        tokens_per_frame: Token cost of a single frame at the target detail.
            Must be > 0.
        budget: Total token budget for the request. Defaults to
            :data:`TOKEN_BUDGET`.
        audio_tokens_per_sec: Per-second audio token cost. Defaults to
            :data:`AUDIO_TOKENS_PER_SEC`.

    Returns:
        The maximum fps that keeps the request within ``budget``. Clamped to
        ``0.0`` if the budget cannot even cover the audio track.

    Raises:
        ValueError: If ``seconds`` or ``tokens_per_frame`` is not positive.
    """
    if seconds <= 0:
        raise ValueError("seconds must be positive")
    if tokens_per_frame <= 0:
        raise ValueError("tokens_per_frame must be positive")

    per_second_budget = budget / seconds
    frame_budget = per_second_budget - audio_tokens_per_sec
    if frame_budget <= 0:
        return 0.0
    return frame_budget / tokens_per_frame


def clamp_fps(desired_fps: float, seconds: float, detail: str) -> float:
    """Clamp a desired fps to what the token budget allows for a given detail.

    Args:
        desired_fps: The fps we would like to sample at.
        seconds: Duration of the video in seconds.
        detail: Detail level used to look up the per-frame token cost.

    Returns:
        ``min(desired_fps, fps_max(...))`` but never below ``0.0``.
    """
    ceiling = fps_max(seconds, tokens_per_frame(detail))
    return max(0.0, min(desired_fps, ceiling))


if __name__ == "__main__":  # pragma: no cover - smoke test
    sample_seconds = 600.0  # a 10 minute video
    for level in ("LOW", "MEDIUM", "HIGH"):
        ceiling = fps_max(sample_seconds, tokens_per_frame(level))
        print(
            f"{level:>6}: fps_max over {sample_seconds:.0f}s = {ceiling:.3f} "
            f"(tokens/frame={tokens_per_frame(level)})"
        )
