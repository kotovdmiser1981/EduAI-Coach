
import json
from pathlib import Path
from pprint import pprint

processed = Path("knowledge_base/processed")

catalog_path = processed / "image_catalog.jsonl"

with catalog_path.open("r", encoding="utf-8") as file:
    catalog = [json.loads(line) for line in file if line.strip()]

# Проверяем image2 — пример с токенизатором.
record = catalog[1]
context = record["contexts"][0]

source = record["source"]
block_index = context["block_index"]

jsonl_path = processed / (
    Path(source).stem + ".jsonl"
)

with jsonl_path.open("r", encoding="utf-8") as file:
    blocks = [json.loads(line) for line in file if line.strip()]

print("=" * 90)
print("ПРОВЕРКА ИСХОДНЫХ БЛОКОВ ДОКУМЕНТА")
print("=" * 90)

print(f"Изображение: {record['image_filename']}")
print(f"Источник: {source}")
print(f"Индекс блока: {block_index}")
print(f"Всего блоков: {len(blocks)}")

print("\nСТРУКТУРА БЛОКОВ В ОКРЕСТНОСТИ ИЗОБРАЖЕНИЯ")

for index in range(
    max(0, block_index - 2),
    min(len(blocks), block_index + 3)
):
    print(f"\n--- БЛОК {index} ---")
    pprint(blocks[index], width=110)
