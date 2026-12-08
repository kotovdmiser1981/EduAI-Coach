from pathlib import Path
from zipfile import ZipFile
import xml.etree.ElementTree as ET
import re

DOCX_DIR = Path(__file__).resolve().parents[1] / "knowledge_base" / "raw"

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
}

def tag(name):
    return f"{{{NS['w']}}}{name}"

def paragraph_info(paragraph):
    text = "".join(
        node.text or ""
        for node in paragraph.findall(".//w:t", NS)
    ).strip()

    if not text:
        return None

    runs = paragraph.findall(".//w:r", NS)
    bold_chars = 0
    total_chars = 0
    sizes = []

    for run in runs:
        run_text = "".join(
            node.text or ""
            for node in run.findall(".//w:t", NS)
        )

        if not run_text:
            continue

        total_chars += len(run_text)

        properties = run.find("w:rPr", NS)
        if properties is None:
            continue

        bold = properties.find("w:b", NS)
        if bold is not None and bold.get(tag("val"), "1") not in ("0", "false"):
            bold_chars += len(run_text)

        size = properties.find("w:sz", NS)
        if size is not None:
            try:
                sizes.append(int(size.get(tag("val"))) / 2)
            except (TypeError, ValueError):
                pass

    bold_ratio = bold_chars / total_chars if total_chars else 0
    max_size = max(sizes, default=0)

    return text, bold_ratio, max_size


heading_pattern = re.compile(
    r"^(МОДУЛЬ\s+\d+|Урок\s+\d+[а-яa-z]?|"
    r"\d+(?:\.\d+)*[.)]?\s+\S+)",
    re.IGNORECASE
)

for file_path in sorted(DOCX_DIR.glob("*.docx")):
    print("\n" + "=" * 75)
    print(f"ДОКУМЕНТ: {file_path.name}")

    with ZipFile(file_path) as archive:
        root = ET.fromstring(archive.read("word/document.xml"))
        body = root.find("w:body", NS)

        candidates = []
        paragraph_number = 0

        for element in body:
            if element.tag != tag("p"):
                continue

            paragraph_number += 1
            info = paragraph_info(element)

            if not info:
                continue

            text, bold_ratio, max_size = info

            # Более строгие признаки заголовков
            is_candidate = (
                bold_ratio >= 0.80
                or max_size >= 18
                or bool(heading_pattern.match(text))
            )

            # Исключаем слишком длинные абзацы
            if is_candidate and len(text) <= 180:
                candidates.append(
                    (paragraph_number, bold_ratio, max_size, text)
                )

        print(f"Всего абзацев: {paragraph_number}")
        print(f"Кандидатов в заголовки: {len(candidates)}")

        print("\nПЕРВЫЕ 60 КАНДИДАТОВ:")

        for number, bold, size, text in candidates:
            print(
                f"[Абзац {number}; жирный={bold:.0%}; "
                f"размер={size:g} pt] {text}"
            )
