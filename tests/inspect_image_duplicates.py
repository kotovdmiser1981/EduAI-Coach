
import json
from pathlib import Path
from collections import defaultdict

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPORT_PATH = (
    PROJECT_ROOT
    / "knowledge_base"
    / "processed"
    / "image_references.jsonl"
)


def main():
    grouped = defaultdict(list)

    with REPORT_PATH.open(
        "r",
        encoding="utf-8",
    ) as file:
        for line in file:
            record = json.loads(line)

            key = (
                record["source"],
                record["image_filename"],
            )

            grouped[key].append(record)

    duplicates = {
        key: records
        for key, records in grouped.items()
        if len(records) > 1
    }

    print(f"Всего групп изображений: {len(grouped)}")
    print(f"Повторно используемых изображений: {len(duplicates)}")

    for (source, filename), records in duplicates.items():
        print("\n" + "=" * 70)
        print(f"Документ: {source}")
        print(f"Изображение: {filename}")
        print(f"Количество ссылок: {len(records)}")

        for record in records:
            print(f"\nАбзац: {record['paragraph_index']}")
            print(f"Расположение: {record['location']}")
            print(f"Перед ним: {record['previous_paragraph'][:200]}")
            print(f"После него: {record['next_paragraph'][:200]}")


if __name__ == "__main__":
    main()