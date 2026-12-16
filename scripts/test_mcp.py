from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastmcp import Client

from mcp_servers.sales_server import create_sales_server


async def main() -> None:
    server = create_sales_server(ROOT / "data" / "sales.db")
    async with Client(server) as client:
        tools = await client.list_tools()
        print("TOOLS:", [tool.name for tool in tools])
        result = await client.call_tool(
            "run_readonly_sql",
            {
                "sql": (
                    "SELECT c.region, ROUND(SUM(oi.quantity * oi.unit_price * (1 - oi.discount)), 2) AS revenue "
                    "FROM orders o "
                    "JOIN customers c ON c.id = o.customer_id "
                    "JOIN order_items oi ON oi.order_id = o.id "
                    "WHERE o.status = 'completed' "
                    "GROUP BY c.region ORDER BY revenue DESC"
                ),
                "limit": 10,
            },
        )
        print("STRUCTURED:", result.structured_content)
        print("CONTENT:", result.content[0].text if result.content else None)


if __name__ == "__main__":
    asyncio.run(main())
