
import json
from pathlib import Path

processed = Path("knowledge_base/processed")

for path in sorted(processed.glob("*.jsonl")):
    if path.name in {
        "image_catalog.jsonl",
        "ocr_results.jsonl",
        "image_references.jsonl",
    }:
        continue

    with path.open("r", encoding="utf-8") as file:
        blocks = [json.loads(line) for line in file if line.strip()]

    tables = [item for item in blocks if item.get("type") == "table"]

    print("\n" + "=" * 90)
    print("ФАЙЛ:", path.name)
    print("ТАБЛИЦ:", len(tables))
    print("=" * 90)

    for number, table in enumerate(tables, start=1):
        print(f"\n--- ТАБЛИЦА {number} ---")
        print("Индекс блока:", table.get("block_index"))
        print("Содержимое:")
        print(table.get("text", "")[:2000])
