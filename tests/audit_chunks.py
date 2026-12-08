import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "knowledge_base" / "processed" / "course_corpus_clean.jsonl"
CHUNKS = ROOT / "knowledge_base" / "processed" / "course_chunks.jsonl"


def load_jsonl(path):
    with path.open("r", encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def parse_record_ids(chunk):
    raw = chunk.get("metadata", {}).get("record_ids", "[]")
    if isinstance(raw, list):
        return [str(item) for item in raw]
    try:
        value = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return []
    return [str(item) for item in value] if isinstance(value, list) else []


def main():
    source = load_jsonl(SOURCE)
    chunks = load_jsonl(CHUNKS)

    source_by_id = {
        str(record["record_id"]): record
        for record in source
        if record.get("record_id")
    }

    represented_ids = set()
    unknown_ids = set()
    chunk_ids = []
    source_stats = Counter()
    type_stats = Counter()
    missing_examples = []
    duplicate_record_refs = 0
    malformed_record_id_chunks = 0
    empty_sections = 0

    for chunk in chunks:
        chunk_ids.append(chunk.get("chunk_id"))
        metadata = chunk.get("metadata", {})
        source_stats[metadata.get("source", "unknown")] += 1

        if not metadata.get("section_path"):
            empty_sections += 1

        types = [item for item in metadata.get("record_types", "").split(",") if item]
        type_stats.update(types)

        ids = parse_record_ids(chunk)
        if not ids and metadata.get("record_count", 0):
            malformed_record_id_chunks += 1

        if len(ids) != len(set(ids)):
            duplicate_record_refs += 1

        for record_id in ids:
            if record_id in source_by_id:
                represented_ids.add(record_id)
            else:
                unknown_ids.add(record_id)

    missing_ids = set(source_by_id) - represented_ids
    missing_by_type = Counter()
    for record_id in missing_ids:
        record = source_by_id[record_id]
        missing_by_type[record.get("record_type", "unknown")] += 1
        if len(missing_examples) < 30:
            missing_examples.append(record)

    source_type_counts = Counter(
        record.get("record_type", "unknown") for record in source
    )
    represented_by_type = Counter(
        source_by_id[record_id].get("record_type", "unknown")
        for record_id in represented_ids
    )

    print("=" * 75)
    print("АУДИТ RAG-ФРАГМЕНТОВ EDUAI COACH")
    print("=" * 75)
    print(f"Записей в исходном корпусе:       {len(source)}")
    print(f"Создано фрагментов:               {len(chunks)}")
    print(f"Уникальных исходных записей:      {len(source_by_id)}")
    print(f"Исходных записей в фрагментах:    {len(represented_ids)}")
    print(f"Не представлено в фрагментах:     {len(missing_ids)}")
    print(f"Неизвестных ID:                   {len(unknown_ids)}")
    print(f"Фрагментов с некорректным record_ids: {malformed_record_id_chunks}")
    print(f"Фрагментов с повторными ID внутри:   {duplicate_record_refs}")
    print(f"Пустых путей разделов:             {empty_sections}")

    print("\nУникальность chunk_id:")
    print(f"  Всего ID: {len(chunk_ids)}")
    print(f"  Уникальных: {len(set(chunk_ids))}")
    print(f"  Повторов: {len(chunk_ids) - len(set(chunk_ids))}")

    print("\nПокрытие исходных записей по типам:")
    for kind, total in sorted(source_type_counts.items()):
        represented = represented_by_type.get(kind, 0)
        print(f"  {kind}: {represented}/{total}; пропущено: {total - represented}")

    print("\nФрагменты по документам:")
    for name, count in source_stats.items():
        print(f"  {name}: {count}")

    print("\nТипы исходных записей во фрагментах:")
    for name, count in type_stats.items():
        print(f"  {name}: {count}")

    print("\nНе представленные записи по типам:")
    for name, count in missing_by_type.items():
        print(f"  {name}: {count}")

    if missing_examples:
        print("\nПримеры не представленных записей:")
        for record in missing_examples:
            print(
                f"  {record.get('record_id')} | "
                f"{record.get('record_type')} | "
                f"{str(record.get('text', ''))[:180]!r}"
            )

    print("\nПримеры фрагментов:")
    for source_name in source_stats:
        sample = next(
            (chunk for chunk in chunks if chunk["metadata"]["source"] == source_name),
            None,
        )
        if sample:
            print(f"\n--- {source_name} ---")
            print("Раздел:", sample["metadata"].get("section_path"))
            print("Тип:", sample["metadata"].get("record_types"))
            print("ID:", ", ".join(parse_record_ids(sample)[:8]))
            print("Текст:", sample["text"][:500])

    print("\nПроверка таблиц:")
    tables = [chunk for chunk in chunks if chunk["metadata"].get("has_table")]
    print(f"  Табличных фрагментов: {len(tables)}")
    for table in tables[:8]:
        print(" ", table["text"][:250].replace("\n", " / "))

    print("\nПроверка OCR:")
    ocr = [chunk for chunk in chunks if chunk["metadata"].get("has_ocr")]
    print(f"  OCR-фрагментов: {len(ocr)}")
    for item in ocr[:3]:
        print(" ", item["text"][:250].replace("\n", " / "))

    print("\nРЕЗУЛЬТАТ:")
    if (
        not missing_ids
        and not unknown_ids
        and len(chunk_ids) == len(set(chunk_ids))
        and malformed_record_id_chunks == 0
    ):
        print("  ПОКРЫТИЕ ПОЛНОЕ: все исходные записи представлены во фрагментах.")
    else:
        print("  ЕСТЬ ЗАМЕЧАНИЯ: проверьте пропуски и целостность идентификаторов.")

    print("\nАудит завершён.")


if __name__ == "__main__":
    main()
