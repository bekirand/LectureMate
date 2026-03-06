"""
LectureMate — Главный модуль FastAPI приложения.

Пайплайн: Аудио → STT (faster-whisper) → Суммаризация (Ollama) → Obsidian
"""

import os
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from dotenv import load_dotenv

# Загрузка переменных окружения
load_dotenv()

# Директории для данных
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "data/uploads"))
TRANSCRIPTS_DIR = Path(os.getenv("TRANSCRIPTS_DIR", "data/transcripts"))


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Инициализация при запуске и очистка при остановке."""
    # Создаём директории для данных
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    TRANSCRIPTS_DIR.mkdir(parents=True, exist_ok=True)

    print("🚀 LectureMate запущен")
    print(f"   📂 Загрузки: {UPLOAD_DIR.resolve()}")
    print(f"   📝 Транскрипты: {TRANSCRIPTS_DIR.resolve()}")

    yield

    print("👋 LectureMate остановлен")


# Инициализация FastAPI
app = FastAPI(
    title="LectureMate",
    description="Аудио лекций → Конспекты в Obsidian",
    version="0.1.0",
    lifespan=lifespan,
)

# Подключение роутеров
from app.routers import upload, history, settings  # noqa: E402

app.include_router(upload.router, prefix="/api", tags=["upload"])
app.include_router(history.router, prefix="/api", tags=["history"])
app.include_router(settings.router, prefix="/api", tags=["settings"])

# Статические файлы (фронтенд)
STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
async def serve_frontend():
    """Отдаёт главную страницу веб-интерфейса."""
    return FileResponse(str(STATIC_DIR / "index.html"))
