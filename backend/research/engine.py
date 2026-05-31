"""Research orchestration engine.

The :class:`ResearchEngine` turns a raw idea/topic brief into a structured,
source-backed :class:`ResearchResult` that downstream scriptwriting agents
(Архитектор → Сценарист → Линтер → Критик) can rely on.

Pipeline (all steps degrade gracefully when no model/key is present, so the
module is fully importable and ``run`` never raises just because the sandbox is
offline):

1. **Decompose** the brief into focused sub-questions.
2. **Gather** evidence per sub-question: live web search (Perplexity) plus
   reasoning research (router ``research`` role).
3. **Compile** a :class:`ResearchResult`: synthesized summary, key facts,
   candidate angles, de-duplicated sources, and the raw per-question sections.

The engine is provider-agnostic: every LLM call goes through the role router
and every external client is lazy/guarded.
"""

from __future__ import annotations

import json
import re
from typing import Literal, Optional

from pydantic import BaseModel, Field

from .gemini_research import GeminiResearcher, ResearchUnavailableError
from .perplexity import PerplexityClient, PerplexityError

#: Supported depth presets mapped to a target sub-question count.
DEPTH_QUESTIONS: dict[str, int] = {"quick": 3, "full": 6, "deep": 10}

Depth = Literal["quick", "full", "deep"]


class Source(BaseModel):
    """A single cited source."""

    url: str
    title: Optional[str] = None


class ResearchSection(BaseModel):
    """Raw evidence gathered for one sub-question."""

    question: str
    web_findings: str = ""
    reasoning_findings: str = ""
    sources: list[str] = Field(default_factory=list)


class ResearchResult(BaseModel):
    """The compiled research brief.

    Attributes:
        brief: The original input brief.
        summary: A synthesized narrative summary.
        key_facts: Concrete, citeable facts.
        angles: Candidate narrative angles / hooks for the script.
        sources: De-duplicated list of all source URLs.
        raw_sections: Per-sub-question raw evidence.
        depth: The depth preset used.
    """

    brief: str
    summary: str = ""
    key_facts: list[str] = Field(default_factory=list)
    angles: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    raw_sections: list[ResearchSection] = Field(default_factory=list)
    depth: str = "full"


def _dedupe(items: list[str]) -> list[str]:
    """Order-preserving de-duplication of non-empty strings."""
    seen: list[str] = []
    for item in items:
        norm = (item or "").strip()
        if norm and norm not in seen:
            seen.append(norm)
    return seen


def _extract_list(text: str) -> list[str]:
    """Parse a model reply into a clean list of lines.

    Accepts a JSON array if present, otherwise falls back to splitting on
    newlines and stripping common bullet/number prefixes.
    """
    text = (text or "").strip()
    if not text:
        return []
    # Try JSON array first.
    match = re.search(r"\[.*\]", text, re.DOTALL)
    if match:
        try:
            data = json.loads(match.group(0))
            if isinstance(data, list):
                return _dedupe([str(x) for x in data])
        except json.JSONDecodeError:
            pass
    lines = []
    for raw in text.splitlines():
        line = raw.strip()
        line = re.sub(r"^\s*(?:[-*\u2022]|\d+[.)])\s*", "", line)
        if line:
            lines.append(line)
    return _dedupe(lines)


