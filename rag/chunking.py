import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
INPUT_PATH = PROJECT_ROOT / "knowledge_base" / "processed" / "course_corpus_clean.jsonl"
OUTPUT_PATH = PROJECT_ROOT / "knowledge_base" / "processed" / "course_chunks.jsonl"
REPORT_PATH = PROJECT_ROOT / "knowledge_base" / "processed" / "chunking_report.json"

TARGET_CHARS = 1800
OVERLAP_CHARS = 250
MIN_CHUNK_CHARS = 120

MODULE_RE = re.compile(r"^МОДУЛЬ\s+\d+\b", re.IGNORECASE)
LESSON_RE = re.compile(r"^(?:Урок\s+\d+[а-яa-z]?|PE[a-z]?\d+\.)", re.IGNORECASE)
NUMBERED_RE = re.compile(r"^\d+(?:\.\d+)*[.)]?\s+\S")
HAS_ALNUM_RE = re.compile(r"[A-Za-zА-Яа-яЁё0-9]")
SENTENCE_END_RE = re.compile(r"""[.!?…]+[»”"')\]]*(?:[ \t]+|(?=\n)|$)""")

FENCE_RE = re.compile(r"(?m)^[ \t]*(```|~~~)[^\n]*\n.*?^[ \t]*\1[ \t]*$", re.DOTALL | re.MULTILINE)

KNOWN_SECTION_HEADINGS = {
    "теория на сегодня",
    "что мы умеем",
    "результат дня",
    "практика",
    "итоги урока",
    "итоги",
    "подведем итоги",
    "подведём итоги",
}
NON_SECTION_LABELS = {
    "эксперт модуля:",
    "эксперт:",
    "автор модуля:",
}

CODE_LINE_RE = re.compile(
    r"""^\s*(?:
        (?:async\s+)?(?:def|class)\s+\w+|
        (?:from|import)\s+[\w.*]+|
        (?:if|elif|else|for|while|try|except|finally|with|return|yield|raise|pass|break|continue)\b|
        (?:@[\w.]+)|
        (?:await\s+|return\s+|print\s*\(|raise\s+)|
        (?:[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\s*(?:=|\+=|-=)|
        (?:[-*]\s+[\w.-]+\s*=)|
        (?:[A-Za-z_][\w.-]*\s*:\s*[^:]+)|
        (?:\$\s+\S+|PS\s+[>])|
        (?:pip\s+install|python(?:\s+-m)?\s+|docker\s+|uvicorn\s+|npm\s+|git\s+)
    )""",
    re.VERBOSE | re.IGNORECASE,
)
CODE_SIGNAL_RE = re.compile(
    r"\b(?:FastAPI|BaseModel|JSONResponse|HTTPException|client\.|app\.|response\.|"
    r"asyncio|requests\.|os\.getenv|os\.environ|json\.loads|json\.dumps|"
    r"temperature\s*=|model\s*=|api_key\s*=|peer_id\s*=|"
    r"traefik\.|docker-compose|requirements\.txt|\.env)\b",
    re.IGNORECASE,
)


def read_jsonl(path):
    with path.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if line.strip():
                try:
                    yield json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"Ошибка JSON в строке {line_number}: {exc}"
                    ) from exc


