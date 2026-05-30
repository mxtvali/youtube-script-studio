"""Мини-Cursor в терминале: агентный цикл на Gemini + function calling.

Цикл:
  1. Отправляем запрос + доступные инструменты
  2. Gemini решает: ответить текстом или вызвать инструмент
  3. Выполняем инструмент, возвращаем результат модели
  4. Повторяем, пока не закончит
"""
import sys
from google import genai
from google.genai import types

import tools

MODEL = "gemini-3.1-pro"

SYSTEM = """Ты — инженер-агент, работаешь в репозитории.
В НАЧАЛЕ прочитай AGENTS.md и PROGRESS.md, чтобы войти в контекст.
Работай малыми шагами: читай → пиши → запускай тесты.
В КОНЦЕ обнови PROGRESS.md."""

# Описываем инструменты для Gemini function calling.
TOOL_DECLS = [
    {"name": "list_files", "description": "Список файлов проекта",
     "parameters": {"type": "object", "properties": {"subdir": {"type": "string"}}}},
    {"name": "read_file", "description": "Прочитать файл",
     "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}},
    {"name": "write_file", "description": "Записать файл",
     "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}},
    {"name": "run_command", "description": "Запустить команду (тесты/линт/git)",
     "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}},
]


def chat(user_msg: str) -> None:
    client = genai.Client()
    cfg = types.GenerateContentConfig(
        system_instruction=SYSTEM,
        tools=[types.Tool(function_declarations=TOOL_DECLS)],
    )
    contents = [types.Content(role="user", parts=[types.Part(text=user_msg)])]

    for _ in range(50):  # предохранитель от бесконечного цикла
        resp = client.models.generate_content(model=MODEL, contents=contents, config=cfg)
        part = resp.candidates[0].content.parts[0]
        if part.function_call:
            fc = part.function_call
            print(f"🔧 {fc.name}({dict(fc.args)})")
            result = tools.TOOLS[fc.name](**dict(fc.args))
            contents.append(resp.candidates[0].content)
            contents.append(types.Content(role="user", parts=[types.Part(
                function_response=types.FunctionResponse(name=fc.name, response={"result": result}))]))
        else:
            print(f"🤖 {part.text}")
            return


if __name__ == "__main__":
    chat(" ".join(sys.argv[1:]) or "Прочитай контекст и скажи, что делать дальше.")
