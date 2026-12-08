
import json
import hashlib
import zipfile

from pathlib import Path
from collections import defaultdict


PROJECT_ROOT = Path(__file__).resolve().parents[1]

RAW_DIR = PROJECT_ROOT / "knowledge_base" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "knowledge_base" / "processed"

REFERENCES_PATH = PROCESSED_DIR / "image_references.jsonl"
IMAGES_DIR = PROCESSED_DIR / "images"
CATALOG_PATH = PROCESSED_DIR / "image_catalog.jsonl"


def load_references():
    grouped = defaultdict(list)

    with REFERENCES_PATH.open("r", encoding="utf-8") as file:
        for line in file:
            record = json.loads(line)

            key = (
                record["source"],
                record["image_filename"],
            )

            grouped[key].append(record)

    return grouped


def extract_images(grouped):
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)

    source_archives = {}

    catalog = []

    for (source, filename), references in grouped.items():
        if not filename:
            continue

        if source not in source_archives:
            source_path = RAW_DIR / source
            source_archives[source] = zipfile.ZipFile(
                source_path,
                "r",
            )

        archive = source_archives[source]

        # В DOCX изображения хранятся в word/media/.
        media_path = f"word/media/{filename}"

        if media_path not in archive.namelist():
            print(f"Не найдено изображение: {source} / {filename}")
            continue

        image_data = archive.read(media_path)

        sha256 = hashlib.sha256(image_data).hexdigest()

        extension = Path(filename).suffix.lower()

        output_name = f"{sha256}{extension}"
        output_path = IMAGES_DIR / output_name

        if not output_path.exists():
            output_path.write_bytes(image_data)

        first_reference = references[0]

        catalog_record = {
            "image_id": sha256,
            "image_filename": filename,
            "stored_filename": output_name,
            "image_path": str(output_path.relative_to(PROJECT_ROOT)),
            "source": source,
            "width": first_reference["image_width"],
            "height": first_reference["image_height"],
            "sha256": sha256,
            "reference_count": len(references),
            "contexts": [
                {
                    "paragraph_index": item["paragraph_index"],
                    "block_index": item["block_index"],
                    "location": item["location"],
                    "paragraph_text": item["paragraph_text"],
                    "previous_paragraph": item["previous_paragraph"],
                    "next_paragraph": item["next_paragraph"],
                }
                for item in references
            ],
            "ocr_status": "pending",
        }

        catalog.append(catalog_record)

    for archive in source_archives.values():
        archive.close()

    return catalog


def main():
    if not REFERENCES_PATH.exists():
        print(f"Файл не найден: {REFERENCES_PATH}")
        return

    grouped = load_references()

    catalog = extract_images(grouped)

    with CATALOG_PATH.open("w", encoding="utf-8") as file:
        for record in catalog:
            file.write(
                json.dumps(record, ensure_ascii=False) + "\n"
            )

    total_references = sum(
        item["reference_count"] for item in catalog
    )

    print("\n" + "=" * 70)
    print("КАТАЛОГ ИЗОБРАЖЕНИЙ СОЗДАН")
    print("=" * 70)

    print(f"Уникальных изображений: {len(catalog)}")
    print(f"Всего ссылок: {total_references}")
    print(f"Изображений с повторными ссылками: "
          f"{sum(item['reference_count'] > 1 for item in catalog)}")

    print(f"Папка изображений: {IMAGES_DIR}")
    print(f"Каталог: {CATALOG_PATH}")


if __name__ == "__main__":
    main()