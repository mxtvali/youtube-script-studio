# AGENTS.md — бут-файл для ЛЮБОЙ новой сессии

> Первое, что читаешь в начале сессии. Контекст живёт в РЕПО, не в чате.

## Что это за проект
«Anthropic-style» инструмент для написания идеального YouTube-сценария (для себя, не SaaS).
Пайплайн: идея → нишевание (анализ конкурентов через Gemini) → ресёрч →
планирование («фарш») → генерация сценария («Сценарий как код») → красивый вывод.

## Стек
- Бэкенд: Python + FastAPI; пайплайн анализа на Gemini; ffmpeg для кадров.
- LLM: OpenAI-совместимый клиент через OpenRouter (`backend/llm/router.py`).
- БД: SQLite + SQLModel (single-user, local-first).
- Фронт: Next.js + TS + Tailwind + shadcn/ui; рендер markdown+mermaid+katex.

## Структура — см. `ARCHITECTURE.md`
## Дорожная карта — см. `ROADMAP.md`

## Как проверить
```bash
cd backend && python -m py_compile **/*.py   # синтаксис
cd web && npm run lint                       # после scaffolding
```

## Конвенции
- Python: snake_case, типы, модуль = набор функций, точка входа `run()`.
- Все настройки — в `backend/config.py` / `.env`. Не хардкодим.
- Все модели — только через `backend/llm/router.py` (никаких прямых SDK-вызовов в логике).
- Комментарии на русском.

## ⚡ СТАРТ СЕССИИ
1. Прочитай этот файл.
2. Прочитай `PROGRESS.md` (состояние + handoff).
3. Возьми верхний невыполненный пункт из `ROADMAP.md`.
