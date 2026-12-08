
import json
from pathlib import Path

processed = Path("knowledge_base/processed")

def load_jsonl(path):
    with path.open("r", encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]

catalog = load_jsonl(processed / "image_catalog.jsonl")
ocr_records = load_jsonl(processed / "ocr_results.jsonl")

# Проверяем image2.png из первого модуля
ocr = next(
    item for item in ocr_records
    if item.get("image_filename") == "image2.png"
    and "Модуль 1" in item.get("source", "")
)

image = next(
    item for item in catalog
    if item.get("image_id") == ocr.get("image_id")
)

context = image["contexts"][0]
source_path = processed / (Path(image["source"]).stem + ".jsonl")
blocks = load_jsonl(source_path)

block_index = context["block_index"]

print("=" * 90)
print("ПРОВЕРКА СВЯЗИ ДАННЫХ")
print("=" * 90)

print("\n1. ИДЕНТИФИКАТОРЫ")
print("OCR image_id:     ", ocr["image_id"])
print("Catalog image_id: ", image["image_id"])
print("Совпадают:        ", ocr["image_id"] == image["image_id"])

print("\n2. ИСТОЧНИК")
print("OCR:     ", ocr["source"])
print("Catalog: ", image["source"])

print("\n3. ПОЗИЦИЯ И КОНТЕКСТ")
print("Индекс блока:", block_index)
print("Предыдущий абзац:", context["previous_paragraph"])
print("Абзац изображения:", context["paragraph_text"])
print("Следующий абзац:", context["next_paragraph"])

print("\n4. СООТВЕТСТВИЕ ИСХОДНОМУ ДОКУМЕНТУ")
print("Индекс блока в JSONL:", blocks[block_index]["block_index"])
print("Тип блока:", blocks[block_index]["type"])
print("Текст блока:", blocks[block_index]["text"])

print("\n5. OCR")
print("Статус:", ocr["status"])
print("PSM:", ocr["selected_psm"])
print("Уверенность:", ocr["psm11"]["confidence"])
print("Количество символов:", len(ocr["text"]))
print("Начало текста:", ocr["text"][:250])

print("\nПРОВЕРКА ЗАВЕРШЕНА")
