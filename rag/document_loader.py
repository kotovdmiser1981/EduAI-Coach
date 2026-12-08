
import json
from pathlib import Path

from docx import Document
from docx.document import Document as DocumentClass
from docx.table import Table
from docx.text.paragraph import Paragraph
from docx.oxml.text.paragraph import CT_P
from docx.oxml.table import CT_Tbl


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "knowledge_base" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "knowledge_base" / "processed"


def iter_block_items(parent):
    """Возвращает абзацы и таблицы в исходном порядке документа."""

    if isinstance(parent, DocumentClass):
        parent_element = parent.element.body
    else:
        parent_element = parent._tc

    for child in parent_element.iterchildren():
        if isinstance(child, CT_P):
            yield Paragraph(child, parent)
        elif isinstance(child, CT_Tbl):
            yield Table(child, parent)


def get_paragraph_metadata(paragraph):
    """Извлекает признаки форматирования абзаца."""

    runs = [
        run for run in paragraph.runs
        if run.text.strip()
    ]

    total_chars = sum(len(run.text) for run in runs)
    bold_chars = sum(
        len(run.text) for run in runs if run.bold is True
    )

    bold_ratio = (
        bold_chars / total_chars if total_chars else 0
    )

    font_sizes = [
        run.font.size.pt
        for run in runs
        if run.font.size is not None
    ]

    return {
        "style": paragraph.style.name if paragraph.style else None,
        "bold_ratio": round(bold_ratio, 2),
        "max_font_size_pt": max(font_sizes, default=None),
    }


def extract_document(docx_path):
    """Извлекает абзацы и таблицы, сохраняя их порядок."""

    document = Document(str(docx_path))
    records = []

    paragraph_index = 0

    for block_index, block in enumerate(
        iter_block_items(document)
    ):
        if isinstance(block, Paragraph):
            text = block.text.strip()

            if not text:
                continue

            paragraph_index += 1

            record = {
                "source": docx_path.name,
                "block_index": block_index,
                "paragraph_index": paragraph_index,
                "type": "paragraph",
                "text": text,
                "metadata": get_paragraph_metadata(block),
            }

        elif isinstance(block, Table):
            rows = [
                [cell.text.strip() for cell in row.cells]
                for row in block.rows
            ]

            if not any(
                cell.strip()
                for row in rows
                for cell in row
            ):
                continue

            record = {
                "source": docx_path.name,
                "block_index": block_index,
                "type": "table",
                "rows": rows,
                "text": "\n".join(
                    " | ".join(row) for row in rows
                ),
                "metadata": {
                    "row_count": len(rows),
                    "column_count": max(
                        (len(row) for row in rows),
                        default=0,
                    ),
                },
            }

        records.append(record)

    return records


def main():
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    docx_files = sorted(
        path for path in RAW_DIR.glob("*.docx")
        if not path.name.startswith("~$")
    )

    if not docx_files:
        print(f"Документы DOCX не найдены: {RAW_DIR}")
        return

    total_records = 0

    for docx_path in docx_files:
        print(f"\nОбработка: {docx_path.name}")

        records = extract_document(docx_path)

        output_path = (
            PROCESSED_DIR / f"{docx_path.stem}.jsonl"
        )

        with output_path.open(
            "w",
            encoding="utf-8",
        ) as file:
            for record in records:
                file.write(
                    json.dumps(
                        record,
                        ensure_ascii=False,
                    ) + "\n"
                )

        paragraphs = sum(
            record["type"] == "paragraph"
            for record in records
        )

        tables = sum(
            record["type"] == "table"
            for record in records
        )

        print(f"Абзацев: {paragraphs}")
        print(f"Таблиц: {tables}")
        print(f"Всего блоков: {len(records)}")
        print(f"Результат: {output_path}")

        total_records += len(records)

    print("\n===================================")
    print("Извлечение завершено")
    print(f"Обработано документов: {len(docx_files)}")
    print(f"Всего блоков: {total_records}")
    print(f"Папка результатов: {PROCESSED_DIR}")


if __name__ == "__main__":
    main()