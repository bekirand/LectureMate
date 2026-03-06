import os
import sys
import logging
from logging.handlers import RotatingFileHandler

# Создаём папку для логов, если её нет
os.makedirs("logs", exist_ok=True)

# Формат логов: время | уровень | модуль | сообщение
log_format = logging.Formatter(
    fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)

# Настройка корневого логгера
logger = logging.getLogger("lecturemate")
logger.setLevel(logging.INFO)

# Вывод в консоль
console_handler = logging.StreamHandler(sys.stdout)
console_handler.setFormatter(log_format)
logger.addHandler(console_handler)

# Вывод в файл (ротация на 5 МБ, максимум 3 файла)
file_handler = RotatingFileHandler(
    filename="logs/app.log",
    maxBytes=5 * 1024 * 1024,
    backupCount=3,
    encoding="utf-8"
)
file_handler.setFormatter(log_format)
logger.addHandler(file_handler)

def get_logger(module_name: str) -> logging.Logger:
    """Получить логгер для конкретного модуля."""
    return logger.getChild(module_name)
