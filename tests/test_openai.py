import sys
from pathlib import Path

# Добавляем корневой каталог проекта в sys.path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from openai import OpenAI
from app.config import OPENAI_API_KEY, OPENAI_MODEL


def main():
    if not OPENAI_API_KEY:
        print("ОШИБКА: API-ключ не найден.")
        return

    client = OpenAI(api_key=OPENAI_API_KEY)

    try:
        response = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": "Ответь одной фразой: EduAI Coach готов к работе?"
                }
            ],
            max_tokens=50
        )

        print("Подключение к OpenAI API успешно!")
        print("Ответ модели:", response.choices[0].message.content)

    except Exception as error:
        print("Ошибка обращения к OpenAI API:")
        print(type(error).__name__, str(error))


if __name__ == "__main__":
    main()