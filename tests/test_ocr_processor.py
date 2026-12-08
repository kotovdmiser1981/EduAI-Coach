
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from rag.ocr_processor import process_catalog


if __name__ == "__main__":
    results = process_catalog(limit=20)

    successful = [
        item for item in results
        if item["status"] == "success"
    ]

    print("\nПРОВЕРКА РЕЗУЛЬТАТОВ")
    print(f"Всего записей: {len(results)}")
    print(f"Успешно обработано: {len(successful)}")

    text_records = [
        item for item in successful
        if item["text"].strip()
    ]

    print(f"Записей с текстом: {len(text_records)}")

    print("\nПервые 3 результата:")

    for item in text_records[:3]:
        print("-" * 60)
        print(f"Источник: {item['source']}")
        print(f"Файл: {item['original_filename']}")
        print(f"Выбранный режим: PSM {item['selected_psm']}")
        print(f"Причина: {item['selection_reason']}")
        print("Распознанный текст:")
        print(item["text"][:500])
