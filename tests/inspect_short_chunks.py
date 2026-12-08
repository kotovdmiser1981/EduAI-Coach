
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "knowledge_base" / "processed" / "course_chunks.jsonl"

chunks = []

with PATH.open("r", encoding="utf-8") as file:
    for line in file:
        item = json.loads(line)
        if len(item["text"]) < 120:
            chunks.append(item)

chunks.sort(key=lambda x: len(x["text"]))

print("=" * 75)
print(f"КОРОТКИЕ ФРАГМЕНТЫ: {len(chunks)}")
print("=" * 75)

for i, item in enumerate(chunks[:30], start=1):
    meta = item["metadata"]
    print(f"\n--- {i}. {len(item['text'])} символов ---")
    print("Тип:", meta.get("record_types"))
    print("Источник:", meta.get("source"))
    print("Раздел:", meta.get("section_path"))
    print("Текст:", item["text"])
