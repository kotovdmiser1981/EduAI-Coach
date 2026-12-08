
import json
from pathlib import Path

catalog_path = Path(
    "knowledge_base/processed/image_catalog.jsonl"
)

with catalog_path.open("r", encoding="utf-8") as file:
    catalog = [
        json.loads(line)
        for line in file
        if line.strip()
    ]

print("=" * 100)
print("КОНТЕКСТ ИЗОБРАЖЕНИЙ EDUAI COACH")
print("=" * 100)

for record in catalog[:20]:
    filename = record.get("image_filename", "неизвестно")

    print(f"\nИзображение: {filename}")
    print(f"Источник: {record.get('source')}")

    contexts = record.get("contexts", [])

    if not contexts:
        print("  Контекст не найден.")
        continue

    for context in contexts:
        print(f"  Расположение: {context.get('location')}")
        print(f"  Индекс абзаца: {context.get('paragraph_index')}")
        print(f"  Индекс блока: {context.get('block_index')}")
        print(f"  До изображения: {context.get('previous_paragraph')}")
        print(f"  Абзац изображения: {context.get('paragraph_text')}")
        print(f"  После изображения: {context.get('next_paragraph')}")

    print("-" * 100)
