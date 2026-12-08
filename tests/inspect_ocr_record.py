
import json
from pathlib import Path
from pprint import pprint

path = Path("knowledge_base/processed/ocr_results.jsonl")

with path.open("r", encoding="utf-8") as file:
    records = [json.loads(line) for line in file if line.strip()]

print("=" * 90)
print("СТРУКТУРА OCR-ЗАПИСИ")
print("=" * 90)

print(f"Всего записей: {len(records)}")

# Ищем изображение image2.png из первого модуля
record = next(
    (
        item for item in records
        if item.get("original_filename") == "image2.png"
        and "Модуль 1" in item.get("source", "")
    ),
    None
)

if record is None:
    print("Запись image2.png не найдена.")
else:
    pprint(record, width=110)
