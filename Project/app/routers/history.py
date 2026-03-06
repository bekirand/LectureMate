"""
Роутер истории обработанных лекций.
"""

from fastapi import APIRouter, HTTPException

from app.models.schemas import LectureRecord
from app.services import pipeline

router = APIRouter()


@router.get("/history", response_model=list[LectureRecord])
async def get_history():
    """Получить список всех обработанных лекций."""
    return pipeline.get_history()


@router.get("/history/{task_id}")
async def get_history_detail(task_id: str):
    """Получить детальную информацию о конкретной лекции."""
    result = pipeline.get_result(task_id)
    if not result:
        raise HTTPException(status_code=404, detail=f"Лекция {task_id} не найдена")
    return result


@router.delete("/history/{task_id}")
async def delete_history_record(task_id: str):
    """Удалить запись о лекции из истории."""
    success = pipeline.delete_history_item(task_id)
    if not success:
        raise HTTPException(status_code=404, detail=f"Лекция {task_id} не найдена в истории")
    return {"message": "Запись успешно удалена"}
