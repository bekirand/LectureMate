"""
Роутер загрузки аудио и обработки.

Поддерживает загрузку файлов, запуск пайплайна в фоне,
и WebSocket для real-time обновлений прогресса.
"""

import asyncio
import shutil
from pathlib import Path
from typing import Any

from fastapi import APIRouter, UploadFile, File, Form, WebSocket, WebSocketDisconnect, HTTPException

from app.models.schemas import UploadResponse, ProcessingStatus
from app.services import pipeline

router = APIRouter()

# Хранилище WebSocket-подключений по task_id
_ws_connections: dict[str, list[WebSocket]] = {}

# Допустимые расширения аудиофайлов
ALLOWED_EXTENSIONS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".wma", ".aac", ".webm", ".mp4"}


def _validate_file(filename: str) -> None:
    """Проверить расширение файла."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Неподдерживаемый формат: {ext}. Допустимые: {', '.join(ALLOWED_EXTENSIONS)}",
        )


@router.post("/upload", response_model=UploadResponse)
async def upload_audio(
    file: UploadFile = File(..., description="Аудиофайл лекции"),
    subject: str = Form(default="", description="Название предмета"),
    custom_title: str = Form(default="", description="Свое название лекции"),
    custom_folder: str = Form(default="", description="Своя папка Obsidian"),
):
    """
    Загрузить аудиофайл и запустить обработку.

    Возвращает task_id для отслеживания прогресса через WebSocket или polling.
    """
    _validate_file(file.filename)

    # Создаём задачу
    task_id = pipeline.create_task()

    # Сохраняем файл
    upload_dir = Path("data/uploads")
    upload_dir.mkdir(parents=True, exist_ok=True)

    file_path = upload_dir / f"{task_id}_{file.filename}"
    with open(file_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    # Запускаем пайплайн в фоне
    asyncio.get_event_loop().run_in_executor(
        None,
        _run_pipeline,
        task_id,
        str(file_path),
        file.filename,
        subject,
        custom_title,
        custom_folder,
    )

    return UploadResponse(task_id=task_id, message="Файл загружен, обработка началась")


def _run_pipeline(
    task_id: str, 
    audio_path: str, 
    filename: str, 
    subject: str,
    custom_title: str,
    custom_folder: str,
) -> None:
    """Запуск пайплайна в отдельном потоке."""
    def progress_callback(status: ProcessingStatus) -> None:
        """Отправка прогресса через WebSocket."""
        _broadcast_sync(task_id, status.model_dump(mode="json"))

    try:
        pipeline.process(
            task_id=task_id,
            audio_path=audio_path,
            filename=filename,
            subject=subject,
            custom_title=custom_title,
            custom_folder=custom_folder,
            callback=progress_callback,
        )
    except Exception as e:
        error_status = ProcessingStatus(
            task_id=task_id,
            stage="error",
            progress=0,
            message=f"Ошибка: {e}",
        )
        _broadcast_sync(task_id, error_status.model_dump(mode="json"))


def _broadcast_sync(task_id: str, data: dict[str, Any]) -> None:
    """Синхронная отправка сообщений через WebSocket (вызывается из потока)."""
    if task_id in _ws_connections:
        loop = asyncio.new_event_loop()
        for ws in _ws_connections[task_id]:
            try:
                loop.run_until_complete(ws.send_json(data))
            except Exception:
                pass
        loop.close()


@router.get("/status/{task_id}", response_model=ProcessingStatus)
async def get_status(task_id: str):
    """Получить текущий статус обработки."""
    status = pipeline.get_status(task_id)
    if not status:
        raise HTTPException(status_code=404, detail=f"Задача {task_id} не найдена")
    return status


@router.get("/result/{task_id}")
async def get_result(task_id: str):
    """Получить полный результат обработки."""
    result = pipeline.get_result(task_id)
    if not result:
        raise HTTPException(status_code=404, detail=f"Результат для {task_id} не найден")
    return result


@router.websocket("/ws/progress/{task_id}")
async def websocket_progress(websocket: WebSocket, task_id: str):
    """WebSocket-эндпоинт для real-time прогресса."""
    await websocket.accept()

    # Регистрируем подключение
    if task_id not in _ws_connections:
        _ws_connections[task_id] = []
    _ws_connections[task_id].append(websocket)

    try:
        # Отправляем текущий статус при подключении
        status = pipeline.get_status(task_id)
        if status:
            await websocket.send_json(status.model_dump(mode="json"))

        # Держим соединение открытым
        while True:
            # Ожидаем сообщения от клиента (keep-alive)
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        # Удаляем подключение
        if task_id in _ws_connections:
            _ws_connections[task_id].remove(websocket)
            if not _ws_connections[task_id]:
                del _ws_connections[task_id]
