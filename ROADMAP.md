# Дорожная карта

Принцип: каждый этап — рабочий вертикальный срез, а не «всё сразу».

## Phase 0 — Фундамент
- [ ] Перенести анализ в `backend/analysis/` (config, pass1, pass2), почистить корень
- [ ] `backend/config.py` + `.env.example`
- [ ] `backend/app.py` — FastAPI skeleton (`/health`)
- [ ] `backend/db/` — SQLite модели (project, idea, research, script)
- [x] `backend/llm/router.py` — роутер моделей (OpenRouter / OpenAI-compatible)
- [ ] `web/` — Next.js + Tailwind + shadcn + дизайн-токены (Anthropic-стиль)

## Phase 1 — Чат идей (вертикальный срез)
- [ ] Эндпоинт чата (SSE) + роль `idea`
- [ ] Экран чата (Anthropic-look), сохранение выбранной идеи в БД

## Phase 2 — Ресёрч
- [ ] Гибкий deep-research (Gemini + Perplexity), мульти-запрос
- [ ] Сохранение фактов + просмотр/правка (human-in-the-loop)

## Phase 3 — Нишевание (анализ видео)
- [ ] Подключить pass1/pass2 → niche_profile
- [ ] Кадры через ffmpeg по таймкодам

## Phase 4 — Сценарист («Сценарий как код»)
- [ ] script_rubric + роли Архитектор/Сценарист/Линтер/Критик
- [ ] Граф ценности (мёртвые строки = авто-вырез), scorecard, анти-слоп

## Phase 5 — Полировка
- [ ] Рендер mermaid/формул, экспорт, удобство, горячие клавиши
