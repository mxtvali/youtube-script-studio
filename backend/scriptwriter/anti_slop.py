"""Programmatic anti-slop checker.

Scans a script for AI-slop markers and returns structured, line-numbered issues
with suggestions. Detects:

* Banned vocabulary (EN) — generic AI words and overused hype words.
* Banned physiological clichés (EN) — "heart pounding", "shivers down the spine".
* Banned syntax patterns (EN) — "Not X, but Y", rhetorical-question cascades,
  "In conclusion", em-dash / ellipsis overuse, "in this video we…", etc.
* Russian clichés (RU) — "сердце бешено колотилось", "мурашки по коже",
  "в этом видео мы расскажем", and friends.
* Filler and hedging words.

The canonical lists are embedded below so the module works standalone. If
``banned_lexicon.md`` sits next to this file, its entries are parsed and merged
at import time, letting users customize the checker without editing code.

The module imports without any network access or API keys.

Example
-------
>>> issues = scan("In conclusion, this is a testament to our journey.")
>>> sorted({i.category for i in issues})
['banned_syntax', 'banned_vocab']
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Pattern, Tuple

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Embedded default lexicon (canonical source of truth; mirrored in the .md)
# ---------------------------------------------------------------------------

_EN_VOCAB: List[str] = [
    "delve", "tapestry", "testament to", "a testament", "realm",
    "in the realm of", "navigate the complexities", "navigating the complexities",
    "foster", "leverage", "unlock", "unleash", "elevate", "embark", "journey",
    "landscape", "ever-evolving", "ever-changing", "fast-paced world",
    "in today's world", "in today's digital age", "when it comes to",
    "the world of", "at the end of the day", "needless to say",
    "it goes without saying", "beacon", "treasure trove", "game-changer",
    "game changer", "plethora", "myriad", "robust", "seamless", "seamlessly",
    "cutting-edge", "state-of-the-art", "paradigm shift", "harness the power",
    "dive deep", "deep dive", "in conclusion", "in summary", "last but not least",
    "first and foremost", "rest assured", "look no further", "whopping", "boasts",
    "nestled", "bustling", "vibrant", "pivotal", "crucial", "utilize",
    "utilization", "furthermore", "moreover", "aforementioned",
]

_EN_PHYSIO_CLICHE: List[str] = [
    "heart hammered", "heart pounding", "heart pounded", "heart racing",
    "pulse raced", "pulse spiked", "heart skipped a beat", "breath hitched",
    "breath caught", "breath catching", "shivers down her spine",
    "shivers down his spine", "shiver down the spine", "shivers down the spine",
    "chills down the spine", "butterflies in the stomach", "stomach dropped",
    "a pit in the stomach", "knuckles whitened", "jaw clenched", "jaw tightened",
    "blood ran cold", "blood turned to ice", "a wave of", "released a breath",
    "let out a breath she didn't know", "let out a breath he didn't know",
    "eyes darkened", "eyes blazed", "gaze hardened", "sent shivers",
]

_RU_VOCAB: List[str] = [
    "сердце бешено колотилось", "сердце колотилось", "мурашки по коже",
    "холодок пробежал по спине", "кровь застыла в жилах",
    "затаив дыхание", "в этом видео мы расскажем",
    "в этом видео я расскажу", "не секрет, что", "ни для кого не секрет",
    "в современном мире", "каждый из нас", "давайте разберёмся",
    "давайте разберемся", "дамы и господа", "оставайтесь с нами",
    "без лишних слов", "подведём итог", "подведем итог",
    "на протяжении многих веков", "как говорится", "стоит отметить, что",
    "нельзя не сказать", "захватывающий дух",
]

_FILLER: List[str] = [
    "basically", "actually", "literally", "really", "very", "just", "simply",
    "quite", "pretty much", "kind of", "sort of", "you know", "i mean",
    "so yeah", "and stuff", "or whatever", "to be honest", "honestly",
    "obviously", "of course", "as you can see", "as we all know",
]

_HEDGING: List[str] = [
    "i think", "i guess", "maybe", "perhaps", "probably", "it seems",
    "it appears", "somewhat", "arguably", "in my opinion", "i would say",
    "more or less", "to some extent", "if i'm being honest",
]

# Syntax patterns: (label, raw_regex). Matched case-insensitive + Unicode.
_EN_SYNTAX: List[Tuple[str, str]] = [
    ("not_x_but_y", r"\bnot\s+\w+(?:\s+\w+){0,4},?\s+but\s+\w+"),
    ("it_was_not_x_it_was_y", r"\bit\s+(?:was|is|wasn't|isn't)\s+not\b.*\bit\s+(?:was|is)\b"),
    ("no_x_just_y", r"\bno\s+\w+,?\s+just\s+\w+"),
    ("in_conclusion", r"\bin\s+(?:conclusion|summary)\b"),
    ("without_further_ado", r"\bwithout\s+further\s+ado\b"),
    ("lets_dive_in", r"\blet'?s\s+(?:dive|jump)\s+(?:in|into|right in)\b"),
    ("buckle_up", r"\bbuckle\s+up\b"),
    ("little_did_they_know", r"\blittle\s+did\s+(?:they|he|she|i|we)\s+know\b"),
    ("in_this_video_we", r"\bin\s+this\s+video,?\s+(?:we|i|i'?ll|we'?ll)\b"),
    ("ellipsis_overuse", r"\.\.\."),
    ("em_dash_overuse", r"\s\u2014\s"),
    ("rhetorical_question_cascade", r"\?[^.?!\n]*\?[^.?!\n]*\?"),
]

_RU_SYNTAX: List[Tuple[str, str]] = [
    ("ne_x_a_y", r"\u043dе\s+\w+,\s+а\s+\w+"),
]

_SUGGESTIONS: Dict[str, str] = {
    "banned_vocab": "Replace the generic word with the specific thing it stands for (from research).",
    "banned_physio_cliche": "Drop the stock body reaction; show the concrete, specific detail instead.",
    "banned_syntax": "Rewrite the construction; state what IS, plainly, without the formula.",
    "ru_cliche": "Замените штамп на конкретную, точную формулировку.",
    "ru_syntax": "Перепишите конструкцию «не X, а Y» — скажите прямо, что есть.",
    "filler": "Cut the filler word; it adds length, not weight.",
    "hedging": "Cut the hedge or commit to the claim; hedging drains authority.",
}

_PATTERN_NOTES: Dict[str, str] = {
    "not_x_but_y": "'Not X, but Y' reflexive contrast — a slop default.",
    "it_was_not_x_it_was_y": "'It was not X, it was Y' contrast formula.",
    "no_x_just_y": "'No X, just Y' contrast formula.",
    "in_conclusion": "Wrap-up phrase; just land the point.",
    "without_further_ado": "Throat-clearing opener.",
    "lets_dive_in": "Filler transition; start the value instead.",
    "buckle_up": "Hype cliché.",
    "little_did_they_know": "Narration cliché.",
    "in_this_video_we": "Weak hook opener; lead with the payoff or stake.",
    "ellipsis_overuse": "Ellipsis used for rhythm; use real sentence rhythm.",
    "em_dash_overuse": "Gratuitous em-dash; restructure the sentence.",
    "rhetorical_question_cascade": "Three+ rhetorical questions fake thought.",
    "ne_x_a_y": "Формула «не X, а Y».",
}


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class Issue(BaseModel):
    """A single anti-slop finding."""

    line: int = Field(..., description="1-based line number in the scanned text.")
    column: int = Field(0, description="0-based character offset within the line.")
    category: str = Field(
        ...,
        description=(
            "One of: banned_vocab, banned_physio_cliche, banned_syntax, "
            "ru_cliche, ru_syntax, filler, hedging."
        ),
    )
    matched_text: str = Field(..., description="The exact text that triggered the issue.")
    suggestion: str = Field("", description="How to fix it.")
    severity: str = Field("warn", description="'error' for banned items, 'warn' for filler/hedging.")


# ---------------------------------------------------------------------------
# Lexicon assembly (embedded + optional markdown merge)
# ---------------------------------------------------------------------------

def _parse_lexicon_md(path: Path) -> Dict[str, List[str]]:
    """Parse ``banned_lexicon.md`` into ``{SECTION_ID: [entries]}``.

    Only list items (lines starting with ``- ``) under an ALL-CAPS level-3
    heading are collected. Returns an empty mapping if the file is missing.
    """
    sections: Dict[str, List[str]] = {}
    if not path.exists():
        return sections
    current: Optional[str] = None
    heading_re = re.compile(r"^#{1,6}\s+([A-Z][A-Z0-9_]+)\s*$")
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.rstrip()
        m = heading_re.match(line.strip())
        if m:
            current = m.group(1)
            sections.setdefault(current, [])
            continue
        if current and line.lstrip().startswith("- "):
            entry = line.lstrip()[2:].strip()
            if entry:
                sections[current].append(entry)
    return sections


def _merge(base: List[str], extra: List[str]) -> List[str]:
    seen = {item.lower(): item for item in base}
    for item in extra:
        if item.lower() not in seen:
            seen[item.lower()] = item
            base.append(item)
    return base


def _build_lexicon() -> Dict[str, object]:
    """Assemble the active lexicon, merging the sibling markdown if present."""
    en_vocab = list(_EN_VOCAB)
    en_physio = list(_EN_PHYSIO_CLICHE)
    ru_vocab = list(_RU_VOCAB)
    filler = list(_FILLER)
    hedging = list(_HEDGING)
    en_syntax = list(_EN_SYNTAX)
    ru_syntax = list(_RU_SYNTAX)

    md = _parse_lexicon_md(Path(__file__).with_name("banned_lexicon.md"))
    if md:
        _merge(en_vocab, md.get("EN_VOCAB", []))
        _merge(en_physio, md.get("EN_PHYSIO_CLICHE", []))
        _merge(ru_vocab, md.get("RU_VOCAB", []))
        _merge(filler, md.get("FILLER", []))
        _merge(hedging, md.get("HEDGING", []))
        for label_pat in md.get("EN_SYNTAX", []):
            if " :: " in label_pat:
                lbl, pat = label_pat.split(" :: ", 1)
                if lbl not in {l for l, _ in en_syntax}:
                    en_syntax.append((lbl.strip(), pat.strip()))
        for label_pat in md.get("RU_SYNTAX", []):
            if " :: " in label_pat:
                lbl, pat = label_pat.split(" :: ", 1)
                if lbl not in {l for l, _ in ru_syntax}:
                    ru_syntax.append((lbl.strip(), pat.strip()))

    return {
        "en_vocab": en_vocab,
        "en_physio": en_physio,
        "ru_vocab": ru_vocab,
        "filler": filler,
        "hedging": hedging,
        "en_syntax": en_syntax,
        "ru_syntax": ru_syntax,
    }


def _compile_phrase(phrase: str) -> Pattern[str]:
    """Compile a literal phrase into a word-boundary, case-insensitive regex.

    ``\\b`` is unreliable around non-ASCII (Cyrillic) text, so for entries
    containing non-ASCII characters we use lookarounds on word characters.
    """
    escaped = re.escape(phrase)
    if phrase.isascii():
        return re.compile(r"\b" + escaped + r"\b", re.IGNORECASE | re.UNICODE)
    return re.compile(r"(?<!\w)" + escaped + r"(?!\w)", re.IGNORECASE | re.UNICODE)


class _Compiled:
    """Lazily-compiled regex bundles for the active lexicon."""

    def __init__(self) -> None:
        lex = _build_lexicon()
        self.vocab: List[Tuple[str, Pattern[str], str]] = (
            [("banned_vocab", _compile_phrase(p), p) for p in lex["en_vocab"]]
            + [("banned_physio_cliche", _compile_phrase(p), p) for p in lex["en_physio"]]
            + [("ru_cliche", _compile_phrase(p), p) for p in lex["ru_vocab"]]
            + [("filler", _compile_phrase(p), p) for p in lex["filler"]]
            + [("hedging", _compile_phrase(p), p) for p in lex["hedging"]]
        )
        self.syntax: List[Tuple[str, str, Pattern[str]]] = []
        for label, pat in lex["en_syntax"]:
            self.syntax.append(("banned_syntax", label, re.compile(pat, re.IGNORECASE | re.UNICODE)))
        for label, pat in lex["ru_syntax"]:
            self.syntax.append(("ru_syntax", label, re.compile(pat, re.IGNORECASE | re.UNICODE)))


_COMPILED: Optional[_Compiled] = None


def _compiled() -> _Compiled:
    global _COMPILED
    if _COMPILED is None:
        _COMPILED = _Compiled()
    return _COMPILED


def reload_lexicon() -> None:
    """Force a re-read of the lexicon (e.g. after editing the markdown)."""
    global _COMPILED
    _COMPILED = None


_WARN_CATEGORIES = {"filler", "hedging"}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def scan(text: str) -> List[Issue]:
    """Scan ``text`` and return a list of :class:`Issue`, ordered by position.

    Word/phrase entries match on word boundaries (case-insensitive, EN + RU).
    Syntax entries match documented regex patterns. ``filler`` and ``hedging``
    are reported as ``severity='warn'``; everything else as ``'error'``.
    """
    if not text:
        return []
    comp = _compiled()
    issues: List[Issue] = []
    lines = text.splitlines() or [text]

    for idx, line in enumerate(lines, start=1):
        for category, pattern, phrase in comp.vocab:
            for match in pattern.finditer(line):
                issues.append(
                    Issue(
                        line=idx,
                        column=match.start(),
                        category=category,
                        matched_text=match.group(0),
                        suggestion=_SUGGESTIONS.get(category, ""),
                        severity="warn" if category in _WARN_CATEGORIES else "error",
                    )
                )
        for category, label, pattern in comp.syntax:
            for match in pattern.finditer(line):
                note = _PATTERN_NOTES.get(label, "")
                suggestion = _SUGGESTIONS.get(category, "")
                issues.append(
                    Issue(
                        line=idx,
                        column=match.start(),
                        category=category,
                        matched_text=match.group(0).strip(),
                        suggestion=(note + " " + suggestion).strip(),
                        severity="error",
                    )
                )

    issues.sort(key=lambda i: (i.line, i.column))
    return issues


def summarize(issues: List[Issue]) -> Dict[str, int]:
    """Return ``{category: count}`` for a list of issues."""
    counts: Dict[str, int] = {}
    for issue in issues:
        counts[issue.category] = counts.get(issue.category, 0) + 1
    return counts


def has_blocking_issues(issues: List[Issue]) -> bool:
    """True if any ``error``-severity issue is present."""
    return any(i.severity == "error" for i in issues)


if __name__ == "__main__":  # pragma: no cover - manual smoke test
    sample = (
        "In this video we'll delve into a testament to our journey.\n"
        "It was not luck, but skill. Honestly, I think maybe it works...\n"
        "В этом видео мы расскажем, как мурашки по коже бегают."
    )
    found = scan(sample)
    for issue in found:
        print(f"L{issue.line}:{issue.column} [{issue.category}] {issue.matched_text!r}")
    print("summary:", summarize(found))
