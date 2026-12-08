
import json
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "knowledge_base/processed/course_corpus_clean.jsonl"
CHUNKS = ROOT / "knowledge_base/processed/course_chunks.jsonl"

with CLEAN.open(encoding="utf-8") as f:
    source = [json.loads(line) for line in f]

with CHUNKS.open(encoding="utf-8") as f:
    chunks = [json.loads(line) for line in f]

represented = set()
for chunk in chunks:
    represented.update(chunk.get("source_record_ids", []))

missing = [
    r for r in source
    if r["record_id"] not in represented
]

# Проверяем, встречается ли текст пропущенных записей
# в путях разделов или тексте других фрагментов.
paths = [
    str(c.get("metadata", {}).get("section_path", ""))
    for c in chunks
]

chunk_texts = [c.get("text", "") for c in chunks]

covered_by_path = []
not_covered = []

for r in missing:
    text = r.get("text", "").strip()
    if not text:
        continue

    if any(text in path for path in paths):
        covered_by_path.append(r)
    elif any(text in body for body in chunk_texts):
        covered_by_path.append(r)
    else:
        not_covered.append(r)

print("=" * 70)
print("ПРОВЕРКА ПОКРЫТИЯ ИСХОДНЫХ ЗАПИСЕЙ")
print("=" * 70)
print("Не представлены отдельными записями:", len(missing))
print("Найдены в тексте или путях разделов:", len(covered_by_path))
print("Не найдены:", len(not_covered))

print("\nПРИМЕРЫ НЕ НАЙДЕННЫХ ЗАПИСЕЙ:")
for r in not_covered[:30]:
    print(
        f"\n{r['record_id']} | {r['record_type']}\n"
        f"{r.get('text', '')[:250]}"
    )

print("\nПОДОЗРИТЕЛЬНЫЕ ПУТИ РАЗДЕЛОВ:")
bad = [
    p for p in paths
    if any(x in p for x in ["✅", "💡", "📌", "🔹", "⭐"])
]
print("Количество:", len(bad))
for p in bad[:15]:
    print("-", p[:300])
