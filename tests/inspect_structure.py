from pathlib import Path
from zipfile import ZipFile
from collections import Counter
import xml.etree.ElementTree as ET

DOCX_DIR = Path(__file__).resolve().parents[1] / "knowledge_base" / "raw"

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
}

def get_text(element):
    return "".join(
        node.text or ""
        for node in element.findall(".//w:t", NS)
    ).strip()

for file_path in sorted(DOCX_DIR.glob("*.docx")):
    print("\n" + "=" * 75)
    print(f"ДОКУМЕНТ: {file_path.name}")

    with ZipFile(file_path) as archive:
        # Получаем названия стилей Word
        style_names = {}

        if "word/styles.xml" in archive.namelist():
            styles_root = ET.fromstring(archive.read("word/styles.xml"))

            for style in styles_root.findall(".//w:style", NS):
                style_id = style.get(f"{{{NS['w']}}}styleId")
                name = style.find("w:name", NS)

                if style_id:
                    style_names[style_id] = (
                        name.get(f"{{{NS['w']}}}val")
                        if name is not None else style_id
                    )

        root = ET.fromstring(archive.read("word/document.xml"))

        paragraphs = root.findall(".//w:body/w:p", NS)

        style_counter = Counter()
        outline_counter = Counter()
        samples = []

        for paragraph in paragraphs:
            text = get_text(paragraph)

            if not text:
                continue

            p_style = paragraph.find("w:pPr/w:pStyle", NS)
            style_id = (
                p_style.get(f"{{{NS['w']}}}val")
                if p_style is not None else "Normal/Без стиля"
            )

            style_name = style_names.get(style_id, style_id)
            style_counter[style_name] += 1

            outline = paragraph.find("w:pPr/w:outlineLvl", NS)
            if outline is not None:
                outline_counter[outline.get(f"{{{NS['w']}}}val")] += 1

            if len(samples) < 15:
                samples.append((style_name, text[:180]))

        print("\nТОП-15 СТИЛЕЙ АБЗАЦЕВ:")
        for name, count in style_counter.most_common(15):
            print(f"{name}: {count}")

        print("\nУРОВНИ ЗАГОЛОВКОВ (outlineLvl):")
        print(dict(outline_counter) if outline_counter else "Не обнаружены")

        print("\nПРИМЕРЫ АБЗАЦЕВ:")
        for style, text in samples:
            print(f"[{style}] {text}")

        tables = root.findall(".//w:body/w:tbl", NS)

        print(f"\nТАБЛИЦЫ: {len(tables)}")

        for index, table in enumerate(tables[:3], start=1):
            print(f"\nТаблица {index}:")

            for row in table.findall(".//w:tr", NS)[:5]:
                cells = [
                    get_text(cell)
                    for cell in row.findall("w:tc", NS)
                ]
                print(" | ".join(cells)[:400])

        media = [
            name for name in archive.namelist()
            if name.startswith("word/media/")
        ]

        extensions = Counter(
            Path(name).suffix.lower() or "(без расширения)"
            for name in media
        )

        print("\nФОРМАТЫ ИЗОБРАЖЕНИЙ:")
        print(dict(extensions))
