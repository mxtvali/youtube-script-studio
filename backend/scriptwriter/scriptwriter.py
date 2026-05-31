"""The scriptwriter pipeline: Architect -> Writer -> Linter -> Critic.

Turns a :class:`ScriptBrief` plus optional research and a niche profile into a
script where *every line has weight*. The pipeline runs four stages and emits a
final polished version with a full retention/craft scorecard:

* **Architect** (Архитектор) - designs the structure / outline only.
* **Writer** (Сценарист) - drafts the full spoken script from the structure.
* **Linter** (Линтер) - strips AI slop using :mod:`anti_slop` + :mod:`value_graph`.
* **Critic** (Критик, the "Council of Vexes") - hardens the draft for retention.

Design rules shared with the rest of the package:

* **Never invent facts.** Drafting uses only the supplied research; heuristic
  fallbacks never fabricate sources, numbers, or quotes.
* **Imports stay offline.** The LLM router is imported lazily and fully
  guarded; with no provider configured every stage degrades to a deterministic,
  heuristic-only mode instead of raising.

The public surface (mirrored by ``scriptwriter/__init__.py``) is::

    Architect, Writer, Linter, Critic, ScriptPipeline,
    ScriptResult, ScriptBrief, NicheProfile, Research

Quality is measured with :func:`scorecard.compute_scorecard`, :func:`anti_slop.scan`
and :func:`value_graph.analyze` so the pipeline and the standalone tools always
agree.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Union

from pydantic import BaseModel, ConfigDict, Field

from .anti_slop import Issue, scan, summarize
from .value_graph import ValueReport, analyze
from .scorecard import compute_scorecard

# Ordered pipeline stages; values match ``backend.db.models.ScriptStage``.
PIPELINE_STAGES: tuple[str, ...] = ("architect", "writer", "linter", "critic", "final")

# The "Council of Vexes" - adversarial lenses the Critic argues through.
CRITIC_PERSONAS: tuple[str, ...] = (
    "The Skeptic - hunts unearned claims and vague filler.",
    "The Impatient Viewer - drops off the instant a line stops paying off.",
    "The Craftsman - demands concrete detail over generic phrasing.",
    "The Strategist - guards the hook's promise and its payoff.",
)


# --------------------------------------------------------------------------- #
# Input models
# --------------------------------------------------------------------------- #
class ScriptBrief(BaseModel):
    """What the pipeline is asked to write."""

    model_config = ConfigDict(extra="ignore")

    topic: str = Field("", description="The core subject / through-line of the video.")
    title: Optional[str] = Field(None, description="Optional working title.")
    audience: Optional[str] = Field(None, description="Who the video is for.")
    angle: Optional[str] = Field(None, description="Optional chosen angle / hook.")
    target_minutes: Optional[float] = Field(None, description="Optional target runtime.")
    extra_instructions: Optional[str] = Field(None, description="Any extra direction.")

    @property
    def display_title(self) -> str:
        """A human-friendly title for headings."""
        return (self.title or self.topic or "Untitled script").strip() or "Untitled script"

    @property
    def through_line(self) -> str:
        """The topic string used for value/scorecard analysis."""
        return (self.topic or self.title or "").strip()


class Research(BaseModel):
    """Source-backed research the Writer may draw on (and only this)."""

    model_config = ConfigDict(extra="ignore")

    brief: str = ""
    summary: str = ""
    key_facts: List[str] = Field(default_factory=list)
    angles: List[str] = Field(default_factory=list)
    sources: List[str] = Field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return not (self.summary or self.key_facts or self.angles)


class NicheProfile(BaseModel):
    """Synthesized competitor-niche signal used to shape structure and hooks.

    Mirrors :class:`backend.analysis.niche_profile.NicheProfile` but as a
    pydantic model so it round-trips cleanly through the API layer.
    """

    model_config = ConfigDict(extra="ignore")

    hooks_that_work: List[str] = Field(default_factory=list)
    pacing: List[str] = Field(default_factory=list)
    recurring_beats: List[str] = Field(default_factory=list)
    visual_patterns: List[str] = Field(default_factory=list)
    audience_promises: List[str] = Field(default_factory=list)
    gaps_to_exploit: List[str] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# Output models
# --------------------------------------------------------------------------- #
class StageOutput(BaseModel):
    """The result of one pipeline stage."""

    stage: str = Field(..., description="One of PIPELINE_STAGES.")
    title: str = ""
    content: str = ""
    note: str = ""
    llm_used: bool = Field(False, description="True if an LLM produced this stage.")
    scorecard: Optional[Dict[str, Any]] = Field(
        None, description="compute_scorecard(...).as_dict() for script-bearing stages."
    )


class ScriptResult(BaseModel):
    """The full pipeline output: every stage plus the final script + scorecard."""

    brief: ScriptBrief
    stages: List[StageOutput] = Field(default_factory=list)
    final_script: str = ""
    scorecard: Optional[Dict[str, Any]] = None
    issues: List[Issue] = Field(default_factory=list)
    value_report: Optional[ValueReport] = None

    def stage(self, name: str) -> Optional[StageOutput]:
        """Return the :class:`StageOutput` for ``name`` if present."""
        for item in self.stages:
            if item.stage == name:
                return item
        return None


# --------------------------------------------------------------------------- #
# Coercion helpers (accept models, dicts, strings, or sibling result objects)
# --------------------------------------------------------------------------- #
def _as_brief(value: Union["ScriptBrief", str, Dict[str, Any], None, Any]) -> ScriptBrief:
    if isinstance(value, ScriptBrief):
        return value
    if value is None:
        return ScriptBrief()
    if isinstance(value, str):
        return ScriptBrief(topic=value)
    if isinstance(value, dict):
        return ScriptBrief(**value)
    if hasattr(value, "model_dump"):
        return ScriptBrief(**value.model_dump())
    return ScriptBrief(topic=str(value))


def _as_research(value: Union["Research", Dict[str, Any], None, Any]) -> Research:
    if isinstance(value, Research):
        return value
    if value is None:
        return Research()
    if isinstance(value, dict):
        return Research(**value)
    if hasattr(value, "model_dump"):
        return Research(**value.model_dump())
    if hasattr(value, "to_dict"):
        return Research(**value.to_dict())
    return Research()


def _as_niche(value: Union["NicheProfile", Dict[str, Any], None, Any]) -> NicheProfile:
    if isinstance(value, NicheProfile):
        return value
    if value is None:
        return NicheProfile()
    if isinstance(value, dict):
        return NicheProfile(**value)
    if hasattr(value, "to_dict"):
        return NicheProfile(**value.to_dict())
    if hasattr(value, "model_dump"):
        return NicheProfile(**value.model_dump())
    return NicheProfile()


# --------------------------------------------------------------------------- #
# Lazy, guarded LLM access + sibling doc loading
# --------------------------------------------------------------------------- #
def _maybe_llm(role: str):
    """Return a role LLM client, or ``None`` if unavailable (offline-safe)."""
    try:
        from backend.llm.router import for_role  # type: ignore
    except Exception:
        return None
    try:
        return for_role(role)
    except Exception:
        return None


def _llm_chat(client: Any, messages: List[Dict[str, str]]) -> Optional[str]:
    """Best-effort chat call; returns ``None`` on any failure or empty reply."""
    if client is None:
        return None
    try:
        result = client.chat(messages)
    except Exception:
        return None
    text = result if isinstance(result, str) else getattr(result, "content", "")
    text = (text or "").strip()
    return text or None


def _doc(name: str, limit: int = 4000) -> str:
    """Read a sibling guidance doc (rubric / craft notes), trimmed. Offline-safe."""
    try:
        path = Path(__file__).with_name(name)
        if path.exists():
            return path.read_text(encoding="utf-8")[:limit]
    except Exception:
        pass
    return ""


def _bullets(items: List[str], limit: int = 8) -> str:
    return "\n".join(f"- {item}" for item in items[:limit] if str(item).strip())


def _research_block(research: Research) -> str:
    parts: List[str] = []
    if research.summary:
        parts.append(f"SUMMARY:\n{research.summary}")
    if research.key_facts:
        parts.append("KEY FACTS (use only these; do not invent):\n" + _bullets(research.key_facts, 20))
    if research.angles:
        parts.append("CANDIDATE ANGLES:\n" + _bullets(research.angles, 12))
    if research.sources:
        parts.append("SOURCES:\n" + _bullets(research.sources, 12))
    return "\n\n".join(parts) or "(no research supplied)"


def _niche_block(niche: NicheProfile) -> str:
    parts: List[str] = []
    if niche.hooks_that_work:
        parts.append("HOOKS THAT WORK:\n" + _bullets(niche.hooks_that_work))
    if niche.recurring_beats:
        parts.append("RECURRING BEATS:\n" + _bullets(niche.recurring_beats))
    if niche.pacing:
        parts.append("PACING:\n" + _bullets(niche.pacing))
    if niche.audience_promises:
        parts.append("AUDIENCE PROMISES:\n" + _bullets(niche.audience_promises))
    if niche.gaps_to_exploit:
        parts.append("GAPS TO EXPLOIT:\n" + _bullets(niche.gaps_to_exploit))
    return "\n\n".join(parts) or "(no niche profile supplied)"


def _brief_block(brief: ScriptBrief) -> str:
    rows = [f"TOPIC: {brief.topic or brief.display_title}"]
    if brief.title:
        rows.append(f"WORKING TITLE: {brief.title}")
    if brief.audience:
        rows.append(f"AUDIENCE: {brief.audience}")
    if brief.angle:
        rows.append(f"ANGLE: {brief.angle}")
    if brief.target_minutes:
        rows.append(f"TARGET RUNTIME: ~{brief.target_minutes:g} min")
    if brief.extra_instructions:
        rows.append(f"EXTRA INSTRUCTIONS: {brief.extra_instructions}")
    return "\n".join(rows)


_SLOP_RULES = (
    "Hard rules: every line must earn its place (advance the promise, open/sustain "
    "tension, or deliver concrete info). No AI slop, no filler, no hedging, no "
    "'in this video we', no 'not X but Y', no rhetorical-question cascades, no "
    "physiological cliches. Never invent facts, numbers, names, or sources \u2014 use "
    "only the supplied research."
)


# --------------------------------------------------------------------------- #
# Stage: Architect
# --------------------------------------------------------------------------- #
class Architect:
    """Designs the script's structure (not its prose)."""

    role = "architect"

    def run(self, brief: ScriptBrief, research: Research, niche: NicheProfile) -> tuple[str, bool]:
        """Return ``(architecture_text, llm_used)``."""
        messages = self._messages(brief, research, niche)
        text = _llm_chat(_maybe_llm(self.role), messages)
        if text:
            return text, True
        return self._fallback(brief, research, niche), False

    def _messages(self, brief: ScriptBrief, research: Research, niche: NicheProfile) -> List[Dict[str, str]]:
        rubric = _doc("script_rubric.md")
        system = (
            "You are the Architect of a YouTube script. Design the STRUCTURE only \u2014 "
            "hook, body beats, loops to open and pay off, and the close. Do not write "
            "final prose. " + _SLOP_RULES
        )
        if rubric:
            system += "\n\nRUBRIC:\n" + rubric
        user = (
            f"{_brief_block(brief)}\n\nRESEARCH:\n{_research_block(research)}\n\n"
            f"NICHE PROFILE:\n{_niche_block(niche)}\n\n"
            "Output a tight outline: a hook concept (first 15s), 3-6 numbered body "
            "beats each tied to a concrete fact or angle, the loops you open and where "
            "they pay off, and a one-line close that delivers the hook's promise."
        )
        return [{"role": "system", "content": system}, {"role": "user", "content": user}]

    def _fallback(self, brief: ScriptBrief, research: Research, niche: NicheProfile) -> str:
        lines: List[str] = [f"# Architecture \u2014 {brief.display_title}"]
        if brief.angle:
            lines.append(f"Angle: {brief.angle}")
        if brief.audience:
            lines.append(f"Audience: {brief.audience}")

        hooks = niche.hooks_that_work or research.angles
        lines += ["", "## Hook (0-15s)"]
        if hooks:
            lines.append(f"- Open on: {hooks[0]}")
        elif research.key_facts:
            lines.append(f"- Open on the single most concrete detail: {research.key_facts[0]}")
        else:
            lines.append(f"- Open on the sharpest concrete detail about {brief.through_line or 'the topic'}.")

        lines += ["", "## Body beats"]
        beats = niche.recurring_beats or research.angles or research.key_facts
        if beats:
            for i, beat in enumerate(beats[:6], start=1):
                lines.append(f"{i}. {beat}")
        else:
            lines += [
                "1. Establish the stakes.",
                "2. Deliver the core payoff.",
                "3. Show the proof.",
            ]

        if niche.gaps_to_exploit:
            lines += ["", "## Differentiation (gaps to exploit)", _bullets(niche.gaps_to_exploit)]

        lines += ["", "## Close", "- Pay off the hook's promise; end on the single takeaway."]
        return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Stage: Writer
