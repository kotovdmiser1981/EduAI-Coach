from __future__ import annotations

import json
import re
import hashlib
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "knowledge_base" / "processed"

CORPUS_PATH = PROCESSED / "course_corpus_with_ocr.jsonl"
REVIEW_PATH = PROCESSED / "ocr_manual_review.jsonl"

REPORT_PATH = PROCESSED / "knowledge_corpus_audit_report.json"
FINDINGS_PATH = PROCESSED / "knowledge_corpus_audit_findings.jsonl"

PATTERNS = [
    ("openai_like_key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b")),
    ("bearer_token", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{16,}")),
    ("private_key_header", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("email_address", re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)),
    ("ipv4_address", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
    ("phone_like", re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{8,}\d)(?!\w)")),
]

# Deliberately conservative: these are review signals, not proof of personal data.
NAME_CONTEXT_HINTS = re.compile(
    r"(?i)\b(?:ученик|студент|автор|отправитель|пользователь|эксперт|"
    r"имя|фамилия|ответ создан|домашн(?:ее|его) задани)\b"
)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Не найден файл: {path}")
    result = []
    with path.open("r", encoding="utf-8-sig") as f:
        for line_no, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path.name}, строка {line_no}: {exc}") from exc
            if not isinstance(obj, dict):
                raise ValueError(f"{path.name}, строка {line_no}: ожидался JSON-объект")
            result.append(obj)
    return result


