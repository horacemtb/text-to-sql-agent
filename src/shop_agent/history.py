import sqlite3
import time
from contextlib import closing
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver


class ChatHistory:
    """Хранит состояние агента и список бесед в одном файле SQLite."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path

        connection = sqlite3.connect(path, check_same_thread=False)
        self.checkpointer = SqliteSaver(connection)
        self.checkpointer.setup()

        with connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS conversations (
                    thread_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    updated_at INTEGER NOT NULL
                )
            """)

    def conversations(self) -> dict[str, str]:
        with closing(sqlite3.connect(self.path)) as connection:
            rows = connection.execute("""
                SELECT thread_id, title FROM conversations ORDER BY updated_at DESC
            """).fetchall()
        return dict(rows)

    def record_turn(self, thread_id: str, question: str) -> None:
        """Для новой беседы сохраняет заголовок, для старой обновляет дату."""
        title = " ".join(question.split())
        if len(title) > 60:
            title = title[:59] + "…"

        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute(
                """
                INSERT INTO conversations (thread_id, title, updated_at) VALUES (?, ?, ?)
                ON CONFLICT (thread_id) DO UPDATE SET updated_at = excluded.updated_at
                """,
                (thread_id, title, time.time_ns()),
            )
