import json
from pathlib import Path
from typing import Any

import pytesseract
from PIL import Image
from pytesseract import Output

from app.config import TESSERACT_CMD


# ---------------------------------------------------------
# Настройки
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]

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
    / "ocr_results.jsonl"
)

LANGUAGES = "rus+eng"

PRIMARY_PSM = 11
FALLBACK_PSM = 6

MIN_WIDTH = 100
MIN_HEIGHT = 100
MIN_CONFIDENCE = 65.0

# Минимальные критерии содержательности OCR-текста.
MIN_TEXT_CHARS = 20
MIN_TEXT_WORDS = 4

pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD


# ---------------------------------------------------------
# Работа с каталогом
# ---------------------------------------------------------

def load_catalog() -> list[dict[str, Any]]:
    """Загружает каталог изображений JSONL."""

    if not CATALOG_PATH.exists():
        raise FileNotFoundError(
            f"Каталог изображений не найден: {CATALOG_PATH}"
        )

    records = []

    with open(CATALOG_PATH, "r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue

            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"Ошибка JSON в строке {line_number}: {error}"
                ) from error

    return records


def resolve_image_path(record: dict[str, Any]) -> Path | None:
    """Определяет расположение изображения по записи каталога."""

    candidates = []

    # В каталоге EduAI Coach фактическое поле — image_path.
    for key in (
        "image_path",
        "stored_path",
        "path",
        "stored_filename",
        "filename"
    ):
        value = record.get(key)

        if not value:
            continue

        path = Path(value)

        if not path.is_absolute():
            candidates.append(PROJECT_ROOT / path)

        candidates.append(path)

        if key in ("stored_filename", "filename"):
            candidates.append(IMAGES_DIR / path.name)

    for path in candidates:
        if path.is_file():
            return path.resolve()

    return None


def get_image_id(record: dict[str, Any]) -> str | None:
    """Получает идентификатор изображения."""

    for key in ("image_id", "sha256", "id"):
        value = record.get(key)

        if value:
            return str(value)

    return None


def get_image_dimensions(
    record: dict[str, Any],
    image_path: Path
) -> tuple[int, int]:
    """Берёт размеры из каталога или проверяет само изображение."""

    width = record.get("width")
    height = record.get("height")

    if width and height:
        return int(width), int(height)

    with Image.open(image_path) as image:
        return image.size


def get_original_filename(record: dict[str, Any]) -> str | None:
    """Получает исходное имя изображения из каталога."""

    return (
        record.get("image_filename")
        or record.get("original_filename")
        or record.get("filename")
    )


# ---------------------------------------------------------
# OCR одного изображения
# ---------------------------------------------------------

def recognize_text(
    image_path: Path,
    psm: int
) -> dict[str, Any]:
    """Распознаёт текст и рассчитывает среднюю уверенность."""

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

        if not text:
            continue

        words.append(text)

        try:
            confidence = float(confidence)

            if confidence >= 0:
                confidences.append(confidence)

        except (ValueError, TypeError):
            continue

    recognized_text = " ".join(words)

    average_confidence = (
        round(sum(confidences) / len(confidences), 2)
        if confidences
        else 0.0
    )

    return {
        "text": recognized_text,
        "chars": len(recognized_text),
        "words": len(words),
        "confidence": average_confidence
    }


def is_usable_text(result: dict[str, Any]) -> bool:
    """Проверяет минимальную содержательность OCR-текста."""

    text = result.get("text", "").strip()
    words = result.get("words", 0)

    return (
        len(text) >= MIN_TEXT_CHARS
        and words >= MIN_TEXT_WORDS
    )


# ---------------------------------------------------------
# Обработка одного изображения
# ---------------------------------------------------------

