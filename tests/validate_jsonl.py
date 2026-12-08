
import json
from pathlib import Path
from collections import Counter

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_ROOT / "knowledge_base" / "processed"


def validate_file(path):
    records = []

    with path.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as error:
                print(f"ОШИБКА JSON, строка {line_number}: {error}")
                return

    types = Counter(record.get("type") for record in records)

    empty_text = sum(
        not record.get("text", "").strip()
        for record in records
    )

    indexes = [
        record["block_index"]
        for record in records
    ]

    order_ok = indexes == sorted(indexes)

    print(f"\nФайл: {path.name}")
    print(f"Всего записей: {len(records)}")
    print(f"Абзацев: {types['paragraph']}")
    print(f"Таблиц: {types['table']}")
    print(f"Пустых текстовых записей: {empty_text}")
    print(f"Порядок блоков сохранён: {'Да' if order_ok else 'Нет'}")

    print("\nПервые 3 записи:")
    for record in records[:3]:
        print(
            f"[{record['type']}] "
            f"{record.get('text', '')[:180]}"
        )

    print("\nПоследняя запись:")
    if records:
        last = records[-1]
        print(f"[{last['type']}] {last.get('text', '')[:180]}")

    if types["table"]:
        print("\nПроверка содержимого таблиц:")
        for record in records:
            if record["type"] == "table":
                print(
                    f"Строк: {record['metadata']['row_count']}, "
                    f"столбцов: {record['metadata']['column_count']}"
                )
                print(record["text"][:300])


def main():
    files = sorted(PROCESSED_DIR.glob("*.jsonl"))

    if not files:
        print("JSONL-файлы не найдены.")
        return

    for path in files:
        validate_file(path)


if __name__ == "__main__":
    main()