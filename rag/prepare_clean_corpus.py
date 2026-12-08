from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "knowledge_base" / "processed"

SOURCE_PATH = PROCESSED / "course_corpus_with_ocr.jsonl"
CLEAN_PATH = PROCESSED / "course_corpus_clean.jsonl"
QUARANTINE_PATH = PROCESSED / "course_corpus_quarantine.jsonl"
REPORT_PATH = PROCESSED / "course_corpus_cleaning_report.json"

# The audit identified this exact DOCX paragraph as a learner's submission
# metadata (name + submission timestamp). Exclude it from the RAG corpus.
PERSONAL_RECORD_IDS = {
    "module_1_block_808",
}

# Short OCR snippets mostly consist of isolated interface labels/icons.
# The original records are preserved in the quarantine file.
MIN_OCR_CHARS = 40
MIN_OCR_WORDS = 6

EMAIL_RE = re.compile(
    r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
    re.IGNORECASE,
)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Не найден исходный корпус: {path}")
    records = []
    with path.open("r", encoding="utf-8-sig") as file:
        for line_no, line in enumerate(file, start=1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Ошибка JSON, строка {line_no}: {exc}") from exc
            if not isinstance(item, dict):
                raise ValueError(f"Строка {line_no}: ожидался JSON-объект")
            records.append(item)
    return records


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as file:
        for item in records:
            file.write(json.dumps(item, ensure_ascii=False) + "\n")


def redact_emails(value: Any) -> tuple[Any, int]:
    """Recursively redact email addresses in text and nested metadata."""
    if isinstance(value, str):
        replaced, count = EMAIL_RE.subn("[EMAIL_REDACTED]", value)
        return replaced, count
    if isinstance(value, list):
        result = []
        total = 0
        for item in value:
            cleaned, count = redact_emails(item)
            result.append(cleaned)
            total += count
        return result, total
    if isinstance(value, dict):
        result = {}
        total = 0
        for key, item in value.items():
            cleaned, count = redact_emails(item)
            result[key] = cleaned
            total += count
        return result, total
    return value, 0


def quarantine_reason(record: dict[str, Any]) -> str | None:
    record_id = str(record.get("record_id") or "")
    if record_id in PERSONAL_RECORD_IDS:
        return "identified_personal_submission_metadata"

    if record.get("record_type") == "image_ocr":
        text = str(record.get("text") or "").strip()
        if len(text) < MIN_OCR_CHARS or len(text.split()) < MIN_OCR_WORDS:
            return "short_low_information_ocr"

    return None


def main() -> None:
    print("=" * 72)
    print("ПОДГОТОВКА ОЧИЩЕННОГО КОРПУСА EDUAI COACH")
    print("=" * 72)

    source_records = read_jsonl(SOURCE_PATH)

    clean_records: list[dict[str, Any]] = []
    quarantine_records: list[dict[str, Any]] = []

    quarantine_counts: Counter[str] = Counter()
    redacted_email_count = 0
    source_type_counts: Counter[str] = Counter()
    clean_type_counts: Counter[str] = Counter()

    for original in source_records:
        source_type_counts[str(original.get("record_type", "unknown"))] += 1

        reason = quarantine_reason(original)
        if reason:
            quarantined = dict(original)
            quarantined["_quarantine_reason"] = reason
            quarantine_records.append(quarantined)
            quarantine_counts[reason] += 1
            continue

        cleaned, count = redact_emails(original)
        redacted_email_count += count
        clean_records.append(cleaned)
        clean_type_counts[str(cleaned.get("record_type", "unknown"))] += 1

    write_jsonl(CLEAN_PATH, clean_records)
    write_jsonl(QUARANTINE_PATH, quarantine_records)

    report = {
        "source_file": str(SOURCE_PATH.relative_to(ROOT)),
        "clean_file": str(CLEAN_PATH.relative_to(ROOT)),
        "quarantine_file": str(QUARANTINE_PATH.relative_to(ROOT)),
        "source_records": len(source_records),
        "clean_records": len(clean_records),
        "quarantined_records": len(quarantine_records),
        "source_record_types": dict(source_type_counts),
        "clean_record_types": dict(clean_type_counts),
        "quarantine_reasons": dict(quarantine_counts),
        "redacted_email_occurrences": redacted_email_count,
        "preserved_without_redaction": [
            "127.0.0.1 addresses (local technical examples)",
            "phone-like numeric sequences flagged by audit (dates, times, formats)",
            "generic student/user wording flagged by broad context heuristic",
            "repeated source records (deduplication is deferred to indexing)",
        ],
        "limitations": [
            "This is a conservative automated cleanup, not a guarantee of absence of personal data or secrets.",
            "Only the identified submission-metadata record is automatically excluded by record_id.",
            "Other names or personal data not detected by the audit may remain and require human review.",
            "Email addresses are replaced with [EMAIL_REDACTED] wherever found in record text or nested metadata.",
            "The original source corpus is not modified.",
        ],
    }

    with REPORT_PATH.open("w", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=False, indent=2)

    # Read back outputs and verify counts and JSON validity.
    clean_check = read_jsonl(CLEAN_PATH)
    quarantine_check = read_jsonl(QUARANTINE_PATH)

    if len(clean_check) != len(clean_records):
        raise RuntimeError("Контроль основного очищенного корпуса не пройден.")
    if len(quarantine_check) != len(quarantine_records):
        raise RuntimeError("Контроль карантинного файла не пройден.")
    if len(clean_check) + len(quarantine_check) != len(source_records):
        raise RuntimeError("Нарушен баланс исходных, очищенных и отложенных записей.")

    print(f"Исходных записей:             {len(source_records)}")
    print(f"Оставлено в чистом корпусе:   {len(clean_records)}")
    print(f"Отложено на проверку:         {len(quarantine_records)}")
    print(f"Email-адресов заменено:       {redacted_email_count}")

    print("\nПричины исключения:")
    for reason, count in sorted(quarantine_counts.items()):
        print(f"  {reason}: {count}")

    print("\nТипы записей в чистом корпусе:")
    for record_type, count in sorted(clean_type_counts.items()):
        print(f"  {record_type}: {count}")

    print("\nСозданы файлы:")
    print(f"  Чистый корпус: {CLEAN_PATH}")
    print(f"  Карантин:      {QUARANTINE_PATH}")
    print(f"  Отчёт:         {REPORT_PATH}")

    print("\nКонтрольная проверка: успешно.")
    print("Исходный course_corpus_with_ocr.jsonl не изменён.")


if __name__ == "__main__":
    main()
