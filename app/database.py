import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "eduai_coach.db"


def get_connection():
    """Создает подключение к SQLite."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row

    return connection


def init_db():
    """Создает таблицу истории запросов и необходимые индексы."""
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS interactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                difficulty_level TEXT,
                sources TEXT NOT NULL DEFAULT '[]',
                retrieved_count INTEGER NOT NULL DEFAULT 0,
                context_sufficient INTEGER,
                validation_reason TEXT,
                latency_ms REAL
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_interactions_created_at
            ON interactions(created_at)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_interactions_level
            ON interactions(difficulty_level)
        """)


def log_interaction(
    question: str,
    answer: str,
    difficulty_level: str = "Beginner",
    sources: list | None = None,
    retrieved_count: int = 0,
    context_sufficient: bool | None = None,
    validation_reason: str | None = None,
    latency_ms: float | None = None,
):
    """Сохраняет результат взаимодействия с ассистентом."""

    if not question or not question.strip():
        raise ValueError("Вопрос не должен быть пустым.")

    if not isinstance(answer, str):
        raise TypeError("Ответ должен быть строкой.")

    if not isinstance(retrieved_count, int) or retrieved_count < 0:
        raise ValueError("Количество найденных фрагментов должно быть неотрицательным целым числом.")

    if latency_ms is not None and latency_ms < 0:
        raise ValueError("Время обработки не может быть отрицательным.")

    sources_json = json.dumps(
        sources or [],
        ensure_ascii=False,
    )

    context_value = (
        None if context_sufficient is None
        else int(context_sufficient)
    )

    created_at = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO interactions (
                created_at,
                question,
                answer,
                difficulty_level,
                sources,
                retrieved_count,
                context_sufficient,
                validation_reason,
                latency_ms
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                created_at,
                question.strip(),
                answer,
                difficulty_level,
                sources_json,
                retrieved_count,
                context_value,
                validation_reason,
                latency_ms,
            ),
        )

        return cursor.lastrowid


def get_interactions(limit: int = 100):
    """Возвращает последние записи истории запросов."""

    if not isinstance(limit, int) or limit < 1:
        raise ValueError("Лимит должен быть положительным целым числом.")

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT *
            FROM interactions
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    return [dict(row) for row in rows]


if __name__ == "__main__":
    init_db()

    print("База данных SQLite успешно инициализирована.")
    print(f"Путь: {DB_PATH}")

    with get_connection() as connection:
        result = connection.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type='table' AND name='interactions'"
        ).fetchone()

    print("Таблица interactions:", "создана" if result else "не найдена")
