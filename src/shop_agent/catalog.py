import math
import sqlite3
import time
from contextlib import closing
from pathlib import Path

TABLES = {
    "customers": "Покупатели и их города.",
    "orders": "Заказы покупателей с датой (ГГГГ-ММ-ДД) и статусом.",
    "order_items": "Товары в заказах, количество и цена за единицу на момент заказа (копейки).",
    "products": "Каталог товаров с категориями и текущими ценами (копейки).",
}

ALLOWED_FUNCTIONS = {
    "abs", "avg", "coalesce", "count", "date", "datetime", "dense_rank",
    "glob", "group_concat", "ifnull", "instr", "julianday", "lag", "lead",
    "length", "like", "lower", "ltrim", "max", "min", "nullif", "rank", "replace",
    "round", "row_number", "rtrim", "strftime", "substr", "sum", "time", "total",
    "trim", "upper",
}
MAX_ROWS = 20
MAX_SQL_LENGTH = 6000
QUERY_TIMEOUT = 0.35


class CatalogError(Exception):
    """Ошибка каталога, текст которой можно показать в чате."""


def initialize_catalog(path: Path) -> None:
    """Создаёт каталог и заполняет его фиксированным набором данных."""
    path.parent.mkdir(parents=True, exist_ok=True)
    seed = Path(__file__).with_name("seed.sql").read_text(encoding="utf-8")
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(seed)


def open_catalog(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=0.1)


def list_tables() -> dict:
    return {"tables": [{"name": name, "description": purpose} for name, purpose in TABLES.items()]}


def describe_table(path: Path, table_names: list[str]) -> dict:
    """Читает поля и внешние ключи разрешённых таблиц из SQLite."""
    names = list(dict.fromkeys(name.strip().lower() for name in table_names))
    if not names or any(name not in TABLES for name in names):
        raise CatalogError("Укажи имена таблиц из списка: " + ", ".join(TABLES) + ".")

    tables = []
    with closing(open_catalog(path)) as connection:
        connection.row_factory = sqlite3.Row
        for name in names:
            fields = connection.execute(f"PRAGMA table_info({name})").fetchall()
            keys = connection.execute(f"PRAGMA foreign_key_list({name})").fetchall()
            tables.append({
                "name": name,
                "description": TABLES[name],
                "columns": [
                    {"name": field["name"], "type": field["type"], "primary_key": bool(field["pk"])}
                    for field in fields
                ],
                "foreign_keys": [
                    {"column": key["from"], "table": key["table"], "related_column": key["to"]}
                    for key in keys
                ],
            })
    return {"tables": tables}


def authorize_read(action, table, column, database, _source):
    """Разрешает чтение четырёх таблиц и выбранные функции SQLite."""
    if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_RECURSIVE):
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ and table in TABLES:
        # COUNT(*) может обращаться к таблице без указания колонки и схемы.
        if database == "main" or (database is None and column == ""):
            return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION and column in ALLOWED_FUNCTIONS:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def json_value(value):
    """Готовит значения SQLite, для которых в JSON нет отдельного типа."""
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return value


def run_sql(path: Path, sql: str) -> dict:
    """Выполняет одно выражение SQLite и возвращает до MAX_ROWS строк."""
    sql = sql.strip()
    if not sql or len(sql) > MAX_SQL_LENGTH or "\x00" in sql:
        raise CatalogError(f"Введи один SQL-запрос длиной до {MAX_SQL_LENGTH} символов.")

    try:
        with closing(open_catalog(path)) as connection:
            connection.execute("PRAGMA query_only = ON")
            connection.execute("PRAGMA trusted_schema = OFF")
            connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 2048)
            connection.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 24)
            connection.set_authorizer(authorize_read)
            deadline = time.monotonic() + QUERY_TIMEOUT
            connection.set_progress_handler(lambda: int(time.monotonic() >= deadline), 500)

            cursor = connection.execute(sql)
            if cursor.description is None:
                raise CatalogError("Запрос должен возвращать строки.")

            columns = [column[0] for column in cursor.description]
            rows = cursor.fetchmany(MAX_ROWS + 1)
            return {
                "columns": columns,
                "rows": [[json_value(value) for value in row] for row in rows[:MAX_ROWS]],
                "truncated": len(rows) > MAX_ROWS,
            }
    except sqlite3.ProgrammingError:
        raise CatalogError("За один вызов можно выполнить только одно SQL-выражение.") from None
    except sqlite3.Error as error:
        if error.sqlite_errorcode == sqlite3.SQLITE_INTERRUPT:
            message = "Истекло время выполнения SQL. Упрости запрос."
        elif error.sqlite_errorcode in (sqlite3.SQLITE_AUTH, sqlite3.SQLITE_PERM, sqlite3.SQLITE_READONLY):
            message = "Разрешено только чтение таблиц каталога и поддерживаемые функции SQLite."
        elif error.sqlite_errorcode == sqlite3.SQLITE_TOOBIG:
            message = "SQL вернул слишком большое значение. Выбери более короткие поля."
        elif error.sqlite_errorcode == sqlite3.SQLITE_CANTOPEN:
            message = "Не удалось открыть каталог магазина."
        else:
            message = f"SQLite отклонил запрос: {error}."
        raise CatalogError(message) from None
