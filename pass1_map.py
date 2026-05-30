"""Проход 1: карта видео и горячие таймкоды."""
import json
from google import genai
from google.genai import types

import config

PROMPT = """Ты — аналитик YouTube-видео. Сделай ПЕРВИЧНУЮ КАРТУ ролика.
Верни СТРОГО валидный JSON по схеме:
{
  "overview": "2-3 предложения о чём ролик и его подача",
  "hot_moments": [
    {"start": "MM:SS", "end": "MM:SS", "why": "...", "tags": ["сложный_монтаж"]}
  ]
}
Находи 5-12 самых ценных моментов."""


def run(youtube_url: str) -> dict:
    client = genai.Client(api_key=config.API_KEY)
    response = client.models.generate_content(
        model=config.MODEL_PASS1,
        contents=types.Content(parts=[
            types.Part(
                file_data=types.FileData(file_uri=youtube_url),
                video_metadata=types.VideoMetadata(fps=config.PASS1_FPS),
            ),
            types.Part(text=PROMPT),
        ]),
        config=types.GenerateContentConfig(
            media_resolution=config.PASS1_RESOLUTION,
            response_mime_type="application/json",
        ),
    )
    data = json.loads(response.text)
    with open("pass1_map.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return data
