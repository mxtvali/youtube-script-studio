# Script Rubric — Pipeline, Anchor, Council & Scorecard

The operating manual for the scriptwriter pipeline. Code lives in
``scriptwriter.py`` (orchestration), ``anti_slop.py``, ``value_graph.py``, and
``scorecard.py``.

> **Hard rule across every stage: NEVER invent facts.** Stages may only use the
> supplied research. The Critic explicitly checks for fabricated specificity.

---

## The pipeline: Архитектор → Сценарист → Линтер → Критик

### 1. Архитектор (Architect)
Input: `brief` + `niche_profile` + `research`.
Output: an ordered beat sheet / outline.
- Decide the through-line (the single promise of the video).
- Lay out beats: Hook -> setup -> escalating value beats -> turn(s) -> payoff ->
  CTA. Each beat names its **purpose** and its **narrative pressure**
  (secret / clock / cost / debt) and the research facts it will use.
- Mark where open loops open and where they close.
- No beat may rely on a fact absent from research.

### 2. Сценарист (Writer)
Input: the beat sheet + research + `prose_craft.md`.
Output: the spoken script draft.
- Write for the ear: contractions, varied sentence length, front-loaded points.
- Apply the camera/lens rule and concrete specificity.
- Pick a primary register per beat; blend a secondary only to solve a problem.
- Every line must advance promise, tension, or information.

### 3. Линтер (Linter)
Input: the draft.
Output: fix notes (deterministic, no LLM required).
- Runs ``anti_slop.scan`` (banned vocab, banned syntax, filler, hedging, EN+RU).
- Runs ``value_graph.analyze`` to flag dead lines.
- Returns line numbers + suggestions. Does not rewrite; it reports.

### 4. Критик (Critic) — the Council of Vexes
Input: the draft + linter notes + scorecard.
Output: prioritized, prescriptive revision notes (imperative, one fix each).

Fixed council (always convened):
- **Continuity** — do claims stay consistent; do opened loops get closed; does
  the payoff match the promise?
- **Agency** — does the script respect the viewer's intelligence and keep them
  active (curious, deciding) rather than lectured?
- **Consequence** — does every segment carry pressure (secret/clock/cost/debt)?
  Flag segments with no stakes.
- **Craft** — cut slop, cliché, filler, monotone rhythm; demand concreteness and
  show-don't-tell.

Situational vexes (convene 1-3 only when the topic needs them), e.g.:
- **Fact-Check Vex** — every specific must trace to research; flag fabrication.
- **Hook Vex** — does the first 15s earn the next 15?
- **Pacing Vex** — are re-hooks landing every 30-60s?
- **CTA Vex** — is the ask earned and placed at a payoff?
- **Audience Vex** — does diction/level match the niche profile?

Resolution: prescriptions over commentary. Choose a direction; no consensus
sludge. The council exists to decide what the next revision does.

---

## The 5-step CoT "Anchor"

Before writing or revising, the writer/critic runs this silent anchor so output
stays grounded:

1. **Promise.** State the one thing this video promises the viewer, in a sentence.
2. **Audience & register.** Who is watching; what do they already know; which
   primary register fits.
3. **Evidence inventory.** List the research facts available for this beat. If a
   needed fact is missing, plan to narrow the claim — never invent it.
4. **Pressure & loops.** Name the pressure (secret/clock/cost/debt) and which
   loops open/close here.
5. **Weight test.** For each planned line: does it advance promise, tension, or
   info? If not, cut it before writing.

---

## Scorecard metrics

Computed by ``scorecard.compute_scorecard`` (heuristics + anti_slop + value_graph).
A spoken-rate assumption converts word offsets to seconds (default ~2.5 words/s).

| Metric | Target | Meaning |
| --- | --- | --- |
| `hook_strength` | high (>= 0.6) | Does the first <15s carry a loop/stake/specific and no slop? |
| `loop_density_per_min` | >= 1.0 | Open loops opened per minute. |
| `rehook_rhythm` | gaps 30-60s | Spacing between engagement beats; flags dead stretches > 60s. |
| `promise_payoff` | high (>= 0.6) | Does the close deliver the hook's promise? |
| `filler_ratio` | 0% | Share of words flagged as filler/hedging/banned. |
| `concreteness` | high (>= 0.5) | Share of lines carrying a concrete detail. |
| `readability` | conversational | Avg spoken sentence length; ~8-18 words is ideal. |
| `dead_line_ratio` | 0% | Lines that advance nothing (from value_graph). |

The scorecard returns the raw values, a per-metric pass/fail against target, and
an overall 0-100 score so stages and the UI can show progress.