def normalize_prose(value):
    """Нормализует обычный текст, сохраняя переносы и отступы в коде."""
    text = str(value or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = []
    for line in text.split("\n"):
        if not line.strip():
            continue
        # Отступы и формат строк кода сохраняем: они могут быть значимы
        # для Python, YAML и конфигурационных примеров.
        if line[:1].isspace() or is_code_line(line) or "{" in line or "}" in line:
            lines.append(line.rstrip())
        else:
            lines.append(re.sub(r"[ \t]+", " ", line).strip())
    return "\n".join(lines).strip()


def clean_text(value):
    """Совместимость с предыдущей версией: компактный текст без лишних пробелов."""
    return re.sub(r"\s+", " ", str(value or "")).strip()


def detect_heading(record):
    if record.get("record_type", "paragraph") != "paragraph":
        return None

    text = clean_text(record.get("text"))
    if not text or len(text) > 180 or not HAS_ALNUM_RE.search(text):
        return None

    lower = text.casefold().strip()
    if lower in NON_SECTION_LABELS:
        return None

    metadata = record.get("metadata") or {}
    try:
        bold_ratio = float(metadata.get("bold_ratio") or 0)
        font_size = float(metadata.get("max_font_size_pt") or 0)
    except (TypeError, ValueError):
        bold_ratio, font_size = 0.0, 0.0

    if MODULE_RE.match(text):
        return 1, text
    if LESSON_RE.match(text):
        return 2, text
    if NUMBERED_RE.match(text) and (bold_ratio >= 0.65 or font_size >= 16):
        return 3, text
    if lower in KNOWN_SECTION_HEADINGS and (
        bold_ratio >= 0.5 or font_size >= 14
    ):
        return 4, text
    if font_size >= 18 and bold_ratio >= 0.65:
        return 3, text
    return None


def format_table(record):
    rows = record.get("rows") or []
    if rows:
        return "\n".join(
            " | ".join(normalize_prose(cell) for cell in row) for row in rows
        )
    return normalize_prose(record.get("text"))


def sentence_spans(text):
    spans = []
    start = 0
    for match in SENTENCE_END_RE.finditer(text):
        end = match.end()
        if end > start and text[start:end].strip():
            spans.append((start, end))
            start = end
    if start < len(text) and text[start:].strip():
        spans.append((start, len(text)))
    if not spans and text.strip():
        spans.append((0, len(text)))
    return spans


def split_long_sentence(sentence, max_chars):
    """Аварийный split только для одного предложения длиннее лимита."""
    sentence = sentence.strip()
    if len(sentence) <= max_chars:
        return [sentence]

    parts = []
    start = 0
    while start < len(sentence):
        end = min(start + max_chars, len(sentence))
        if end < len(sentence):
            floor = start + int(max_chars * 0.65)
            candidates = [
                sentence.rfind(" ", floor, end),
                sentence.rfind("\t", floor, end),
            ]
            cut = max(candidates)
            if cut > start:
                end = cut
        piece = sentence[start:end].strip()
        if piece:
            parts.append(piece)
        if end >= len(sentence):
            break
        start = end
        while start < len(sentence) and sentence[start].isspace():
            start += 1
    return parts


def split_text_units(text, max_chars):
    units = []
    for start, end in sentence_spans(text):
        sentence = text[start:end].strip()
        if not sentence:
            continue
        if len(sentence) <= max_chars:
            units.append(sentence)
        else:
            units.extend(split_long_sentence(sentence, max_chars))
    return units


def looks_like_json_value(value):
    value = value.strip()
    if len(value) < 2 or value[0] not in "{[":
        return False
    try:
        json.loads(value)
        return True
    except (json.JSONDecodeError, TypeError):
        return False


def find_balanced_json_spans(text):
    """
    Находит валидные JSON-объекты/массивы внутри текста.
    Сканер учитывает кавычки и экранирование, поэтому фигурные скобки
    внутри строк не считаются структурными.
    """
    spans = []
    i = 0
    while i < len(text):
        if text[i] not in "{[":
            i += 1
            continue

        stack = []
        in_string = False
        escaped = False
        end = None

        for j in range(i, len(text)):
            char = text[j]
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    in_string = False
                continue

            if char == '"':
                in_string = True
            elif char in "{[":
                stack.append(char)
            elif char in "}]":
                if not stack:
                    break
                opener = stack.pop()
                if (opener, char) not in {("{", "}"), ("[", "]")}:
                    break
                if not stack:
                    end = j + 1
                    break

        if end is not None:
            candidate = text[i:end]
            json_like = bool(
                re.search(r'"[^"\\n]+"\\s*:', candidate)
                and candidate[0] in "{["
            )
            if looks_like_json_value(candidate) or json_like:
                spans.append((i, end, candidate))
                i = end
                continue
        i += 1

    # Оставляем внешние spans, вложенные элементы отдельно не дублируем.
    result = []
    last_end = -1
    for start, end, value in spans:
        if start >= last_end:
            result.append((start, end, value))
            last_end = end
    return result


def json_to_retrieval_units(value, max_chars):
    """
    Сохраняет JSON целиком, если он помещается. Большой объект/массив
    раскладывает на валидные JSON-фрагменты по верхнеуровневым элементам.
    """
    compact = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if len(compact) <= max_chars:
        return [compact]

    if isinstance(value, dict):
        entries = [(key, item) for key, item in value.items()]
        wrapper = lambda key, item: json.dumps(
            {key: item}, ensure_ascii=False, separators=(",", ":")
        )
    elif isinstance(value, list):
        entries = list(enumerate(value))
        wrapper = lambda index, item: json.dumps(
            [item], ensure_ascii=False, separators=(",", ":")
        )
    else:
        return split_long_sentence(compact, max_chars)

    units = []
    current = []
    current_len = 2  # {}
    opening, closing = ("{", "}") if isinstance(value, dict) else ("[", "]")

    for key, item in entries:
        serialized = (
            json.dumps(key, ensure_ascii=False) + ":" +
            json.dumps(item, ensure_ascii=False, separators=(",", ":"))
            if isinstance(value, dict)
            else json.dumps(item, ensure_ascii=False, separators=(",", ":"))
        )
        extra = len(serialized) + (1 if current else 0)

        if current and current_len + extra > max_chars:
            if isinstance(value, dict):
                units.append("{" + ",".join(current) + "}")
            else:
                units.append("[" + ",".join(current) + "]")
            current = []
            current_len = 2

        if len(serialized) + 2 <= max_chars:
            current.append(serialized)
            current_len += len(serialized) + (1 if len(current) > 1 else 0)
        else:
            # Очень крупное значение: сохраняем его как самостоятельный
            # валидный JSON-фрагмент, если возможно, иначе режем по словам.
            sub = wrapper(key, item)
            if len(sub) <= max_chars:
                units.append(sub)
            else:
                value_text = json.dumps(item, ensure_ascii=False)
                units.extend(split_long_sentence(value_text, max_chars))

    if current:
        if isinstance(value, dict):
            units.append("{" + ",".join(current) + "}")
        else:
            units.append("[" + ",".join(current) + "]")

    return units or [compact[:max_chars]]


def is_code_line(line):
    stripped = line.strip()
    if not stripped:
        return False
    return bool(CODE_LINE_RE.match(line) or CODE_SIGNAL_RE.search(line))


def extract_code_blocks(text):
    """
    Возвращает интервалы fenced-code и эвристически распознанных блоков кода.
    Блоки кода не смешиваются с обычным текстом при упаковке.
    """
    spans = []

    for match in FENCE_RE.finditer(text):
        spans.append((match.start(), match.end(), match.group(0), "code"))

    occupied = [(start, end) for start, end, _, _ in spans]
    lines = list(re.finditer(r".*(?:\n|$)", text))
    run_start = None
    run_end = None
    code_lines = 0

    def add_run():
        nonlocal run_start, run_end, code_lines
        if run_start is not None and run_end is not None and code_lines >= 2:
            if not any(
                not (run_end <= left or run_start >= right)
                for left, right in occupied
            ):
                value = text[run_start:run_end].strip()
                if value:
                    spans.append((run_start, run_end, value, "code"))
        run_start = None
        run_end = None
        code_lines = 0

    for line_match in lines:
        line = line_match.group(0)
        start, end = line_match.span()
        if any(start < right and end > left for left, right in occupied):
            add_run()
            continue

        if is_code_line(line):
            if run_start is None:
                run_start = start
            run_end = end
            code_lines += 1
        elif not line.strip() and run_start is not None:
            # Пустые строки допускаются внутри короткого блока кода.
            run_end = end
        else:
            add_run()
    add_run()

    spans.sort(key=lambda item: item[0])
    merged = []
    for span in spans:
        if merged and span[0] < merged[-1][1]:
            if span[3] == "code" and merged[-1][3] == "code":
                old = merged[-1]
                merged[-1] = (
                    old[0],
                    max(old[1], span[1]),
                    text[old[0]:max(old[1], span[1])].strip(),
                    "code",
                )
            continue
        merged.append(span)
    return merged


def classify_content_units(text, max_chars):
    """
    Делит текст на последовательность units: prose, JSON и code.
    Валидные JSON-структуры извлекаются раньше обычного предложения.
    """
    text = str(text or "").strip()
    if not text:
        return []

    code_spans = extract_code_blocks(text)
    json_spans = find_balanced_json_spans(text)

    special = []
    for start, end, value, kind in code_spans:
        special.append((start, end, value, kind))

    for start, end, value in json_spans:
        if any(start < right and end > left for left, right, _, _ in special):
            continue
        special.append((start, end, value, "json"))

    special.sort(key=lambda item: item[0])

    units = []
    cursor = 0

    def append_prose(value):
        value = value.strip()
        if not value:
            return
        for sentence in split_text_units(value, max_chars):
            units.append((sentence, "prose"))

    for start, end, value, kind in special:
        if start < cursor:
            continue
        append_prose(text[cursor:start])
        if kind == "json":
            try:
                parsed = json.loads(value)
                for piece in json_to_retrieval_units(parsed, max_chars):
                    units.append((piece, "json"))
            except json.JSONDecodeError:
                units.append((value, "code"))
        else:
            units.append((value, "code"))
        cursor = end

    append_prose(text[cursor:])

    expanded = []
    for unit, kind in units:
        if len(unit) <= max_chars:
            expanded.append((unit, kind))
            continue

        if kind == "json":
            try:
                parsed = json.loads(unit)
                pieces = json_to_retrieval_units(parsed, max_chars)
                expanded.extend((piece, "json") for piece in pieces)
            except json.JSONDecodeError:
                expanded.extend((piece, "code") for piece in split_code_block(unit, max_chars))
        elif kind == "code":
            expanded.extend((piece, "code") for piece in split_code_block(unit, max_chars))
        else:
            expanded.extend((piece, "prose") for piece in split_long_sentence(unit, max_chars))

    return expanded


def split_code_block(code, max_chars):
    """
    Разбивает длинный код по строкам/пустым строкам, а не посреди строки.
    По возможности держит вместе функции/классы; отдельная слишком длинная
    строка делится только по границе пробела.
    """
    code = code.strip()
    if len(code) <= max_chars:
        return [code]

    lines = code.splitlines()
    pieces = []
    current = []

    def flush():
        if current:
            value = "\n".join(current).strip()
            if value:
                pieces.append(value)
            current.clear()

    for line in lines:
        if len(line) > max_chars:
            flush()
            pieces.extend(split_long_sentence(line, max_chars))
            continue

        candidate = "\n".join(current + [line])
        if current and len(candidate) > max_chars:
            flush()
        current.append(line)

    flush()
    return pieces


def pack_units(units, target, overlap):
    """
    Упаковывает целые смысловые units. Перекрытие переносит только целые
    units: предложения, кодовые блоки или валидные JSON-фрагменты.
    """
    if not units:
        return []

    result = []
    start = 0

    while start < len(units):
        end = start
        current_length = 0

        while end < len(units):
            unit_text, _kind = units[end]
            separator = 2 if end > start else 0
            proposed = current_length + separator + len(unit_text)

            if proposed > target and end > start:
                break

            if proposed > target and end == start:
                # Страховка: ни один unit не должен превышать лимит.
                subpieces = split_code_block(unit_text, target)
                if len(subpieces) > 1:
                    units[start:start + 1] = [(piece, _kind) for piece in subpieces]
                    continue
                unit_text = unit_text[:target]
                units[start] = (unit_text, _kind)

            current_length += separator + len(units[end][0])
            end += 1

        piece = "\n\n".join(unit[0] for unit in units[start:end]).strip()
        if piece:
            result.append(piece)

        if end >= len(units):
            break

        # В overlap попадают только целые соседние units.
        next_start = end
        overlap_length = 0
        while next_start > start:
            candidate = len(units[next_start - 1][0])
            separator = 2 if overlap_length else 0
            if overlap_length + separator + candidate > overlap:
                break
            overlap_length += separator + candidate
            next_start -= 1

        # Если последняя единица слишком велика для overlap, не делим её.
        # Следующий фрагмент обязан содержать хотя бы одну новую unit,
        # иначе короткий фрагмент, целиком помещающийся в overlap, зациклится.
        if next_start <= start:
            next_start = min(start + 1, end)
        start = next_start

    return result


def split_long_text(text, target=TARGET_CHARS, overlap=OVERLAP_CHARS):
    units = classify_content_units(text, target)
    return pack_units(units, target, overlap)


def unique_records(records):
    result = []
    seen = set()
    for record in records:
        record_id = str(record.get("record_id") or "")
        if record_id and record_id not in seen:
            seen.add(record_id)
            result.append(record)
    return result


def make_chunk(source, module, section_path, records, text, chunk_index):
    text = text.strip()
    if not text:
        return None

    records = unique_records(records)
    block_indexes = [
        int(r["block_index"])
        for r in records
        if r.get("block_index") is not None
    ]
    record_ids = [
        str(r["record_id"]) for r in records if r.get("record_id")
    ]
    record_types = sorted({
        str(r.get("record_type", "paragraph")) for r in records
    })

    identity = (
        f"{source}|{chunk_index}|"
        f"{min(block_indexes) if block_indexes else -1}|"
        f"{max(block_indexes) if block_indexes else -1}|{text}"
    )
    chunk_id = hashlib.sha256(identity.encode("utf-8")).hexdigest()

    return {
        "chunk_id": chunk_id,
        "text": text,
        "metadata": {
            "source": str(source or ""),
            "module": str(module or ""),
            "section_path": " > ".join(section_path),
            "start_block_index": min(block_indexes) if block_indexes else -1,
            "end_block_index": max(block_indexes) if block_indexes else -1,
            "chunk_index": chunk_index,
            "char_count": len(text),
            "record_count": len(record_ids),
            "record_types": ",".join(record_types),
            "record_ids": json.dumps(record_ids, ensure_ascii=False),
            "has_table": "table" in record_types,
            "has_ocr": "image_ocr" in record_types,
        },
    }


def tail_complete_units(segments, tail_chars):
    """
    Для межбуферного overlap берёт целые последние предложения/параграфы.
    Если последний сегмент похож на код, переносит его целиком только когда
    он помещается в overlap. Не отрезает произвольный хвост строки.
    """
    selected = []
    total = 0

    for text, record in reversed(segments):
        value = normalize_prose(text)
        if not value:
            continue

        if is_code_line(value) or "{" in value or "[" in value:
            candidates = [value] if len(value) <= tail_chars else []
        else:
            candidates = split_text_units(value, tail_chars)
            # Если сегмент содержит несколько предложений, сохраняем хвостовые.
            tail = []
            tail_len = 0
            for sentence in reversed(candidates):
                extra = len(sentence) + (2 if tail else 0)
                if total + tail_len + extra > tail_chars:
                    break
                tail.insert(0, sentence)
                tail_len += extra
            candidates = tail

        if not candidates:
            break

        value = "\n\n".join(candidates)
        extra = len(value) + (2 if selected else 0)
        if total + extra > tail_chars:
            break

        selected.insert(0, (value, record))
        total += extra

    return selected


def main():
    if not INPUT_PATH.exists():
        raise FileNotFoundError(f"Не найден очищенный корпус: {INPUT_PATH}")

    source_records = list(read_jsonl(INPUT_PATH))
    source_records.sort(
        key=lambda r: (
            str(r.get("source", "")),
            int(r.get("block_index") or 0),
            str(r.get("record_id", "")),
        )
    )

    chunks = []
    per_source_index = defaultdict(int)
    source_counts = Counter()
    chunk_lengths = []
    record_type_counts = Counter()
    content_type_counts = Counter()

    current_source = None
    current_module = None
    section_path = []
    buffer_segments = []
    pending_heading_records = []

    def next_chunk(body_text, records):
        body_text = body_text.strip()
        if not body_text:
            return

        section_label = " > ".join(section_path)
        prefix = f"Раздел: {section_label}\n\n" if section_label else ""
        body_limit = TARGET_CHARS - len(prefix)

        if body_limit <= 0:
            raise ValueError(
                "Путь раздела длиннее целевого размера фрагмента: "
                f"{len(prefix)} символов"
            )

        pieces = split_long_text(
            body_text,
            target=body_limit,
            overlap=OVERLAP_CHARS,
        )

        key = current_source or "unknown"
        for piece in pieces:
            full_text = f"{prefix}{piece}" if prefix else piece
            if len(full_text) > TARGET_CHARS:
                raise AssertionError(
                    f"Фрагмент превышает лимит: {len(full_text)} символов"
                )

            per_source_index[key] += 1
            chunk = make_chunk(
                current_source,
                current_module,
                list(section_path),
                records,
                full_text,
                per_source_index[key],
            )
            if chunk:
                chunks.append(chunk)
                source_counts[current_source or "unknown"] += 1
                chunk_lengths.append(len(chunk["text"]))
                for kind in chunk["metadata"]["record_types"].split(","):
                    if kind:
                        record_type_counts[kind] += 1
                # Классификация содержимого нужна для отчёта, но не влияет
                # на метаданные исходных типов paragraph/image_ocr/table.
                for _unit, content_kind in classify_content_units(piece, body_limit):
                    content_type_counts[content_kind] += 1

    def segment_text_length(segments):
        if not segments:
            return 0
        return sum(len(text) for text, _ in segments) + 2 * (len(segments) - 1)

    def flush_buffer(keep_overlap=False):
        nonlocal buffer_segments, pending_heading_records

        body_text = "\n\n".join(
            normalize_prose(text) for text, _ in buffer_segments if normalize_prose(text)
        ).strip()

        if not body_text:
            return

        content_records = [record for _, record in buffer_segments]
        all_records = unique_records(pending_heading_records + content_records)
        next_chunk(body_text, all_records)
        pending_heading_records = []

        if keep_overlap and OVERLAP_CHARS > 0:
            buffer_segments = tail_complete_units(
                buffer_segments,
                OVERLAP_CHARS,
            )
        else:
            buffer_segments = []

    def flush_pending_headings():
        nonlocal pending_heading_records
        if not pending_heading_records:
            return
        label = " > ".join(section_path)
        body = f"Заголовок раздела: {label}" if label else "Заголовок раздела"
        next_chunk(body, pending_heading_records)
        pending_heading_records = []

    for record in source_records:
        source = record.get("source", "")
        module = record.get("module", "")

        if source != current_source:
            flush_buffer()
            flush_pending_headings()
            current_source = source
            current_module = module
            section_path = []
            buffer_segments = []
            pending_heading_records = []

        record_type = record.get("record_type", "paragraph")
        raw_text = record.get("text")
        text = normalize_prose(raw_text)

        if record_type == "paragraph":
            heading = detect_heading(record)
            if heading:
                flush_buffer()
                level, heading_text = heading
                section_path = section_path[:level - 1]
                section_path.append(heading_text)
                pending_heading_records.append(record)
                continue

            if not text:
                continue

            section_prefix_length = len(
                f"Раздел: {' > '.join(section_path)}\n\n"
            ) if section_path else 0
            body_limit = max(1, TARGET_CHARS - section_prefix_length)

            candidate_length = (
                segment_text_length(buffer_segments)
                + (2 if buffer_segments else 0)
                + len(text)
            )
            if buffer_segments and candidate_length > body_limit:
                flush_buffer(keep_overlap=True)

            buffer_segments.append((text, record))

            # Большой абзац обрабатывается content-aware splitter отдельно.
            if len(text) > body_limit:
                flush_buffer()
            continue

        # OCR и таблицы не меняют section_path и обрабатываются отдельно.
        flush_buffer()
        special_text = format_table(record) if record_type == "table" else text
        if special_text:
            next_chunk(special_text, pending_heading_records + [record])
            pending_heading_records = []

    flush_buffer()
    flush_pending_headings()

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", encoding="utf-8") as file:
        for chunk in chunks:
            file.write(json.dumps(chunk, ensure_ascii=False) + "\n")

    lengths_sorted = sorted(chunk_lengths)

    def percentile(values, fraction):
        if not values:
            return 0
        index = min(len(values) - 1, round((len(values) - 1) * fraction))
        return values[index]

    report = {
        "input_file": str(INPUT_PATH.relative_to(PROJECT_ROOT)),
        "output_file": str(OUTPUT_PATH.relative_to(PROJECT_ROOT)),
        "source_records": len(source_records),
        "chunks_created": len(chunks),
        "target_chars_including_section": TARGET_CHARS,
        "overlap_chars": OVERLAP_CHARS,
        "split_strategy": "prose_by_sentences_code_by_blocks_json_by_valid_structures",
        "overlap_strategy": "whole_units_only_no_arbitrary_code_or_json_tail",
        "section_path_included_in_embedding_text": True,
        "heading_records_preserved_in_record_ids": True,
        "ocr_and_tables_do_not_change_section_path": True,
        "chunk_length_chars": {
            "min": min(chunk_lengths) if chunk_lengths else 0,
            "max": max(chunk_lengths) if chunk_lengths else 0,
            "average": round(sum(chunk_lengths) / len(chunk_lengths), 1)
            if chunk_lengths else 0,
            "median": percentile(lengths_sorted, 0.5),
            "p90": percentile(lengths_sorted, 0.9),
        },
        "chunks_by_source": dict(source_counts),
        "record_type_occurrences_in_chunks": dict(record_type_counts),
        "content_unit_occurrences": dict(content_type_counts),
        "chunks_under_120_chars": sum(
            1 for n in chunk_lengths if n < MIN_CHUNK_CHARS
        ),
        "chunks_over_target": sum(1 for n in chunk_lengths if n > TARGET_CHARS),
    }

    REPORT_PATH.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    verified = list(read_jsonl(OUTPUT_PATH))
    assert len(verified) == len(chunks), "Число записей после сохранения не совпало"
    assert all(item.get("chunk_id") and item.get("text") for item in verified)
    assert all(len(item["text"]) <= TARGET_CHARS for item in verified), (
        "Обнаружен фрагмент больше целевого размера"
    )

    print("=" * 72)
    print("РАЗБИЕНИЕ КОРПУСА EDUAI COACH НА RAG-ФРАГМЕНТЫ")
    print("=" * 72)
    print(f"Исходных записей:             {len(source_records)}")
    print(f"Создано фрагментов:           {len(chunks)}")
    print(f"Целевой размер с разделом:    {TARGET_CHARS} символов")
    print(f"Перекрытие:                   до {OVERLAP_CHARS} символов")
    print("Обычный текст:                по предложениям")
    print("JSON:                         по валидным объектам/массивам")
    print("Код:                          по блокам и строкам")
    print("Перекрытие кода/JSON:         только целыми единицами")
    print("Заголовки включены в record_ids: Да")
    print("OCR и таблицы не меняют section_path: Да")
    print()

    print("Размеры фрагментов:")
    for key, value in report["chunk_length_chars"].items():
        print(f"  {key}: {value}")
    print()

    print("Фрагментов по документам:")
    for name, count in source_counts.items():
        print(f"  {name}: {count}")
    print()

    print("Типы исходных записей во фрагментах:")
    for name, count in record_type_counts.items():
        print(f"  {name}: {count}")
    print()

    print("Распознанные типы содержимого:")
    for name, count in content_type_counts.items():
        print(f"  {name}: {count}")
    print()

    print(
        f"Фрагментов короче {MIN_CHUNK_CHARS} символов: "
        f"{report['chunks_under_120_chars']}"
    )
    print(f"Фрагментов длиннее целевого размера: {report['chunks_over_target']}")
    print()
    print(f"Корпус фрагментов: {OUTPUT_PATH}")
    print(f"Отчёт:             {REPORT_PATH}")
    print("Контрольная проверка: успешно.")


if __name__ == "__main__":
    main()
