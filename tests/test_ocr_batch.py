
import json
import sys
from pathlib import Path

from PIL import Image
import pytesseract
from pytesseract import Output


# ---------------------------------------------------------
# Пути и настройки
# ---------------------------------------------------------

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

IMAGES_DIR = (
    PROJECT_ROOT
    / "knowledge_base"
    / "processed"
    / "images"
)

OUTPUT_PATH = (
    PROJECT_ROOT
    / "knowledge_base"
    / "processed"
    / "ocr_batch_results.jsonl"
)

LANGUAGES = "rus+eng"
PSM_MODES = [6, 11]
SAMPLES_PER_MODULE = 10

# Не тратим OCR на маленькие иконки.
MIN_WIDTH = 100
MIN_HEIGHT = 100


# ---------------------------------------------------------
# Загрузка каталога
# ---------------------------------------------------------

def load_catalog():
    records = []

    with open(CATALOG_PATH, "r", encoding="utf-8") as file:
        for line in file:
            if line.strip():
                records.append(json.loads(line))

    return records


# ---------------------------------------------------------
# Определение модуля
# ---------------------------------------------------------

def get_module_name(record):
    source = str(record.get("source", "")).lower()

    if "модуль 1" in source:
        return "Модуль 1"

    if "модуль 2" in source:
        return "Модуль 2"

    if "модуль 3" in source:
        return "Модуль 3"

    return None


# ---------------------------------------------------------
# Получение пути к изображению
# ---------------------------------------------------------

def get_image_path(record):
    stored_path = record.get("stored_path")

    if stored_path:
        path = Path(stored_path)

        if path.exists():
            return path

    stored_filename = (
        record.get("stored_filename")
        or record.get("filename")
    )

    if stored_filename:
        path = IMAGES_DIR / stored_filename

        if path.exists():
            return path

    return None


# ---------------------------------------------------------
# Выбор равномерной выборки по размеру изображений
# ---------------------------------------------------------

def select_samples(records, module_name):
    candidates = []

    for record in records:
        if get_module_name(record) != module_name:
            continue

        width = int(record.get("width", 0))
        height = int(record.get("height", 0))

        if width < MIN_WIDTH or height < MIN_HEIGHT:
            continue

        image_path = get_image_path(record)

        if image_path is None:
            continue

        record["_image_path"] = str(image_path)
        record["_area"] = width * height

        candidates.append(record)

    # Сортируем по площади изображения.
    candidates.sort(key=lambda item: item["_area"])

    if len(candidates) <= SAMPLES_PER_MODULE:
        return candidates

    # Выбираем 10 изображений равномерно по диапазону размеров.
    indexes = [
        round(
            i * (len(candidates) - 1)
            / (SAMPLES_PER_MODULE - 1)
        )
        for i in range(SAMPLES_PER_MODULE)
    ]

    return [candidates[index] for index in indexes]


# ---------------------------------------------------------
# Распознавание одного изображения
# ---------------------------------------------------------

def run_ocr(image_path, psm):
    config = f"--oem 3 --psm {psm}"

    with Image.open(image_path) as image:
        image = image.convert("RGB")

        data = pytesseract.image_to_data(
            image,
            lang=LANGUAGES,
            config=config,
            output_type=Output.DICT
        )

    words = []
    confidences = []

    for text, confidence in zip(
        data["text"],
        data["conf"]
    ):
        text = text.strip()

        if text:
            words.append(text)

        try:
            confidence = float(confidence)

            if confidence >= 0:
                confidences.append(confidence)

        except (ValueError, TypeError):
            pass

    recognized_text = " ".join(words)

    average_confidence = (
        round(sum(confidences) / len(confidences), 2)
        if confidences
        else 0
    )

    return {
        "text": recognized_text,
        "chars": len(recognized_text),
        "confidence": average_confidence,
        "recognized_words": len(words)
    }


# ---------------------------------------------------------
# Основной процесс
# ---------------------------------------------------------

def main():
    print("=" * 75)
    print("МАССОВЫЙ ТЕСТ OCR — EDUAI COACH")
    print("=" * 75)

    if not CATALOG_PATH.exists():
        print(f"ОШИБКА: каталог не найден: {CATALOG_PATH}")
        return

    records = load_catalog()

    print(f"Записей в каталоге: {len(records)}")
    print(f"Языки OCR: {LANGUAGES}")
    print(f"Режимы PSM: {PSM_MODES}")
    print()

    modules = [
        "Модуль 1",
        "Модуль 2",
        "Модуль 3"
    ]

    results = []
    total_samples = 0

    for module_name in modules:
        samples = select_samples(records, module_name)

        print("-" * 75)
        print(f"{module_name}: выбрано изображений — {len(samples)}")
        print("-" * 75)

        for index, record in enumerate(samples, start=1):
            image_path = Path(record["_image_path"])

            filename = (
                record.get("original_filename")
                or record.get("filename")
                or image_path.name
            )

            width = record.get("width")
            height = record.get("height")

            print(
                f"\n[{module_name}] "
                f"{index}/{len(samples)}: "
                f"{filename} ({width}x{height})"
            )

            result = {
                "module": module_name,
                "image_id": record.get("image_id"),
                "filename": filename,
                "width": width,
                "height": height,
                "image_path": str(image_path)
            }

            for psm in PSM_MODES:
                try:
                    ocr_result = run_ocr(image_path, psm)

                    result[f"psm{psm}"] = ocr_result

                    print(
                        f"  PSM {psm}: "
                        f"{ocr_result['chars']} символов, "
                        f"уверенность {ocr_result['confidence']}, "
                        f"слов {ocr_result['recognized_words']}"
                    )

                except Exception as error:
                    result[f"psm{psm}"] = {
                        "error": str(error),
                        "chars": 0,
                        "confidence": 0,
                        "text": ""
                    }

                    print(f"  PSM {psm}: ОШИБКА — {error}")

            results.append(result)
            total_samples += 1

    # -----------------------------------------------------
    # Сохранение результатов
    # -----------------------------------------------------

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(
        OUTPUT_PATH,
        "w",
        encoding="utf-8"
    ) as file:
        for result in results:
            file.write(
                json.dumps(
                    result,
                    ensure_ascii=False
                ) + "\n"
            )

    # -----------------------------------------------------
    # Итоговая статистика
    # -----------------------------------------------------

    print("\n" + "=" * 75)
    print("ИТОГОВАЯ СТАТИСТИКА")
    print("=" * 75)

    for psm in PSM_MODES:
        key = f"psm{psm}"

        valid = [
            item[key]["confidence"]
            for item in results
            if key in item
            and "error" not in item[key]
            and item[key]["confidence"] > 0
        ]

        if valid:
            average = sum(valid) / len(valid)

            print(
                f"PSM {psm}: "
                f"средняя уверенность {average:.2f}; "
                f"успешных распознаваний {len(valid)}/{total_samples}"
            )

    print(f"\nВсего обработано изображений: {total_samples}")
    print(f"Результаты сохранены: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
