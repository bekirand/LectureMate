import pytest
from app.services.summarizer import _split_text, _parse_response

def test_split_text_short():
    """Тест: короткий текст не должен разбиваться."""
    text = "Это короткий текст. Он не должен быть разбит."
    chunks = _split_text(text, max_size=1000)
    assert len(chunks) == 1
    assert chunks[0] == text

def test_split_text_long():
    """Тест: длинный текст должен корректно разбиваться."""
    text = "Первое длинное предложение. Второе длинное предложение. Третье предложение."
    # Ставим очень маленький лимит, чтобы заставить функцию разбить текст
    chunks = _split_text(text, max_size=30)
    
    assert len(chunks) > 1
    assert "Первое длинное предложение." in chunks[0]

def test_parse_response_valid():
    """Тест: корректный парсинг ответа от LLM."""
    llm_output = (
        "ЗАГОЛОВОК: Теория струн\n"
        "ТЕМЫ: Физика, Квантовая механика, Струны\n"
        "КОНСПЕКТ:\n"
        "## Основы теории\n"
        "Здесь расположен сам конспект."
    )
    
    result = _parse_response(llm_output)
    
    assert result.title == "Теория струн"
    assert result.key_topics == ["Физика", "Квантовая механика", "Струны"]
    assert "## Основы теории" in result.summary

def test_parse_response_invalid():
    """Тест: поведение при некорректном или пустом ответе LLM."""
    llm_output = "Какой-то текст без правильного форматирования заголовков"
    
    result = _parse_response(llm_output)
    
    # Должны применяться значения по умолчанию
    assert result.title == "Лекция"  
    assert result.key_topics == []
    # Весь текст уходит в конспект
    assert result.summary == llm_output
