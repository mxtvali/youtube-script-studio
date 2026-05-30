# PROGRESS.md — живое состояние проекта

> Обновляется В КОНЦЕ каждой сессии и коммитится.

## Статус: спроектирована полная экосистема; каркас анализа готов

## ✅ Сделано
- Анализ: `config.py`, `pass1_map.py`, `main.py`, `agent_ide/` (мини-агент). Проверено `py_compile`.
- Зафиксированы архитектура, стек и дизайн-система (`ARCHITECTURE.md` + мастер-план в Notion).
- Добавлен фундамент LLM-роутера (`backend/llm/router.py`, OpenRouter / OpenAI-compatible).

## 🔄 Следующее — Phase 0 (см. `ROADMAP.md`)
1. Перенести анализ в `backend/analysis/` (config/pass1/pass2), почистить корень.
2. `backend/config.py` + `.env.example`; `backend/app.py` (FastAPI skeleton, `/health`).
3. `backend/db/` — SQLite модели (project, idea, research, script).
4. `web/` — Next.js + Tailwind + shadcn scaffold + дизайн-токены Anthropic-стиля.

## 📣 HANDOFF
Начни с Phase 0, пункт 1. Стиль кода — см. `backend/llm/router.py` и `pass1_map.py`.
