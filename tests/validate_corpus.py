
import json
from pathlib import Path
from collections import Counter

path = Path("knowledge_base/processed/course_corpus.jsonl")

with path.open("r", encoding="utf-8") as file:
    records = [
        json.loads(line)
        for line in file
        if line.strip()
    ]

print("=" * 70)
print("ПРОВЕРКА КАЧЕСТВА КОРПУСА EDUAI COACH")
print("=" * 70)

# 1. Количество записей
print("\n1. ОБЩАЯ СТАТИСТИКА")
print("Всего записей:", len(records))

# 2. Распределение по модулям
print("\n2. РАСПРЕДЕЛЕНИЕ ПО МОДУЛЯМ")
modules = Counter(item["module"] for item in records)

for module, count in sorted(modules.items()):
    print(f"Модуль {module}: {count} записей")

# 3. Типы записей
print("\n3. ТИПЫ ЗАПИСЕЙ")
types = Counter(item["record_type"] for item in records)

for record_type, count in types.items():
    print(f"{record_type}: {count}")

# 4. Пустые тексты
empty_text = [
    item for item in records
    if not item.get("text", "").strip()
]
print("\n4. ПУСТЫЕ ТЕКСТЫ:", len(empty_text))

# 5. Повторяющиеся ID
ids = [item["record_id"] for item in records]
duplicates = [
    record_id
    for record_id, count in Counter(ids).items()
    if count > 1
]
print("5. ПОВТОРЯЮЩИЕСЯ ID:", len(duplicates))

if duplicates:
    print("Примеры:", duplicates[:10])

# 6. Проверка таблиц
tables = [
    item for item in records
    if item["record_type"] == "table"
]

invalid_tables = [
    item for item in tables
    if not item.get("rows")
    or not all(isinstance(row, list) for row in item["rows"])
]

print("\n6. ТАБЛИЦЫ")
print("Всего таблиц:", len(tables))
print("Некорректных таблиц:", len(invalid_tables))

# 7. Последовательность блоков
print("\n7. ПОСЛЕДОВАТЕЛЬНОСТЬ БЛОКОВ")

for module in sorted(modules):
    module_records = [
        item for item in records
        if item["module"] == module
    ]

    indexes = [
        item["block_index"]
        for item in module_records
    ]

    ordered = indexes == sorted(indexes)

    print(
        f"Модуль {module}: "
        f"{'OK' if ordered else 'ОШИБКА'}"
    )

# 8. Итог
print("\n" + "=" * 70)

passed = (
    not empty_text
    and not duplicates
    and not invalid_tables
    and len(tables) == 8
)

print(
    "РЕЗУЛЬТАТ:",
    "ПРОВЕРКА ПРОЙДЕНА" if passed else "ЕСТЬ ЗАМЕЧАНИЯ"
)
print("=" * 70)
