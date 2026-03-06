"""
Сервис суммаризации текста лекций через Ollama (локальный LLM).

Генерирует структурированный конспект с ключевыми тезисами.
"""

import os
import ollama

from app.models.schemas import SummaryResult
from app.utils.logger import get_logger

logger = get_logger("summarizer")

MAX_CHUNK_SIZE = 12000

SYSTEM_PROMPT = """Ты — профессиональный ассистент для конспектирования лекций. 
Твоя задача — создать качественный, структурированный конспект из транскрипции лекции.

Правила:
1. Выдели главную тему лекции и придумай краткий заголовок
2. Выдели 3-7 ключевых тем/понятий
3. Создай структурированный конспект в формате Markdown
4. Включи: определения, ключевые тезисы, примеры, важные даты/формулы
5. Используй заголовки (##), списки (-), жирный (**) для выделения
6. Пиши на русском языке
7. Будь точным — не добавляй информацию, которой нет в тексте
8. Если в тексте есть повторы или слова-паразиты — игнорируй их"""

USER_PROMPT_TEMPLATE = """Создай конспект из следующей транскрипции лекции.

Ответ должен быть СТРОГО в формате:
ЗАГОЛОВОК: <краткий заголовок лекции>
ТЕМЫ: <тема1>, <тема2>, <тема3>
КОНСПЕКТ:
<структурированный конспект в Markdown>

Транскрипция:
{text}"""


def _get_client() -> ollama.Client:
    """Создать клиент Ollama."""
    base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    return ollama.Client(host=base_url)


def _split_text(text: str, max_size: int = MAX_CHUNK_SIZE) -> list[str]:
    """
    Разбить текст на чанки по предложениям.
    
    Если текст короче max_size — возвращает один чанк.
    """
    if len(text) <= max_size:
        return [text]

    chunks = []
    current_chunk = ""

    sentences = text.replace(". ", ".\n").split("\n")

    for sentence in sentences:
        if len(current_chunk) + len(sentence) > max_size and current_chunk:
            chunks.append(current_chunk.strip())
            current_chunk = ""
        current_chunk += sentence + " "

    if current_chunk.strip():
        chunks.append(current_chunk.strip())

    return chunks


def _parse_response(response_text: str) -> SummaryResult:
    """Парсинг ответа LLM в структурированный результат."""
    title = "Лекция"
    key_topics: list[str] = []
    summary = response_text

    lines = response_text.strip().split("\n")

    for i, line in enumerate(lines):
        line_stripped = line.strip()

        if line_stripped.startswith("ЗАГОЛОВОК:"):
            title = line_stripped.replace("ЗАГОЛОВОК:", "").strip()
        elif line_stripped.startswith("ТЕМЫ:"):
            topics_str = line_stripped.replace("ТЕМЫ:", "").strip()
            key_topics = [t.strip() for t in topics_str.split(",") if t.strip()]
        elif line_stripped.startswith("КОНСПЕКТ:"):
            summary = "\n".join(lines[i + 1:]).strip()
            break

    return SummaryResult(
        summary=summary,
        title=title,
        key_topics=key_topics,
    )


from typing import Callable

def summarize(text: str, progress_callback: Callable[[float], None] | None = None) -> SummaryResult:
    """
    Суммаризировать текст лекции.

    Args:
        text: Полный текст транскрипции.
        progress_callback: Функция для отчета о прогрессе (0.0 - 100.0)

    Returns:
        SummaryResult с конспектом, заголовком и ключевыми темами.
    """
    client = _get_client()
    model = os.getenv("OLLAMA_MODEL", "mistral")

    chunks = _split_text(text)

    if len(chunks) == 1:
        if progress_callback: progress_callback(50.0)
        response = client.chat(
            model=model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": USER_PROMPT_TEMPLATE.format(text=text)},
            ],
        )
        if progress_callback: progress_callback(100.0)
        return _parse_response(response.message.content)

    chunk_summaries = []
    chunk_weight = 80.0 / len(chunks)
    
    for i, chunk in enumerate(chunks):
        if progress_callback:
            progress_callback(i * chunk_weight)
            
        chunk_prompt = f"Это часть {i + 1} из {len(chunks)} транскрипции лекции.\n\n{USER_PROMPT_TEMPLATE.format(text=chunk)}"
        response = client.chat(
            model=model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": chunk_prompt},
            ],
        )
        chunk_summaries.append(response.message.content)
        
        if progress_callback:
            progress_callback((i + 1) * chunk_weight)

    if progress_callback: progress_callback(85.0)
    combined = "\n\n---\n\n".join(chunk_summaries)
    merge_prompt = f"""Объедини следующие конспекты частей одной лекции в единый связный конспект.
Убери повторы, сохрани структуру.

Ответ в формате:
ЗАГОЛОВОК: <заголовок>
ТЕМЫ: <темы через запятую>
КОНСПЕКТ:
<единый конспект>

Конспекты частей:
{combined}"""

    response = client.chat(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": merge_prompt},
        ],
    )
    return _parse_response(response.message.content)


def check_connection() -> tuple[bool, str]:
    """
    Проверить подключение к Ollama.
    
    Returns:
        (is_connected, model_name)
    """
    try:
        client = _get_client()
        model_name = os.getenv("OLLAMA_MODEL", "mistral")
        # Проверяем что модель доступна
        models = client.list()
        available = [m.model for m in models.models]
        # Проверяем наличие модели (с учетом тега :latest)
        is_available = any(model_name in m for m in available)
        return is_available, model_name
    except Exception:
        return False, ""
