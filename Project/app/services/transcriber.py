"""
Сервис транскрибации аудио через faster-whisper.

Использует CTranslate2 для быстрого локального STT без ограничений.
"""

import os
from pathlib import Path

from faster_whisper import WhisperModel

from app.models.schemas import TranscriptResult, TranscriptSegment
from app.utils.logger import get_logger

logger = get_logger("transcriber")

# Глобальный экземпляр модели (lazy loading)
_model: WhisperModel | None = None


def _get_model() -> WhisperModel:
    """Получить или инициализировать модель Whisper (lazy loading)."""
    global _model
    if _model is None:
        model_size = os.getenv("WHISPER_MODEL", "medium")
        logger.info(f"⏳ Загрузка модели faster-whisper '{model_size}'...")
        
        _model = WhisperModel(
            model_size,
            device="cpu",
            compute_type="int8",
        )
        logger.info(f"✅ Модель '{model_size}' загружена (CPU)")
            
    return _model


from typing import Callable

def transcribe(audio_path: str | Path, progress_callback: Callable[[float], None] | None = None) -> TranscriptResult:
    """
    Транскрибировать аудиофайл в текст.

    Args:
        audio_path: Путь к аудиофайлу (mp3, wav, m4a, ogg, etc.)
        progress_callback: Функция для отчета о прогрессе (0.0 - 100.0)

    Returns:
        TranscriptResult с полным текстом и сегментами с таймкодами.
    """
    model = _get_model()
    audio_path = str(audio_path)

    segments_gen, info = model.transcribe(
        audio_path,
        language="ru",
        beam_size=2,
        condition_on_previous_text=False,
        vad_filter=True,
        vad_parameters=dict(
            min_silence_duration_ms=500,
        ),
    )

    segments: list[TranscriptSegment] = []
    full_text_parts: list[str] = []

    for segment in segments_gen:
        segments.append(TranscriptSegment(
            start=round(segment.start, 2),
            end=round(segment.end, 2),
            text=segment.text.strip(),
        ))
        full_text_parts.append(segment.text.strip())

        if progress_callback and info.duration > 0:
            progress = min(100.0, (segment.end / info.duration) * 100.0)
            progress_callback(progress)

    full_text = " ".join(full_text_parts)

    return TranscriptResult(
        text=full_text,
        segments=segments,
        language=info.language,
        duration=round(info.duration, 2),
    )


def is_model_loaded() -> bool:
    """Проверить, загружена ли модель."""
    return _model is not None


def get_model_name() -> str:
    """Получить имя текущей модели."""
    return os.getenv("WHISPER_MODEL", "medium")
