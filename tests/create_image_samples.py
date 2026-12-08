
import zipfile
import re
from pathlib import Path
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "knowledge_base" / "raw"
OUTPUT_DIR = (
    PROJECT_ROOT / "knowledge_base" / "processed"
    / "image_samples"
)

COLUMNS = 4
ROWS = 4
CELL_WIDTH = 360
CELL_HEIGHT = 280
THUMB_WIDTH = 330
THUMB_HEIGHT = 225


def natural_key(value):
    return [
        int(part) if part.isdigit() else part.lower()
        for part in re.split(r"(\d+)", value)
    ]


def select_samples(media_files, count=16):
    if len(media_files) <= count:
        return media_files

    indexes = [
        round(i * (len(media_files) - 1) / (count - 1))
        for i in range(count)
    ]

    return [media_files[index] for index in indexes]


def create_contact_sheet(docx_path):
    with zipfile.ZipFile(docx_path, "r") as archive:
        media_files = sorted(
            [
                name for name in archive.namelist()
                if name.startswith("word/media/")
                and not name.endswith("/")
            ],
            key=natural_key,
        )

        samples = select_samples(media_files)

        sheet = Image.new(
            "RGB",
            (COLUMNS * CELL_WIDTH, ROWS * CELL_HEIGHT),
            "white",
        )

        draw = ImageDraw.Draw(sheet)

        for index, media_name in enumerate(samples):
            data = archive.read(media_name)

            with Image.open(BytesIO(data)) as original:
                original.load()
                width, height = original.size

                image = original.convert("RGB")
                image.thumbnail((THUMB_WIDTH, THUMB_HEIGHT))

            column = index % COLUMNS
            row = index // COLUMNS

            x = column * CELL_WIDTH
            y = row * CELL_HEIGHT

            image_x = x + (CELL_WIDTH - image.width) // 2
            image_y = y + 8

            sheet.paste(image, (image_x, image_y))

            filename = Path(media_name).name
            label = f"{filename} | {width}x{height}"

            draw.text(
                (x + 10, y + THUMB_HEIGHT + 20),
                label,
                fill="black",
            )

        output_path = OUTPUT_DIR / (
            docx_path.stem + "_contact_sheet.png"
        )

        sheet.save(output_path)

        print(f"\nДокумент: {docx_path.name}")
        print(f"Всего изображений: {len(media_files)}")
        print(f"Образцов: {len(samples)}")
        print(f"Контактный лист: {output_path}")


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for docx_path in sorted(RAW_DIR.glob("*.docx")):
        create_contact_sheet(docx_path)

    print("\nСоздание контактных листов завершено.")


if __name__ == "__main__":
    main()