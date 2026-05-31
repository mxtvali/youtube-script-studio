# YouTube Script Studio

A local-first, desktop-style web app for a single power user that turns a raw
idea into a finished, high-quality YouTube script. Anti-slop is a first-class
feature - every line must "have weight" and earn the viewer's attention.

## Pipeline

1. **Idea chat** - shape and sharpen the concept.
2. **Flexible research** - Gemini + Perplexity gather supporting material.
3. **Niche analysis** - two-pass Gemini native multimodal review of competitor
   videos.
4. **Scriptwriter pipeline** - Architect -> Writer -> Linter -> Critic.
5. **Polish & export** - final tightening and output.

## Stack

- **Backend:** Python 3.13, FastAPI + uvicorn, SQLModel + SQLite, pydantic,
  the OpenAI-compatible multi-provider LLM router, and SSE streaming.
- **Frontend:** Next.js (App Router) + TypeScript + Tailwind + shadcn/ui with a
  warm, Anthropic-style design.

## LLM providers

All LLM access goes through `backend/llm/router.py`, a role-based
(`idea`, `research`, `architect`, `writer`, `critic`, `linter`, `vision`)
multi-provider router.

**It is OpenAI-compatible first.** Out of the box, *every role* runs on **Gemini**
through Google's OpenAI-compatible endpoint - set a single `GEMINI_API_KEY` and
you're done. OpenRouter, OpenAI and any custom OpenAI-compatible gateway are
fully supported but **optional**: enable them only if you want, by adding their
key and pointing a role at them with a `MODEL_<ROLE>` override (or by changing
`DEFAULT_PROVIDER`). See `.env.example`.

## Running

Run backend: `uvicorn backend.app:app --reload`

Run frontend: `cd web && npm i && npm run dev`

The backend boots with no external services or API keys; add credentials to
`.env` only for the features you want to exercise.