# --------------------------------------------------------------------------- #
class Writer:
    """Drafts the full spoken script from the architecture."""

    role = "writer"

    def run(
        self,
        brief: ScriptBrief,
        architecture: str,
        research: Research,
        niche: NicheProfile,
    ) -> tuple[str, bool]:
        """Return ``(draft_text, llm_used)``."""
        messages = self._messages(brief, architecture, research, niche)
        text = _llm_chat(_maybe_llm(self.role), messages)
        if text:
            return text, True
        return self._fallback(brief, research), False

    def _messages(
        self,
        brief: ScriptBrief,
        architecture: str,
        research: Research,
        niche: NicheProfile,
    ) -> List[Dict[str, str]]:
        craft = _doc("prose_craft.md")
        system = (
            "You are the Writer. Turn the architecture into a full, spoken-word "
            "YouTube script. Conversational, concrete, every sentence carries weight. "
            + _SLOP_RULES
        )
        if craft:
            system += "\n\nCRAFT NOTES:\n" + craft
        user = (
            f"{_brief_block(brief)}\n\nARCHITECTURE:\n{architecture}\n\n"
            f"RESEARCH:\n{_research_block(research)}\n\n"
            "Write the script as spoken lines (one beat per line). Open with the hook "
            "in the first line. Use only facts present in the research."
        )
        return [{"role": "system", "content": system}, {"role": "user", "content": user}]

    def _fallback(self, brief: ScriptBrief, research: Research) -> str:
        """Assemble a lean draft strictly from supplied material (no fabrication)."""
        lines: List[str] = []
        hooks = research.angles
        if hooks:
            lines.append(hooks[0])
        elif research.summary:
            first = research.summary.strip().split(". ")[0].strip()
            if first:
                lines.append(first if first.endswith(".") else first + ".")
        elif brief.through_line:
            lines.append(brief.through_line + ".")

        for fact in research.key_facts:
            if str(fact).strip():
                lines.append(str(fact).strip())

        if not research.key_facts and research.summary:
            lines.append(research.summary.strip())

        if len(research.angles) > 1:
            lines.append(research.angles[-1])

        deduped: List[str] = []
        for line in lines:
            if line and line not in deduped:
                deduped.append(line)
        return "\n".join(deduped)


