
import json
from collections import Counter, defaultdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REVIEW_PATH = (
    PROJECT_ROOT
    / "knowledge_base"
    / "processed"
    / "ocr_review.jsonl"
)

stats = defaultdict(Counter)

with REVIEW_PATH.open("r", encoding="utf-8") as file:
    for line in file:
        if not line.strip():
            continue

        item = json.loads(line)

        source = item.get("source", "Неизвестный документ")
        status = item.get("ocr_status", "unknown")

        stats[source][status] += 1

print("=" * 75)
print("РАСПРЕДЕЛЕНИЕ OCR ПО УЧЕБНЫМ МОДУЛЯМ")
print("=" * 75)

for source, counts in stats.items():
    total = sum(counts.values())
    processed = total - counts.get("not_processed", 0)

    print(f"\n{source}")
    print(f"  Всего изображений: {total}")
    print(f"  Обработано: {processed}")
    print(f"  Без обработки: {counts.get('not_processed', 0)}")

    for status, count in counts.items():
        print(f"  {status}: {count}")

print("\n" + "=" * 75)
