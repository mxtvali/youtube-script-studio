"""Value graph — does every line earn its place?

Scores each line of a script for how much it advances the three jobs a line can
do (see ``prose_craft.md`` and ``script_rubric.md``):

* **promise**  — ties to the video's through-line / topic.
* **tension**  — opens or sustains a loop, stakes, or pressure.
* **info**     — delivers concrete, specific information the viewer wants.

Lines that advance none of these are flagged as **dead lines**. The default
implementation is a transparent heuristic that needs no network or keys. An
optional LLM assist (``for_role('critic')``) can refine scores when a provider
is configured; it is lazy and guarded so imports never fail offline.

Hard rule: this module never fabricates facts. It only measures the supplied
text; it does not add content.

Example
-------
>>> report = analyze(["Here's the one trick that cut my render time in half.",
...                    "Anyway, yeah, so basically that's kind of it."])
>>> report.lines[1].is_dead
True
"""

from __future__ import annotations

import re
from typing import List, Optional, Sequence

from pydantic import BaseModel, Field

from .anti_slop import scan

# ---------------------------------------------------------------------------
# Heuristic signal vocabularies
# ---------------------------------------------------------------------------

_TENSION_MARKERS = [
    "but", "until", "because", "so that", "if", "unless", "before", "after",
    "secret", "hidden", "nobody", "no one", "until now", "here's why",
    "here's the", "the problem", "the catch", "the twist", "turns out",
    "what happened next", "watch what", "wait", "warning", "mistake", "risk",
    "cost", "lose", "lost", "deadline", "too late", "running out", "stakes",
    "reveal", "discover", "realize", "shock", "surprising",
]

_PROMISE_KEYWORD_FALLBACK = [
    "how", "why", "this", "you", "your", "learn", "show", "step", "guide",
    "way", "method", "trick", "result",
]

_QUESTION_RE = re.compile(r"\?")
_NUMBER_RE = re.compile(r"\b\d[\d,.]*\b")
_PERCENT_MONEY_RE = re.compile(r"[%$€£₽]|\b\d+\s*(?:percent|x|hours?|minutes?|days?|years?|kg|km|gb|mb)\b", re.I)
_PROPER_NOUN_RE = re.compile(r"\b[A-Z][a-zA-Z0-9]{2,}\b")
_WORD_RE = re.compile(r"[\w']+", re.UNICODE)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class LineValue(BaseModel):
    """Per-line value scores in the range 0..1."""

    index: int = Field(..., description="0-based line index.")
    text: str = Field(..., description="The line's text.")
    promise: float = Field(0.0, description="How much the line advances the through-line.")
    tension: float = Field(0.0, description="How much the line opens/sustains pressure.")
    info: float = Field(0.0, description="How much concrete information the line delivers.")
    weight: float = Field(0.0, description="Overall weight (max of the three jobs, penalized for slop).")
    is_dead: bool = Field(False, description="True if the line advances nothing.")
    notes: List[str] = Field(default_factory=list, description="Why the line scored as it did.")


class ValueReport(BaseModel):
    """Aggregate value-graph report for a script."""

    lines: List[LineValue] = Field(default_factory=list)
    dead_line_indexes: List[int] = Field(default_factory=list)
    dead_line_ratio: float = Field(0.0, description="Share of non-empty lines that are dead.")
    mean_weight: float = Field(0.0, description="Average weight across non-empty lines.")
    llm_assisted: bool = Field(False, description="True if an LLM refined the scores.")


# The build spec refers to this report type as ``VonValueReport``; keep an alias
# so either name imports cleanly.
VonValueReport = ValueReport


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _to_lines(lines: Sequence[str] | str) -> List[str]:
    if isinstance(lines, str):
        return lines.splitlines()
    return list(lines)


def _clip(value: float) -> float:
    return max(0.0, min(1.0, value))


def _promise_keywords(topic: Optional[str]) -> List[str]:
    if not topic:
        return _PROMISE_KEYWORD_FALLBACK
    words = [w.lower() for w in _WORD_RE.findall(topic) if len(w) > 3]
    return words or _PROMISE_KEYWORD_FALLBACK


def _score_line(text: str, promise_kw: List[str]) -> LineValue:
    """Heuristically score a single line."""
    stripped = text.strip()
    lv = LineValue(index=-1, text=text)
    if not stripped:
        return lv

    lower = stripped.lower()
    words = _WORD_RE.findall(lower)
    n_words = max(1, len(words))

    # --- info: concrete signals -------------------------------------------
    info = 0.0
    if _NUMBER_RE.search(stripped):
        info += 0.45
        lv.notes.append("contains a number")
    if _PERCENT_MONEY_RE.search(stripped):
        info += 0.25
        lv.notes.append("contains a unit/percent/money")
    proper_nouns = [m for m in _PROPER_NOUN_RE.findall(stripped) if m.lower() not in {"i"}]
    if proper_nouns:
        info += min(0.3, 0.15 * len(proper_nouns))
        lv.notes.append("contains proper noun(s)")
    # Longer, content-bearing lines carry more potential info.
    info += _clip((n_words - 3) / 25.0) * 0.3
    lv.info = _clip(info)

    # --- tension ----------------------------------------------------------
    tension = 0.0
    if _QUESTION_RE.search(stripped):
        tension += 0.4
        lv.notes.append("poses a question")
    hits = [m for m in _TENSION_MARKERS if m in lower]
    if hits:
        tension += min(0.5, 0.2 * len(hits))
        lv.notes.append("tension marker: " + ", ".join(hits[:3]))
    lv.tension = _clip(tension)

    # --- promise ----------------------------------------------------------
    promise_hits = sum(1 for kw in promise_kw if kw in lower)
    promise = _clip(0.25 * promise_hits)
    if "you" in words or "your" in words:
        promise += 0.15
    lv.promise = _clip(promise)
    if promise_hits:
        lv.notes.append("ties to topic/audience")

    # --- slop penalty -----------------------------------------------------
    issues = scan(text)
    filler_like = [i for i in issues if i.category in {"filler", "hedging"}]
    error_like = [i for i in issues if i.severity == "error"]
    penalty = 0.12 * len(filler_like) + 0.08 * len(error_like)
    # Pure-filler short lines collapse toward zero.
    filler_ratio = len(filler_like) / n_words

    base = max(lv.promise, lv.tension, lv.info)
    weight = _clip(base - penalty)
    if filler_ratio >= 0.4 and base < 0.3:
        weight = min(weight, 0.1)
        lv.notes.append("dominated by filler/hedging")
    lv.weight = weight

    lv.is_dead = weight < 0.18
    if lv.is_dead and "dead line" not in lv.notes:
        lv.notes.append("dead line: advances neither promise, tension, nor info")
    return lv