# --------------------------------------------------------------------------- #
# Stage: Linter
# --------------------------------------------------------------------------- #
class Linter:
    """Removes AI slop using the anti-slop scanner and the value graph."""

    role = "linter"

    def run(self, script: str, brief: ScriptBrief) -> tuple[str, bool]:
        """Return ``(linted_text, llm_used)``."""
        issues = scan(script)
        if not issues:
            return script, False
        messages = self._messages(script, brief, issues)
        text = _llm_chat(_maybe_llm(self.role), messages)
        if text:
            return text, True
        return self._fallback(script, brief), False

    def _messages(self, script: str, brief: ScriptBrief, issues: List[Issue]) -> List[Dict[str, str]]:
        listing = "\n".join(
            f"L{i.line}:{i.column} [{i.category}/{i.severity}] {i.matched_text!r} \u2014 {i.suggestion}"
            for i in issues[:80]
        )
        system = (
            "You are the Linter. Rewrite the script to remove every flagged slop "
            "marker while preserving meaning and all factual content. Return only the "
            "cleaned script. " + _SLOP_RULES
        )
        user = f"FLAGGED ISSUES:\n{listing}\n\nSCRIPT:\n{script}"
        return [{"role": "system", "content": system}, {"role": "user", "content": user}]

    def _fallback(self, script: str, brief: ScriptBrief) -> str:
        """Drop dead lines (value-graph) without inventing replacements."""
        report = analyze(script, topic=brief.through_line or None)
        dead = set(report.dead_line_indexes)
        kept = [lv.text for lv in report.lines if not (lv.index in dead and lv.text.strip())]
        cleaned = "\n".join(kept).strip()
        return cleaned or script


