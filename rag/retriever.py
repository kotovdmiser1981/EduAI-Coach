import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from app.config import OPENAI_API_KEY, EMBEDDING_MODEL, validate_config
from langchain_openai import OpenAIEmbeddings
from langchain_chroma import Chroma


VECTOR_DB_DIR = BASE_DIR / "vector_db" / "chroma_db"
COLLECTION_NAME = "eduai_course"


class CourseRetriever:
    """Поиск релевантных фрагментов в базе знаний EduAI Coach."""

    def __init__(self):
        validate_config()

        embeddings = OpenAIEmbeddings(
            model=EMBEDDING_MODEL,
            api_key=OPENAI_API_KEY,
        )

        self.vector_store = Chroma(
            collection_name=COLLECTION_NAME,
            embedding_function=embeddings,
            persist_directory=str(VECTOR_DB_DIR),
        )

        count = self.vector_store._collection.count()

        if count == 0:
            raise RuntimeError("Векторная база знаний пуста.")

    def search(self, question: str, k: int = 5):
        """
        Возвращает k наиболее релевантных фрагментов.

        Каждый результат содержит:
        - текст;
        - расстояние;
        - источник;
        - модуль;
        - раздел.
        """
        if not question or not question.strip():
            raise ValueError("Вопрос не должен быть пустым.")

        if not isinstance(k, int) or k < 1:
            raise ValueError("Параметр k должен быть положительным целым числом.")

        results = self.vector_store.similarity_search_with_score(
            question.strip(),
            k=k,
        )

        documents = []

        for document, distance in results:
            metadata = document.metadata

            documents.append({
                "text": document.page_content,
                "distance": float(distance),
                "source": metadata.get("source", "Не указан"),
                "module": metadata.get("module", "Не указан"),
                "section_path": metadata.get("section_path", "Не указан"),
                "chunk_id": document.id,
            })

        return documents


if __name__ == "__main__":
    retriever = CourseRetriever()

    question = "Что такое zero-shot prompting?"
    results = retriever.search(question, k=3)

    print("=" * 65)
    print("ПОИСК В БАЗЕ ЗНАНИЙ EDUAI COACH")
    print("=" * 65)
    print("Вопрос:", question)

    for index, result in enumerate(results, start=1):
        print(f"\nРезультат {index}")
        print("Модуль:", result["module"])
        print("Раздел:", result["section_path"])
        print("Источник:", result["source"])
        print("Расстояние:", round(result["distance"], 4))
        print("Текст:")
        print(result["text"][:600])
