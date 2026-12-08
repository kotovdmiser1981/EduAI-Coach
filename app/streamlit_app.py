import sys
import json
from pathlib import Path

import pandas as pd
import streamlit as st

# Добавляем корневую папку проекта в Python path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from rag.answer_generator import EduAICoach
from app.database import get_interactions
from app.analytics import load_interactions


st.set_page_config(
    page_title="EduAI Coach",
    page_icon="🎓",
    layout="wide",
)


@st.cache_resource
def get_coach():
    """Создаёт один экземпляр RAG-ассистента на время работы приложения."""
    return EduAICoach()


def parse_bool(value):
    """Преобразует значение из SQLite в True/False."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in ("true", "1", "yes")
    return False


def parse_sources(value):
    """Безопасно преобразует сохранённые источники в список."""
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        try:
            result = json.loads(value)
            return result if isinstance(result, list) else []
        except (json.JSONDecodeError, TypeError):
            return []
    return []


def show_sources(sources):
    """Отображает использованные источники знаний."""
    if not sources:
        st.caption("Источники не указаны.")
        return

    with st.expander("📚 Использованные источники"):
        for index, source in enumerate(sources, start=1):
            st.markdown(f"**Источник {index}**")

            if isinstance(source, dict):
                st.write(
                    f"Модуль: {source.get('module', 'Не указан')}"
                )
                st.write(
                    f"Раздел: {source.get('section_path', 'Не указан')}"
                )
                st.write(
                    f"Документ: {source.get('source', 'Не указан')}"
                )
            else:
                st.write(str(source))


def render_learning():
    """Раздел обучения и взаимодействия с ассистентом."""
    st.header("🎓 Обучение")
    st.write(
        "Задайте вопрос по материалам курса «Промпт-инжиниринг 3.0». "
        "Ассистент подготовит ответ с опорой на базу знаний."
    )

    with st.form("question_form"):
        question = st.text_area(
            "Ваш вопрос",
            placeholder="Например: Что такое few-shot prompting?",
            height=110,
        )

        level_label = st.selectbox(
            "Уровень объяснения",
            ["Начальный (Beginner)", "Продвинутый (Advanced)"],
        )

        submitted = st.form_submit_button(
            "Получить ответ",
            type="primary",
        )

    if submitted:
        if not question.strip():
            st.warning("Введите вопрос перед отправкой.")
        else:
            difficulty_level = (
                "Beginner"
                if level_label.startswith("Начальный")
                else "Advanced"
            )

            try:
                with st.spinner("Анализирую вопрос и материалы курса..."):
                    coach = get_coach()
                    result = coach.ask(
                        question=question.strip(),
                        difficulty_level=difficulty_level,
                    )

                st.session_state["last_question"] = question.strip()
                st.session_state["last_level"] = level_label
                st.session_state["last_result"] = result

            except Exception as error:
                st.error(f"Не удалось получить ответ: {error}")

    result = st.session_state.get("last_result")

    if result:
        st.divider()
        st.subheader("Ответ EduAI Coach")

        last_question = st.session_state.get("last_question", "")
        last_level = st.session_state.get("last_level", "")

        st.markdown(f"**Ваш вопрос:** {last_question}")
        st.caption(f"Уровень: {last_level}")

        context_sufficient = result.get("context_sufficient")

        if context_sufficient is False:
            st.warning(
                "В найденных материалах недостаточно информации "
                "для уверенного ответа."
            )
        elif context_sufficient is True:
            st.success("Ответ подготовлен на основе материалов курса.")

        st.markdown(result.get("answer", "Ответ отсутствует."))

        show_sources(result.get("sources", []))

        if result.get("validation_reason"):
            with st.expander("Подробнее о проверке контекста"):
                st.write(result["validation_reason"])


def render_history():
    """Раздел истории взаимодействий."""
    st.header("📖 История вопросов и ответов")

    try:
        records = get_interactions(limit=100)

        if not records:
            st.info("История пока пуста.")
            return

        df = pd.DataFrame([dict(record) for record in records])

        if df.empty:
            st.info("История пока пуста.")
            return

        st.caption(f"Всего загружено записей: {len(df)}")

        for _, record in df.iterrows():
            created_at = record.get("created_at", "")
            question = record.get("question", "Вопрос отсутствует")
            level = record.get("difficulty_level", "Не указан")

            with st.expander(
                f"{created_at} — {str(question)[:100]}"
            ):
                st.markdown(f"**Вопрос:** {question}")
                st.caption(f"Уровень: {level}")

                st.markdown("**Ответ:**")
                st.markdown(str(record.get("answer", "")))

                sources = parse_sources(record.get("sources", "[]"))
                show_sources(sources)

                sufficient = parse_bool(
                    record.get("context_sufficient", False)
                )

                st.caption(
                    "Контекст признан достаточным"
                    if sufficient
                    else "Контекст признан недостаточным"
                )

    except Exception as error:
        st.error(f"Ошибка загрузки истории: {error}")


def render_analytics():
    """Раздел аналитики с графиками Streamlit."""
    st.header("📊 Аналитика")

    try:
        df = load_interactions()

        if df.empty:
            st.info("Пока недостаточно данных для аналитики.")
            return

        total = len(df)

        sufficient_count = sum(
            parse_bool(value)
            for value in df["context_sufficient"]
        )

        insufficient_count = total - sufficient_count

        sufficient_rate = (
            sufficient_count / total * 100
            if total else 0
        )

        average_latency = (
            pd.to_numeric(df["latency_ms"], errors="coerce").mean()
        )

        # Основные показатели
        col1, col2, col3, col4 = st.columns(4)

        col1.metric("Всего запросов", total)
        col2.metric("Контекст достаточен", sufficient_count)
        col3.metric("Контекст недостаточен", insufficient_count)
        col4.metric("Достаточность контекста", f"{sufficient_rate:.1f}%")

        if pd.notna(average_latency):
            st.metric(
                "Среднее время ответа",
                f"{average_latency / 1000:.2f} сек."
            )

        st.divider()

        # 1. Достаточность контекста
        st.subheader("1. Достаточность контекста")

        context_df = pd.DataFrame({
            "Результат проверки": [
                "Достаточно",
                "Недостаточно",
            ],
            "Количество": [
                sufficient_count,
                insufficient_count,
            ],
        }).set_index("Результат проверки")

        st.bar_chart(context_df)

        # 2. Распределение по уровням
        st.subheader("2. Распределение запросов по уровням")

        level_df = (
            df["difficulty_level"]
            .fillna("Не указан")
            .value_counts()
            .rename_axis("Уровень")
            .to_frame("Количество")
        )

        st.bar_chart(level_df)

        # 3. Количество запросов по дням
        st.subheader("3. Динамика количества запросов")

        df["created_at"] = pd.to_datetime(
            df["created_at"],
            errors="coerce",
            utc=True,
        )

        daily_df = df.dropna(subset=["created_at"]).copy()

        if not daily_df.empty:
            daily_df["date"] = (
                daily_df["created_at"]
                .dt.strftime("%Y-%m-%d")
            )

            requests_by_day = (
                daily_df.groupby("date")
                .size()
                .rename("Количество запросов")
                .to_frame()
            )

            st.bar_chart(requests_by_day)

            # 4. Среднее время ответа по дням
            st.subheader("4. Среднее время ответа")

            daily_latency = (
                daily_df.assign(
                    latency_ms=pd.to_numeric(
                        daily_df["latency_ms"],
                        errors="coerce",
                    )
                )
                .groupby("date")["latency_ms"]
                .mean()
                .div(1000)
                .rename("Среднее время, сек.")
                .to_frame()
            )

            st.bar_chart(daily_latency)

        st.caption(
            "Показатель достаточности контекста отражает оценку "
            "проверяющего модуля, а не фактическую точность ответа."
        )

    except Exception as error:
        st.error(f"Ошибка построения аналитики: {error}")


def main():
    st.title("🎓 EduAI Coach")
    st.caption(
        "Интеллектуальный помощник для изучения "
        "курса «Промпт-инжиниринг 3.0»"
    )

    tab_learning, tab_history, tab_analytics = st.tabs(
        ["Обучение", "История", "Аналитика"]
    )

    with tab_learning:
        render_learning()

    with tab_history:
        render_history()

    with tab_analytics:
        render_analytics()


if __name__ == "__main__":
    main()