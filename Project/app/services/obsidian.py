"""
Клиент Obsidian Local REST API.

Сохраняет заметки в Obsidian vault через HTTP API.
Требует установленный плагин "Local REST API" в Obsidian.
"""

import os
from datetime import datetime

import httpx
from jinja2 import Template

from app.models.schemas import SummaryResult, TranscriptResult


# Шаблон заметки для Obsidian (Jinja2)
NOTE_TEMPLATE = """---
date: "{{ date }}"
type: lecture
subject: "{{ subject }}"
tags:
  - лекция
  - "{{ subject }}"
  {% for topic in key_topics %}- "{{ topic }}"
  {% endfor %}
duration: {{ duration }}
---

# {{ title }}

## 📋 Ключевые темы

{% for topic in key_topics %}- {{ topic }}
{% endfor %}

## 📝 Конспект

{{ summary }}

## 🎙️ Полная транскрипция

<details>
<summary>Развернуть транскрипцию ({{ duration_formatted }})</summary>

{{ transcript }}

</details>
"""


def _get_client() -> httpx.Client:
    """Создать HTTP-клиент для Obsidian API."""
    api_url = os.getenv("OBSIDIAN_API_URL", "https://localhost:27124")
    api_key = os.getenv("OBSIDIAN_API_KEY", "")

    return httpx.Client(
        base_url=api_url,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "text/markdown",
        },
        verify=False,  # Obsidian использует self-signed сертификат
        timeout=30.0,
    )


def _format_duration(seconds: float) -> str:
    """Форматировать длительность в чч:мм:сс."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)

    if hours > 0:
        return f"{hours}ч {minutes:02d}мин {secs:02d}сек"
    return f"{minutes}мин {secs:02d}сек"


def _render_note(
    summary_result: SummaryResult,
    transcript_result: TranscriptResult,
    subject: str = "",
) -> str:
    """Отрендерить шаблон заметки."""
    template = Template(NOTE_TEMPLATE)

    return template.render(
        date=datetime.now().strftime("%Y-%m-%d"),
        title=summary_result.title,
        subject=subject or "Без предмета",
        key_topics=summary_result.key_topics,
        summary=summary_result.summary,
        transcript=transcript_result.text,
        duration=round(transcript_result.duration),
        duration_formatted=_format_duration(transcript_result.duration),
    )


def save_note(
    summary_result: SummaryResult,
    transcript_result: TranscriptResult,
    subject: str = "",
    custom_title: str = "",
    custom_folder: str = "",
) -> str:
    """
    Сохранить заметку в Obsidian vault.

    Args:
        summary_result: Результат суммаризации.
        transcript_result: Результат транскрибации.
        subject: Название предмета.
        custom_title: Кастомный заголовок (переопределяет title от LLM).
        custom_folder: Кастомная папка в vault (переопределяет .env).

    Returns:
        Путь к заметке в vault.
    """
    vault_folder = custom_folder if custom_folder else os.getenv("OBSIDIAN_VAULT_FOLDER", "Лекции")
    
    # Убираем лишние слэши в начале и конце
    vault_folder = vault_folder.strip("/")
    
    date_str = datetime.now().strftime("%Y-%m-%d")
    
    # Используем кастомный заголовок, если он задан, иначе сгенерированный
    final_title = custom_title if custom_title else summary_result.title
    safe_title = final_title.replace("/", "-").replace("\\", "-")

    # Путь в vault. Если папка пустая, кладем в корень
    if vault_folder:
        note_path = f"{vault_folder}/{date_str} — {safe_title}.md"
    else:
        note_path = f"{date_str} — {safe_title}.md"

    # Подменяем заголовок в результатах для шаблона
    summary_result_copy = summary_result.model_copy(update={"title": final_title})

    # Рендерим содержимое заметки
    content = _render_note(summary_result_copy, transcript_result, subject)

    # Сохраняем через Obsidian API
    client = _get_client()
    try:
        response = client.put(
            f"/vault/{note_path}",
            content=content.encode("utf-8"),
        )
        response.raise_for_status()
    finally:
        client.close()

    return note_path


def check_connection() -> bool:
    """Проверить подключение к Obsidian API."""
    try:
        client = _get_client()
        response = client.get("/")
        client.close()
        return response.status_code == 200
    except Exception:
        return False


def get_folders() -> list[str]:
    """
    Получить список всех папок из Obsidian vault.
    Возвращает список относительных путей к папкам (например, ['Лекции', 'Универ/Семестр 2']).
    """
    folders = []
    
    try:
        client = _get_client()
        # Запрашиваем корень vault. Плагин Local REST API возвращает структуру.
        response = client.get("/vault/")
        response.raise_for_status()
        
        data = response.json()
        
        # Рекурсивная функция для обхода дерева файлов Obsidian
        def _extract_folders(node: dict, current_path: str = ""):
            # Если это папка (не файл)
            if node.get("children") is not None:
                # Добавляем текущий путь, если он не пустой (не корень)
                if current_path:
                    folders.append(current_path)
                
                # Обходим дочерние элементы
                for child in node.get("children", []):
                    child_path = f"{current_path}/{child['name']}" if current_path else child["name"]
                    _extract_folders(child, child_path)
                    
        # Запускаем рекурсию с корня (структура меняется в зависимости от версии API, 
        # но обычно корень это и есть node с children)
        _extract_folders(data)
        
    except Exception as e:
        print(f"Ошибка получения папок из Obsidian: {e}")
        # Если не удалось получить, возвращаем базовую папку из настроек
        default_folder = os.getenv("OBSIDIAN_VAULT_FOLDER", "Лекции")
        folders = [default_folder, "/"]
    finally:
        try:
            client.close()
        except Exception:
            pass
            
    # Удаляем дубликаты и сортируем ("корень" обозначаем пустым или '/')
    folders = sorted(list(set(folders)))
    if not folders:
        folders = ["/"]
        
    return folders
