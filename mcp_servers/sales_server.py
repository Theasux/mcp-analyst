from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from fastmcp import FastMCP

from mcp_servers.sql_guard import (
    SQLGuardError,
    describe_table,
    execute_readonly_query,
    list_table_names,
    profile_column as profile_column_data,
    safe_json,
)


BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB = BASE_DIR / "data" / "sales.db"


def create_sales_server(
    db_path: str | Path = DEFAULT_DB,
    *,
    max_rows: int = 200,
    timeout_seconds: int = 5,
) -> FastMCP:
    database_path = Path(db_path).resolve()
    server = FastMCP(
        "Sales Data MCP",
        instructions=(
            "只读电商经营数据服务。先用 list_tables 和 describe_table 了解 Schema，"
            "再使用 run_readonly_sql 查询事实数据。所有 SQL 必须是 SELECT/WITH。"
        ),
    )

    def tables_json() -> str:
        tables = list_table_names(database_path)
        details = {table: describe_table(database_path, table) for table in tables}
        return safe_json({"tables": tables, "schema": details})

    @server.resource("schema://database", mime_type="application/json")
    def database_schema() -> str:
        """Expose the complete database schema as an MCP resource."""

        return tables_json()

    @server.tool()
    def list_tables() -> str:
        """列出电商数据库中的业务表及其字段结构。"""

        return tables_json()

    @server.tool()
    def get_table_schema(table_name: str) -> str:
        """获取指定表的字段、类型、主键和非空约束。"""

        try:
            return safe_json({"table": table_name, "columns": describe_table(database_path, table_name)})
        except SQLGuardError as exc:
            return safe_json({"error": str(exc)})

    @server.tool()
    def run_readonly_sql(sql: str, limit: int = 200) -> str:
        """执行只读 SQL。仅允许 SELECT/WITH；结果行数会自动截断。"""

        try:
            result = execute_readonly_query(
                database_path,
                sql,
                max_rows=min(limit, max_rows),
                timeout_seconds=timeout_seconds,
            )
            return safe_json(result)
        except Exception as exc:
            return safe_json({"error": str(exc), "sql": sql})

    @server.tool()
    def profile_column(table_name: str, column_name: str) -> str:
        """统计指定字段的非空值、唯一值、最小值和最大值。"""

        try:
            return safe_json(profile_column_data(database_path, table_name, column_name))
        except Exception as exc:
            return safe_json({"error": str(exc)})

    @server.tool()
    def build_chart_spec(
        title: str,
        labels: list[str],
        values: list[float],
        chart_type: str = "bar",
    ) -> str:
        """根据分析结果生成前端可渲染的图表配置。"""

        normalized_type = chart_type if chart_type in {"bar", "line"} else "bar"
        return safe_json(
            {
                "type": normalized_type,
                "title": title,
                "labels": labels,
                "values": values,
                "series_name": title,
            }
        )

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Sales Data MCP server")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--transport", default="http", choices=["http", "stdio", "sse"])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()

    server = create_sales_server(args.db)
    kwargs: dict[str, Any] = {"transport": args.transport}
    if args.transport != "stdio":
        kwargs.update({"host": args.host, "port": args.port})
    server.run(**kwargs)


if __name__ == "__main__":
    main()


