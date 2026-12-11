import json
import logging
import sqlite3
import time
from pathlib import Path

from langchain.agents.middleware import wrap_tool_call
from langchain.tools import tool
from langchain_core.messages import ToolMessage

from shop_agent import catalog

logger = logging.getLogger("shop_agent")


def catalog_tools(catalog_path: Path):
    """Привязывает три инструмента LangChain к файлу каталога."""

    @tool
    def list_tables() -> dict:
        """Перечисляет доступные таблицы магазина и их назначение.

        Вызывай для вопросов о том, какие данные есть.
        """
        return catalog.list_tables()

    @tool
    def describe_table(table_names: list[str]) -> dict:
        """Показывает поля, типы и связи указанных таблиц.

        table_names — список имён, например ["orders", "customers"].
        """
        try:
            return catalog.describe_table(catalog_path, table_names)
        except sqlite3.Error:
            raise catalog.CatalogError("Не удалось прочитать схему каталога.") from None

    @tool
    def run_sql(sql: str) -> dict:
        """Выполняет один запрос SQLite на чтение, включая JOIN, CTE и агрегаты.

        Вызывай для расчётов и ответов по записям. Результат содержит колонки,
        до 20 строк и признак усечения.
        """
        return catalog.run_sql(catalog_path, sql)

    return [list_tables, describe_table, run_sql]


@wrap_tool_call
def record_tool_call(request, handler):
    """Логирует вызов инструмента и передаёт детали в интерфейс чата."""
    call = request.tool_call
    name = call["name"]
    started = time.perf_counter()

    try:
        message = handler(request)
    except catalog.CatalogError as error:
        message = ToolMessage(
            content=str(error),
            name=name,
            tool_call_id=call["id"],
            status="error",
        )

    status = message.status
    details = {}
    if name == "run_sql":
        sql = call["args"].get("sql")
        if isinstance(sql, str):
            details["sql"] = sql
        if status == "success" and not json.loads(message.content)["rows"]:
            status = "empty"

    duration_ms = round((time.perf_counter() - started) * 1000, 1)
    turn = request.runtime.context
    logger.info(
        "tool=%s status=%s duration_ms=%.1f request_id=%s thread_id=%s",
        name,
        status,
        duration_ms,
        turn.request_id,
        turn.thread_id,
    )

    details["status"] = status
    details["duration_ms"] = duration_ms
    message.artifact = details
    return message
