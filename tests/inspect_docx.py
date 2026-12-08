from pathlib import Path
from zipfile import ZipFile
from collections import Counter
import xml.etree.ElementTree as ET

DOCX_DIR = Path(__file__).resolve().parents[1] / "knowledge_base" / "raw"

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
}

for file_path in sorted(DOCX_DIR.glob("*.docx")):
    print("\n" + "=" * 70)
    print(f"ФАЙЛ: {file_path.name}")
    print(f"РАЗМЕР: {file_path.stat().st_size / (1024 * 1024):.2f} MB")

    with ZipFile(file_path) as archive:
        files = archive.infolist()

        media = [
            item for item in files
            if item.filename.startswith("word/media/")
        ]

        total_media_size = sum(item.file_size for item in media)

        print(f"Количество элементов архива: {len(files)}")
        print(f"Количество медиафайлов: {len(media)}")
        print(f"Размер медиафайлов: {total_media_size / (1024 * 1024):.2f} MB")

        if "word/document.xml" not in archive.namelist():
            print("ОШИБКА: word/document.xml не найден")
            continue

        root = ET.fromstring(archive.read("word/document.xml"))

        paragraphs = root.findall(".//w:body/w:p", NS)
        tables = root.findall(".//w:body/w:tbl", NS)

        nonempty = []
        for paragraph in paragraphs:
            text = "".join(
                node.text or ""
                for node in paragraph.findall(".//w:t", NS)
            ).strip()

            if text:
                nonempty.append(text)

        headings = [
            paragraph for paragraph in paragraphs
            if paragraph.find(
                ".//w:pPr/w:pStyle[@w:val='Heading1']", NS
            ) is not None
        ]

        print(f"Количество абзацев: {len(paragraphs)}")
        print(f"Непустых абзацев: {len(nonempty)}")
        print(f"Количество таблиц: {len(tables)}")
        print(f"Абзацев со стилем Heading1: {len(headings)}")
        print(f"Количество символов текста: {sum(map(len, nonempty)):,}")

        print("\nПервые 5 непустых абзацев:")
        for text in nonempty[:5]:
            print("-", text[:250])
