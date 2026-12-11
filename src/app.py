import logging

import streamlit as st

from shop_agent.chat import ShopChat
from shop_agent.config import ConfigurationError, load_config
from shop_agent.ui import show_history, show_sidebar


@st.cache_resource
def load_chat() -> ShopChat:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    catalog_path, history_path, model, tracing = load_config()
    return ShopChat(catalog_path, history_path, model, tracing)


def main() -> None:
    st.set_page_config(page_title="Заказы магазина", page_icon="📦")
    st.title("Заказы магазина")
    st.caption("Чат по данным вымышленного магазина за январь и февраль 2026 года")

    try:
        chat = load_chat()
    except ConfigurationError as error:
        st.error(str(error))
        st.stop()

    thread_id, example = show_sidebar(chat.conversations())
    if not chat.model_configured:
        st.info("Добавь ключ GigaChat в локальный .env, чтобы задавать вопросы по каталогу.")

    show_history(chat.messages(thread_id))
    typed_question = st.chat_input("Спроси о заказах, покупателях или товарах", max_chars=2000)
    question = example or typed_question

    if question and question.strip():
        with st.spinner("Готовлю ответ…"):
            chat.ask(thread_id, question)
        st.rerun()


if __name__ == "__main__":
    main()
