"""Script scorecard — retention + craft metrics.

Computes the scorecard described in ``script_rubric.md`` for a whole script by
combining :mod:`anti_slop`, :mod:`value_graph`, and simple, transparent
heuristics. Word offsets are converted to seconds with a configurable speaking
rate so the time-based retention metrics (hook < 15s, loops/min, re-hook rhythm
30-60s) have meaning.

No network or API keys required. Never invents content; only measures it.

Metrics
-------
* ``hook_strength``         — first <15s carries a loop/stake/specific, no slop.
* ``loop_density_per_min``  — open loops opened per minute (target >= 1.0).
* ``rehook_rhythm``         — spacing of engagement beats; flags gaps > 60s.
* ``promise_payoff``        — does the close deliver the hook's promise.
* ``filler_ratio``          — share of words flagged filler/hedging/banned.
* ``concreteness``          — share of lines carrying a concrete detail.
* ``readability``           — avg spoken sentence length (conversational target).
* ``dead_line_ratio``       — lines advancing nothing (from value_graph).

Example
-------
>>> card = compute_scorecard("How I cut renders to 6 minutes. Here's the catch.")
>>> 0 <= card.overall <= 100
True
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional

from pydantic import BaseModel, Field

from .anti_slop import scan, summarize
from .value_graph import analyze

_WORD_RE = re.compile(r"[\w']+", re.UNICODE)
_SENTENCE_SPLIT_RE = re.compile(r"[.!?]+\s+|\n+")
_NUMBER_RE = re.compile(r"\b\d[\d,.]*\b")
_PERCENT_MONEY_RE = re.compile(r"[%$€£₽]|\b\d+\s*(?:percent|x|hours?|minutes?|days?|years?|kg|km|gb|mb)\b", re.I)
_PROPER_NOUN_RE = re.compile(r"\b[A-Z][a-zA-Z0-9]{2,}\b")
_QUESTION_RE = re.compile(r"\?")

# Loop-opening cues (promises of a later payoff).
_LOOP_OPEN_CUES = [
    "here's why", "here's how", "here's the", "but first", "i'll show you",
    "we'll get to", "more on that", "stay", "keep watching", "in a second",
    "later", "by the end", "the catch", "the problem", "the secret",
    "what happened next", "turns out", "wait for it", "the twist", "hold on",
]

DEFAULT_WORDS_PER_SECOND = 2.5  # ~150 wpm conversational delivery


class MetricResult(BaseModel):
    """A single scored metric with its target verdict."""

    value: float = Field(..., description="Computed value (units depend on metric).")
    target: str = Field(..., description="Human-readable target.")
    passed: bool = Field(..., description="Whether the value meets its target.")
    detail: str = Field("", description="Optional explanation / diagnostics.")


class Scorecard(BaseModel):
    """Full scorecard for a script."""

    duration_seconds: float = Field(0.0, description="Estimated spoken duration.")
    word_count: int = Field(0)
    metrics: Dict[str, MetricResult] = Field(default_factory=dict)
    issue_summary: Dict[str, int] = Field(default_factory=dict)
    overall: float = Field(0.0, description="0-100 weighted overall score.")

    def as_dict(self) -> Dict[str, object]:
        """Return a plain dict (handy for the API/UI)."""
        return self.model_dump()


def _words(text: str) -> List[str]:
    return _WORD_RE.findall(text)


def _sentences(text: str) -> List[str]:
    return [s.strip() for s in _SENTENCE_SPLIT_RE.split(text) if s.strip()]


def _is_concrete(line: str) -> bool:
    if _NUMBER_RE.search(line) or _PERCENT_MONEY_RE.search(line):
        return True
    return bool([m for m in _PROPER_NOUN_RE.findall(line) if m.lower() != "i"])


def _hook_strength(words: List[str], wps: float, full_text: str) -> MetricResult:
    """Score the first <15s of speech."""
    hook_word_count = max(1, int(15 * wps))
    hook_words = words[:hook_word_count]
    hook_text = " ".join(hook_words)
    lower = hook_text.lower()

    score = 0.0
    reasons: List[str] = []
    if _QUESTION_RE.search(hook_text) or any(c in lower for c in _LOOP_OPEN_CUES):
        score += 0.35
        reasons.append("opens a loop/question")
    if _is_concrete(hook_text):
        score += 0.35
        reasons.append("carries a concrete detail")
    if "you" in hook_words or "your" in hook_words:
        score += 0.15
        reasons.append("direct address")
    # Penalize slop in the hook heavily — the worst place for it.
    hook_issues = scan(hook_text)
    if any(i.severity == "error" for i in hook_issues):
        score -= 0.3
        reasons.append("slop in hook")
    score = max(0.0, min(1.0, score))
    return MetricResult(
        value=round(score, 3),
        target=">= 0.6",
        passed=score >= 0.6,
        detail="; ".join(reasons) or "weak hook: no loop, stake, or specific",
    )


def _loop_density(text: str, duration_seconds: float) -> MetricResult:
    lower = text.lower()
    opens = sum(lower.count(cue) for cue in _LOOP_OPEN_CUES)
    opens += len(_QUESTION_RE.findall(text))
    minutes = max(duration_seconds / 60.0, 1e-6)
    density = opens / minutes
    return MetricResult(
        value=round(density, 3),
        target=">= 1.0 / min",
        passed=density >= 1.0,
        detail=f"{opens} loop/question cues over {round(minutes, 2)} min",
    )


def _rehook_rhythm(words: List[str], text_lines: List[str], wps: float) -> MetricResult:
    """Check engagement beats land every 30-60s; flag dead stretches > 60s."""
    # Locate engagement beats by cumulative word position of each line.
    beats_seconds: List[float] = [0.0]
    cumulative = 0
    for line in text_lines:
        lw = _words(line)
        line_lower = line.lower()
        is_beat = (
            _QUESTION_RE.search(line)
            or any(c in line_lower for c in _LOOP_OPEN_CUES)
            or _is_concrete(line)
        )
        if is_beat:
            beats_seconds.append(cumulative / wps)
        cumulative += len(lw)
    total_seconds = cumulative / wps if wps else 0.0
    beats_seconds.append(total_seconds)

    gaps = [b - a for a, b in zip(beats_seconds, beats_seconds[1:]) if b >= a]
    max_gap = max(gaps) if gaps else total_seconds
    long_gaps = [g for g in gaps if g > 60.0]
    # "Good" rhythm: no dead stretch longer than 60s.
    passed = max_gap <= 60.0
    return MetricResult(
        value=round(max_gap, 1),
        target="max gap <= 60s (ideal 30-60s cadence)",
        passed=passed,
        detail=f"{len(long_gaps)} stretch(es) over 60s; largest gap {round(max_gap, 1)}s",
    )


def _promise_payoff(text_lines: List[str], wps: float) -> MetricResult:
    """Heuristic: do hook keywords reappear in the closing third?"""
    non_empty = [l for l in text_lines if l.strip()]
    if len(non_empty) < 2:
        return MetricResult(value=0.0, target=">= 0.6", passed=False, detail="too short to assess")
    hook_n = max(1, len(non_empty) // 5)
    close_n = max(1, len(non_empty) // 3)
    hook_text = " ".join(non_empty[:hook_n]).lower()
    close_text = " ".join(non_empty[-close_n:]).lower()
    hook_kw = {w for w in _WORD_RE.findall(hook_text) if len(w) > 4}
    close_kw = {w for w in _WORD_RE.findall(close_text) if len(w) > 4}
    if not hook_kw:
        return MetricResult(value=0.0, target=">= 0.6", passed=False, detail="no substantive hook keywords")
    overlap = len(hook_kw & close_kw) / len(hook_kw)
    score = min(1.0, overlap * 1.5)
    return MetricResult(
        value=round(score, 3),
        target=">= 0.6",
        passed=score >= 0.6,
        detail=f"{len(hook_kw & close_kw)} hook keyword(s) paid off in the close",
    )


def _filler_ratio(text: str, word_count: int) -> MetricResult:
    issues = scan(text)
    flagged = [i for i in issues if i.category in {"filler", "hedging"} or i.severity == "error"]
    ratio = (len(flagged) / word_count) if word_count else 0.0
    return MetricResult(
        value=round(ratio, 4),
        target="0% (no filler/hedging/banned)",
        passed=len(flagged) == 0,
        detail=f"{len(flagged)} flagged token(s)",
    )


def _concreteness(text_lines: List[str]) -> MetricResult:
    non_empty = [l for l in text_lines if l.strip()]
    if not non_empty:
        return MetricResult(value=0.0, target=">= 0.5", passed=False, detail="empty")
    concrete = sum(1 for l in non_empty if _is_concrete(l))
    ratio = concrete / len(non_empty)
    return MetricResult(
        value=round(ratio, 3),
        target=">= 0.5",
        passed=ratio >= 0.5,
        detail=f"{concrete}/{len(non_empty)} lines carry a concrete detail",
    )


def _readability(text: str) -> MetricResult:
    sentences = _sentences(text)
    if not sentences:
        return MetricResult(value=0.0, target="~8-18 words/sentence", passed=False, detail="no sentences")
    lengths = [len(_words(s)) for s in sentences if _words(s)]
    avg = sum(lengths) / len(lengths) if lengths else 0.0
    passed = 6.0 <= avg <= 20.0
    return MetricResult(
        value=round(avg, 2),
        target="~8-18 words/sentence (conversational)",
        passed=passed,
        detail=f"avg {round(avg, 1)} words across {len(lengths)} sentence(s)",
    )


def compute_scorecard(
    script: str,
    *,
    topic: Optional[str] = None,
    words_per_second: float = DEFAULT_WORDS_PER_SECOND,
) -> Scorecard:
    """Compute the full :class:`Scorecard` for ``script``.

    Parameters
    ----------
    script:
        The full script text (spoken lines).
    topic:
        Optional through-line, forwarded to the value graph for dead-line
        detection relative to the promise.
    words_per_second:
        Speaking-rate assumption used to convert word offsets to seconds.
    """
    wps = words_per_second if words_per_second > 0 else DEFAULT_WORDS_PER_SECOND
    words = _words(script)
    word_count = len(words)
    duration_seconds = word_count / wps
    text_lines = script.splitlines()

    value_report = analyze(script, topic=topic)
    dead_metric = MetricResult(
        value=round(value_report.dead_line_ratio, 3),
        target="0% dead lines",
        passed=value_report.dead_line_ratio == 0.0,
        detail=f"{len(value_report.dead_line_indexes)} dead line(s)",
    )

    metrics: Dict[str, MetricResult] = {
        "hook_strength": _hook_strength(words, wps, script),
        "loop_density_per_min": _loop_density(script, duration_seconds),
        "rehook_rhythm": _rehook_rhythm(words, text_lines, wps),
        "promise_payoff": _promise_payoff(text_lines, wps),
        "filler_ratio": _filler_ratio(script, word_count),
        "concreteness": _concreteness(text_lines),
        "readability": _readability(script),
        "dead_line_ratio": dead_metric,
    }

    # Weighted overall (0-100). Hook and slop weigh most for retention.
    weights = {
        "hook_strength": 0.22,
        "loop_density_per_min": 0.12,
        "rehook_rhythm": 0.12,
        "promise_payoff": 0.14,
        "filler_ratio": 0.16,
        "concreteness": 0.12,
        "readability": 0.06,
        "dead_line_ratio": 0.06,
    }
    overall = sum(weights[name] * (1.0 if metrics[name].passed else 0.0) for name in weights)

    return Scorecard(
        duration_seconds=round(duration_seconds, 1),
        word_count=word_count,
        metrics=metrics,
        issue_summary=summarize(scan(script)),
        overall=round(overall * 100, 1),
    )


if __name__ == "__main__":  # pragma: no cover - manual smoke test
    demo = (
        "How I cut my render time from 40 minutes to 6. Here's the catch.\n"
        "Most editors never touch this one setting in DaVinci Resolve.\n"
        "I'll show you the exact toggle, but first, why it matters.\n"
        "By the end you'll save hours every week."
    )
    card = compute_scorecard(demo, topic="speed up video renders")
    print("overall:", card.overall, "duration:", card.duration_seconds, "s")
    for name, metric in card.metrics.items():
        print(f"  {name}: {metric.value} (target {metric.target}) -> {'PASS' if metric.passed else 'FAIL'}")
