import json
import re
import sys
from pathlib import Path

from rank_bm25 import BM25Okapi

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from rag.retriever import CourseRetriever


CHUNKS_FILE = BASE_DIR / "knowledge_base" / "processed" / "course_chunks.jsonl"


def tokenize(text: str) -> list[str]:
    """Разбивает русский и английский текст на нормализованные слова."""
    return re.findall(r"[a-z0-9_]+|[а-яё]+", text.casefold())


class HybridRetriever:
    """Гибридный поиск: ChromaDB + BM25 + Reciprocal Rank Fusion."""

    def __init__(self, rrf_constant: int = 60):
        if not CHUNKS_FILE.exists():
            raise FileNotFoundError(f"Не найден файл: {CHUNKS_FILE}")

        self.vector_retriever = CourseRetriever()
        self.rrf_constant = rrf_constant

        with CHUNKS_FILE.open("r", encoding="utf-8") as file:
            self.chunks = [
                json.loads(line)
                for line in file
                if line.strip()
            ]

        if not self.chunks:
            raise RuntimeError("Файл чанков пуст.")

        self.tokenized_corpus = [
            tokenize(chunk.get("text", ""))
            for chunk in self.chunks
        ]

        self.bm25 = BM25Okapi(self.tokenized_corpus)

        self.chunks_by_id = {
            chunk["chunk_id"]: chunk
            for chunk in self.chunks
        }

        print(f"BM25 загружен: {len(self.chunks)} чанков.")

    def search(
        self,
        question: str,
        k: int = 5,
        vector_k: int = 10,
        lexical_k: int = 10,
    ) -> list[dict]:

        if not question or not question.strip():
            raise ValueError("Вопрос не должен быть пустым.")

        if any(
            not isinstance(value, int) or value < 1
            for value in (k, vector_k, lexical_k)
        ):
            raise ValueError("Параметры k, vector_k и lexical_k должны быть положительными целыми числами.")

        question = question.strip()
        query_tokens = tokenize(question)

        if not query_tokens:
            raise ValueError("Вопрос не содержит слов для поиска.")

        # 1. Семантический поиск в ChromaDB
        vector_results = self.vector_retriever.search(
            question,
            k=vector_k,
        )

        # 2. Лексический поиск BM25
        bm25_scores = self.bm25.get_scores(query_tokens)

        lexical_indices = sorted(
            range(len(bm25_scores)),
            key=lambda index: bm25_scores[index],
            reverse=True,
        )[:lexical_k]

        # 3. Объединение результатов через RRF
        combined = {}

        for rank, result in enumerate(vector_results, start=1):
            chunk_id = result["chunk_id"]

            combined[chunk_id] = {
                "chunk": self.chunks_by_id[chunk_id],
                "vector_rank": rank,
                "bm25_rank": None,
                "distance": result["distance"],
                "bm25_score": None,
                "hybrid_score": 1 / (self.rrf_constant + rank),
            }

        for rank, index in enumerate(lexical_indices, start=1):
            score = float(bm25_scores[index])

            if score <= 0:
                continue

            chunk = self.chunks[index]
            chunk_id = chunk["chunk_id"]

            if chunk_id not in combined:
                combined[chunk_id] = {
                    "chunk": chunk,
                    "vector_rank": None,
                    "bm25_rank": rank,
                    "distance": None,
                    "bm25_score": score,
                    "hybrid_score": 0.0,
                }
            else:
                combined[chunk_id]["bm25_rank"] = rank
                combined[chunk_id]["bm25_score"] = score

            combined[chunk_id]["hybrid_score"] += (
                1 / (self.rrf_constant + rank)
            )

        # 4. Формирование итоговой выдачи
        ranked = sorted(
            combined.values(),
            key=lambda item: item["hybrid_score"],
            reverse=True,
        )

        results = []

        for item in ranked[:k]:
            chunk = item["chunk"]
            metadata = chunk.get("metadata", {})

            results.append({
                "chunk_id": chunk["chunk_id"],
                "text": chunk.get("text", ""),
                "source": metadata.get("source", "Не указан"),
                "module": metadata.get("module", "Не указан"),
                "section_path": metadata.get("section_path", "Не указан"),
                "distance": item["distance"],
                "bm25_score": item["bm25_score"],
                "vector_rank": item["vector_rank"],
                "bm25_rank": item["bm25_rank"],
                "hybrid_score": item["hybrid_score"],
            })

        return results


if __name__ == "__main__":
    retriever = HybridRetriever()

    questions = [
        "Что такое zero-shot prompting?",
        "Что такое few-shot prompting?",
        "Как работает temperature в LLM?",
        "Как создать автоматизированный сценарий в n8n?",
        "Какой номер телефона службы поддержки OpenAI?",
        "Какова столица Австралии?",
    ]

    for question in questions:
        print("\n" + "=" * 80)
        print("ВОПРОС:", question)

        results = retriever.search(question, k=5)

        for index, item in enumerate(results, start=1):
            print(
                f"\n{index}. RRF={item['hybrid_score']:.5f} | "
                f"Vector rank={item['vector_rank']} | "
                f"BM25 rank={item['bm25_rank']} | "
                f"Distance={item['distance']}"
            )
            print("Модуль:", item["module"])
            print("Раздел:", item["section_path"])
            print("Текст:", item["text"][:500].replace("\n", " "))
