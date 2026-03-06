import pytest
from app.services.pipeline import create_task, get_status, delete_history_item
from app.models.schemas import ProcessingStage

def test_create_task():
    """Тест: создание новой задачи возвращает валидный ID и устанавливает статус."""
    task_id = create_task()
    
    assert isinstance(task_id, str)
    assert len(task_id) == 8
    
    status = get_status(task_id)
    assert status is not None
    assert status.task_id == task_id
    assert status.stage == ProcessingStage.UPLOADING
    assert status.progress == 0

def test_delete_history_item_not_found():
    """Тест: удаление несуществующей записи возвращает False."""
    result = delete_history_item("non_existent_id_123")
    assert result is False
