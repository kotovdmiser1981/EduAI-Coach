
import json
from pathlib import Path

path = Path("knowledge_base/processed/ocr_results.jsonl")

with path.open("r", encoding="utf-8") as file:
    rows = [
        json.loads(line)
        for line in file
        if line.strip()
    ]

print("=" * 100)
print("ПРОВЕРКА РЕЗУЛЬТАТОВ OCR")
print("=" * 100)

for index, record in enumerate(rows, start=1):
    status = record.get("status", "unknown")
    filename = record.get("original_filename") or "неизвестно"
    psm = record.get("selected_psm")
    text = record.get("text", "").replace("\n", " ")

    print(
        f"{index:02} | {status:11} | "
        f"{filename:12} | PSM {psm} | "
        f"{len(text)} симв."
    )
    print(f"     {text[:200]}")
    print("-" * 100)
