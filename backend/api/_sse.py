"""Server-Sent Events (SSE) formatting helpers.

Small, dependency-free helpers used by the streaming routes (idea chat and the
scriptwriter pipeline). We deliberately avoid a hard dependency on
``sse-starlette`` so the module imports cleanly offline; callers wrap these
strings in a :class:`starlette.responses.StreamingResponse` with media type
``text/event-stream``.
"""

from __future__ import annotations

import json
from typing import Any, Optional


def sse_event(data: Any, event: Optional[str] = None) -> str:
    """Format ``data`` as a single SSE message.

    Args:
        data: Either a pre-formatted ``str`` or any JSON-serialisable value
            (which is encoded with :func:`json.dumps`).
        event: Optional SSE ``event:`` name (e.g. ``"stage"``, ``"done"``,
            ``"error"``).

    Returns:
        A string terminated by a blank line, ready to be yielded from a
        streaming response body.
    """
    if not isinstance(data, str):
        data = json.dumps(data, ensure_ascii=False, default=str)
    lines = []
    if event:
        lines.append(f"event: {event}")
    # Multi-line payloads must repeat the ``data:`` field per line.
    for line in data.split("\n") or [""]:
        lines.append(f"data: {line}")
    return "\n".join(lines) + "\n\n"


__all__ = ["sse_event"]
