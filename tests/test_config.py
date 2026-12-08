import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.config import (
    TESSERACT_CMD,
    OPENAI_MODEL,
    EMBEDDING_MODEL,
)

import pytesseract


def main():
    print("=" * 55)
    print("ПРОВЕРКА КОНФИГУРАЦИИ EDUAI COACH")
    print("=" * 55)

    print(f"Модель OpenAI: {OPENAI_MODEL}")
    print(f"Модель эмбеддингов: {EMBEDDING_MODEL}")

    print(f"\nПуть к Tesseract: {TESSERACT_CMD}")
    print(f"Файл существует: {Path(TESSERACT_CMD).exists()}")

    print(f"\nВерсия Tesseract: {pytesseract.get_tesseract_version()}")

    languages = pytesseract.get_languages(config="")

    print(f"Доступные языки: {languages}")

    if "rus" in languages and "eng" in languages:
        print("\nРЕЗУЛЬТАТ: КОНФИГУРАЦИЯ OCR РАБОТАЕТ.")
    else:
        print("\nРЕЗУЛЬТАТ: НЕ ВСЕ ЯЗЫКИ ДОСТУПНЫ.")


if __name__ == "__main__":
    main()