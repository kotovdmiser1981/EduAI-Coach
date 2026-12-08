
import json
from pathlib import Path
from pprint import pprint

processed = Path("knowledge_base/processed")

# Находим файл второго модуля
candidates = list(processed.glob("Модуль 2*.jsonl"))

# Исключаем служебные файлы
candidates = [
    path for path in candidates
    if path.name not in {
        "image_catalog.jsonl",
        "image_references.jsonl",
    }
]

if len(candidates) != 1:
    raise RuntimeError(
        f"Ожидался один файл модуля 2, найдено: {len(candidates)}"
    )

path = candidates[0]

with path.open("r", encoding="utf-8") as file:
    blocks = [json.loads(line) for line in file if line.strip()]

table = next(
    item for item in blocks
    if item.get("type") == "table"
    and item.get("block_index") == 1236
)

print("=" * 90)
print("ФАЙЛ:", path.name)
print("ПОЛНАЯ СТРУКТУРА ЗАПИСИ ТАБЛИЦЫ")
print("=" * 90)

pprint(table, width=110)

print("\nСЛЕДУЮЩИЕ ДВА БЛОКА:")
for block in blocks[1237:1239]:
    pprint(block, width=110)
