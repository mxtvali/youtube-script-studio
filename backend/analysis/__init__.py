"""Video analysis / niche package.

Two-pass Gemini native-multimodal competitor analysis:

* Pass 1 (map): cheaply map the whole video at MEDIUM detail / low fps and
  surface "hot moments" worth a closer look.
* Pass 2 (zoom): deep-dive each hot moment at HIGH detail / high fps.
* Niche profile: synthesize one or more analyzed competitor videos into a
  structured profile (hooks, pacing, recurring beats, gaps to exploit).

Every module in this package is importable without network access, API keys, or
external binaries (ffmpeg/ffprobe/yt-dlp). Heavy clients and subprocess calls
are created/invoked lazily at call time, never at import time.
"""

from backend.analysis import config

__all__ = ["config"]
