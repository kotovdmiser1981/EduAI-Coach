import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]

CATALOG_PATH = (
    PROJECT_ROOT
    / "knowledge_base"
    / "processed"
    / "image_catalog.jsonl"
)

OCR_PATH = (
    PROJECT_ROOT
    / "knowledge_base"
    / "processed"
    / "ocr_results.jsonl"
)

OUTPUT_PATH = (
    PROJECT_ROOT
    / "knowledge_base"
    / "processed"
    / "ocr_review.jsonl"
)


def load_jsonl(path: Path) -> list[dict]:
    """Загружает JSONL-файл в список словарей."""
    if not path.exists():
        raise FileNotFoundError(f"Файл не найден: {path}")

    records = []

    with path.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            line = line.strip()

            if not line:
                continue

            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"Ошибка JSON в файле {path.name}, "
                    f"строка {line_number}: {error}"
                ) from error

    return records


def save_jsonl(records: list[dict], path: Path) -> None:
    """Сохраняет список словарей в JSONL."""
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as file:
        for record in records:
            file.write(
                json.dumps(record, ensure_ascii=False) + "\n"
            )


def main() -> None:
    print("=" * 70)
    print("ПОДГОТОВКА РЕЕСТРА ДЛЯ ПРОВЕРКИ OCR")
    print("=" * 70)

    catalog = load_jsonl(CATALOG_PATH)
    ocr_records = load_jsonl(OCR_PATH)

    # Индексируем результаты OCR по image_id.
    # Если для одного изображения встретилось несколько записей,
    # используем последнюю.
    ocr_by_id = {
        item["image_id"]: item
        for item in ocr_records
        if item.get("image_id")
    }

    review_records = []

    for image in catalog:
        image_id = image.get("image_id")

        if not image_id:
            continue

        ocr = ocr_by_id.get(image_id)

        # В каталоге contexts — список всех мест, где изображение
        # встречается в исходном документе. Сохраняем его целиком.
        contexts = image.get("contexts", [])

        if not isinstance(contexts, list):
            contexts = []

        ocr_text = ocr.get("text", "") if ocr else ""
        ocr_status = (
            ocr.get("status", "not_processed")
            if ocr
            else "not_processed"
        )

        item = {
            "image_id": image_id,
            "image_filename": image.get("image_filename"),
            "stored_filename": image.get("stored_filename"),
            "image_path": image.get("image_path"),
            "source": image.get("source"),
            "width": image.get("width"),
            "height": image.get("height"),
            "reference_count": image.get("reference_count", len(contexts) or 1),
            "contexts": contexts,
            "ocr_status": ocr_status,
            "ocr_method": ocr.get("method") if ocr else None,
            "ocr_confidence": ocr.get("confidence") if ocr else None,
            "ocr_text": ocr_text,
            "review_status": "pending",
            "review_comment": ""
        }

        review_records.append(item)

    save_jsonl(review_records, OUTPUT_PATH)

    processed_count = sum(
        1 for item in review_records
        if item["ocr_status"] != "not_processed"
    )

    status_counts = {}
    for item in review_records:
        status = item["ocr_status"]
        status_counts[status] = status_counts.get(status, 0) + 1

    source_counts = {}
    for item in review_records:
        source = item.get("source") or "Источник не указан"
        source_counts[source] = source_counts.get(source, 0) + 1

    print(f"\nВсего изображений в каталоге: {len(catalog)}")
    print(f"Записей в реестре проверки: {len(review_records)}")
    print(f"Изображений с результатами OCR: {processed_count}")
    print(f"Изображений без OCR: {len(review_records) - processed_count}")

    print("\nРаспределение по исходным документам:")
    for source, count in source_counts.items():
        print(f"  {source}: {count}")

    print("\nРаспределение по статусам OCR:")
    for status, count in sorted(status_counts.items()):
        print(f"  {status}: {count}")

    print(f"\nФайл проверки создан:\n{OUTPUT_PATH}")

    if review_records:
        print("\nПроверка первой записи:")
        first = review_records[0]
        print(f"  Файл изображения: {first.get('image_filename')}")
        print(f"  Источник: {first.get('source')}")
        print(f"  Количество контекстов: {len(first.get('contexts', []))}")
        print(f"  Статус OCR: {first.get('ocr_status')}")


if __name__ == "__main__":
    main()
