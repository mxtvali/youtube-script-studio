# YouTube Script Studio — Progress

> Локальный, self-hosted инструмент: сырая идея → исследование → нишевый анализ
> конкурентов → готовый YouTube-сценарий, где **каждая строчка имеет вес**.

## Архитектура

```
youtube-script-studio/
├── backend/                  # FastAPI + SQLModel (Python)
│   ├── app.py                # FastAPI app, /health, монтаж роутеров
│   ├── config.py             # глобальные настройки
│   ├── llm/
│   │   └── router.py         # OpenAI-compatible роутинг по ролям (дефолт — локальный localhost)
│   ├── db/
│   │   ├── engine.py         # lazy SQLite engine (sqlite:///./data/app.db)
│   │   ├── models.py         # Project, IdeaMessage, ResearchDoc, CompetitorVideo, Script, ScriptVersion
│   │   └── repository.py     # helper-функции доступа к данным
│   ├── analysis/             # двухпроходный multimodal-анализ видео (Gemini)
│   │   ├── pass1_map.py       # PASS 1: карта всего видео под бюджет токенов + горячие моменты
│   │   ├── pass2_zoom.py      # PASS 2: глубокий разбор горячих моментов на высоком FPS
│   │   ├── keyframes.py       # извлечение кадров (ffmpeg/ffprobe)
│   │   ├── gemini_client.py   # клиент Gemini (native multimodality по ссылке)
│   │   └── niche_profile.py   # дистилляция в переносимый «нишевый профиль»
│   ├── research/             # гибкое исследование (Gemini + Perplexity)
│   │   ├── engine.py          # ResearchEngine.run(brief, depth=quick/full/deep)
│   │   ├── perplexity.py      # PerplexityClient (sonar-pro)
│   │   └── gemini_research.py # GeminiResearcher
│   ├── scriptwriter/         # конвейер написания сценария
│   │   ├── scriptwriter.py    # Architect → Writer → Linter → Critic → Final
│   │   ├── anti_slop.py       # детектор «ИИ-слопа» (scan → List[Issue])
│   │   ├── value_graph.py     # «вес» каждой строки (analyze → ValueReport)
│   │   ├── scorecard.py       # итоговый скоркард 0–100
│   │   ├── prose_craft.md     # выжимка ремесла прозы (из топовых пресетов)
│   │   ├── banned_lexicon.md  # запрещённая лексика / клише
│   │   └── script_rubric.md   # рубрика оценки
│   └── api/                  # FastAPI-роутеры (SSE-стриминг)
│       ├── projects.py        # CRUD проектов
│       ├── ideas.py           # чат-идея (SSE)
│       ├── research.py        # запуск исследования
│       ├── analysis.py        # нишевый анализ конкурентов
│       └── scripts.py         # запуск конвейера (SSE по стадиям)
├── web/                      # Next.js 14 (App Router) + Tailwind, тёплая Anthropic-тема
│   ├── app/                  # layout, дашборд, рабочая область проекта
│   ├── components/           # AppShell, Sidebar, idea/research/niche/script вью + UI-примитивы
│   └── lib/                  # api.ts (fetch + SSE), types.ts, utils.ts
├── requirements.txt
├── README.md
└── .env.example
```

## Статус

| Слой | Состояние |
| --- | --- |
| Backend core (app/config/llm/db) | ✅ на GitHub |
| Analysis (двухпроходный Gemini) | ✅ на GitHub |
| Research (Gemini + Perplexity) | ✅ на GitHub |
| Scriptwriter (4-стадийный конвейер) | ✅ на GitHub |
| API-роутеры (SSE) | ✅ на GitHub |
| Frontend (Next.js, ~29 файлов) | ✅ на GitHub |

Всё деградирует «мягко» в офлайне: без доступного эндпоинта конвейер и анализ
используют эвристики-заглушки, а не падают.

## Как запустить

### Backend
```bash
pip install -r requirements.txt
cp .env.example .env        # укажи PROVIDER_LOCAL_BASE_URL на свой localhost
uvicorn backend.app:app --reload   # http://localhost:8000
```

### Frontend
```bash
cd web
npm install
cp .env.local.example .env.local   # NEXT_PUBLIC_API_URL=http://localhost:8000
npm run dev                        # http://localhost:3000
```

## Провайдеры моделей (OpenAI-compatible, vendor-neutral)

По умолчанию **все роли бьют в твой локальный OpenAI-compatible шлюз** (`localhost`).
Что внутри него (Gemini или любая другая модель) — решаешь ты. Настройка:

```bash
DEFAULT_PROVIDER=local
DEFAULT_MODEL=gemini
PROVIDER_LOCAL_BASE_URL=http://localhost:8080/v1   # твой эндпоинт
```

OpenRouter / OpenAI / hosted Gemini / любой другой шлюз — **опционально**.
Чтобы на каком-то этапе взять другую модель — одна строка:
`MODEL_<ROLE>=<provider>:<model>` (напр. `MODEL_WRITER=local:my-strong-model`
или `MODEL_RESEARCH=openrouter:perplexity/...`). Больше менять ничего не надо.

## Дальше

- [ ] Указать `PROVIDER_LOCAL_BASE_URL` на свой localhost и прогнать первый сквозной проект.
- [ ] Подключить реальные Gemini-модели для анализа видео.
- [ ] Развить ветка→PR workflow для будущих изменений.
