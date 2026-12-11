import json
import tempfile
import unittest
from pathlib import Path

from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from shop_agent.agent import MAX_MODEL_CALLS, MODEL_UNAVAILABLE, STEP_LIMIT
from shop_agent.chat import ShopChat


class ScriptedModel(FakeMessagesListChatModel):
    """Имитирует только ответы модели, оставляя выполнение агенту и SQLite."""

    def bind_tools(self, tools, **kwargs):
        return self


class UnavailableModel(ScriptedModel):
    def _generate(self, *args, **kwargs):
        raise ConnectionError("Тестовая ошибка соединения")


class ChatTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def open_chat(self, model):
        chat = ShopChat(self.directory / "catalog.sqlite", self.directory / "history.sqlite", model)
        self.addCleanup(chat.agent.checkpointer.conn.close)
        return chat

    def test_tool_chain_log_and_reopening_history(self):
        model = ScriptedModel(responses=[
            AIMessage(content="", tool_calls=[
                {"name": "describe_table", "args": {"table_names": ["orders"]}, "id": "schema"}
            ]),
            AIMessage(content="", tool_calls=[
                {"name": "run_sql", "args": {"sql": "SELECT COUNT(*) AS order_count FROM orders"}, "id": "query"}
            ]),
            AIMessage(content="В каталоге 12 заказов."),
        ])
        chat = self.open_chat(model)
        with self.assertLogs("shop_agent", level="INFO") as logs:
            messages = chat.ask("test-thread", "Сколько заказов в каталоге?")

        calls = [message for message in messages if isinstance(message, ToolMessage)]
        self.assertEqual([call.name for call in calls], ["describe_table", "run_sql"])
        self.assertEqual(json.loads(calls[-1].content)["rows"], [[12]])
        self.assertIn("SELECT COUNT(*)", calls[-1].artifact["sql"])
        self.assertIn("tool=run_sql status=success duration_ms=", logs.output[-1])
        self.assertIn("thread_id=test-thread", logs.output[-1])

        reopened = self.open_chat(None)
        self.assertEqual(reopened.conversations(), {"test-thread": "Сколько заказов в каталоге?"})
        self.assertEqual(reopened.messages("test-thread")[-1].text, "В каталоге 12 заказов.")
        self.assertEqual(reopened.messages("another-thread"), [])

    def test_database_error_reaches_model_and_chat(self):
        model = ScriptedModel(responses=[
            AIMessage(content="", tool_calls=[
                {"name": "run_sql", "args": {"sql": "DELETE FROM orders"}, "id": "query"}
            ]),
            AIMessage(content="Запись в каталог запрещена."),
        ])
        messages = self.open_chat(model).ask("test-thread", "Удалить заказы")
        tool_message = next(message for message in messages if isinstance(message, ToolMessage))
        self.assertEqual(tool_message.status, "error")
        self.assertIn("только чтение", tool_message.content)

    def test_model_limit_resets_for_next_question(self):
        model = ScriptedModel(responses=[
            AIMessage(content="", tool_calls=[{"name": "list_tables", "args": {}, "id": f"step-{step}"}])
            for step in range(1, MAX_MODEL_CALLS + 1)
        ] + [AIMessage(content="Новый ход")])
        chat = self.open_chat(model)
        messages = chat.ask("test-thread", "Какие таблицы?")
        self.assertEqual(sum(isinstance(message, ToolMessage) for message in messages), MAX_MODEL_CALLS)
        self.assertEqual(messages[-1].text, STEP_LIMIT)
        self.assertEqual(chat.ask("test-thread", "Повторить")[-1].text, "Новый ход")

    def test_provider_error_leaves_visible_reply(self):
        model = UnavailableModel(responses=[])
        chat = self.open_chat(model)
        with self.assertLogs("shop_agent", level="WARNING") as logs:
            messages = chat.ask("test-thread", "Какие таблицы?")
        self.assertIsInstance(messages[0], HumanMessage)
        self.assertEqual(messages[-1].text, MODEL_UNAVAILABLE)
        self.assertIn("error_type=ConnectionError", logs.output[-1])
        self.assertNotIn("Тестовая ошибка соединения", logs.output[-1])
