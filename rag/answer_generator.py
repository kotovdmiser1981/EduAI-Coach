import re
import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from openai import OpenAI

from app.config import (
    OPENAI_API_KEY,
    OPENAI_MODEL,
    validate_config,
)
from app.database import init_db, log_interaction
from rag.hybrid_retriever import HybridRetriever
from rag.context_validator import ContextValidator


PROMPT_FILE = BASE_DIR / "prompts" / "eduai_system_prompt.txt"

INSUFFICIENT_CONTEXT_MESSAGE = (
    "В найденных материалах курса недостаточно информации, "
    "чтобы дать достоверный ответ на этот вопрос."
)


class EduAICoach:
    """RAG-ассистент для изучения курса «Промпт-инжиниринг 3.0»."""

    def __init__(self, k: int = 5):
        validate_config()

        if not PROMPT_FILE.exists():
            raise FileNotFoundError(
                f"Не найден системный промпт: {PROMPT_FILE}"
            )

        if not isinstance(k, int) or k < 1:
            raise ValueError(
                "Параметр k должен быть положительным целым числом."
            )

        self.system_prompt = PROMPT_FILE.read_text(encoding="utf-8-sig")

        self.retriever = HybridRetriever()
        self.validator = ContextValidator()

        self.client = OpenAI(api_key=OPENAI_API_KEY)
        self.model = OPENAI_MODEL
        self.k = k

        # Инициализация журнала взаимодействий
        init_db()

    def group_sources(self, documents):
        """Объединяет фрагменты с одинаковыми документом и разделом."""

        groups = {}
        ordered_groups = []

        for document in documents:
            key = (
                document.get("source", "Не указан"),
                document.get("module", "Не указан"),
                document.get("section_path", "Не указан"),
            )

            if key not in groups:
                group = {
                    "source_id": len(ordered_groups) + 1,
                    "module": key[1],
                    "section_path": key[2],
                    "source": key[0],
                    "texts": [],
                }

                groups[key] = group
                ordered_groups.append(group)

            groups[key]["texts"].append(document.get("text", ""))

        return ordered_groups

    def build_context(self, source_groups):
        """Формирует контекст с уникальными источниками."""

        context_parts = []

        for group in source_groups:
            text = "\n\n".join(group["texts"])

            part = (
                f"[Источник {group['source_id']}]\n"
                f"Модуль: {group['module']}\n"
                f"Раздел: {group['section_path']}\n"
                f"Документ: {group['source']}\n"
                f"Текст:\n{text}"
            )

            context_parts.append(part)

        return "\n\n---\n\n".join(context_parts)

    def collect_sources(self, answer, source_groups):
        """Оставляет источники, на которые сослалась модель."""

        cited_ids = {
            int(number)
            for number in re.findall(
                r"\[Источник\s+(\d+)\]",
                answer,
                flags=re.IGNORECASE,
            )
        }

        return [
            {
                "source_id": group["source_id"],
                "module": group["module"],
                "section_path": group["section_path"],
                "source": group["source"],
            }
            for group in source_groups
            if group["source_id"] in cited_ids
        ]

    def save_interaction(
        self,
        question,
        result,
        difficulty_level,
        started_at,
    ):
        """Сохраняет результат работы ассистента в SQLite."""

        latency_ms = (time.perf_counter() - started_at) * 1000

        try:
            log_interaction(
                question=question,
                answer=result["answer"],
                difficulty_level=difficulty_level,
                sources=result["sources"],
                retrieved_count=result["retrieved_count"],
                context_sufficient=result["context_sufficient"],
                validation_reason=result["validation_reason"],
                latency_ms=latency_ms,
            )

        except Exception as error:
            print(
                f"Предупреждение: не удалось сохранить запрос в SQLite: "
                f"{error}"
            )

    def ask(
        self,
        question: str,
        difficulty_level: str = "Beginner",
    ):
        """Ищет контекст, проверяет его, генерирует и сохраняет ответ."""

        if not question or not question.strip():
            raise ValueError("Введите вопрос.")

        if difficulty_level not in ("Beginner", "Advanced"):
            raise ValueError(
                "Уровень сложности должен быть Beginner или Advanced."
            )

        question = question.strip()
        started_at = time.perf_counter()

        # Этап 1. Гибридный поиск
        documents = self.retriever.search(
            question=question,
            k=self.k,
        )

        if not documents:
            result = {
                "answer": INSUFFICIENT_CONTEXT_MESSAGE,
                "sources": [],
                "retrieved_count": 0,
                "unique_source_count": 0,
                "context_sufficient": False,
                "validation_reason": "Поиск не вернул фрагментов курса.",
            }

            self.save_interaction(
                question, result, difficulty_level, started_at
            )
            return result

        # Этап 2. Проверка достаточности контекста
        validation = self.validator.validate(
            question=question,
            documents=documents,
        )

        if not validation["sufficient"]:
            result = {
                "answer": INSUFFICIENT_CONTEXT_MESSAGE,
                "sources": [],
                "retrieved_count": len(documents),
                "unique_source_count": 0,
                "context_sufficient": False,
                "validation_reason": validation["reason"],
            }

            self.save_interaction(
                question, result, difficulty_level, started_at
            )
            return result

        # Этап 3. Группировка источников
        source_groups = self.group_sources(documents)
        context = self.build_context(source_groups)

        # Этап 4. Генерация ответа
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": self.system_prompt,
                },
                {
                    "role": "user",
                    "content": (
                        f"ВОПРОС ПОЛЬЗОВАТЕЛЯ:\n{question}\n\n"
                        f"УРОВЕНЬ СЛОЖНОСТИ:\n{difficulty_level}\n\n"
                        f"КОНТЕКСТ ИЗ БАЗЫ ЗНАНИЙ:\n{context}\n\n"
                        "Обязательные правила формирования ответа:\n"
                        "1. Используй только информацию, подтвержденную контекстом.\n"
                        "2. Не выдавай собственные примеры за примеры из учебных материалов.\n"
                        "3. Собственные иллюстрации обозначай как дополнительные примеры.\n"
                        "4. Каждое существенное утверждение, основанное на учебных материалах, "
                        "сопровождай ссылкой строго в формате [Источник N].\n"
                        "5. Используй только номера источников, которые присутствуют "
                        "в переданном контексте.\n"
                        "6. Если утверждение подтверждается источником 1, указывай именно "
                        "[Источник 1], а не название документа в свободной форме.\n"
                        "7. Не создавай отдельный раздел Источники со свободным перечислением "
                        "документов. Используй ссылки непосредственно в тексте ответа.\n"
                        "8. Не придумывай ссылки и не указывай источник, который не подтверждает "
                        "утверждение.\n"
                        "9. Если контекст не подтверждает часть ответа, прямо сообщи об этом.\n"
                        "10. Для Beginner используй понятные объяснения и раскрывай основные термины.\n"
                        "11. Для Advanced используй более подробное техническое объяснение.\n"
                        "12. В конце ответа добавь раздел Использованные источники и перечисли "
                        "там номера источников, на которые действительно ссылался, "
                        "например: [Источник 1].\n"
                    ),
                },
            ],
            temperature=0.2,
        )

        answer = response.choices[0].message.content or ""

        # Этап 5. Отбор использованных источников
        sources = self.collect_sources(answer, source_groups)

        result = {
            "answer": answer,
            "sources": sources,
            "retrieved_count": len(documents),
            "unique_source_count": len(source_groups),
            "context_sufficient": True,
            "validation_reason": validation["reason"],
        }

        # Этап 6. Журналирование
        self.save_interaction(
            question, result, difficulty_level, started_at
        )

        return result


