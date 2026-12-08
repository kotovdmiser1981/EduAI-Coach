import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from openai import OpenAI
from app.config import OPENAI_API_KEY, OPENAI_MODEL, validate_config


class ContextValidator:
    """Проверяет, достаточно ли найденного контекста для ответа."""

    def __init__(self):
        validate_config()
        self.client = OpenAI(api_key=OPENAI_API_KEY)
        self.model = OPENAI_MODEL

    def validate(self, question: str, documents: list[dict]) -> dict:
        if not question or not question.strip():
            raise ValueError("Вопрос не должен быть пустым.")

        if not documents:
            return {
                "sufficient": False,
                "reason": "Поиск не вернул фрагментов курса.",
            }

        context_parts = []

        for index, document in enumerate(documents, start=1):
            context_parts.append(
                f"[Фрагмент {index}]\n"
                f"Модуль: {document.get('module', 'Не указан')}\n"
                f"Раздел: {document.get('section_path', 'Не указан')}\n"
                f"Текст:\n{document.get('text', '')}"
            )

        context = "\n\n".join(context_parts)

        system_prompt = """
Ты — проверяющий достаточности контекста для образовательного RAG-ассистента.

Твоя задача — определить, содержат ли предоставленные фрагменты
материалов курса информацию, необходимую для ответа на вопрос.

Правила:
1. Используй исключительно предоставленные фрагменты.
2. Не используй собственные знания и сведения из интернета.
3. Упоминание темы или ключевого слова само по себе не означает,
   что контекст содержит ответ.
4. Контекст достаточен, только если в нём есть факты,
   позволяющие дать содержательный и обоснованный ответ.
5. Если вопрос требует конкретных сведений, которых нет
   во фрагментах (например, номера телефона), контекст недостаточен.
6. Если вопрос не относится к материалам курса и ответ
   нельзя подтвердить фрагментами, контекст недостаточен.
7. Не додумывай отсутствующие сведения.

Верни только корректный JSON следующей структуры:
{
  "sufficient": true,
  "reason": "Краткое объяснение решения"
}

Поле sufficient должно быть boolean.
В reason укажи краткое обоснование, не раскрывая пошаговые рассуждения.
"""

        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": (
                        f"ВОПРОС:\n{question.strip()}\n\n"
                        f"НАЙДЕННЫЕ ФРАГМЕНТЫ КУРСА:\n{context}"
                    ),
                },
            ],
            temperature=0,
            response_format={"type": "json_object"},
        )

        content = response.choices[0].message.content

        if not content:
            raise RuntimeError("Валидатор вернул пустой ответ.")

        result = json.loads(content)

        if not isinstance(result.get("sufficient"), bool):
            raise ValueError("В ответе валидатора отсутствует boolean sufficient.")

        return {
            "sufficient": result["sufficient"],
            "reason": str(result.get("reason", "")),
        }


if __name__ == "__main__":
    from rag.hybrid_retriever import HybridRetriever

    retriever = HybridRetriever()
    validator = ContextValidator()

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

        documents = retriever.search(question, k=5)
        result = validator.validate(question, documents)

        status = "ДОСТАТОЧНО" if result["sufficient"] else "НЕДОСТАТОЧНО"
        print("ОЦЕНКА КОНТЕКСТА:", status)
        print("ОБОСНОВАНИЕ:", result["reason"])
