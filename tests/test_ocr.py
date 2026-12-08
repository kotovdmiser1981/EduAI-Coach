
import json
import sys
from pathlib import Path

from PIL import Image, ImageOps
import pytesseract
from pytesseract import Output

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

OUTPUT_PATH = (
    PROJECT_ROOT
    / "knowledge_base"
    / "processed"
    / "ocr_test_results.jsonl"
)

OCR_LANGUAGE = "rus+eng"
OCR_CONFIG = "--oem 3 --psm 6"


def load_catalog():
    records = []

    with CATALOG_PATH.open("r", encoding="utf-8") as file:
        for line in file:
            records.append(json.loads(line))

    return records


def select_samples(records):
    modules = {}

    for record in records:
        modules.setdefault(record["source"], []).append(record)

    selected = []

    for source, images in sorted(modules.items()):
        # Сортируем изображения по площади.
        images.sort(key=lambda item: item["width"] * item["height"])

        # Берём маленькое, среднее и большое изображение.
        indexes = sorted(set([
            0,
            len(images) // 2,
            len(images) - 1
        ]))

        for index in indexes:
            selected.append(images[index])

    return selected


def recognize_image(record):
    image_path = PROJECT_ROOT / record["image_path"]

    with Image.open(image_path) as image:
        image = ImageOps.exif_transpose(image)
        image = image.convert("RGB")

        text = pytesseract.image_to_string(
            image,
            lang=OCR_LANGUAGE,
            config=OCR_CONFIG
        )

        data = pytesseract.image_to_data(
            image,
            lang=OCR_LANGUAGE,
            config=OCR_CONFIG,
            output_type=Output.DICT
        )

    confidences = []

    for confidence in data["conf"]:
        try:
            value = float(confidence)
            if value >= 0:
                confidences.append(value)
        except (ValueError, TypeError):
            continue

    average_confidence = (
        round(sum(confidences) / len(confidences), 2)
        if confidences else None
    )

    result = {
        "image_id": record["image_id"],
        "image_filename": record["image_filename"],
        "image_path": record["image_path"],
        "source": record["source"],
        "width": record["width"],
        "height": record["height"],
        "contexts": record["contexts"],
        "ocr_language": OCR_LANGUAGE,
        "ocr_config": OCR_CONFIG,
        "recognized_text": text.strip(),
        "recognized_characters": len(text.strip()),
        "average_confidence": average_confidence,
        "ocr_status": "success" if text.strip() else "empty"
    }

    return result


def main():
    records = load_catalog()
    samples = select_samples(records)

    print("=" * 70)
    print("ТЕСТОВОЕ РАСПОЗНАВАНИЕ ИЗОБРАЖЕНИЙ EDUAI COACH")
    print("=" * 70)

    print(f"Всего изображений в каталоге: {len(records)}")
    print(f"Выбрано для теста: {len(samples)}")
    print(f"Языки OCR: {OCR_LANGUAGE}")
    print(f"Параметры: {OCR_CONFIG}")

    results = []

    for number, record in enumerate(samples, start=1):
        print("\n" + "-" * 70)
        print(f"ИЗОБРАЖЕНИЕ {number}/{len(samples)}")
        print(f"Файл: {record['image_filename']}")
        print(f"Модуль: {record['source']}")
        print(
            f"Размер: {record['width']} x {record['height']}"
        )

        result = recognize_image(record)
        results.append(result)

        print(f"Распознано символов: {result['recognized_characters']}")
        print(f"Средняя уверенность: {result['average_confidence']}")
        print(f"Статус: {result['ocr_status']}")

        print("\nФрагмент распознанного текста:")
        print(result["recognized_text"][:700] or "[Текст не обнаружен]")

    with OUTPUT_PATH.open("w", encoding="utf-8") as file:
        for result in results:
            file.write(
                json.dumps(result, ensure_ascii=False) + "\n"
            )

    successful = sum(
        1 for result in results
        if result["ocr_status"] == "success"
    )

    print("\n" + "=" * 70)
    print("ИТОГИ ТЕСТИРОВАНИЯ")
    print("=" * 70)
    print(f"Обработано изображений: {len(results)}")
    print(f"С распознанным текстом: {successful}")
    print(f"Без распознанного текста: {len(results) - successful}")
    print(f"Отчёт сохранён: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()