if __name__ == "__main__":
    coach = EduAICoach(k=5)

    test_questions = [
        (
            "Что такое zero-shot prompting и чем он отличается "
            "от few-shot prompting?",
            "Beginner",
        ),
        (
            "Какой номер телефона службы поддержки OpenAI?",
            "Beginner",
        ),
        (
            "Какова столица Австралии?",
            "Advanced",
        ),
    ]

    for question, level in test_questions:
        print("\n" + "=" * 70)
        print("EDUAI COACH — RAG-ГЕНЕРАЦИЯ ОТВЕТА")
        print("=" * 70)

        print("\nВопрос:", question)
        print("Уровень:", level)

        result = coach.ask(
            question=question,
            difficulty_level=level,
        )

        print("\nПРОВЕРКА КОНТЕКСТА")
        print("-" * 70)
        print("Достаточность:", result["context_sufficient"])
        print("Обоснование:", result["validation_reason"])
        print("Найдено фрагментов:", result["retrieved_count"])

        print("\nОТВЕТ АССИСТЕНТА")
        print("-" * 70)
        print(result["answer"])

        print("\nИСПОЛЬЗОВАННЫЕ ИСТОЧНИКИ")
        print("-" * 70)

        if not result["sources"]:
            print("Источники не указаны.")
        else:
            for source in result["sources"]:
                print(f"[Источник {source['source_id']}]")
                print(f"Модуль: {source['module']}")
                print(f"Раздел: {source['section_path']}")
                print(f"Документ: {source['source']}")
                print()

    # Проверка истории взаимодействий
    from app.database import get_interactions

    history = get_interactions(limit=3)

    print("\n" + "=" * 70)
    print("ПОСЛЕДНИЕ ЗАПИСИ В SQLITE")
    print("=" * 70)

    for record in history:
        print(
            f"ID: {record['id']} | "
            f"Уровень: {record['difficulty_level']} | "
            f"Фрагментов: {record['retrieved_count']} | "
            f"Время: {record['latency_ms']:.2f} мс"
        )