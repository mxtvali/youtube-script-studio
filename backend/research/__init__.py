"""Research engine package for YouTube Script Studio.

Provides a provider-agnostic deep-research pipeline used to build a rich
("полный фарш") brief before the scriptwriting pipeline runs.

Public surface:
- ``PerplexityClient`` / ``PerplexityResult`` – lazy Perplexity web search.
- ``research`` / ``GeminiResearcher`` – LLM research via the role router.
- ``ResearchEngine`` and the ``ResearchResult`` model – the orchestrator.

Every client in this package is lazy: importing the package never requires
network access or API keys.
"""

from __future__ import annotations

from .perplexity import PerplexityClient, PerplexityResult
from .gemini_research import GeminiResearcher, research
from .engine import (
    ResearchEngine,
    ResearchResult,
    ResearchSection,
    Source,
)

__all__ = [
    "PerplexityClient",
    "PerplexityResult",
    "GeminiResearcher",
    "research",
    "ResearchEngine",
    "ResearchResult",
    "ResearchSection",
    "Source",
]
