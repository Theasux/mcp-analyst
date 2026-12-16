from pathlib import Path

import pytest

from mcp_servers.sql_guard import SQLGuardError, execute_readonly_query, validate_readonly_sql
from scripts.build_sales_db import build_database


@pytest.fixture()
def sales_db(tmp_path: Path) -> Path:
    path = tmp_path / "sales.db"
    build_database(path)
    return path


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM orders",
        "DROP TABLE orders",
        "UPDATE orders SET status = 'cancelled'",
        "PRAGMA table_info(orders)",
        "SELECT * FROM orders; DROP TABLE orders",
        "ATTACH DATABASE 'evil.db' AS evil",
    ],
)
def test_sql_guard_rejects_write_and_multiple_statements(sql: str) -> None:
    with pytest.raises(SQLGuardError):
        validate_readonly_sql(sql)


def test_select_and_cte_are_allowed() -> None:
    assert validate_readonly_sql("SELECT * FROM orders")
    assert validate_readonly_sql("WITH x AS (SELECT 1 AS n) SELECT n FROM x")


def test_query_row_truncation(sales_db: Path) -> None:
    result = execute_readonly_query(sales_db, "SELECT * FROM orders", max_rows=3)
    assert result["row_count"] == 3
    assert result["truncated"] is True


def test_comment_cannot_hide_write_statement(sales_db: Path) -> None:
    with pytest.raises(SQLGuardError):
        execute_readonly_query(sales_db, "/* harmless */ DELETE FROM orders")


def test_real_sales_query_returns_business_data(sales_db: Path) -> None:
    result = execute_readonly_query(
        sales_db,
        """
        SELECT ch.name AS channel, ROUND(SUM(oi.quantity * oi.unit_price), 2) AS revenue
        FROM orders o
        JOIN order_items oi ON oi.order_id = o.id
        JOIN channels ch ON ch.id = o.channel_id
        WHERE o.status = 'completed'
        GROUP BY ch.name ORDER BY revenue DESC
        """,
    )
    assert result["row_count"] == 5
    assert result["rows"][0]["channel"]
    assert result["rows"][0]["revenue"] > 0
