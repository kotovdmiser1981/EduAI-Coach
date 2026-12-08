
import zipfile
from pathlib import Path
from collections import Counter

from PIL import Image
from io import BytesIO


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "knowledge_base" / "raw"


def inspect_docx_images(docx_path):
    print(f"\n{'=' * 75}")
    print(f"ДОКУМЕНТ: {docx_path.name}")
    print("=" * 75)

    formats = Counter()
    dimensions = Counter()

    total_size = 0
    total_images = 0
    small_images = 0
    large_images = 0
    unreadable = 0

    with zipfile.ZipFile(docx_path, "r") as archive:
        media_files = [
            name for name in archive.namelist()
            if name.startswith("word/media/")
            and not name.endswith("/")
        ]

        for media_name in media_files:
            data = archive.read(media_name)
            total_size += len(data)
            total_images += 1

            try:
                with Image.open(BytesIO(data)) as img:
                    image_format = img.format or "UNKNOWN"
                    width, height = img.size

                    formats[image_format] += 1

                    dimensions[(width, height)] += 1

                    if width < 400 or height < 300:
                        small_images += 1

                    if width >= 1000 or height >= 1000:
                        large_images += 1

            except Exception:
                unreadable += 1

    print(f"Количество изображений: {total_images}")
    print(f"Общий размер: {total_size / 1024 / 1024:.2f} МБ")
    print(f"Форматы: {dict(formats)}")
    print(f"Небольшие изображения: {small_images}")
    print(f"Крупные изображения: {large_images}")
    print(f"Не удалось прочитать: {unreadable}")

    print("\nТОП-10 наиболее частых размеров:")
    for (width, height), count in dimensions.most_common(10):
        print(f"{width} x {height}: {count} шт.")

    return {
        "document": docx_path.name,
        "images": total_images,
        "size_mb": round(total_size / 1024 / 1024, 2),
        "formats": dict(formats),
        "small": small_images,
        "large": large_images,
        "unreadable": unreadable,
    }


def main():
    docx_files = sorted(RAW_DIR.glob("*.docx"))

    if not docx_files:
        print("DOCX-файлы не найдены.")
        return

    results = []

    for docx_path in docx_files:
        results.append(inspect_docx_images(docx_path))

    print(f"\n{'=' * 75}")
    print("ОБЩИЙ ИТОГ")
    print("=" * 75)

    print(
        "Всего изображений:",
        sum(item["images"] for item in results)
    )

    print(
        "Общий размер:",
        round(sum(item["size_mb"] for item in results), 2),
        "МБ"
    )


if __name__ == "__main__":
    main()