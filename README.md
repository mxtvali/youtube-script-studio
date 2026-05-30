# YouTube Script & Video Analysis Tool

Пайплайн анализа YouTube-видео через Gemini (два прохода) и генерация сценариев.

## Структура
- `config.py` — настройки (модели, разрешение, fps, бюджет токенов)
- `pass1_map.py` — Проход 1: карта видео + горячие таймкоды
- `pass2_zoom.py` — Проход 2: глубокий разбор клипов + извлечение кадров
- `knowledge_base/` — мультимодальная база знаний (текст + кадры)
- `main.py` — точка входа

## Запуск
```bash
pip install -r requirements.txt
export GEMINI_API_KEY="..."
python main.py "https://youtube.com/watch?v=..."
```
