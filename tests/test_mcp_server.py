import asyncio
import json
from pathlib import Path

from fastmcp import Client

from mcp_servers.sales_server import create_sales_server
from scripts.build_sales_db import build_database


def test_mcp_server_exposes_and_executes_tools(tmp_path: Path) -> None:
    database = tmp_path / "sales.db"
    build_database(database)
    server = create_sales_server(database)

    async def scenario() -> None:
        async with Client(server) as client:
            tools = await client.list_tools()
            names = {tool.name for tool in tools}
            assert {"list_tables", "get_table_schema", "run_readonly_sql", "profile_column", "build_chart_spec"} <= names

            tables = await client.call_tool("list_tables", {})
            table_payload = json.loads(tables.content[0].text)
            assert "orders" in table_payload["tables"]

            query = await client.call_tool(
                "run_readonly_sql",
                {
                    "sql": "SELECT region, COUNT(*) AS customer_count FROM customers GROUP BY region",
                    "limit": 10,
                },
            )
            payload = json.loads(query.content[0].text)
            assert payload["row_count"] == 5
            assert payload["columns"] == ["region", "customer_count"]

            profile = await client.call_tool(
                "profile_column",
                {"table_name": "orders", "column_name": "status"},
            )
            profile_payload = json.loads(profile.content[0].text)
            assert profile_payload["distinct_count"] >= 3

            blocked = await client.call_tool(
                "run_readonly_sql",
                {"sql": "DELETE FROM orders", "limit": 10},
                raise_on_error=False,
            )
            blocked_payload = json.loads(blocked.content[0].text)
            assert "error" in blocked_payload

    asyncio.run(scenario())

