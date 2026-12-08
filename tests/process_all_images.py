
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from rag.ocr_processor import process_catalog


def main():
    print("=" * 70)
    print("ПОЛНАЯ ОБРАБОТКА ИЗОБРАЖЕНИЙ EDUAI COACH")
    print("=" * 70)

    print("Всего изображений в каталоге: 816")
    print("Режим OCR: PSM 11 с резервным PSM 6")
    print("Языки: rus+eng")
    print("Ограничение количества: отсутствует")
    print()

    process_catalog(limit=None)

    print("\nОбработка каталога завершена.")


if __name__ == "__main__":
    main()
