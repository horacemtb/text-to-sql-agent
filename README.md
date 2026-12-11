# Text-to-SQL · Заказы магазина

Агент отвечает по-русски на вопросы о заказах вымышленного магазина. GigaChat сам выбирает инструменты, а чат показывает ответ, выполненный SQL и результат из SQLite.

```mermaid
flowchart LR
    chat["Streamlit<br/>Вопрос и ответ"] <--> agent["LangChain + GigaChat<br/>Выбор инструментов"]
    agent <-->|Вызов и результат| tools["Инструменты<br/>list_tables · describe_table · run_sql"]
    tools -->|Чтение| catalog[("SQLite<br/>Каталог заказов")]
    agent <-->|thread_id| history[("SQLite<br/>История бесед")]
    agent -.->|Трейсы| trace["Langfuse<br/>Модель и инструменты"]

    classDef chat fill:#dbeafe,stroke:#3b82f6,color:#172554
    classDef agent fill:#ede9fe,stroke:#8b5cf6,color:#2e1065
    classDef data fill:#d1fae5,stroke:#059669,color:#022c22
    classDef trace fill:#fef3c7,stroke:#d97706,color:#451a03
    class chat chat
    class agent,tools agent
    class catalog,history data
    class trace trace
```

**Оглавление** · [Запуск](#запуск) · [Примеры](#примеры) · [Каталог](#каталог)

## Запуск

1. Создайте `.env` по [шаблону](.env.example) и заполните `GIGACHAT_CREDENTIALS`, `LANGFUSE_PUBLIC_KEY` и `LANGFUSE_SECRET_KEY`.
2. Скачайте корневой сертификат Минцифры в формате PEM и сохраните его как `cert/russian_trusted_root_ca_pem.crt`. [Инструкция GigaChat](https://developers.sber.ru/docs/ru/gigachat/certificates)
3. Запустите `docker compose up --build -d` и откройте [http://localhost:8501](http://localhost:8501).

Для запуска тестов выполните `docker compose exec -T app python -m unittest discover -s tests -v`.

## Примеры

| Вопрос | Что видно в чате |
|---|---|
| Какие таблицы доступны? | `list_tables` показывает четыре таблицы |
| Какие поля и связи есть у таблицы order_items? | `describe_table` показывает поля и внешние ключи |
| Какая выручка была в январе 2026 года? | `run_sql` возвращает **10 220 ₽** |
| А за второй месяц? | В той же беседе `run_sql` возвращает **12 900 ₽** |

Для двух вызовов в одном ходе задайте вопрос «Какие поля и внешние ключи есть у таблицы orders и сколько заказов каждого статуса было в феврале?»

![Интерфейс Streamlit с историей беседы и примерами вопросов](docs/screenshots/chat.png)

<details>
<summary>SQL и результат в чате</summary>

![Февральское уточнение с выполненным SQL и таблицей результата](docs/screenshots/sql-result.png)

</details>

<details>
<summary>Langfuse · трейс и сессия</summary>

![Дерево трейса Langfuse с вызовами GigaChat, describe_table и run_sql](docs/screenshots/langfuse-trace.png)

![Сообщения одной сессии Langfuse с шестью ходами](docs/screenshots/langfuse-session.png)

</details>

<details>
<summary>Какие инструменты выбрал агент · docker compose logs app</summary>

```text
2026-12-11 12:54:48,675 INFO shop_agent tool=describe_table status=success duration_ms=1.5 request_id=04c6720c07384eb7b414f08a997c82e4 thread_id=266448df455a474a8b4fcd18cd2d22f7
2026-12-11 12:54:50,112 INFO shop_agent tool=run_sql status=success duration_ms=1.3 request_id=04c6720c07384eb7b414f08a997c82e4 thread_id=266448df455a474a8b4fcd18cd2d22f7
2026-12-11 12:54:52,272 INFO shop_agent trace_id=80df5f79fb5c4710ffc6f1786b431689 request_id=04c6720c07384eb7b414f08a997c82e4 thread_id=266448df455a474a8b4fcd18cd2d22f7
```

</details>

## Каталог

Синтетические данные за январь и февраль 2026 года. Цены хранятся в копейках. В выручку входят позиции заказов со статусом `paid` или `delivered`. Формула в рублях — `SUM(quantity * unit_price_kop) / 100.0`. [Исходные данные](src/shop_agent/seed.sql)

```mermaid
erDiagram
    direction LR
    customers ||..o{ orders : "оформляет"
    orders ||--o{ order_items : "содержит"
    products ||--o{ order_items : "входит в"

    customers {
        INTEGER id PK
        TEXT name
        TEXT city
    }
    orders {
        INTEGER id PK
        INTEGER customer_id FK
        TEXT order_date
        TEXT status
    }
    order_items {
        INTEGER order_id PK, FK
        INTEGER product_id PK, FK
        INTEGER quantity
        INTEGER unit_price_kop
    }
    products {
        INTEGER id PK
        TEXT name
        TEXT category
        INTEGER price_kop
    }
```

**customers**

| id | name | city |
|---:|---|---|
| 1 | Анна Волкова | Екатеринбург |
| 6 | Сергей Белов | Москва |

**orders**

| id | customer_id | order_date | status |
|---:|---:|---|---|
| 1 | 1 | 2026-01-03 | delivered |
| 7 | 6 | 2026-02-02 | delivered |

**order_items**

| order_id | product_id | quantity | unit_price_kop |
|---:|---:|---:|---:|
| 1 | 1 | 2 | 60000 |
| 7 | 3 | 2 | 310000 |

**products**

| id | name | category | price_kop |
|---:|---|---|---:|
| 1 | Кружка | Дом | 65000 |
| 3 | Рюкзак | Аксессуары | 320000 |
