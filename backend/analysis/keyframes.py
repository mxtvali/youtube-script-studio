"""Subprocess wrappers for video probing, download and keyframe extraction.

These helpers shell out to ``ffprobe``, ``yt-dlp`` and ``ffmpeg`` (all listed as
preinstalled in the sandbox). Everything is lazy and guarded:

* No binary is invoked at import time.
* Missing binaries raise a clear :class:`BinaryNotFoundError` only when the
  helper is actually called.
* Functions are pure with respect to their inputs (they only read the given
  path / url and write into the given output directory).

This lets the module import cleanly in an environment without ffmpeg, which is
important for unit tests and for the integrating agent.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence


class BinaryNotFoundError(RuntimeError):
    """Raised when a required external binary is not available on PATH."""


class SubprocessError(RuntimeError):
    """Raised when an external command exits with a non-zero status."""


@dataclass(frozen=True)
class Keyframe:
    """A single extracted frame.

    Attributes:
        index: Zero-based ordinal of the frame within the extraction.
        path: Absolute path to the image file on disk.
        timestamp: Best-effort capture time in seconds from the clip start.
    """

    index: int
    path: str
    timestamp: float


def _require(binary: str) -> str:
    """Return the resolved path to ``binary`` or raise if it is missing."""
    resolved = shutil.which(binary)
    if resolved is None:
        raise BinaryNotFoundError(
            f"required binary {binary!r} not found on PATH; "
            "install it or run in the sandbox where it is preinstalled"
        )
    return resolved


def _run(cmd: Sequence[str], *, timeout: Optional[float] = None) -> str:
    """Run a command, returning stdout, raising :class:`SubprocessError`."""
    try:
        proc = subprocess.run(
            list(cmd),
            check=True,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.CalledProcessError as exc:  # pragma: no cover - needs binary
        raise SubprocessError(
            f"command {cmd[0]!r} failed with code {exc.returncode}: "
            f"{exc.stderr.strip()}"
        ) from exc
    return proc.stdout


def probe_duration(path: str | os.PathLike[str], *, timeout: float = 60.0) -> float:
    """Return the duration of a media file in seconds using ``ffprobe``.

    Args:
        path: Path to a local media file.
        timeout: Maximum seconds to wait for ffprobe.

    Returns:
        Duration in seconds (float).

    Raises:
        BinaryNotFoundError: If ffprobe is not installed.
        FileNotFoundError: If ``path`` does not exist.
        SubprocessError: If ffprobe fails or returns no duration.
    """
    src = Path(path)
    if not src.exists():
        raise FileNotFoundError(str(src))
    ffprobe = _require("ffprobe")
    out = _run(
        [
            ffprobe,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(src),
        ],
        timeout=timeout,
    )
    try:
        data = json.loads(out)
    except json.JSONDecodeError as exc:  # pragma: no cover - needs binary
        raise SubprocessError("ffprobe returned invalid JSON") from exc

    fmt = data.get("format", {})
    if "duration" in fmt:
        return float(fmt["duration"])
    for stream in data.get("streams", []):
        if "duration" in stream:
            return float(stream["duration"])
    raise SubprocessError("could not determine duration from ffprobe output")


def download_youtube(
    url: str,
    out_dir: str | os.PathLike[str],
    *,
    fmt: str = "bv*[height<=1080]+ba/b[height<=1080]",
    timeout: float = 600.0,
) -> str:
    """Download a YouTube video to ``out_dir`` using ``yt-dlp``.

    Args:
        url: The video URL.
        out_dir: Directory to download into (created if missing).
        fmt: yt-dlp format selector. Defaults to <=1080p muxed.
        timeout: Maximum seconds to wait for the download.

    Returns:
        Absolute path to the downloaded media file.

    Raises:
        BinaryNotFoundError: If yt-dlp is not installed.
        SubprocessError: If the download fails or no file is produced.
    """
    dest = Path(out_dir)
    dest.mkdir(parents=True, exist_ok=True)
    yt_dlp = _require("yt-dlp")
    output_template = str(dest / "%(id)s.%(ext)s")
    _run(
        [
            yt_dlp,
            "--no-playlist",
            "--no-progress",
            "-f",
            fmt,
            "-o",
            output_template,
            "--print",
            "after_move:filepath",
            url,
        ],
        timeout=timeout,
    )
    # yt-dlp prints the final filepath; fall back to newest file in dest.
    candidates = sorted(
        (p for p in dest.iterdir() if p.is_file()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not candidates:
        raise SubprocessError("yt-dlp produced no output file")
    return str(candidates[0].resolve())


def extract_keyframes(
    path: str | os.PathLike[str],
    fps: float,
    out_dir: str | os.PathLike[str],
    *,
    start: Optional[float] = None,
    end: Optional[float] = None,
    timeout: float = 600.0,
) -> List[Keyframe]:
    """Extract frames from a video at ``fps`` frames per second via ``ffmpeg``.

    Args:
        path: Path to a local video file.
        fps: Target frames per second (must be > 0).
        out_dir: Directory to write JPEG frames into (created if missing).
        start: Optional clip start in seconds (for zoom passes).
        end: Optional clip end in seconds.
        timeout: Maximum seconds to wait for ffmpeg.

    Returns:
        A list of :class:`Keyframe` ordered by capture time.

    Raises:
        BinaryNotFoundError: If ffmpeg is not installed.
        FileNotFoundError: If ``path`` does not exist.
        ValueError: If ``fps`` <= 0 or the time window is invalid.
        SubprocessError: If ffmpeg fails.
    """
    if fps <= 0:
        raise ValueError("fps must be positive")
    src = Path(path)
    if not src.exists():
        raise FileNotFoundError(str(src))
    if start is not None and start < 0:
        raise ValueError("start must be >= 0")
    if start is not None and end is not None and end <= start:
        raise ValueError("end must be greater than start")

    dest = Path(out_dir)
    dest.mkdir(parents=True, exist_ok=True)
    ffmpeg = _require("ffmpeg")

    cmd: List[str] = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y"]
    if start is not None:
        cmd += ["-ss", f"{start:.3f}"]
    cmd += ["-i", str(src)]
    if end is not None:
        duration = end - (start or 0.0)
        cmd += ["-t", f"{duration:.3f}"]
    pattern = str(dest / "frame_%06d.jpg")
    cmd += ["-vf", f"fps={fps}", "-q:v", "2", pattern]
    _run(cmd, timeout=timeout)

    frames: List[Keyframe] = []
    offset = start or 0.0
    for i, frame_path in enumerate(sorted(dest.glob("frame_*.jpg"))):
        frames.append(
            Keyframe(
                index=i,
                path=str(frame_path.resolve()),
                timestamp=offset + i / fps,
            )
        )
    return frames


if __name__ == "__main__":  # pragma: no cover - smoke test
    for name in ("ffprobe", "ffmpeg", "yt-dlp"):
        print(f"{name}: {'found' if shutil.which(name) else 'MISSING'}")