# --------------------------------------------------------------------------- #
# Stage: Critic (the Council of Vexes)
# --------------------------------------------------------------------------- #
class Critic:
    """Hardens the draft for retention by arguing through adversarial lenses."""

    role = "critic"

    def run(
        self,
        script: str,
        brief: ScriptBrief,
        research: Research,
        niche: NicheProfile,
    ) -> tuple[str, bool, str]:
        """Return ``(revised_text, llm_used, critique_note)``."""
        note = self._note(script, brief)
        messages = self._messages(script, brief, research)
        text = _llm_chat(_maybe_llm(self.role), messages)
        if text:
            return text, True, note
        # Offline: keep the linted text; the note reports what to fix manually.
        return script, False, note

    def _note(self, script: str, brief: ScriptBrief) -> str:
        card = compute_scorecard(script, topic=brief.through_line or None)
        failing = [name for name, metric in card.metrics.items() if not metric.passed]
        issues = scan(script)
        slop = summarize(issues)
        slop_total = sum(slop.values())
        weak = ", ".join(failing) if failing else "none"
        return (
            f"Council of Vexes verdict: overall {card.overall}/100; "
            f"weak metrics: {weak}; {slop_total} slop marker(s)."
        )

    def _messages(self, script: str, brief: ScriptBrief, research: Research) -> List[Dict[str, str]]:
        panel = "\n".join(f"- {p}" for p in CRITIC_PERSONAS)
        system = (
            "You are the Council of Vexes, a panel of ruthless YouTube script critics. "
            "Argue through each lens, then return a single revised script that survives "
            "all of them. Tighten the hook, keep loops paying off, cut anything that "
            "does not earn its place. Return only the revised script. " + _SLOP_RULES
            + "\n\nPANEL:\n" + panel
        )
        user = (
            f"{_brief_block(brief)}\n\nRESEARCH:\n{_research_block(research)}\n\n"
            f"DRAFT TO HARDEN:\n{script}"
        )
        return [{"role": "system", "content": system}, {"role": "user", "content": user}]


