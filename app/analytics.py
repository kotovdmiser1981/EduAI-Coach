import sqlite3
from pathlib import Path

import pandas as pd
import matplotlib.pyplot as plt


BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "eduai_coach.db"


def load_interactions():
    """Загружает историю взаимодействий из SQLite."""

    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"База данных не найдена: {DB_PATH}"
        )

    with sqlite3.connect(DB_PATH) as connection:
        df = pd.read_sql_query(
            """
            SELECT
                id,
                created_at,
                question,
                answer,
                difficulty_level,
                sources,
                retrieved_count,
                context_sufficient,
                validation_reason,
                latency_ms
            FROM interactions
            ORDER BY created_at
            """,
            connection,
        )

    if not df.empty:
        df["created_at"] = pd.to_datetime(
            df["created_at"],
            errors="coerce",
            utc=True,
        )

    return df


def get_summary(df):
    """Формирует основные показатели работы ассистента."""

    if df.empty:
        return {
            "total_requests": 0,
            "successful_requests": 0,
            "rejected_requests": 0,
            "context_success_rate": 0.0,
            "average_latency_ms": 0.0,
        }

    valid_context = df["context_sufficient"].dropna()

    return {
        "total_requests": len(df),
        "successful_requests": int(
            (df["context_sufficient"] == 1).sum()
        ),
        "rejected_requests": int(
            (df["context_sufficient"] == 0).sum()
        ),
        "context_success_rate": (
            float(valid_context.mean() * 100)
            if not valid_context.empty else 0.0
        ),
        "average_latency_ms": (
            float(df["latency_ms"].mean())
            if df["latency_ms"].notna().any() else 0.0
        ),
    }


def get_level_stats(df):
    """Распределение запросов по уровням сложности."""

    if df.empty:
        return pd.DataFrame(
            columns=["difficulty_level", "requests"]
        )

    return (
        df.groupby("difficulty_level", dropna=False)
        .size()
        .reset_index(name="requests")
        .sort_values("difficulty_level")
    )


def get_daily_stats(df):
    """Количество запросов и среднее время обработки по дням."""

    if df.empty:
        return pd.DataFrame(
            columns=["date", "requests", "average_latency_ms"]
        )

    daily = df.dropna(subset=["created_at"]).copy()

    if daily.empty:
        return pd.DataFrame(
            columns=["date", "requests", "average_latency_ms"]
        )

    daily["date"] = daily["created_at"].dt.strftime("%Y-%m-%d")

    return (
        daily.groupby("date")
        .agg(
            requests=("id", "count"),
            average_latency_ms=("latency_ms", "mean"),
        )
        .reset_index()
        .sort_values("date")
    )


def plot_analytics():
    """Строит графики аналитики EduAI Coach."""

    df = load_interactions()

    if df.empty:
        print("Недостаточно данных для построения графиков.")
        return

    summary = get_summary(df)
    level_stats = get_level_stats(df)
    daily_stats = get_daily_stats(df)

    # График 1. Успешные ответы и отказы
    plt.figure(figsize=(8, 5))

    labels = ["Достаточный контекст", "Недостаточный контекст"]
    values = [
        summary["successful_requests"],
        summary["rejected_requests"],
    ]

    plt.bar(labels, values)
    plt.title("Результаты проверки контекста")
    plt.ylabel("Количество запросов")
    plt.grid(axis="y", alpha=0.3)
    plt.tight_layout()

    # График 2. Распределение по уровням сложности
    if not level_stats.empty:
        plt.figure(figsize=(8, 5))

        plt.bar(
            level_stats["difficulty_level"].fillna("Не указан"),
            level_stats["requests"],
        )

        plt.title("Распределение запросов по уровням")
        plt.xlabel("Уровень сложности")
        plt.ylabel("Количество запросов")
        plt.grid(axis="y", alpha=0.3)
        plt.tight_layout()

    # График 3. Количество запросов по дням
    if not daily_stats.empty:
        plt.figure(figsize=(9, 5))

        plt.bar(
            daily_stats["date"],
            daily_stats["requests"],
        )

        plt.title("Количество запросов по дням")
        plt.xlabel("Дата")
        plt.ylabel("Количество запросов")
        plt.xticks(rotation=45)
        plt.grid(axis="y", alpha=0.3)
        plt.tight_layout()

        # График 4. Среднее время обработки по дням
        latency_stats = daily_stats.dropna(
            subset=["average_latency_ms"]
        )

        if not latency_stats.empty:
            plt.figure(figsize=(9, 5))

            plt.plot(
                latency_stats["date"],
                latency_stats["average_latency_ms"],
                marker="o",
            )

            plt.title("Среднее время обработки запросов")
            plt.xlabel("Дата")
            plt.ylabel("Время обработки, мс")
            plt.xticks(rotation=45)
            plt.grid(alpha=0.3)
            plt.tight_layout()

    print("Графики аналитики EduAI Coach построены.")
    print(f"Всего запросов: {summary['total_requests']}")
    print(
        f"Среднее время обработки: "
        f"{summary['average_latency_ms']:.2f} мс"
    )

    plt.show()


def print_report():
    """Выводит текстовый отчет по работе EduAI Coach."""

    df = load_interactions()
    summary = get_summary(df)

    print("=" * 65)
    print("АНАЛИТИКА EDUAI COACH")
    print("=" * 65)

    print("\nОСНОВНЫЕ ПОКАЗАТЕЛИ")
    print("-" * 65)

    print("Всего запросов:", summary["total_requests"])
    print(
        "Ответов с достаточным контекстом:",
        summary["successful_requests"],
    )
    print(
        "Отказов из-за недостатка контекста:",
        summary["rejected_requests"],
    )
    print(
        "Доля достаточного контекста:",
        f"{summary['context_success_rate']:.2f}%"
    )
    print(
        "Среднее время обработки:",
        f"{summary['average_latency_ms']:.2f} мс"
    )

    print("\nРАСПРЕДЕЛЕНИЕ ПО УРОВНЯМ")
    print("-" * 65)

    level_stats = get_level_stats(df)

    if level_stats.empty:
        print("Данных пока нет.")
    else:
        print(level_stats.to_string(index=False))

    print("\nСТАТИСТИКА ПО ДНЯМ")
    print("-" * 65)

    daily_stats = get_daily_stats(df)

    if daily_stats.empty:
        print("Данных пока нет.")
    else:
        print(daily_stats.to_string(index=False))

    print("\n" + "=" * 65)


if __name__ == "__main__":
    print_report()
    plot_analytics()