"""Lazy Gemini multimodal client wrapper.

The sandbox has no network access and may not have a Gemini SDK installed, so
this module must import cleanly with neither the package nor an API key present.
The real client is therefore constructed lazily on first use.

Supported backends (probed in order):

1. ``google-genai`` (the newer ``google.genai`` SDK).
2. ``google-generativeai`` (the older ``google.generativeai`` SDK).

If neither import succeeds, :func:`get_client` raises
:class:`GeminiUnavailableError` with guidance. The :data:`GEMINI_API_KEY`
environment variable is read at call time, never at import.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, List, Optional, Sequence


class GeminiUnavailableError(RuntimeError):
    """Raised when no Gemini SDK or no API key is available."""


@dataclass
class GeminiResponse:
    """Normalized response from a Gemini generate call.

    Attributes:
        text: The concatenated text output.
        raw: The underlying SDK response object (for advanced callers).
    """

    text: str
    raw: Any = None


@dataclass
class GeminiClient:
    """Thin, lazily-initialised wrapper around a Gemini SDK.

    The wrapper deliberately keeps a tiny surface area: upload a video, then
    generate from a list of parts. Both methods raise if the client could not
    be initialised (missing SDK or key).
    """

    api_key: Optional[str] = None
    _backend: Optional[str] = field(default=None, init=False, repr=False)
    _impl: Any = field(default=None, init=False, repr=False)

    def _ensure(self) -> None:
        """Initialise the underlying SDK client on first use."""
        if self._impl is not None:
            return
        key = self.api_key or os.environ.get("GEMINI_API_KEY")
        if not key:
            raise GeminiUnavailableError(
                "GEMINI_API_KEY is not set; cannot initialise Gemini client"
            )
        # Prefer the newer google-genai SDK.
        try:
            from google import genai  # type: ignore

            self._impl = genai.Client(api_key=key)
            self._backend = "google-genai"
            return
        except Exception:  # noqa: BLE001 - fall through to legacy SDK
            pass
        try:
            import google.generativeai as legacy  # type: ignore

            legacy.configure(api_key=key)
            self._impl = legacy
            self._backend = "google-generativeai"
            return
        except Exception as exc:  # noqa: BLE001
            raise GeminiUnavailableError(
                "no supported Gemini SDK is installed "
                "(tried google-genai and google-generativeai)"
            ) from exc

    @property
    def backend(self) -> Optional[str]:
        """Name of the resolved backend, or ``None`` before initialisation."""
        return self._backend

    def upload_video(self, path: str) -> Any:
        """Upload a local video file via the Files API and return its handle.

        Args:
            path: Path to a local video file.

        Returns:
            The SDK-specific uploaded-file handle, usable as a generate part.
        """
        self._ensure()
        if self._backend == "google-genai":
            return self._impl.files.upload(file=path)
        # legacy SDK
        return self._impl.upload_file(path)

    def generate(self, model: str, parts: Sequence[Any]) -> GeminiResponse:
        """Generate content from a list of multimodal parts.

        Args:
            model: Model id, e.g. ``"gemini-3.5-flash"``.
            parts: Ordered list of parts (text strings, uploaded files, or
                ``{"file_data": {"file_uri": ...}}`` style dicts for YouTube
                URLs).

        Returns:
            A :class:`GeminiResponse` with the model's text output.
        """
        self._ensure()
        if self._backend == "google-genai":
            resp = self._impl.models.generate_content(
                model=model, contents=list(parts)
            )
            return GeminiResponse(text=getattr(resp, "text", "") or "", raw=resp)
        # legacy SDK
        gen_model = self._impl.GenerativeModel(model)
        resp = gen_model.generate_content(list(parts))
        return GeminiResponse(text=getattr(resp, "text", "") or "", raw=resp)


def youtube_part(url: str) -> dict:
    """Build a generate part that references a YouTube URL for native ingest.

    Args:
        url: The YouTube watch URL.

    Returns:
        A dict part understood by the Gemini SDKs for native video ingestion.
    """
    return {"file_data": {"file_uri": url}}


_DEFAULT_CLIENT: Optional[GeminiClient] = None


def get_client(api_key: Optional[str] = None) -> GeminiClient:
    """Return a process-wide :class:`GeminiClient` (created lazily).

    A fresh client is returned when an explicit ``api_key`` is supplied;
    otherwise a cached singleton is reused so the Files API session (and its
    ~48h handle reuse) is shared across passes.
    """
    global _DEFAULT_CLIENT
    if api_key is not None:
        return GeminiClient(api_key=api_key)
    if _DEFAULT_CLIENT is None:
        _DEFAULT_CLIENT = GeminiClient()
    return _DEFAULT_CLIENT


if __name__ == "__main__":  # pragma: no cover - smoke test
    client = get_client()
    print("client constructed; backend resolved lazily:", client.backend)
    print("GEMINI_API_KEY present:", bool(os.environ.get("GEMINI_API_KEY")))
