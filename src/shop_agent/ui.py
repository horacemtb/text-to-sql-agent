import json
from uuid import uuid4

import pandas as pd
import streamlit as st
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage

EXAMPLES = (
    "Какие таблицы доступны?",
    "Какие поля и связи есть у таблицы order_items?",
    "Какая выручка была в январе 2026 года?",
    "А за второй месяц?",
)
STATUS_LABELS = {"success": "выполнен", "empty": "нет строк", "error": "ошибка"}


def show_sidebar(conversations: dict[str, str]) -> tuple[str, str | None]:
    if "active_thread" not in st.session_state:
        st.session_state.active_thread = next(iter(conversations), uuid4().hex)

    with st.sidebar:
        st.header("Беседы")
        if st.button("Новая беседа", width="stretch"):
            st.session_state.active_thread = uuid4().hex

        active = st.session_state.active_thread
        if active not in conversations:
            conversations = {active: "Новая беседа", **conversations}

        options = list(conversations)
        thread_id = st.selectbox(
            "Открыть беседу",
            options,
            index=options.index(active),
            format_func=conversations.__getitem__,
        )
        st.session_state.active_thread = thread_id

        st.subheader("Примеры вопросов")
        selected_example = None
        for example in EXAMPLES:
            if st.button(example, width="stretch"):
                selected_example = example

    return thread_id, selected_example


def show_history(messages: list[BaseMessage]) -> None:
    calls = []
    trace_id = None

    for message in messages:
        if isinstance(message, HumanMessage):
            calls = []
            trace_id = message.response_metadata.get("trace_id")
            with st.chat_message("user"):
                st.markdown(message.text)

        elif isinstance(message, ToolMessage):
            calls.append(message)

        elif isinstance(message, AIMessage) and not message.tool_calls and message.text:
            with st.chat_message("assistant"):
                st.markdown(message.text)
                for call in calls:
                    show_tool_call(call)
                if trace_id:
                    st.caption(f"Langfuse · `{trace_id}`")
            calls = []


def show_tool_call(message: ToolMessage) -> None:
    details = message.artifact or {}
    status = details.get("status", message.status)
    label = STATUS_LABELS.get(status, message.status)
    duration_ms = details.get("duration_ms")
    if duration_ms is not None:
        label += f" · {duration_ms:.1f} мс"

    with st.expander(f"`{message.name}` · {label}"):
        if details.get("sql"):
            st.code(details["sql"], language="sql")

        if message.status == "error":
            st.write(message.content)
        elif message.name == "run_sql":
            show_sql_result(json.loads(message.content))
        else:
            st.json(json.loads(message.content))


def show_sql_result(result: dict) -> None:
    columns = result["columns"]
    # Streamlit требует уникальные имена столбцов, а SQLite допускает повторы.
    if len(set(columns)) < len(columns):
        columns = [f"{number}. {name}" for number, name in enumerate(columns, start=1)]

    table = pd.DataFrame(result["rows"], columns=columns)
    st.dataframe(table, hide_index=True)

    if result["truncated"]:
        st.caption("Показаны первые 20 строк результата.")
