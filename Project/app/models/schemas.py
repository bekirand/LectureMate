"""
Pydantic-схемы для LectureMate.
"""

from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field


class ProcessingStage(str, Enum):
    """Стадии пайплайна обработки."""
    UPLOADING = "uploading"
    TRANSCRIBING = "transcribing"
    SUMMARIZING = "summarizing"
    SAVING = "saving"
    DONE = "done"
    ERROR = "error"


class TranscriptSegment(BaseModel):
    """Сегмент транскрипции с таймкодом."""
    start: float = Field(description="Начало сегмента (секунды)")
    end: float = Field(description="Конец сегмента (секунды)")
    text: str = Field(description="Текст сегмента")


class TranscriptResult(BaseModel):
    """Результат транскрибации аудио."""
    text: str = Field(description="Полный текст транскрипции")
    segments: list[TranscriptSegment] = Field(default_factory=list, description="Сегменты с таймкодами")
    language: str = Field(default="ru", description="Распознанный язык")
    duration: float = Field(default=0.0, description="Длительность аудио (секунды)")


class SummaryResult(BaseModel):
    """Результат суммаризации."""
    summary: str = Field(description="Конспект лекции в Markdown")
    title: str = Field(description="Автоматически сгенерированный заголовок")
    key_topics: list[str] = Field(default_factory=list, description="Ключевые темы")


class ProcessingStatus(BaseModel):
    """Статус обработки задачи (для WebSocket и API)."""
    task_id: str
    stage: ProcessingStage
    progress: float = Field(default=0.0, ge=0, le=100, description="Глобальный прогресс в процентах")
    stage_progress: float | None = Field(default=None, description="Прогресс конкретного текущего этапа (0-100)")
    message: str = Field(default="", description="Описание текущего действия")


class PipelineResult(BaseModel):
    """Полный результат пайплайна."""
    task_id: str
    filename: str
    transcript: TranscriptResult
    summary: SummaryResult
    obsidian_path: str = Field(default="", description="Путь к заметке в Obsidian vault")
    created_at: datetime = Field(default_factory=datetime.now)


class LectureRecord(BaseModel):
    """Запись об обработанной лекции (для истории)."""
    task_id: str
    filename: str
    title: str
    subject: str = ""
    duration: float = 0.0
    obsidian_path: str = ""
    created_at: datetime = Field(default_factory=datetime.now)
    stage: ProcessingStage = ProcessingStage.DONE


class UploadResponse(BaseModel):
    """Ответ на загрузку файла."""
    task_id: str
    message: str = "Файл загружен, обработка началась"


class SettingsModel(BaseModel):
    """Настройки приложения."""
    whisper_model: str = "medium"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "mistral"
    obsidian_api_url: str = "https://localhost:27124"
    obsidian_api_key: str = ""
    obsidian_vault_folder: str = "Лекции"


class HealthStatus(BaseModel):
    """Статус здоровья сервисов."""
    whisper: bool = False
    ollama: bool = False
    obsidian: bool = False
    whisper_model: str = ""
    ollama_model: str = ""
