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

**It is OpenAI-compatible first and vendor-neutral.** Out of the box, *every
role* talks to **your own local OpenAI-compatible gateway** (LM Studio,
llama.cpp, LiteLLM, text-generation-webui, or any custom proxy) on `localhost` -
whatever model you serve there (Gemini or otherwise) is your choice. Set:

```bash
DEFAULT_PROVIDER=local
DEFAULT_MODEL=gemini
PROVIDER_LOCAL_BASE_URL=http://localhost:8080/v1   # point at your endpoint
```

OpenRouter, OpenAI, Google's hosted Gemini and any other gateway are fully
supported but **optional**: enable one only if you want, by adding its key/base
URL and pointing a role at it with a `MODEL_<ROLE>` override. See `.env.example`.

## Running

Run backend: `uvicorn backend.app:app --reload`

Run frontend: `cd web && npm i && npm run dev`

The backend boots with no external services or API keys; add credentials to
`.env` only for the features you want to exercise.
