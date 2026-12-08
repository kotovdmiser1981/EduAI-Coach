
import json
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_ROOT / "knowledge_base" / "processed"
OUTPUT_PATH = PROCESSED_DIR / "course_corpus.jsonl"


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    """Загружает JSONL-файл."""
    records = []

    with path.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue

            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"Ошибка JSON: {path.name}, строка {line_number}"
                ) from error

    return records


def get_module_number(source: str) -> int | None:
    """Извлекает номер учебного модуля."""
    import re

    match = re.search(r"Модуль\s+(\d+)", source, re.IGNORECASE)
    return int(match.group(1)) if match else None


def normalize_block(block: dict[str, Any]) -> dict[str, Any] | None:
    """Преобразует исходный блок в единую структуру корпуса."""

    block_type = block.get("type")
    text = block.get("text", "").strip()

    if block_type not in {"paragraph", "table"}:
        return None

    if not text:
        return None

    source = block.get("source", "")

    return {
        "record_id": (
            f"module_{get_module_number(source)}_"
            f"block_{block.get('block_index')}"
        ),
        "record_type": block_type,
        "text": text,
        "source": source,
        "module": get_module_number(source),
        "block_index": block.get("block_index"),
        "paragraph_index": block.get("paragraph_index"),
        "metadata": block.get("metadata", {}),
        "rows": block.get("rows") if block_type == "table" else None,
    }

def build_text_corpus() -> list[dict[str, Any]]:
    """Собирает текстовые блоки и таблицы трёх модулей."""

    module_files = [
        path
        for path in PROCESSED_DIR.glob("Модуль *.jsonl")
        if path.name not in {
            "image_catalog.jsonl",
            "image_references.jsonl",
        }
    ]

    module_files.sort()

    if len(module_files) != 3:
        raise RuntimeError(
            f"Ожидалось 3 файла модулей, найдено: {len(module_files)}. "
            f"Файлы: {[p.name for p in module_files]}"
        )

    corpus = []

    for path in module_files:
        print(f"Обработка: {path.name}")
        blocks = load_jsonl(path)

        for block in blocks:
            record = normalize_block(block)

            if record is not None:
                corpus.append(record)

    corpus.sort(
        key=lambda item: (
            item["module"] or 0,
            item["block_index"] or 0,
        )
    )

    return corpus

def save_corpus(records: list[dict[str, Any]]) -> None:
    """Сохраняет корпус в JSONL."""

    with OUTPUT_PATH.open("w", encoding="utf-8") as file:
        for record in records:
            file.write(
                json.dumps(record, ensure_ascii=False) + "\n"
            )


def main() -> None:
    corpus = build_text_corpus()
    save_corpus(corpus)

    paragraphs = sum(
        item["record_type"] == "paragraph"
        for item in corpus
    )

    tables = sum(
        item["record_type"] == "table"
        for item in corpus
    )

    print("=" * 70)
    print("КОРПУС EDUAI COACH СОЗДАН")
    print("=" * 70)
    print(f"Всего записей: {len(corpus)}")
    print(f"Текстовых блоков: {paragraphs}")
    print(f"Таблиц: {tables}")
    print(f"Файл: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
