# Архитектура — YouTube Script Studio

Личный инструмент (single-user, local-first) для написания идеального YouTube-сценария
в эстетике Anthropic. Не SaaS — оптимизируем под одного пользователя и удобство.

## Поток (pipeline)
1. **Идея** — чат-агент помогает выбрать тему ролика (human-in-the-loop).
2. **Нишевание** — анализ конкурентных видео через Gemini (2 прохода) → niche-profile
   (read-only вводная, чтобы сценарии не «плавали» и попадали в нишу).
3. **Ресёрч** — гибкий deep-research: Gemini 3.1 Pro + опционально Perplexity.
4. **Планирование («фарш»)** — схемы, варианты, связность, граф ценности, архитектура.
5. **Сценарист («Сценарий как код»)** — Архитектор → Сценарист → Линтер → Критик,
   анти-слоп, scorecard.
6. **Вывод** — markdown + mermaid + формулы, как в Notion (или лучше).

## Стек
| Слой | Выбор | Почему |
|---|---|---|
| Фронт | Next.js (App Router) + TS | best-practice React-фреймворк, стриминг, файловый роутинг |
| UI | Tailwind + shadcn/ui | компоненты, которыми ВЛАДЕЕШЬ (копируются в репо), легко красить под Anthropic, без bloat |
| Рендер | react-markdown + remark-gfm + mermaid + KaTeX | форматирование уровня Notion |
| Бэкенд | Python + FastAPI | там живёт Gemini/ffmpeg; async, типизация |
| LLM | OpenAI SDK → OpenRouter | один клиент, любая модель сменой строки |
| БД | SQLite + SQLModel | zero-ops локальное хранилище для одного пользователя |
| Стриминг | SSE | живой чат, human-in-the-loop |

## Структура (monorepo)
```
backend/   # FastAPI + пайплайн (Python)
  app.py             # точка входа API
  config.py          # настройки, токен-бюджет, модели
  llm/router.py      # роутер моделей (OpenRouter / OpenAI-compatible)
  analysis/          # анализ видео через Gemini (pass1, pass2)
  research/          # ресёрч (Gemini + Perplexity)
  scriptwriter/      # «Сценарий как код»
  knowledge_base/    # мультимодальная БД (текст + кадры)
  db/                # SQLite модели (SQLModel)
web/       # Next.js + TS + Tailwind + shadcn/ui
  app/  components/  lib/
```

## LLM-роутер
Все вызовы моделей идут ТОЛЬКО через `backend/llm/router.py`. Роль
(idea/research/architect/writer/critic) → модель (переопределяется через env).

## Данные (черновик схемы)
- `project(id, title, niche_profile_json, created_at)`
- `idea(id, project_id, text, status)`
- `research(id, project_id, query, source, content)`
- `script(id, project_id, version, markdown, scorecard_json)`