class ResearchEngine:
    """Orchestrates web + reasoning research into a structured brief.

    Args:
        perplexity: Optional pre-built Perplexity client (defaults to one
            reading env vars).
        researcher: Optional pre-built reasoning researcher.
    """

    def __init__(
        self,
        perplexity: Optional[PerplexityClient] = None,
        researcher: Optional[GeminiResearcher] = None,
    ) -> None:
        self.perplexity = perplexity or PerplexityClient()
        self.researcher = researcher or GeminiResearcher()

    # -- step 1: decompose -------------------------------------------------
    def decompose(self, brief: str, count: int) -> list[str]:
        """Break ``brief`` into up to ``count`` focused sub-questions.

        Uses the reasoning model when available; otherwise falls back to a
        deterministic template so the pipeline still produces useful structure
        offline.
        """
        prompt = (
            f"Decompose this video topic into exactly {count} focused, "
            "non-overlapping research sub-questions that would surface "
            "surprising, concrete, story-worthy material. Return a JSON array "
            f"of strings only.\n\nTopic: {brief}"
        )
        try:
            reply = self.researcher.research(prompt)
            questions = _extract_list(reply)[:count]
            if questions:
                return questions
        except ResearchUnavailableError:
            pass
        return self._fallback_questions(brief, count)

    @staticmethod
    def _fallback_questions(brief: str, count: int) -> list[str]:
        """Deterministic sub-questions used when no model is available."""
        templates = [
            f"What is the essential background and context of: {brief}?",
            f"What are the most surprising or counter-intuitive facts about {brief}?",
            f"Who are the key people, players, or examples involved in {brief}?",
            f"What is the timeline or sequence of events for {brief}?",
            f"What tensions, debates, or controversies surround {brief}?",
            f"What concrete numbers, stats, or data describe {brief}?",
            f"What are common misconceptions about {brief}?",
            f"What recent developments or news relate to {brief}?",
            f"What makes {brief} emotionally compelling to a viewer?",
            f"What strong narrative hooks or angles exist for {brief}?",
        ]
        return templates[:count]

    # -- step 2: gather ----------------------------------------------------
    def gather(self, question: str) -> ResearchSection:
        """Collect web + reasoning evidence for a single sub-question."""
        web_findings = ""
        sources: list[str] = []
        if self.perplexity.available:
            try:
                pr = self.perplexity.search(question)
                web_findings = pr.content
                sources = list(pr.citations)
            except PerplexityError:
                web_findings = ""

        reasoning_findings = ""
        try:
            reasoning_findings = self.researcher.research(
                question, context=web_findings
            )
        except ResearchUnavailableError:
            reasoning_findings = ""

        return ResearchSection(
            question=question,
            web_findings=web_findings,
            reasoning_findings=reasoning_findings,
            sources=_dedupe(sources),
        )

    # -- step 3: compile ---------------------------------------------------
    def _synthesize(
        self, brief: str, sections: list[ResearchSection]
    ) -> tuple[str, list[str], list[str]]:
        """Produce (summary, key_facts, angles) from gathered sections.

        Attempts a single structured synthesis call; on failure, falls back to
        concatenating the gathered material so callers always get usable output.
        """
        corpus = "\n\n".join(
            f"Q: {s.question}\nWEB: {s.web_findings}\nREASONING: "
            f"{s.reasoning_findings}"
            for s in sections
        )
        prompt = (
            "You are compiling a research brief for a YouTube script. Using the "
            "material below, return a JSON object with keys: 'summary' (string, "
            "dense narrative), 'key_facts' (array of concrete citeable facts), "
            "'angles' (array of compelling narrative hooks). No slop, every item "
            f"must carry weight.\n\nTOPIC: {brief}\n\nMATERIAL:\n{corpus}"
        )
        try:
            reply = self.researcher.research(prompt)
            parsed = self._parse_synthesis(reply)
            if parsed:
                return parsed
        except ResearchUnavailableError:
            pass

        # Offline fallback: stitch findings together heuristically.
        summary = " ".join(
            s.reasoning_findings or s.web_findings for s in sections
        ).strip()
        key_facts = _dedupe(
            [s.web_findings or s.reasoning_findings for s in sections]
        )
        angles = [f"Angle on: {s.question}" for s in sections]
        return summary, key_facts, angles

    @staticmethod
    def _parse_synthesis(
        reply: str,
    ) -> Optional[tuple[str, list[str], list[str]]]:
        """Parse a JSON synthesis reply into its components."""
        text = (reply or "").strip()
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            return None
        try:
            data = json.loads(match.group(0))
        except json.JSONDecodeError:
            return None
        if not isinstance(data, dict):
            return None
        summary = str(data.get("summary", "")).strip()
        key_facts = _dedupe([str(x) for x in data.get("key_facts", []) or []])
        angles = _dedupe([str(x) for x in data.get("angles", []) or []])
        return summary, key_facts, angles

    # -- public entrypoint -------------------------------------------------
    def run(self, brief: str, depth: Depth = "full") -> ResearchResult:
        """Run the full research pipeline for ``brief``.

        Args:
            brief: The topic / idea brief to research.
            depth: One of ``"quick"``, ``"full"``, ``"deep"``.

        Returns:
            A populated :class:`ResearchResult`.
        """
        count = DEPTH_QUESTIONS.get(depth, DEPTH_QUESTIONS["full"])
        questions = self.decompose(brief, count)
        sections = [self.gather(q) for q in questions]

        all_sources: list[str] = []
        for section in sections:
            all_sources.extend(section.sources)

        summary, key_facts, angles = self._synthesize(brief, sections)

        return ResearchResult(
            brief=brief,
            summary=summary,
            key_facts=key_facts,
            angles=angles,
            sources=_dedupe(all_sources),
            raw_sections=sections,
            depth=depth,
        )


if __name__ == "__main__":  # pragma: no cover - manual smoke
    engine = ResearchEngine()
    result = engine.run("the history of the QWERTY keyboard", depth="quick")
    print(f"sub-questions: {len(result.raw_sections)}")
    print(f"sources: {len(result.sources)}")
