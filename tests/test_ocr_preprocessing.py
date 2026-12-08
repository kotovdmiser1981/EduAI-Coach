
import json
import sys
from pathlib import Path

from PIL import Image, ImageOps, ImageEnhance
import pytesseract

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.config import TESSERACT_CMD

pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD

CATALOG_PATH = (
    PROJECT_ROOT
    / "knowledge_base"
    / "processed"
    / "image_catalog.jsonl"
)

TEST_FILES = [
    "image28.png",
    "image88.png",
    "image551.png",
    "image158.png",
]

OUTPUT_PATH = (
    PROJECT_ROOT
    / "knowledge_base"
    / "processed"
    / "ocr_preprocessing_results.jsonl"
)


def load_records():
    with CATALOG_PATH.open("r", encoding="utf-8") as file:
        return [json.loads(line) for line in file]


def prepare_image(image, preprocess):
    image = ImageOps.exif_transpose(image).convert("RGB")

    if preprocess == "original":
        return image

    if preprocess == "enhanced":
        image = image.resize(
            (image.width * 2, image.height * 2),
            Image.Resampling.LANCZOS
        )
        image = ImageOps.grayscale(image)
        image = ImageOps.autocontrast(image)
        image = ImageEnhance.Contrast(image).enhance(1.3)

    return image


def main():
    records = load_records()
    results = []

    for filename in TEST_FILES:
        matches = [
            record for record in records
            if record["image_filename"] == filename
        ]

        if not matches:
            print(f"Файл не найден: {filename}")
            continue

        # Если имя повторяется в разных документах,
        # обрабатываем каждую запись отдельно.
        for record in matches:
            image_path = PROJECT_ROOT / record["image_path"]

            print("\n" + "=" * 65)
            print(f"ИЗОБРАЖЕНИЕ: {filename}")
            print(f"Модуль: {record['source']}")

            with Image.open(image_path) as source_image:
                for preprocess in ["original", "enhanced"]:
                    image = prepare_image(source_image, preprocess)

                    for psm in [6, 11]:
                        config = f"--oem 3 --psm {psm}"

                        text = pytesseract.image_to_string(
                            image,
                            lang="rus+eng",
                            config=config
                        ).strip()

                        data = pytesseract.image_to_data(
                            image,
                            lang="rus+eng",
                            config=config,
                            output_type=pytesseract.Output.DICT
                        )

                        confidences = [
                            float(value)
                            for value in data["conf"]
                            if str(value).replace(".", "", 1).isdigit()
                            and float(value) >= 0
                        ]

                        confidence = (
                            round(sum(confidences) / len(confidences), 2)
                            if confidences else None
                        )

                        result = {
                            "image_id": record["image_id"],
                            "image_filename": filename,
                            "source": record["source"],
                            "preprocessing": preprocess,
                            "psm": psm,
                            "recognized_characters": len(text),
                            "average_confidence": confidence,
                            "recognized_text": text,
                        }

                        results.append(result)

                        print(
                            f"\nРежим: {preprocess}, PSM {psm}"
                        )
                        print(f"Символов: {len(text)}")
                        print(f"Уверенность: {confidence}")
                        print(text[:350] or "[Текст не обнаружен]")

    with OUTPUT_PATH.open("w", encoding="utf-8") as file:
        for result in results:
            file.write(
                json.dumps(result, ensure_ascii=False) + "\n"
            )

    print("\n" + "=" * 65)
    print(f"Всего экспериментов: {len(results)}")
    print(f"Результаты сохранены: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