def process_image(record: dict[str, Any]) -> dict[str, Any]:
    """Обрабатывает изображение и выбирает результат OCR."""

    image_path = resolve_image_path(record)
    original_filename = get_original_filename(record)

    result = {
        "image_id": get_image_id(record),
        "source": record.get("source"),
        "original_filename": original_filename,
        "image_filename": original_filename,
        "stored_filename": record.get("stored_filename"),
        "width": record.get("width"),
        "height": record.get("height"),
        "image_path": str(image_path) if image_path else None,
        "status": None,
        "selected_psm": None,
        "selection_reason": None,
        "psm11": None,
        "psm6": None,
        "text": ""
    }

    if image_path is None:
        result["status"] = "file_not_found"
        result["selection_reason"] = "Файл изображения не найден"
        return result

    try:
        width, height = get_image_dimensions(record, image_path)

        result["width"] = width
        result["height"] = height

        if width < MIN_WIDTH or height < MIN_HEIGHT:
            result["status"] = "skipped_small"
            result["selection_reason"] = (
                f"Размер меньше минимального: "
                f"{MIN_WIDTH}x{MIN_HEIGHT}"
            )
            return result

        # 1. Основной режим PSM 11.
        primary = recognize_text(image_path, PRIMARY_PSM)
        result["psm11"] = primary

        # 2. Проверяем объём текста и уверенность.
        primary_usable = (
            is_usable_text(primary)
            and primary["confidence"] >= MIN_CONFIDENCE
        )

        # 3. Если результат слабый — запускаем резервный PSM 6.
        if not primary_usable:
            fallback = recognize_text(image_path, FALLBACK_PSM)
            result["psm6"] = fallback

            candidates = [
                (PRIMARY_PSM, primary),
                (FALLBACK_PSM, fallback)
            ]

            nonempty = [
                item for item in candidates
                if item[1]["text"].strip()
            ]

            if not nonempty:
                result["status"] = "no_text"
                result["selection_reason"] = (
                    "Оба режима не распознали текст"
                )
                return result

            # Сначала рассматриваем результаты, прошедшие
            # оба критерия: объём текста и уверенность.
            good_candidates = [
                item for item in nonempty
                if (
                    is_usable_text(item[1])
                    and item[1]["confidence"] >= MIN_CONFIDENCE
                )
            ]

            if good_candidates:
                selected_psm, selected = max(
                    good_candidates,
                    key=lambda item: (
                        item[1]["confidence"],
                        item[0] == PRIMARY_PSM
                    )
                )
                result["status"] = "success"

            else:
                # Сохраняем лучший доступный результат,
                # но помечаем его для ручной проверки.
                selected_psm, selected = max(
                    nonempty,
                    key=lambda item: (
                        is_usable_text(item[1]),
                        item[1]["confidence"],
                        item[1]["chars"]
                    )
                )
                result["status"] = "low_quality"

        else:
            selected_psm = PRIMARY_PSM
            selected = primary
            result["status"] = "success"

        result["selected_psm"] = selected_psm
        result["text"] = selected["text"]

        if result["status"] == "low_quality":
            result["selection_reason"] = (
                "Результат не прошёл проверку минимального "
                "объёма текста или порога уверенности"
            )
        elif selected_psm == PRIMARY_PSM:
            result["selection_reason"] = (
                "Выбран PSM 11 по критериям качества"
            )
        else:
            result["selection_reason"] = (
                "Выбран резервный PSM 6 по критериям качества"
            )

    except Exception as error:
        result["status"] = "error"
        result["selection_reason"] = str(error)

    return result


# ---------------------------------------------------------
# Обработка каталога
# ---------------------------------------------------------

def save_results(results: list[dict[str, Any]]) -> None:
    """Сохраняет результаты в JSONL."""

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(OUTPUT_PATH, "w", encoding="utf-8") as file:
        for result in results:
            file.write(
                json.dumps(result, ensure_ascii=False) + "\n"
            )


def process_catalog(
    limit: int | None = 20
) -> list[dict[str, Any]]:
    """
    Обрабатывает каталог изображений.

    limit=20 — первые 20 записей для теста.
    limit=None — весь каталог.
    """

    records = load_catalog()

    if limit is not None:
        records = records[:limit]

    results = []

    print("=" * 70)
    print("OCR PROCESSOR — EDUAI COACH")
    print("=" * 70)
    print(f"Изображений для обработки: {len(records)}")
    print(f"Основной режим: PSM {PRIMARY_PSM}")
    print(f"Резервный режим: PSM {FALLBACK_PSM}")
    print(f"Порог уверенности: {MIN_CONFIDENCE}")
    print(
        f"Минимальный текст: {MIN_TEXT_CHARS} символов, "
        f"{MIN_TEXT_WORDS} слов"
    )
    print()

    for index, record in enumerate(records, start=1):
        filename = (
            get_original_filename(record)
            or record.get("stored_filename")
            or get_image_id(record)
            or "неизвестное изображение"
        )

        print(f"[{index}/{len(records)}] {filename}")

        result = process_image(record)
        results.append(result)

        if result["status"] == "success":
            print(
                f"  Статус: успешно | "
                f"PSM {result['selected_psm']} | "
                f"символов: {len(result['text'])}"
            )
        else:
            print(
                f"  Статус: {result['status']} | "
                f"{result['selection_reason']}"
            )

    save_results(results)

    print()
    print("=" * 70)
    print("ИТОГ")
    print("=" * 70)

    statuses = {}

    for result in results:
        status = result["status"]
        statuses[status] = statuses.get(status, 0) + 1

    for status, count in sorted(statuses.items()):
        print(f"{status}: {count}")

    selected_modes = {}

    for result in results:
        mode = result["selected_psm"]

        if mode is not None:
            selected_modes[mode] = selected_modes.get(mode, 0) + 1

    print("\nВыбранные режимы:")

    for mode, count in sorted(selected_modes.items()):
        print(f"PSM {mode}: {count}")

    print(f"\nРезультаты: {OUTPUT_PATH}")

    return results
