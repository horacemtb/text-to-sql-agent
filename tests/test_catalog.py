import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from shop_agent.catalog import MAX_ROWS, CatalogError, initialize_catalog
from shop_agent.tools import catalog_tools

MONTHLY_REVENUE_SQL = """
    SELECT substr(o.order_date, 1, 7) AS month,
           SUM(i.quantity * i.unit_price_kop) / 100.0 AS revenue_rub
    FROM orders AS o
    JOIN order_items AS i ON i.order_id = o.id
    WHERE o.status IN ('paid', 'delivered')
    GROUP BY month
    ORDER BY month
"""


class CatalogTests(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.catalog = directory / "catalog.sqlite"
        self.history = directory / "history.sqlite"
        initialize_catalog(self.catalog)
        with closing(sqlite3.connect(self.history)) as connection, connection:
            connection.execute("CREATE TABLE checkpoints (content TEXT)")
            connection.execute("INSERT INTO checkpoints VALUES ('история беседы')")
        self.list_tables, self.describe_table, self.run_sql = catalog_tools(self.catalog)

    def test_tables(self):
        tables = self.list_tables.invoke({})["tables"]
        self.assertEqual({table["name"] for table in tables},
                         {"customers", "orders", "order_items", "products"})
        self.assertTrue(all(table["description"] for table in tables))

    def test_fields_and_relationships(self):
        schema = self.describe_table.invoke({"table_names": ["order_items", "orders", "products"]})
        items, orders, products = schema["tables"]
        self.assertEqual(
            {field["name"]: field["type"] for field in items["columns"]},
            {name: "INTEGER" for name in ("order_id", "product_id", "quantity", "unit_price_kop")},
        )
        self.assertIn("price_kop", {field["name"] for field in products["columns"]})
        self.assertEqual(
            {(key["column"], key["table"], key["related_column"]) for key in items["foreign_keys"]},
            {("order_id", "orders", "id"), ("product_id", "products", "id")},
        )
        self.assertEqual(orders["foreign_keys"], [
            {"column": "customer_id", "table": "customers", "related_column": "id"}
        ])
        with self.assertRaises(CatalogError):
            self.describe_table.invoke({"table_names": ["checkpoints"]})

    def test_monthly_revenue_and_repeatable_seed(self):
        expected = {"columns": ["month", "revenue_rub"],
                    "rows": [["2026-01", 10220.0], ["2026-02", 12900.0]], "truncated": False}
        self.assertEqual(self.run_sql.invoke({"sql": MONTHLY_REVENUE_SQL}), expected)
        initialize_catalog(self.catalog)
        self.assertEqual(self.run_sql.invoke({"sql": MONTHLY_REVENUE_SQL}), expected)
        self.assertEqual(self.run_sql.invoke({"sql": "SELECT COUNT(*) FROM orders"})["rows"], [[12]])

    def test_empty_result(self):
        result = self.run_sql.invoke({"sql": "SELECT id FROM orders WHERE order_date >= '2026-03-01'"})
        self.assertEqual(result, {"columns": ["id"], "rows": [], "truncated": False})

    def test_row_limit(self):
        sql = "SELECT o.id, p.name FROM orders o CROSS JOIN products p ORDER BY o.id, p.id"
        result = self.run_sql.invoke({"sql": sql})
        self.assertEqual(len(result["rows"]), MAX_ROWS)
        self.assertTrue(result["truncated"])

    def test_rejects_writes_multiple_statements_and_history_access(self):
        forbidden = (
            "UPDATE orders SET status = 'paid'",
            "WITH candidate AS (SELECT id FROM orders) DELETE FROM orders WHERE id IN candidate",
            "DROP TABLE orders",
            f"ATTACH DATABASE '{self.history.as_posix()}' AS history",
            "SELECT id FROM orders; SELECT id FROM customers",
            "SELECT id FROM orders; DELETE FROM orders",
            "SELECT * FROM sqlite_schema",
            "SELECT * FROM checkpoints",
            "PRAGMA table_info(orders)",
        )
        for sql in forbidden:
            with self.subTest(sql=sql), self.assertRaises(CatalogError):
                self.run_sql.invoke({"sql": sql})

        self.assertEqual(self.run_sql.invoke({"sql": "SELECT COUNT(*) FROM orders"})["rows"], [[12]])
        self.assertEqual(self.run_sql.invoke({"sql": MONTHLY_REVENUE_SQL})["rows"][0], ["2026-01", 10220.0])
        with closing(sqlite3.connect(self.history)) as connection:
            self.assertEqual(connection.execute("SELECT content FROM checkpoints").fetchall(),
                             [("история беседы",)])

    def test_query_timeout(self):
        sql = """
            WITH RECURSIVE seq(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 100000000)
            SELECT SUM(n) FROM seq
        """
        with self.assertRaisesRegex(CatalogError, "Истекло время"):
            self.run_sql.invoke({"sql": sql})