def normalized(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def scan_text(text: str) -> list[str]:
    return [label for label, pattern in PATTERNS if pattern.search(text)]


def main() -> None:
    print("=" * 72)
    print("АУДИТ КОРПУСА ЗНАНИЙ EDUAI COACH")
    print("=" * 72)

    corpus = read_jsonl(CORPUS_PATH)
    manual_review = read_jsonl(REVIEW_PATH) if REVIEW_PATH.exists() else []

    findings: list[dict[str, Any]] = []
    pattern_counts: Counter[str] = Counter()
    record_type_counts: Counter[str] = Counter()
    source_counts: Counter[str] = Counter()
    duplicate_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)

    missing_source = 0
    missing_text = 0
    missing_image_context = 0
    image_records = 0
    short_ocr = 0
    low_confidence_ocr = 0
    suspicious_contexts = 0

    for index, record in enumerate(corpus):
        record_type = str(record.get("record_type", "unknown"))
        source = str(record.get("source") or "")
        text = str(record.get("text") or "")

        record_type_counts[record_type] += 1
        source_counts[source or "(источник не указан)"] += 1

        if not source:
            missing_source += 1
            findings.append({
                "finding_type": "missing_source",
                "corpus_index": index,
                "record_id": record.get("record_id"),
                "record_type": record_type,
                "source": source,
            })

        if not text.strip():
            missing_text += 1
            findings.append({
                "finding_type": "empty_text",
                "corpus_index": index,
                "record_id": record.get("record_id"),
                "record_type": record_type,
                "source": source,
            })
            continue

        digest = hashlib.sha256(normalized(text).encode("utf-8")).hexdigest()
        duplicate_groups[digest].append({
            "corpus_index": index,
            "record_id": record.get("record_id"),
            "record_type": record_type,
            "source": source,
            "text_preview": text[:180],
        })

        hits = scan_text(text)
        for hit in hits:
            pattern_counts[hit] += 1
        if hits:
            findings.append({
                "finding_type": "sensitive_pattern",
                "patterns": hits,
                "corpus_index": index,
                "record_id": record.get("record_id"),
                "record_type": record_type,
                "source": source,
                "text_preview": text[:500],
            })

        if record_type == "image_ocr":
            image_records += 1
            metadata = record.get("metadata") or {}
            contexts = metadata.get("contexts") or []
            if not contexts:
                missing_image_context += 1
                findings.append({
                    "finding_type": "image_without_context",
                    "corpus_index": index,
                    "record_id": record.get("record_id"),
                    "source": source,
                    "image_id": metadata.get("image_id"),
                    "text_preview": text[:300],
                })

            if len(text.strip()) < 40 or len(text.split()) < 6:
                short_ocr += 1
                findings.append({
                    "finding_type": "short_ocr_text",
                    "corpus_index": index,
                    "record_id": record.get("record_id"),
                    "source": source,
                    "image_id": metadata.get("image_id"),
                    "text_preview": text[:300],
                })

            confidence = metadata.get("ocr_confidence")
            if isinstance(confidence, (int, float)) and confidence < 65:
                low_confidence_ocr += 1
                findings.append({
                    "finding_type": "low_ocr_confidence",
                    "corpus_index": index,
                    "record_id": record.get("record_id"),
                    "source": source,
                    "image_id": metadata.get("image_id"),
                    "ocr_confidence": confidence,
                    "text_preview": text[:300],
                })

        # Flag student/coursework-style context for a human glance; no automatic
        # person-name extraction or deletion is attempted.
        if NAME_CONTEXT_HINTS.search(text):
            suspicious_contexts += 1
            findings.append({
                "finding_type": "possible_personal_or_submission_context",
                "corpus_index": index,
                "record_id": record.get("record_id"),
                "record_type": record_type,
                "source": source,
                "text_preview": text[:500],
            })

    duplicate_sets = [
        group for group in duplicate_groups.values() if len(group) > 1
    ]
    for group in duplicate_sets:
        findings.append({
            "finding_type": "duplicate_text",
            "occurrences": group,
        })

    review_pattern_counts: Counter[str] = Counter()
    for item in manual_review:
        text = str(item.get("ocr_text") or "")
        for hit in scan_text(text):
            review_pattern_counts[hit] += 1

    report = {
        "corpus_file": str(CORPUS_PATH.relative_to(ROOT)),
        "manual_review_file": str(REVIEW_PATH.relative_to(ROOT)),
        "total_corpus_records": len(corpus),
        "manual_review_records": len(manual_review),
        "record_types": dict(record_type_counts),
        "records_by_source": dict(source_counts),
        "integrity": {
            "missing_source": missing_source,
            "empty_text": missing_text,
            "image_ocr_records": image_records,
            "image_ocr_without_context": missing_image_context,
        },
        "ocr_quality_review_signals": {
            "short_text_records": short_ocr,
            "low_confidence_records_below_65": low_confidence_ocr,
        },
        "sensitive_pattern_counts_in_main_corpus": dict(pattern_counts),
        "sensitive_pattern_counts_in_manual_review": dict(review_pattern_counts),
        "possible_personal_or_submission_context_records": suspicious_contexts,
        "duplicate_text_groups": len(duplicate_sets),
        "duplicate_records_beyond_first": sum(len(g) - 1 for g in duplicate_sets),
        "findings_total": len(findings),
        "limitations": [
            "Pattern matching does not prove that a match is sensitive or a secret.",
            "Absence of matches does not prove that the corpus contains no secrets.",
            "Names and other personal data cannot be reliably detected by these simple rules.",
            "OCR confidence is a Tesseract estimate, not measured character accuracy.",
            "Duplicate text can be legitimate repetition in course materials.",
        ],
    }

    with REPORT_PATH.open("w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    with FINDINGS_PATH.open("w", encoding="utf-8", newline="\n") as f:
        for finding in findings:
            f.write(json.dumps(finding, ensure_ascii=False) + "\n")

    print(f"Записей основного корпуса: {len(corpus)}")
    print(f"Записей ручной проверки OCR: {len(manual_review)}")
    print("\nТипы записей:")
    for key, value in sorted(record_type_counts.items()):
        print(f"  {key}: {value}")

    print("\nКонтроль целостности:")
    print(f"  Без источника: {missing_source}")
    print(f"  Пустой текст: {missing_text}")
    print(f"  OCR-записей: {image_records}")
    print(f"  OCR без контекста: {missing_image_context}")

    print("\nСигналы качества OCR:")
    print(f"  Короткий текст: {short_ocr}")
    print(f"  Уверенность ниже 65: {low_confidence_ocr}")

    print("\nПотенциально чувствительные совпадения в основном корпусе:")
    if pattern_counts:
        for key, value in sorted(pattern_counts.items()):
            print(f"  {key}: {value}")
    else:
        print("  Не обнаружены")

    print("\nКонтексты, требующие внимания человека:")
    print(f"  Возможные персональные данные / учебные отправки: {suspicious_contexts}")

    print("\nПовторы:")
    print(f"  Групп повторяющегося текста: {len(duplicate_sets)}")
    print(f"  Дополнительных повторных записей: {sum(len(g) - 1 for g in duplicate_sets)}")

    print("\nФайлы отчёта:")
    print(f"  {REPORT_PATH}")
    print(f"  {FINDINGS_PATH}")
    print("\nАудит завершён. Исходный корпус не изменялся.")


if __name__ == "__main__":
    main()