# --------------------------------------------------------------------------- #
# Pipeline
# --------------------------------------------------------------------------- #
class ScriptPipeline:
    """Runs Architect -> Writer -> Linter -> Critic -> final.

    Use :meth:`run` for a single :class:`ScriptResult`, or :meth:`run_iter` to
    stream :class:`StageOutput` objects as each stage completes (used by the
    SSE script route).
    """

    def __init__(self) -> None:
        self.architect = Architect()
        self.writer = Writer()
        self.linter = Linter()
        self.critic = Critic()

    def run_iter(
        self,
        brief: Union[ScriptBrief, str, Dict[str, Any], None],
        niche_profile: Union[NicheProfile, Dict[str, Any], None, Any] = None,
        research: Union[Research, Dict[str, Any], None, Any] = None,
    ) -> Iterator[StageOutput]:
        """Yield one :class:`StageOutput` per stage, in pipeline order."""
        b = _as_brief(brief)
        n = _as_niche(niche_profile)
        r = _as_research(research)
        topic = b.through_line or None

        architecture, used = self.architect.run(b, r, n)
        yield StageOutput(
            stage="architect",
            title=b.display_title,
            content=architecture,
            note="Structure / outline",
            llm_used=used,
        )

        draft, used = self.writer.run(b, architecture, r, n)
        yield self._scored("writer", b, draft, used, "First full draft", topic)

        linted, used = self.linter.run(draft, b)
        remaining = len(scan(linted))
        yield self._scored(
            "linter", b, linted, used, f"Anti-slop pass: {remaining} marker(s) remaining", topic
        )

        revised, used, critique = self.critic.run(linted, b, r, n)
        yield self._scored("critic", b, revised, used, critique, topic)

        yield self._scored("final", b, revised, False, "Final polished script", topic)

    def run(
        self,
        brief: Union[ScriptBrief, str, Dict[str, Any], None],
        niche_profile: Union[NicheProfile, Dict[str, Any], None, Any] = None,
        research: Union[Research, Dict[str, Any], None, Any] = None,
    ) -> ScriptResult:
        """Run the full pipeline and return a :class:`ScriptResult`."""
        b = _as_brief(brief)
        stages = list(self.run_iter(b, niche_profile, research))
        final_script = stages[-1].content if stages else ""
        scorecard = stages[-1].scorecard if stages else None
        topic = b.through_line or None
        return ScriptResult(
            brief=b,
            stages=stages,
            final_script=final_script,
            scorecard=scorecard,
            issues=scan(final_script),
            value_report=analyze(final_script, topic=topic),
        )

    @staticmethod
    def _scored(
        stage: str,
        brief: ScriptBrief,
        content: str,
        used: bool,
        note: str,
        topic: Optional[str],
    ) -> StageOutput:
        card = compute_scorecard(content, topic=topic) if content.strip() else None
        return StageOutput(
            stage=stage,
            title=brief.display_title,
            content=content,
            note=note,
            llm_used=used,
            scorecard=card.as_dict() if card else None,
        )


