import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from app.config import OPENAI_API_KEY, EMBEDDING_MODEL, validate_config
from langchain_openai import OpenAIEmbeddings
from langchain_chroma import Chroma


VECTOR_DB_DIR = BASE_DIR / "vector_db" / "chroma_db"
COLLECTION_NAME = "eduai_course"

QUESTIONS = [
    "Что такое zero-shot prompting и чем он отличается от few-shot prompting?",
    "Как параметры temperature и top_p влияют на генерацию ответов языковой модели?",
    "Для чего используется n8n и как с его помощью создавать автоматизированные сценарии?",
]


def main():
    validate_config()

    embeddings = OpenAIEmbeddings(
        model=EMBEDDING_MODEL,
        api_key=OPENAI_API_KEY,
    )

    vector_store = Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=embeddings,
        persist_directory=str(VECTOR_DB_DIR),
    )

    print("=" * 70)
    print("ТЕСТ СЕМАНТИЧЕСКОГО ПОИСКА EDUAI COACH")
    print("=" * 70)
    print("Записей в базе:", vector_store._collection.count())

    for number, question in enumerate(QUESTIONS, start=1):
        print("\n" + "=" * 70)
        print(f"ВОПРОС {number}: {question}")
        print("=" * 70)

        results = vector_store.similarity_search_with_score(
            question,
            k=3,
        )

        for rank, (document, distance) in enumerate(results, start=1):
            metadata = document.metadata

            print(f"\nРезультат {rank}")
            print(f"Модуль: {metadata.get('module', 'не указан')}")
            print(f"Раздел: {metadata.get('section_path', 'не указан')}")
            print(f"Источник: {metadata.get('source', 'не указан')}")
            print(f"Расстояние: {distance:.4f}")
            print("Фрагмент:")
            print(document.page_content[:700])

    print("\n" + "=" * 70)
    print("ТЕСТ ПОИСКА ЗАВЕРШЁН")
    print("=" * 70)


if __name__ == "__main__":
    main()
