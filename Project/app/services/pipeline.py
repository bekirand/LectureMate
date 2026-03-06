"""
Оркестратор пайплайна: Аудио → Транскрипт → Конспект → Obsidian.

Управляет последовательным выполнением всех стадий обработки
и отправкой обновлений прогресса через коллбэк.
"""

import json
import uuid
from pathlib import Path
from datetime import datetime
from typing import Callable

from app.models.schemas import (
    ProcessingStage,
    ProcessingStatus,
    PipelineResult,
    LectureRecord,
)
from app.services import transcriber, summarizer, obsidian

_tasks: dict[str, ProcessingStatus] = {}
_results: dict[str, PipelineResult] = {}
_history: list[LectureRecord] = []

# Путь к файлу истории
HISTORY_FILE = Path("data/history.json")


def _load_history() -> None:
    """Загрузить историю из файла."""
    global _history
    if HISTORY_FILE.exists():
        try:
            data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
            _history = [LectureRecord(**record) for record in data]
        except Exception:
            _history = []


def _save_history() -> None:
    """Сохранить историю в файл."""
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    data = [record.model_dump(mode="json") for record in _history]
    HISTORY_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _update_status(
    task_id: str,
    stage: ProcessingStage,
    progress: float,
    message: str,
    callback: Callable[[ProcessingStatus], None] | None = None,
    stage_progress: float | None = None,
) -> None:
    """Обновить статус задачи и отправить через коллбэк."""
    status = ProcessingStatus(
        task_id=task_id,
        stage=stage,
        progress=progress,
        stage_progress=stage_progress,
        message=message,
    )
    _tasks[task_id] = status
    if callback:
        callback(status)


def create_task() -> str:
    """Создать новую задачу и вернуть ID."""
    task_id = str(uuid.uuid4())[:8]
    _update_status(task_id, ProcessingStage.UPLOADING, 0, "Ожидание загрузки")
    return task_id


def get_status(task_id: str) -> ProcessingStatus | None:
    """Получить текущий статус задачи."""
    return _tasks.get(task_id)


def get_result(task_id: str) -> PipelineResult | None:
    """Получить результат обработки."""
    return _results.get(task_id)


def get_history() -> list[LectureRecord]:
    """Получить историю обработанных лекций."""
    if not _history:
        _load_history()
    return _history


def delete_history_item(task_id: str) -> bool:
    """Удалить запись из истории."""
    global _history
    
    index_to_remove = -1
    for i, record in enumerate(_history):
        if record.task_id == task_id:
            index_to_remove = i
            break
            
    if index_to_remove == -1:
        return False
        
    _history.pop(index_to_remove)
    _save_history()
    
    _results.pop(task_id, None)
    _tasks.pop(task_id, None)
    
    return True


def process(
    task_id: str,
    audio_path: str | Path,
    filename: str,
    subject: str = "",
    custom_title: str = "",
    custom_folder: str = "",
    callback: Callable[[ProcessingStatus], None] | None = None,
) -> PipelineResult:
    """
    Запустить полный пайплайн обработки аудио.

    Args:
        task_id: ID задачи.
        audio_path: Путь к аудиофайлу.
        filename: Имя оригинального файла.
        subject: Название предмета.
        custom_title: Свое название лекции.
        custom_folder: Своя папка для сохранения.
        callback: Функция для обновления прогресса.

    Returns:
        PipelineResult с результатами всех стадий.
    """
    try:
        _update_status(task_id, ProcessingStage.TRANSCRIBING, 10, "Загрузка модели Whisper...", callback, stage_progress=0.0)
        _update_status(task_id, ProcessingStage.TRANSCRIBING, 20, "Распознавание речи...", callback, stage_progress=0.0)

        def transcriber_progress(p: float):
            _update_status(
                task_id, 
                ProcessingStage.TRANSCRIBING, 
                20 + (p * 0.25), 
                f"Распознавание речи... {int(p)}%", 
                callback, 
                stage_progress=p
            )

        transcript_result = transcriber.transcribe(audio_path, progress_callback=transcriber_progress)

        _update_status(task_id, ProcessingStage.TRANSCRIBING, 45, 
                       f"Транскрибация завершена ({len(transcript_result.text)} символов)", callback, stage_progress=100.0)

        _update_status(task_id, ProcessingStage.SUMMARIZING, 50, "Генерация конспекта через LLM...", callback, stage_progress=0.0)

        def summarizer_progress(p: float):
            _update_status(
                task_id, 
                ProcessingStage.SUMMARIZING, 
                50 + (p * 0.30), 
                f"Генерация конспекта... {int(p)}%", 
                callback, 
                stage_progress=p
            )

        summary_result = summarizer.summarize(transcript_result.text, progress_callback=summarizer_progress)
        
        final_title = custom_title if custom_title else summary_result.title

        _update_status(task_id, ProcessingStage.SUMMARIZING, 80, 
                       f"Конспект готов: {final_title}", callback, stage_progress=100.0)

        _update_status(task_id, ProcessingStage.SAVING, 85, "Сохранение в Obsidian...", callback, stage_progress=0.0)

        obsidian_path = ""
        try:
            obsidian_path = obsidian.save_note(
                summary_result, 
                transcript_result, 
                subject,
                custom_title=custom_title,
                custom_folder=custom_folder,
            )
            _update_status(task_id, ProcessingStage.SAVING, 95, 
                           f"Сохранено: {obsidian_path}", callback)
        except Exception as e:
            _update_status(task_id, ProcessingStage.SAVING, 95, 
                           f"⚠️ Obsidian недоступен, конспект сохранён локально: {e}", callback)

        if custom_title:
            summary_result = summary_result.model_copy(update={"title": custom_title})
            
        result = PipelineResult(
            task_id=task_id,
            filename=filename,
            transcript=transcript_result,
            summary=summary_result,
            obsidian_path=obsidian_path,
            created_at=datetime.now(),
        )

        _results[task_id] = result

        record = LectureRecord(
            task_id=task_id,
            filename=filename,
            title=final_title,
            subject=subject,
            duration=transcript_result.duration,
            obsidian_path=obsidian_path,
            created_at=datetime.now(),
        )
        _history.insert(0, record)
        _save_history()

        _update_status(task_id, ProcessingStage.DONE, 100, "Обработка завершена! ✅", callback)

        return result

    except Exception as e:
        _update_status(task_id, ProcessingStage.ERROR, 0, f"Ошибка: {e}", callback)
        raise
