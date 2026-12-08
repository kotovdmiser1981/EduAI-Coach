
import json
import hashlib

from pathlib import Path
from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]

CATALOG_PATH = (
    PROJECT_ROOT
    / "knowledge_base"
    / "processed"
    / "image_catalog.jsonl"
)


def calculate_sha256(path):
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def main():
    records = []

    with CATALOG_PATH.open("r", encoding="utf-8") as file:
        for line in file:
            records.append(json.loads(line))

    checked = 0
    missing = 0
    corrupted = 0
    hash_errors = 0
    total_references = 0

    for record in records:
        image_path = PROJECT_ROOT / record["image_path"]

        total_references += record["reference_count"]

        if not image_path.exists():
            missing += 1
            print(f"ОТСУТСТВУЕТ: {image_path}")
            continue

        try:
            with Image.open(image_path) as image:
                image.verify()

            actual_hash = calculate_sha256(image_path)

            if actual_hash != record["sha256"]:
                hash_errors += 1
                print(f"ОШИБКА SHA256: {image_path.name}")

            checked += 1

        except Exception as error:
            corrupted += 1
            print(f"ПОВРЕЖДЕНО: {image_path.name}: {error}")

    print("\n" + "=" * 65)
    print("ПРОВЕРКА КАТАЛОГА ИЗОБРАЖЕНИЙ")
    print("=" * 65)

    print(f"Записей в каталоге: {len(records)}")
    print(f"Проверено файлов: {checked}")
    print(f"Отсутствует: {missing}")
    print(f"Повреждено: {corrupted}")
    print(f"Ошибок SHA-256: {hash_errors}")
    print(f"Всего ссылок: {total_references}")

    if not any([missing, corrupted, hash_errors]):
        print("\nРЕЗУЛЬТАТ: ВСЕ ИЗОБРАЖЕНИЯ ПРОВЕРЕНЫ УСПЕШНО.")
    else:
        print("\nРЕЗУЛЬТАТ: ОБНАРУЖЕНЫ ПРОБЛЕМЫ.")


if __name__ == "__main__":
    main()