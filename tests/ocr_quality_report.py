
import json
from pathlib import Path
from collections import Counter

path = Path("knowledge_base/processed/ocr_results.jsonl")

with path.open("r", encoding="utf-8") as file:
    records = [
        json.loads(line)
        for line in file
        if line.strip()
    ]

print("=" * 75)
print("ОТЧЁТ О КАЧЕСТВЕ OCR")
print("=" * 75)

# Распределение по статусам
statuses = Counter(item.get("status") for item in records)

print("\n1. СТАТУСЫ OCR")
for status, count in statuses.items():
    print(f"{status}: {count}")

# Распределение по модулям
print("\n2. РАСПРЕДЕЛЕНИЕ ПО МОДУЛЯМ")

modules = Counter(
    item.get("source", "Неизвестно")
    for item in records
)

for module, count in modules.items():
    print(f"{module}: {count}")

# Записи для ручной проверки
print("\n3. ЗАПИСИ ДЛЯ РУЧНОЙ ПРОВЕРКИ")

for item in records:
    if item.get("status") != "success":
        print(
            f"\nФайл: {item.get('image_filename')}"
            f"\nИсточник: {item.get('source')}"
            f"\nСтатус: {item.get('status')}"
            f"\nТекст: {item.get('text', '')[:180]}"
        )

# Подозрительно короткие успешные результаты
print("\n4. КОРОТКИЕ УСПЕШНЫЕ РЕЗУЛЬТАТЫ")

for item in records:
    text = item.get("text", "").strip()

    if item.get("status") == "success" and len(text) < 100:
        print(
            f"\nФайл: {item.get('image_filename')}"
            f"\nИсточник: {item.get('source')}"
            f"\nСимволов: {len(text)}"
            f"\nТекст: {text}"
        )

print("\n" + "=" * 75)
print("ОТЧЁТ СФОРМИРОВАН")
print("=" * 75)
