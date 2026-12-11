import logging
from dataclasses import dataclass
from pathlib import Path

from langchain.agents import create_agent
from langchain.agents.middleware import ModelResponse, wrap_model_call
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.sqlite import SqliteSaver

from shop_agent.tools import catalog_tools, record_tool_call

logger = logging.getLogger("shop_agent")
MAX_MODEL_CALLS = 5

NO_CREDENTIALS = (
    "Чтобы получить ответ, заполни GIGACHAT_CREDENTIALS в локальном .env и перезапусти приложение."
)
MODEL_UNAVAILABLE = (
    "GigaChat сейчас недоступен. Проверь ключ, тариф, модель и подключение к API, затем повтори вопрос."
)
STEP_LIMIT = "Достигнут лимит шагов на один вопрос. Попробуй разделить его на несколько коротких запросов."

SYSTEM_PROMPT = """
Ты русскоязычный аналитик вымышленного интернет-магазина. Отвечай кратко и понятно.
Инструменты выбираешь сам по смыслу вопроса:
- Какие данные или таблицы доступны → list_tables.
- Какие поля, типы или связи есть → describe_table. Если имена неизвестны, сначала list_tables.
- Показатели, суммы, сравнения и выборки по записям → run_sql. При необходимости сначала уточни схему через describe_table.

Для каждого нового вопроса о данных используй результат подходящего инструмента в этом ходе.
Для уточнений используй контекст беседы. «Второй месяц» — февраль 2026 года, первый — январь 2026 года.
В каталоге даты заказов за январь и февраль 2026 года. Статусы заказов: paid, delivered, pending, cancelled.
В выручку входят только paid и delivered. Считай сумму order_items.quantity * order_items.unit_price_kop
по этим заказам и дели на 100.0 для ответа в рублях. Используй цену позиции на момент заказа.
Для фильтра по месяцу используй полуоткрытый интервал дат (>= начало месяца и < начало следующего).
SQL и результаты видны в интерфейсе, поэтому в тексте дай вывод с периодом и единицами измерения.
Если строк нет, прямо сообщи, что подходящих данных нет. При ошибке можно исправить запрос по схеме.
Если получить данные не удалось, объясни это без выдуманных чисел. Не выдавай усечённый список за полный.
Для запроса вне темы или просьбы изменить данные поясни, что можешь отвечать на вопросы
о покупателях, заказах, товарах и показателях магазина по данным каталога. Инструменты в этом случае не нужны.
"""


@dataclass
class ChatTurn:
    thread_id: str
    request_id: str
    model_calls: int = 0


@wrap_model_call
def call_model(request, handler):
    """Ограничивает число обращений к модели и обрабатывает ошибки API."""
    turn = request.runtime.context
    if turn.model_calls >= MAX_MODEL_CALLS:
        return ModelResponse(result=[AIMessage(content=STEP_LIMIT)])

    turn.model_calls += 1
    try:
        return handler(request)
    except Exception as error:
        # Ответ API может содержать секреты. В журнал идут только признаки сбоя.
        status = getattr(getattr(error, "response", None), "status_code", None)
        if status is None:
            status = getattr(error, "status_code", None)

        logger.warning(
            "model_status=error error_type=%s http_status=%s request_id=%s thread_id=%s",
            type(error).__name__,
            status,
            turn.request_id,
            turn.thread_id,
        )
        return ModelResponse(result=[AIMessage(content=MODEL_UNAVAILABLE)])


class UnconfiguredModel(BaseChatModel):
    """Возвращает подсказку вместо запроса к GigaChat, пока ключ не задан."""

    @property
    def _llm_type(self) -> str:
        return "unconfigured"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        message = AIMessage(content=NO_CREDENTIALS)
        return ChatResult(generations=[ChatGeneration(message=message)])


def build_agent(model: BaseChatModel | None, catalog_path: Path, checkpointer: SqliteSaver):
    return create_agent(
        model=model if model is not None else UnconfiguredModel(),
        tools=catalog_tools(catalog_path),
        system_prompt=SYSTEM_PROMPT,
        middleware=[call_model, record_tool_call],
        checkpointer=checkpointer,
        context_schema=ChatTurn,
    )
