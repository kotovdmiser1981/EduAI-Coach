import json
import sys
from pathlib import Path

# Добавляем корень проекта в пути импорта
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from app.config import (
    OPENAI_API_KEY,
    EMBEDDING_MODEL,
    validate_config,
)
from langchain_openai import OpenAIEmbeddings
from langchain_chroma import Chroma
from langchain_core.documents import Document


CHUNKS_FILE = BASE_DIR / "knowledge_base" / "processed" / "course_chunks.jsonl"
VECTOR_DB_DIR = BASE_DIR / "vector_db" / "chroma_db"
COLLECTION_NAME = "eduai_course"

BATCH_SIZE = 50


def load_chunks():
    """Загружает и проверяет подготовленные чанки."""
    chunks = []

    with CHUNKS_FILE.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue

            try:
                chunk = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"Ошибка JSON в строке {line_number}: {error}"
                )

            chunk_id = chunk.get("chunk_id")
            content = chunk.get("text")
            metadata = chunk.get("metadata")

            if not chunk_id or not isinstance(chunk_id, str):
                raise ValueError(
                    f"Отсутствует корректный chunk_id, строка {line_number}"
                )

            if not content or not isinstance(content, str):
                raise ValueError(
                    f"Пустой или некорректный текст, строка {line_number}"
                )

            if not isinstance(metadata, dict):
                raise ValueError(
                    f"Некорректные метаданные, строка {line_number}"
                )

            chunks.append(chunk)

    ids = [chunk["chunk_id"] for chunk in chunks]

    if len(ids) != len(set(ids)):
        raise ValueError("Обнаружены повторяющиеся chunk_id.")

    return chunks


def prepare_metadata(metadata):
    """Преобразует метаданные в форматы, поддерживаемые ChromaDB."""
    result = {}

    for key, value in metadata.items():
        if value is None:
            continue

        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False)

        elif not isinstance(value, (str, int, float, bool)):
            value = str(value)

        result[key] = value

    return result


def main():
    print("=" * 65)
    print("СОЗДАНИЕ ВЕКТОРНОЙ БАЗЫ EDUAI COACH")
    print("=" * 65)

    validate_config()

    if not CHUNKS_FILE.exists():
        raise FileNotFoundError(
            f"Не найден файл чанков: {CHUNKS_FILE}"
        )

    chunks = load_chunks()
    total = len(chunks)

    print(f"Загружено чанков: {total}")
    print(f"Модель эмбеддингов: {EMBEDDING_MODEL}")
    print(f"Пакет: {BATCH_SIZE}")
    print(f"Папка базы: {VECTOR_DB_DIR}")

    embeddings = OpenAIEmbeddings(
        model=EMBEDDING_MODEL,
        api_key=OPENAI_API_KEY,
    )

    VECTOR_DB_DIR.mkdir(parents=True, exist_ok=True)

    vector_store = Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=embeddings,
        persist_directory=str(VECTOR_DB_DIR),
    )

    existing_count = vector_store._collection.count()

    if existing_count > total:
        raise RuntimeError(
            f"В коллекции уже {existing_count} записей, "
            f"а в исходном файле {total}. "
            "Остановлено во избежание некорректного смешивания данных."
        )

    documents = []
    ids = []

    for chunk in chunks:
        documents.append(
            Document(
                page_content=chunk["text"],
                metadata=prepare_metadata(chunk["metadata"]),
            )
        )
        ids.append(chunk["chunk_id"])

    print("\nНачинаю индексацию...")

    for start in range(0, total, BATCH_SIZE):
        end = min(start + BATCH_SIZE, total)

        vector_store.add_documents(
            documents=documents[start:end],
            ids=ids[start:end],
        )

        print(f"Обработано: {end} / {total}")

    final_count = vector_store._collection.count()

    print("\n" + "=" * 65)
    print("РЕЗУЛЬТАТ ИНДЕКСАЦИИ")
    print("=" * 65)
    print(f"Исходных чанков:       {total}")
    print(f"Записей в ChromaDB:    {final_count}")
    print(f"Коллекция:             {COLLECTION_NAME}")
    print(f"Модель:                {EMBEDDING_MODEL}")
    print(f"Путь:                  {VECTOR_DB_DIR}")

    if final_count != total:
        raise RuntimeError(
            "Количество записей в ChromaDB не совпадает "
            "с количеством исходных чанков."
        )

    print("\nИндексация завершена успешно.")


if __name__ == "__main__":
    main()
