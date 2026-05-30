"""Центральные настройки пайплайна."""
import os

# --- Модели ---
MODEL_PASS1 = "gemini-3.5-flash"   # дешёвый триаж
MODEL_PASS2 = "gemini-3.1-pro"     # точный глубокий разбор

# --- Токены на кадр (Gemini 3) ---
TOKENS_PER_FRAME = {"HIGH": 280, "MEDIUM": 70, "LOW": 70}
AUDIO_TOKENS_PER_SEC = 32

# --- Бюджет ---
TOKEN_BUDGET = 900_000

# --- Проход 1 (карта) ---
PASS1_RESOLUTION = "MEDIA_RESOLUTION_MEDIUM"
PASS1_FPS = 1.0

# --- Проход 2 (зум) ---
PASS2_RESOLUTION = "MEDIA_RESOLUTION_HIGH"
PASS2_FPS = 5.0

API_KEY = os.environ.get("GEMINI_API_KEY", "")


def max_fps(duration_sec: int, tokens_per_frame: int, budget: int = TOKEN_BUDGET) -> float:
    """Максимальный fps, чтобы уложиться в бюджет токенов."""
    if duration_sec <= 0:
        return 0.0
    return (budget / duration_sec - AUDIO_TOKENS_PER_SEC) / tokens_per_frame
