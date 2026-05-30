"""Инструменты агента — руки, которыми LLM трогает репо.

Каждая функция = один инструмент, который Gemini может вызвать через function calling.
Намеренно простые и тестируемые без сети.
"""
import os
import subprocess

# Корень проекта, за пределы которого агент не выходит (предохранитель).
ROOT = os.path.abspath(os.environ.get("AGENT_ROOT", "."))


def _safe(path: str) -> str:
    """Запрещаем выход за корень проекта."""
    full = os.path.abspath(os.path.join(ROOT, path))
    if not full.startswith(ROOT):
        raise ValueError(f"Отказ: путь вне проекта: {path}")
    return full


def list_files(subdir: str = ".") -> str:
    """Список файлов проекта (без мусора)."""
    base = _safe(subdir)
    out = []
    for root, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d not in {"__pycache__", ".git", "node_modules"}]
        for f in files:
            rel = os.path.relpath(os.path.join(root, f), ROOT)
            out.append(rel)
    return "\n".join(sorted(out)) or "(пусто)"


def read_file(path: str) -> str:
    """Прочитать файл."""
    with open(_safe(path), encoding="utf-8") as f:
        return f.read()


def write_file(path: str, content: str) -> str:
    """Записать файл (создаёт папки при нужде)."""
    full = _safe(path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)
    return f"OK: записан {path} ({len(content)} симв.)"


def run_command(command: str) -> str:
    """Запустить команду в корне проекта (тесты, линт, git)."""
    r = subprocess.run(command, shell=True, cwd=ROOT,
                       capture_output=True, text=True, timeout=120)
    return f"exit={r.returncode}\nSTDOUT:\n{r.stdout}\nSTDERR:\n{r.stderr}"


# Реестр инструментов: имя -> функция
TOOLS = {
    "list_files": list_files,
    "read_file": read_file,
    "write_file": write_file,
    "run_command": run_command,
}
