import os
import pytesseract

TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD

from pathlib import Path

from dotenv import load_dotenv

# Корневая папка проекта
BASE_DIR = Path(__file__).resolve().parent.parent

# Загружаем настройки из .env
load_dotenv(BASE_DIR / ".env")

# Настройки OpenAI
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
EMBEDDING_MODEL = os.getenv(
    "EMBEDDING_MODEL",
    "text-embedding-3-small"
)


def validate_config():
    """Проверяет наличие обязательных настроек."""
    if not OPENAI_API_KEY or OPENAI_API_KEY == "your_openai_api_key_here":
        raise ValueError(
            "Не указан OPENAI_API_KEY. "
            "Добавьте настоящий API-ключ в файл .env"
        )


if __name__ == "__main__":
    print(f"Корневая папка: {BASE_DIR}")
    print(f"Модель OpenAI: {OPENAI_MODEL}")
    print(f"Модель эмбеддингов: {EMBEDDING_MODEL}")
    print(f"API-ключ задан: {'Да' if OPENAI_API_KEY else 'Нет'}")
