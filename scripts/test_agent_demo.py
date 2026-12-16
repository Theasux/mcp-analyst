from __future__ import annotations

import asyncio
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import Settings
from app.container import build_services


async def main() -> None:
    settings = Settings(
        deepseek_api_key=None,
        allow_demo_mode=True,
        sales_db_path=ROOT / "data" / "sales.db",
        audit_db_path=ROOT / "data" / "analyst.db",
    )
    services = build_services(settings)
    async with services.toolkit:
        async for event in services.agent.stream("各销售渠道的销售额和销量是多少？哪个渠道贡献最高？"):
            if event["type"] == "delta":
                continue
            print(event["type"], event["data"])


if __name__ == "__main__":
    asyncio.run(main())
