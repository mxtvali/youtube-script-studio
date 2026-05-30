# PROGRESS — YouTube Script Studio

## Где мы сейчас
Монорепо: `backend/` (Python + FastAPI) + `web/` (Next.js, ещё не залит).
Local-first, один пользователь. Все LLM-вызовы — через `backend/llm/router.py` (OpenAI-compatible, мульти-провайдер).

## Сделано
- **Phase 0 (фундамент, частично):**
  - `backend/llm/router.py` — мульти-провайдерный OpenAI-совместимый роутер. Роль → `provider:model`, провайдеры резолвятся из env (OpenRouter, OpenAI, любой кастомный OpenAI-совместимый шлюз). Методы `chat()` / `stream()`.
  - `backend/config.py` + `.env.example` — настройки, ключи только через env.
  - `backend/app.py` — FastAPI-скелет с `/health`.
  - **База знаний сценариста** (дистилляция суб-агентами из 4 топовых RP-пресетов, RP/NSFW-мусор отброшен):
    - `backend/scriptwriter/prose_craft.md` — анти-слоп библия (правило камеры, show-don't-tell, ритм, стилевые регистры, retention-движок, инверсии для YouTube).
    - `backend/scriptwriter/banned_lexicon.md` — банлисты слов и синтаксиса (EN + русские аналоги).
    - `backend/scriptwriter/script_rubric.md` — пайплайн Архитектор→Сценарист→Линтер→Критик, CoT-чек-лист, совет критиков, скоркарта качества.
- Анализ видео (Gemini 2-pass) — прототип в корне репо (`pass1_map.py`, `config.py`, `main.py`), ждёт переезда в `backend/analysis/`.

## Дальше (Phase 0 — добить)
1. Перенести анализ в `backend/analysis/` (config/pass1/pass2_zoom), почистить корень.
2. `backend/db/` — SQLite + SQLModel: модели project / idea / research / script.
3. `web/` — Next.js + Tailwind + shadcn/ui, дизайн-токены в стиле Anthropic (тёплый кремовый фон, clay/coral акцент + amber для «ценных» хайлайтов).
4. Подключить `requirements.txt`: добавить `fastapi`, `uvicorn`, `openai`, `python-dotenv`, `pydantic`, `sqlmodel`.

## Phase 1+
Идея-чат (SSE) → ресёрч-движок (Gemini + Perplexity) → нишевание (pass1/pass2 + ffmpeg-кадры) → сценарист (по rubric) → полировка.

## Ритуал сессии
В конце каждой build-сессии обновлять этот файл и коммитить.
