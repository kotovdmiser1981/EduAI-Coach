import json
import re
from collections import defaultdict
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CHUNKS_PATH = PROJECT_ROOT / "knowledge_base" / "processed" / "course_chunks.jsonl"

TAIL_CHARS = 320
HEAD_CHARS = 320
MAX_EXAMPLES = 30

TERMINAL_RE = re.compile(r"""[.!?…][»”"')\]]*\s*$""")
LOWERCASE_START_RE = re.compile(r"^[«\"'(\[]*[а-яёa-z]")


def read_jsonl(path):
    with path.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if line.strip():
                try:
                    yield json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"Некорректный JSON, строка {line_number}: {exc}"
                    ) from exc


def record_types(chunk):
    value = chunk.get("metadata", {}).get("record_types", "")
    return set(filter(None, value.split(",")))


def remove_section_prefix(text):
    return re.sub(r"^Раздел:.*?\n\n", "", text, count=1, flags=re.DOTALL)


def longest_suffix_prefix(left, right, limit=700):
    left = left[-limit:]
    right = right[:limit]
    max_len = min(len(left), len(right))
    for size in range(max_len, 0, -1):
        if left[-size:] == right[:size]:
            return size
    return 0


def main():
    if not CHUNKS_PATH.exists():
        raise FileNotFoundError(f"Не найден файл: {CHUNKS_PATH}")

    chunks = list(read_jsonl(CHUNKS_PATH))
    grouped = defaultdict(list)

    for chunk in chunks:
        metadata = chunk.get("metadata", {})
        source = metadata.get("source", "")
        grouped[source].append(chunk)

    for source in grouped:
        grouped[source].sort(
            key=lambda item: int(item.get("metadata", {}).get("chunk_index", 0))
        )

    checked_pairs = 0
    candidate_pairs = []

    for source, items in grouped.items():
        for previous, current in zip(items, items[1:]):
            pm = previous.get("metadata", {})
            cm = current.get("metadata", {})

            # Проверяем соседние фрагменты в рамках одного раздела.
            if pm.get("section_path") != cm.get("section_path"):
                continue

            # Сосредотачиваемся на обычном тексте, исключая отдельные OCR/таблицы.
            if "paragraph" not in record_types(previous):
                continue
            if "paragraph" not in record_types(current):
                continue

            checked_pairs += 1
            left = remove_section_prefix(previous.get("text", "")).rstrip()
            right = remove_section_prefix(current.get("text", "")).lstrip()

            if not left or not right:
                continue

            left_tail = left[-TAIL_CHARS:]
            right_head = right[:HEAD_CHARS]
            overlap = longest_suffix_prefix(left, right)

            last_char = left[-1]
            first_char = right[0]
            missing_terminal = not TERMINAL_RE.search(left_tail)
            lowercase_start = bool(LOWERCASE_START_RE.match(right_head))

            # Показываем потенциально проблемные места и все случаи,
            # где начало следующего фрагмента выглядит продолжением предложения.
            if missing_terminal or lowercase_start:
                candidate_pairs.append({
                    "source": source,
                    "previous_id": pm.get("chunk_index"),
                    "current_id": cm.get("chunk_index"),
                    "section": pm.get("section_path", ""),
                    "left_tail": left_tail,
                    "right_head": right_head,
                    "overlap": overlap,
                    "missing_terminal": missing_terminal,
                    "lowercase_start": lowercase_start,
                    "last_char": last_char,
                    "first_char": first_char,
                })

    print("=" * 76)
    print("ПРОВЕРКА ГРАНИЦ СОСЕДНИХ RAG-ФРАГМЕНТОВ")
    print("=" * 76)
    print(f"Всего фрагментов: {len(chunks)}")
    print(f"Проверено соседних пар paragraph: {checked_pairs}")
    print(f"Потенциально требующих просмотра пар: {len(candidate_pairs)}")
    print()

    if not candidate_pairs:
        print("Подозрительных границ по выбранным эвристикам не обнаружено.")
        return

    # Сначала выводим случаи, где следующий фрагмент начинается со строчной буквы.
    candidate_pairs.sort(
        key=lambda item: (
            not item["lowercase_start"],
            not item["missing_terminal"],
            -item["overlap"],
        )
    )

    for index, item in enumerate(candidate_pairs[:MAX_EXAMPLES], start=1):
        print("-" * 76)
        print(f"ПАРА {index}: {item['source']}")
        print(
            f"Фрагменты #{item['previous_id']} -> #{item['current_id']} | "
            f"Перекрытие: {item['overlap']} символов"
        )
        print(f"Раздел: {item['section']}")
        print(
            f"Предыдущий фрагмент заканчивается знаком предложения: "
            f"{not item['missing_terminal']}"
        )
        print(
            f"Следующий фрагмент начинается со строчной буквы: "
            f"{item['lowercase_start']}"
        )
        print("\nКОНЕЦ ПРЕДЫДУЩЕГО:")
        print(item["left_tail"])
        print("\nНАЧАЛО СЛЕДУЮЩЕГО:")
        print(item["right_head"])
        print()

    if len(candidate_pairs) > MAX_EXAMPLES:
        print(
            f"Показаны первые {MAX_EXAMPLES} из {len(candidate_pairs)} "
            "потенциальных случаев."
        )

    print()
    print("ВАЖНО: это эвристическая проверка, а не автоматическое доказательство")
    print("ошибки. Заголовки, списки, код и OCR могут завершаться без точки.")


if __name__ == "__main__":
    main()