# ---------------------------------------------------------------------------
# Optional, guarded LLM assist
# ---------------------------------------------------------------------------

def _maybe_llm():
    """Return a critic-role LLM client, or ``None`` if unavailable.

    Import is lazy and fully guarded: missing module, missing provider, or any
    construction error simply disables the assist.
    """
    try:
        from backend.llm.router import for_role  # type: ignore
    except Exception:
        return None
    try:
        return for_role("critic")
    except Exception:
        return None


def for_critic():
    """Public accessor used by callers that want the critic-role client."""
    return _maybe_llm()


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def analyze(
    lines: Sequence[str] | str,
    *,
    topic: Optional[str] = None,
    use_llm: bool = False,
) -> ValueReport:
    """Analyze ``lines`` and return a :class:`ValueReport`.

    Parameters
    ----------
    lines:
        A list of lines or a single multi-line string.
    topic:
        Optional through-line / topic string. When provided, its keywords are
        used to score how each line advances the promise.
    use_llm:
        When True *and* a critic provider is configured, refine the heuristic
        scores with an LLM pass. Defaults to False so analysis stays offline
        and deterministic. The LLM is only asked to re-rank existing lines; it
        is never asked to invent content.
    """
    raw = _to_lines(lines)
    promise_kw = _promise_keywords(topic)

    scored: List[LineValue] = []
    for i, text in enumerate(raw):
        lv = _score_line(text, promise_kw)
        lv.index = i
        scored.append(lv)

    report = ValueReport(lines=scored)

    if use_llm:
        client = _maybe_llm()
        if client is not None:
            report.llm_assisted = _apply_llm_assist(client, scored)

    non_empty = [lv for lv in scored if lv.text.strip()]
    dead = [lv for lv in non_empty if lv.is_dead]
    report.dead_line_indexes = [lv.index for lv in dead]
    report.dead_line_ratio = (len(dead) / len(non_empty)) if non_empty else 0.0
    report.mean_weight = (
        sum(lv.weight for lv in non_empty) / len(non_empty) if non_empty else 0.0
    )
    return report


def _apply_llm_assist(client, scored: List[LineValue]) -> bool:
    """Best-effort LLM refinement. Returns True if it actually ran.

    Guarded end-to-end: any failure leaves the heuristic scores untouched.
    """
    try:
        numbered = "\n".join(f"{lv.index}: {lv.text}" for lv in scored if lv.text.strip())
        if not numbered:
            return False
        messages = [
            {
                "role": "system",
                "content": (
                    "You audit a YouTube script line by line. For each numbered "
                    "line, judge whether it advances the video's promise, its "
                    "tension, or delivers concrete information. Reply with one "
                    "line per input as 'index:keep' or 'index:dead'. Never invent "
                    "content; only judge what is present."
                ),
            },
            {"role": "user", "content": numbered},
        ]
        result = client.chat(messages)
        text = result if isinstance(result, str) else getattr(result, "content", "")
        verdicts = {}
        for row in str(text).splitlines():
            if ":" in row:
                idx_s, _, verdict = row.partition(":")
                idx_s = idx_s.strip()
                if idx_s.isdigit():
                    verdicts[int(idx_s)] = verdict.strip().lower()
        by_index = {lv.index: lv for lv in scored}
        for idx, verdict in verdicts.items():
            lv = by_index.get(idx)
            if lv is None:
                continue
            if "dead" in verdict and not lv.is_dead:
                lv.is_dead = True
                lv.notes.append("critic flagged as dead")
            elif "keep" in verdict and lv.is_dead:
                lv.is_dead = False
                lv.notes.append("critic rescued from dead")
        return True
    except Exception:
        return False


if __name__ == "__main__":  # pragma: no cover - manual smoke test
    demo = [
        "Here's the one change that cut my render time from 40 minutes to 6.",
        "So yeah, basically, I think it's kind of a cool thing, honestly.",
        "But the catch is your GPU has to support it.",
    ]
    rep = analyze(demo, topic="speed up video renders")
    for lv in rep.lines:
        print(f"[{lv.index}] w={lv.weight:.2f} dead={lv.is_dead} :: {lv.text}")
    print("dead ratio:", round(rep.dead_line_ratio, 2), "mean weight:", round(rep.mean_weight, 2))
