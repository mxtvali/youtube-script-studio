"""Scriptwriter pipeline package.

The heart of YouTube Script Studio: turn research + a niche profile into a
script where *every line has weight* — no AI slop, no filler, viewer enjoyment
first.

Pipeline (see ``script_rubric.md``):
    Architect -> Writer -> Linter -> Critic

Quality tooling:
    * :mod:`anti_slop`  - programmatic banned-vocab / banned-syntax checker
    * :mod:`value_graph` - per-line "does this line earn its place" analysis
    * :mod:`scorecard`  - retention + craft scorecard for a whole script

Hard rule shared by every module: **NEVER invent facts.** Drafting uses only
the supplied research. Heuristics never fabricate sources, numbers, or quotes.

Every module imports cleanly without network access or API keys. LLM access is
lazy and guarded; when no provider is configured the pipeline degrades to
heuristic-only mode instead of raising at import time.
"""

from __future__ import annotations

from .anti_slop import Issue, scan
from .value_graph import LineValue, ValueReport, VonValueReport, analyze
from .scorecard import Scorecard, compute_scorecard
from .scriptwriter import (
    Architect,
    Critic,
    Linter,
    NicheProfile,
    Research,
    ScriptBrief,
    ScriptPipeline,
    ScriptResult,
    Writer,
)

__all__ = [
    "Issue",
    "scan",
    "LineValue",
    "ValueReport",
    "VonValueReport",
    "analyze",
    "Scorecard",
    "compute_scorecard",
    "Architect",
    "Writer",
    "Linter",
    "Critic",
    "ScriptPipeline",
    "ScriptResult",
    "ScriptBrief",
    "NicheProfile",
    "Research",
]
