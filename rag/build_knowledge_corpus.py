from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_ROOT / "knowledge_base" / "processed"

COURSE_CORPUS = PROCESSED_DIR / "course_corpus.jsonl"
OCR_REVIEW = PROCESSED_DIR / "ocr_review.jsonl"

OUTPUT_CORPUS = PROCESSED_DIR / "course_corpus_with_ocr.jsonl"
OUTPUT_REVIEW = PROCESSED_DIR / "ocr_manual_review.jsonl"

# These patterns identify obvious credential-like strings and contact/network
# identifiers. Matches are quarantined for manual review, not silently deleted.
SENSITIVE_PATTERNS = [
    ("openai_like_key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b")),
    ("bearer_token", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{16,}")),
    ("private_key_header", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("email_address", re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)),
    ("ipv4_address", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
    ("phone_like", re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{8,}\d)(?!\w)")),
]


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Не найден файл: {path}")
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Ошибка JSON в {path.name}, строка {line_number}: {exc}"
                ) from exc
            if not isinstance(value, dict):
                raise ValueError(
                    f"Ожидался JSON-объект: {path.name}, строка {line_number}"
                )
            records.append(value)
    return records


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")


def find_sensitive_patterns(text: str) -> list[str]:
    found = []
    for label, pattern in SENSITIVE_PATTERNS:
        if pattern.search(text):
            found.append(label)
    return found


def module_number(source: str, known_modules: dict[str, int]) -> int | None:
    if source in known_modules:
        return known_modules[source]
    match = re.search(r"Модуль\s*(\d+)", source, re.I)
    return int(match.group(1)) if match else None


def main() -> None:
    print("=" * 72)
    print("ФОРМИРОВАНИЕ ЕДИНОГО КОРПУСА EDUAI COACH + OCR")
    print("=" * 72)

    course_records = read_jsonl(COURSE_CORPUS)
    ocr_records = read_jsonl(OCR_REVIEW)

    known_modules: dict[str, int] = {}
    for record in course_records:
        source = str(record.get("source", ""))
        module = record.get("module")
        if source and isinstance(module, int):
            known_modules[source] = module

    # Keep the original DOCX records unchanged and in their original order.
    final_corpus: list[dict[str, Any]] = list(course_records)
    manual_review: list[dict[str, Any]] = []

    status_counts: Counter[str] = Counter()
    added_by_module: Counter[str] = Counter()
    quarantined_by_reason: Counter[str] = Counter()

    for item in ocr_records:
        source = str(item.get("source", ""))
        image_id = str(item.get("image_id", ""))
        status = str(item.get("ocr_status") or item.get("ocr_result_status") or "unknown")
        status_counts[status] += 1

        text = str(item.get("ocr_text") or "").strip()
        contexts = item.get("contexts") or []
        if not isinstance(contexts, list):
            contexts = []

        module = module_number(source, known_modules)
        base = {
            "source": source,
            "module": module,
            "image_id": image_id,
            "image_filename": item.get("image_filename"),
            "stored_filename": item.get("stored_filename"),
            "image_path": item.get("image_path"),
            "width": item.get("width"),
            "height": item.get("height"),
            "reference_count": item.get("reference_count", len(contexts)),
            "contexts": contexts,
            "ocr_status": status,
            "ocr_confidence": item.get("ocr_confidence"),
            "ocr_method": item.get("ocr_method"),
            "ocr_selected_psm": item.get("ocr_selected_psm"),
        }

        # Only success records are candidates for the main RAG corpus.
        if status != "success" or not text:
            if status == "low_quality":
                manual_review.append({
                    "review_id": f"ocr_review_{source}_{image_id}",
                    "review_reason": ["low_quality_ocr"],
                    "ocr_text": text,
                    **base,
                })
                quarantined_by_reason["low_quality_ocr"] += 1
            continue

        sensitive_hits = find_sensitive_patterns(text)
        if sensitive_hits:
            manual_review.append({
                "review_id": f"ocr_sensitive_{source}_{image_id}",
                "review_reason": sensitive_hits,
                "ocr_text": text,
                **base,
            })
            for hit in sensitive_hits:
                quarantined_by_reason[hit] += 1
            continue

        # One image record per source + image_id. Contexts are retained as a list,
        # including repeated references inside the same source document.
        final_corpus.append({
            "record_id": f"ocr_{module or 'unknown'}_{image_id}",
            "record_type": "image_ocr",
            "text": text,
            "source": source,
            "module": module,
            "block_index": min(
                (c.get("block_index") for c in contexts
                 if isinstance(c, dict) and isinstance(c.get("block_index"), int)),
                default=None,
            ),
            "paragraph_index": min(
                (c.get("paragraph_index") for c in contexts
                 if isinstance(c, dict) and isinstance(c.get("paragraph_index"), int)),
                default=None,
            ),
            "metadata": {
                "image_id": image_id,
                "image_filename": item.get("image_filename"),
                "stored_filename": item.get("stored_filename"),
                "width": item.get("width"),
                "height": item.get("height"),
                "reference_count": item.get("reference_count", len(contexts)),
                "ocr_confidence": item.get("ocr_confidence"),
                "ocr_method": item.get("ocr_method"),
                "ocr_selected_psm": item.get("ocr_selected_psm"),
                "contexts": contexts,
            },
            "rows": None,
        })
        added_by_module[source] += 1

    write_jsonl(OUTPUT_CORPUS, final_corpus)
    write_jsonl(OUTPUT_REVIEW, manual_review)

    print(f"Исходных записей DOCX:       {len(course_records)}")
    print(f"Записей OCR в реестре:       {len(ocr_records)}")
    print(f"Всего записей основного корпуса: {len(final_corpus)}")
    print(f"Добавлено OCR в корпус:      {sum(added_by_module.values())}")
    print(f"Отправлено на ручную проверку: {len(manual_review)}")

    print("\nСтатусы OCR:")
    for key, value in sorted(status_counts.items()):
        print(f"  {key}: {value}")

    print("\nДобавлено OCR по документам:")
    for source, value in sorted(added_by_module.items()):
        print(f"  {source}: {value}")

    print("\nПричины ручной проверки:")
    if quarantined_by_reason:
        for reason, value in sorted(quarantined_by_reason.items()):
            print(f"  {reason}: {value}")
    else:
        print("  Нет")

    print("\nСозданы файлы:")
    print(f"  Основной корпус: {OUTPUT_CORPUS}")
    print(f"  Ручная проверка: {OUTPUT_REVIEW}")

    # Re-open outputs and perform structural integrity checks.
    check_corpus = read_jsonl(OUTPUT_CORPUS)
    check_review = read_jsonl(OUTPUT_REVIEW)

    if len(check_corpus) != len(course_records) + sum(added_by_module.values()):
        raise RuntimeError("Контроль количества записей основного корпуса не пройден.")
    if len(check_review) != len(manual_review):
        raise RuntimeError("Контроль файла ручной проверки не пройден.")

    print("\nКонтрольная проверка: успешно.")


if __name__ == "__main__":
    main()
