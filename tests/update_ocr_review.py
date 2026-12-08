import json
import sys
from collections import Counter
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_ROOT / "knowledge_base" / "processed"

CATALOG_PATH = PROCESSED_DIR / "image_catalog.jsonl"
OCR_PATH = PROCESSED_DIR / "ocr_results.jsonl"
OUTPUT_PATH = PROCESSED_DIR / "ocr_review.jsonl"


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        raise FileNotFoundError(f"Файл не найден: {path}")

    records = []
    with path.open("r", encoding="utf-8-sig") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Ошибка JSON в файле {path.name}, строка {line_number}: {exc}"
                ) from exc
    return records


def write_jsonl(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")


def get_image_key(record: dict) -> tuple[str, str]:
    source = record.get("source", "")
    image_id = record.get("image_id") or record.get("sha256") or ""
    return source, image_id


def main() -> None:
    print("=" * 72)
    print("ОБНОВЛЕНИЕ РЕЕСТРА OCR EDUAI COACH")
    print("=" * 72)

    catalog = read_jsonl(CATALOG_PATH)
    ocr_results = read_jsonl(OCR_PATH)

    print(f"Записей в каталоге изображений: {len(catalog)}")
    print(f"Записей с результатами OCR:     {len(ocr_results)}")

    # Индексируем по паре «исходный документ + image_id».
    # Это сохраняет отдельные контексты, если одинаковое изображение
    # встречается в разных документах курса.
    ocr_index = {}
    duplicate_ocr_keys = []

    for record in ocr_results:
        key = get_image_key(record)
        if not key[0] or not key[1]:
            raise ValueError(
                "В результате OCR отсутствует source или image_id: "
                f"{record.get('original_filename', '<без имени>')}"
            )
        if key in ocr_index:
            duplicate_ocr_keys.append(key)
        ocr_index[key] = record

    if duplicate_ocr_keys:
        raise ValueError(
            "В OCR-файле найдены повторные пары source + image_id. "
            "Объединение остановлено, чтобы не потерять данные. "
            f"Количество повторов: {len(duplicate_ocr_keys)}"
        )

    review_records = []
    matched_keys = set()
    unmatched_catalog = []

    for catalog_record in catalog:
        key = get_image_key(catalog_record)
        ocr_record = ocr_index.get(key)

        review_record = dict(catalog_record)

        if ocr_record is None:
            review_record.update({
                "ocr_status": "not_processed",
                "ocr_text": "",
                "ocr_confidence": None,
                "ocr_method": None,
                "ocr_selected_psm": None,
                "ocr_selection_reason": None,
                "ocr_result_status": "not_processed",
                "ocr_result": None,
            })
            unmatched_catalog.append(key)
        else:
            matched_keys.add(key)

            selected_psm = ocr_record.get("selected_psm")
            selected_result = ocr_record.get(
                f"psm{selected_psm}"
            ) if selected_psm else None

            confidence = None
            if isinstance(selected_result, dict):
                confidence = selected_result.get("confidence")

            review_record.update({
                "ocr_status": ocr_record.get("status", "unknown"),
                "ocr_text": ocr_record.get("text", ""),
                "ocr_confidence": confidence,
                "ocr_method": f"PSM {selected_psm}" if selected_psm else None,
                "ocr_selected_psm": selected_psm,
                "ocr_selection_reason": ocr_record.get("selection_reason"),
                "ocr_result_status": ocr_record.get("status", "unknown"),
                "ocr_result": ocr_record,
            })

        review_records.append(review_record)

    catalog_keys = {get_image_key(record) for record in catalog}
    unmatched_ocr = [
        key for key in ocr_index
        if key not in catalog_keys
    ]

    if unmatched_ocr:
        print("\nВНИМАНИЕ: есть OCR-записи, которых нет в каталоге:")
        for source, image_id in unmatched_ocr[:10]:
            print(f"  {source} | {image_id}")
        print(f"Всего несовпадений: {len(unmatched_ocr)}")

    write_jsonl(OUTPUT_PATH, review_records)

    status_counts = Counter(
        record.get("ocr_status", "unknown")
        for record in review_records
    )
    module_counts = {}
    for record in review_records:
        source = record.get("source", "Неизвестный документ")
        module_counts.setdefault(source, Counter())
        module_counts[source][record.get("ocr_status", "unknown")] += 1

    print("\nРЕЗУЛЬТАТ ОБНОВЛЕНИЯ")
    print("-" * 72)
    print(f"Записей в новом реестре: {len(review_records)}")
    print(f"Совпало с OCR:           {len(matched_keys)}")
    print(f"Без результата OCR:      {len(unmatched_catalog)}")
    print(f"OCR-записей без пары:    {len(unmatched_ocr)}")

    print("\nРаспределение статусов:")
    for status, count in sorted(status_counts.items()):
        print(f"  {status}: {count}")

    print("\nРаспределение по документам:")
    for source, counts in module_counts.items():
        total = sum(counts.values())
        print(f"\n{source}")
        print(f"  Всего: {total}")
        for status, count in sorted(counts.items()):
            print(f"  {status}: {count}")

    print("\nФайл обновлён:")
    print(OUTPUT_PATH)

    # Контрольная проверка записанного файла.
    saved_records = read_jsonl(OUTPUT_PATH)
    if len(saved_records) != len(catalog):
        raise RuntimeError(
            "Контрольная проверка не пройдена: количество записей "
            "в сохранённом реестре не совпадает с каталогом."
        )

    print("\nКонтрольная проверка: успешно.")
    print("Контексты изображений из исходного каталога сохранены.")


if __name__ == "__main__":
    main()
