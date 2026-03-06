"""
Роутер настроек и проверки здоровья сервисов.
"""

import os
from fastapi import APIRouter

from app.models.schemas import SettingsModel, HealthStatus
from app.services import transcriber, summarizer, obsidian

router = APIRouter()


@router.get("/settings", response_model=SettingsModel)
async def get_settings():
    """Получить текущие настройки приложения."""
    return SettingsModel(
        whisper_model=os.getenv("WHISPER_MODEL", "medium"),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        ollama_model=os.getenv("OLLAMA_MODEL", "mistral"),
        obsidian_api_url=os.getenv("OBSIDIAN_API_URL", "https://localhost:27124"),
        obsidian_api_key="***" if os.getenv("OBSIDIAN_API_KEY") else "",
        obsidian_vault_folder=os.getenv("OBSIDIAN_VAULT_FOLDER", "Лекции"),
    )


@router.get("/health", response_model=HealthStatus)
async def health_check():
    """Проверить доступность всех сервисов."""
    # Проверка Ollama
    ollama_ok, ollama_model = summarizer.check_connection()

    # Проверка Obsidian
    obsidian_ok = obsidian.check_connection()

    return HealthStatus(
        whisper=True,  # faster-whisper всегда доступен (загружается при первом вызове)
        ollama=ollama_ok,
        obsidian=obsidian_ok,
        whisper_model=transcriber.get_model_name(),
        ollama_model=ollama_model,
    )


@router.get("/obsidian/folders")
async def get_obsidian_folders():
    """Получить список папок из Obsidian."""
    return {"folders": obsidian.get_folders()}