__all__ = [
    "Architect",
    "Writer",
    "Linter",
    "Critic",
    "ScriptPipeline",
    "ScriptResult",
    "ScriptBrief",
    "NicheProfile",
    "Research",
    "StageOutput",
    "PIPELINE_STAGES",
    "CRITIC_PERSONAS",
]


if __name__ == "__main__":  # pragma: no cover - manual smoke test
    demo_research = Research(
        summary="DaVinci Resolve has a single setting that dramatically cuts render time.",
        key_facts=[
            "Switching the decode setting cut a 40-minute render to 6 minutes.",
            "The toggle lives under Project Settings > Decode Options.",
        ],
        angles=["The one render setting most editors never touch."],
    )
    demo_niche = NicheProfile(
        hooks_that_work=["Lead with the concrete before/after number."],
        gaps_to_exploit=["Nobody explains *why* the setting works."],
    )
    result = ScriptPipeline().run(
        ScriptBrief(topic="speed up video renders", title="Cut your render time"),
        niche_profile=demo_niche,
        research=demo_research,
    )
    for s in result.stages:
        score = s.scorecard["overall"] if s.scorecard else "-"
        print(f"[{s.stage}] llm={s.llm_used} overall={score} :: {s.note}")
    print("\nFINAL:\n" + result.final_script)
