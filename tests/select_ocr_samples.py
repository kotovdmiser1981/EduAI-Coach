
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

CATALOG_PATH = (
    PROJECT_ROOT
    / "knowledge_base"
    / "processed"
    / "image_catalog.jsonl"
)

OUTPUT_PATH = (
    PROJECT_ROOT
    / "knowledge_base"
    / "processed"
    / "ocr_samples.jsonl"
)

SAMPLES_PER_MODULE = 10
MIN_WIDTH = 100
MIN_HEIGHT = 100


def load_jsonl(path):
    records = []

    with path.open("r", encoding="utf-8") as file:
        for line in file:
            if line.strip():
                records.append(json.loads(line))

    return records


catalog = load_jsonl(CATALOG_PATH)

modules = {}

for item in catalog:
    source = item.get("source", "Неизвестный документ")

    width = item.get("width", 0)
    height = item.get("height", 0)

    if width < MIN_WIDTH or height < MIN_HEIGHT:
        continue

    modules.setdefault(source, []).append(item)


selected = []

for source, images in modules.items():
    images.sort(
        key=lambda item: (
            item.get("width", 0) * item.get("height", 0)
        )
    )

    count = min(SAMPLES_PER_MODULE, len(images))

    if count == 1:
        indexes = [0]
    else:
        indexes = [
            round(i * (len(images) - 1) / (count - 1))
            for i in range(count)
        ]

    samples = [images[index] for index in indexes]

    selected.extend(samples)

    print(f"\n{source}")
    print(f"  Доступно изображений: {len(images)}")
    print(f"  Выбрано для теста: {len(samples)}")

with OUTPUT_PATH.open("w", encoding="utf-8") as file:
    for item in selected:
        file.write(
            json.dumps(item, ensure_ascii=False) + "\n"
        )

print("\n" + "=" * 70)
print(f"Всего выбрано изображений: {len(selected)}")
print(f"Файл выборки: {OUTPUT_PATH}")
print("=" * 70)
