
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

CHUNKS = ROOT / "knowledge_base/processed/course_chunks.jsonl"
CORPUS = ROOT / "knowledge_base/processed/course_corpus_clean.jsonl"

TARGETS = {
    717, 718, 710, 711, 539, 540, 304, 305, 307, 308,
    590, 591, 190, 191
}


def read_jsonl(path):
    with path.open("r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def main():
    chunks = read_jsonl(CHUNKS)
    corpus = read_jsonl(CORPUS)

    # В каждом документе chunk_index начинается заново.
    selected = [
        chunk for chunk in chunks
        if chunk["metadata"]["chunk_index"] in TARGETS
    ]

    source_ids = set()

    print("=" * 75)
    print("ПРОВЕРКА ИСХОДНЫХ ЗАПИСЕЙ ПРОБЛЕМНЫХ ФРАГМЕНТОВ")
    print("=" * 75)

    for chunk in selected:
        meta = chunk["metadata"]
        ids = json.loads(meta["record_ids"])
        source_ids.update(ids)

        print("\n" + "-" * 75)
        print("Документ:", meta["source"])
        print("Фрагмент:", meta["chunk_index"])
        print("Раздел:", meta["section_path"])
        print("Исходные ID:", ", ".join(ids))
        print("Текст фрагмента (последние 900 символов):")
        print(chunk["text"][-900:])

    print("\n" + "=" * 75)
    print("ИСХОДНЫЕ ЗАПИСИ")
    print("=" * 75)

    for record in corpus:
        if record.get("record_id") in source_ids:
            print("\n" + "-" * 75)
            print("ID:", record.get("record_id"))
            print("Тип:", record.get("record_type"))
            print("Источник:", record.get("source"))
            print("Текст:")
            print((record.get("text") or "")[:1800])


if __name__ == "__main__":
    main()
