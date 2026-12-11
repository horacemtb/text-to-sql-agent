import logging
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from uuid import uuid4

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage
from langfuse import Langfuse, propagate_attributes
from langfuse.langchain import CallbackHandler

from shop_agent.agent import ChatTurn, build_agent
from shop_agent.catalog import initialize_catalog
from shop_agent.history import ChatHistory

logger = logging.getLogger("shop_agent")


class ShopChat:
    """Запускает ходы агента и читает сохранённые беседы."""

    def __init__(
        self,
        catalog_path: Path,
        history_path: Path,
        model: BaseChatModel | None,
        tracing: Langfuse | None = None,
    ):
        if catalog_path.resolve() == history_path.resolve():
            raise ValueError("Каталог и история должны храниться в разных файлах.")
        if not catalog_path.exists():
            initialize_catalog(catalog_path)

        self.history = ChatHistory(history_path)
        self.agent = build_agent(model, catalog_path, self.history.checkpointer)
        self.model_configured = model is not None
        self.tracing = tracing

        # Один ход за раз сохраняет порядок сообщений при отправке из двух вкладок.
        self.turn_lock = Lock()

    def conversations(self) -> dict[str, str]:
        return self.history.conversations()

    def messages(self, thread_id: str) -> list[BaseMessage]:
        state = self.agent.get_state({"configurable": {"thread_id": thread_id}})
        return state.values.get("messages", [])

    def ask(self, thread_id: str, question: str) -> list[BaseMessage]:
        question = question.strip()
        if not question or len(question) > 2000:
            raise ValueError("Введи вопрос длиной от 1 до 2000 символов.")

        turn = ChatTurn(thread_id=thread_id, request_id=uuid4().hex)
        message = HumanMessage(content=question)
        config = {
            "configurable": {"thread_id": thread_id},
            "recursion_limit": 30,
            "run_name": "shop-agent",
        }

        with self.turn_lock:
            self.history.record_turn(thread_id, question)
            with trace_turn(self.tracing, turn) as trace_id:
                if trace_id:
                    config["callbacks"] = [CallbackHandler()]
                    message.response_metadata["trace_id"] = trace_id

                result = self.agent.invoke({"messages": [message]}, config, context=turn)

        return result["messages"]


@contextmanager
def trace_turn(tracing: Langfuse | None, turn: ChatTurn) -> Iterator[str | None]:
    if tracing is None:
        yield None
        return

    with tracing.start_as_current_observation(name="shop-chat-turn", as_type="span") as span:
        with propagate_attributes(session_id=turn.thread_id, metadata={"request_id": turn.request_id}):
            yield span.trace_id

    logger.info(
        "trace_id=%s request_id=%s thread_id=%s",
        span.trace_id,
        turn.request_id,
        turn.thread_id,
    )
