
import json
from pathlib import Path, PurePosixPath
from collections import Counter
from io import BytesIO

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from docx.document import Document as DocumentClass
from docx.oxml.text.paragraph import CT_P
from docx.oxml.table import CT_Tbl
from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "knowledge_base" / "raw"
OUTPUT_DIR = PROJECT_ROOT / "knowledge_base" / "processed"

REPORT_PATH = OUTPUT_DIR / "image_references.jsonl"

RELATIONSHIP_NS = (
    "http://schemas.openxmlformats.org/"
    "officeDocument/2006/relationships"
)

IMAGE_REL_ATTRS = {
    f"{{{RELATIONSHIP_NS}}}embed",
    f"{{{RELATIONSHIP_NS}}}id",
}


def iter_block_items(parent):
    """Обходит абзацы и таблицы в исходном порядке."""

    if isinstance(parent, DocumentClass):
        parent_element = parent.element.body
    else:
        parent_element = parent._tc

    for child in parent_element.iterchildren():
        if isinstance(child, CT_P):
            yield Paragraph(child, parent)

        elif isinstance(child, CT_Tbl):
            yield Table(child, parent)


def get_image_references(paragraph):
    """Находит изображения, встроенные в абзац."""

    references = []

    for element in paragraph._p.iter():
        # DrawingML: обычные изображения Word.
        # VML: изображения старого формата Word.
        if not (
            element.tag.endswith("}blip")
            or element.tag.endswith("}imagedata")
        ):
            continue

        relationship_ids = [
            value
            for key, value in element.attrib.items()
            if key in IMAGE_REL_ATTRS
        ]

        for relationship_id in relationship_ids:
            if relationship_id not in paragraph.part.rels:
                references.append({
                    "relationship_id": relationship_id,
                    "filename": None,
                    "width": None,
                    "height": None,
                })
                continue

            relationship = paragraph.part.rels[relationship_id]

            if relationship.is_external:
                references.append({
                    "relationship_id": relationship_id,
                    "filename": relationship.target_ref,
                    "width": None,
                    "height": None,
                })
                continue

            target_part = relationship.target_part

            filename = PurePosixPath(
                str(target_part.partname)
            ).name

            width = None
            height = None

            try:
                with Image.open(
                    BytesIO(target_part.blob)
                ) as image:
                    width, height = image.size
            except Exception:
                pass

            references.append({
                "relationship_id": relationship_id,
                "filename": filename,
                "width": width,
                "height": height,
            })

    return references


def collect_paragraphs(parent, location="document", seen_cells=None):
    """Собирает абзацы, включая абзацы внутри таблиц."""

    if seen_cells is None:
        seen_cells = set()

    for block_index, block in enumerate(
        iter_block_items(parent)
    ):
        if isinstance(block, Paragraph):
            yield {
                "paragraph": block,
                "location": location,
                "block_index": block_index,
            }

        elif isinstance(block, Table):
            for row_index, row in enumerate(block.rows):
                for cell_index, cell in enumerate(row.cells):
                    cell_id = id(cell._tc)

                    # Защита от повторного обхода объединённых ячеек.
                    if cell_id in seen_cells:
                        continue

                    seen_cells.add(cell_id)

                    cell_location = (
                        f"{location}/table_{block_index + 1}"
                        f"/row_{row_index + 1}"
                        f"/cell_{cell_index + 1}"
                    )

                    yield from collect_paragraphs(
                        cell,
                        cell_location,
                        seen_cells,
                    )


def inspect_document(docx_path):
    document = Document(str(docx_path))

    paragraphs = list(
        collect_paragraphs(document)
    )

    records = []

    # Сначала собираем текст всех абзацев.
    paragraph_data = []

    for index, item in enumerate(paragraphs):
        paragraph = item["paragraph"]

        paragraph_data.append({
            "index": index,
            "text": paragraph.text.strip(),
            "location": item["location"],
            "block_index": item["block_index"],
            "images": get_image_references(paragraph),
        })

    # Затем связываем каждое изображение с контекстом.
    for index, item in enumerate(paragraph_data):
        if not item["images"]:
            continue

        previous_text = ""
        next_text = ""

        for previous in reversed(paragraph_data[:index]):
            if previous["text"]:
                previous_text = previous["text"]
                break

        for following in paragraph_data[index + 1:]:
            if following["text"]:
                next_text = following["text"]
                break

        for image in item["images"]:
            records.append({
                "source": docx_path.name,
                "paragraph_index": index + 1,
                "block_index": item["block_index"],
                "location": item["location"],
                "image_filename": image["filename"],
                "relationship_id": image["relationship_id"],
                "image_width": image["width"],
                "image_height": image["height"],
                "paragraph_text": item["text"],
                "previous_paragraph": previous_text,
                "next_paragraph": next_text,
            })

    return records


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    docx_files = sorted(RAW_DIR.glob("*.docx"))

    if not docx_files:
        print("DOCX-файлы не найдены.")
        return

    total_references = 0
    all_records = []

    for docx_path in docx_files:
        print("\n" + "=" * 75)
        print(f"ДОКУМЕНТ: {docx_path.name}")
        print("=" * 75)

        records = inspect_document(docx_path)

        unique_images = {
            record["image_filename"]
            for record in records
            if record["image_filename"]
        }

        locations = Counter(
            "Таблица" if "/table_" in record["location"]
            else "Основной текст"
            for record in records
        )

        print(f"Найдено ссылок на изображения: {len(records)}")
        print(f"Уникальных изображений: {len(unique_images)}")
        print(f"В основном тексте: {locations['Основной текст']}")
        print(f"В таблицах: {locations['Таблица']}")

        for record in records:
            all_records.append(record)

        total_references += len(records)

    with REPORT_PATH.open(
        "w",
        encoding="utf-8",
    ) as file:
        for record in all_records:
            file.write(
                json.dumps(
                    record,
                    ensure_ascii=False,
                ) + "\n"
            )

    print("\n" + "=" * 75)
    print("ОБЩИЙ ИТОГ")
    print("=" * 75)
    print(f"Обработано документов: {len(docx_files)}")
    print(f"Всего ссылок на изображения: {total_references}")
    print(f"Записей в отчёте: {len(all_records)}")
    print(f"Результат: {REPORT_PATH}")

    print("\nПервые 5 найденных связей:")

    for record in all_records[:5]:
        print(f"\nИзображение: {record['image_filename']}")
        print(f"Абзац: {record['paragraph_index']}")
        print(f"Расположение: {record['location']}")
        print(f"Текст: {record['paragraph_text'][:200]}")
        print(f"Перед ним: {record['previous_paragraph'][:150]}")
        print(f"После него: {record['next_paragraph'][:150]}")


if __name__ == "__main__":
    main()