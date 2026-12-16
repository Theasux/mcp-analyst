from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastmcp import Client

from mcp_servers.sales_server import create_sales_server


async def evaluate(top_k: int = 10) -> dict:
    cases = [
        json.loads(line)
        for line in (ROOT / "eval" / "cases.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    server = create_sales_server(ROOT / "data" / "sales.db")
    results: list[dict] = []
    async with Client(server) as client:
        for case in cases:
            started = time.perf_counter()
            response = await client.call_tool(
                "run_readonly_sql",
                {"sql": case["sql"], "limit": top_k},
                raise_on_error=False,
            )
            latency_ms = int((time.perf_counter() - started) * 1000)
            text = response.content[0].text if response.content else "{}"
            payload = json.loads(text)
            matched = "error" not in payload and all(
                keyword.lower() in text.lower() for keyword in case["expected_keywords"]
            )
            results.append(
                {
                    "question": case["question"],
                    "success": "error" not in payload,
                    "matched": matched,
                    "latency_ms": latency_ms,
                    "row_count": payload.get("row_count", 0),
                    "error": payload.get("error"),
                }
            )

    total = len(results)
    return {
        "cases": total,
        "top_k": top_k,
        "execution_success_rate": round(sum(item["success"] for item in results) / total, 4),
        "expected_result_rate": round(sum(item["matched"] for item in results) / total, 4),
        "avg_latency_ms": round(sum(item["latency_ms"] for item in results) / total, 2),
        "results": results,
    }


def main() -> None:
    report = asyncio.run(evaluate())
    output = ROOT / "eval" / "latest_report.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("cases", "top_k", "execution_success_rate", "expected_result_rate", "avg_latency_ms")}, ensure_ascii=False, indent=2))
    print(f"Report written to {output}")


if __name__ == "__main__":
    main()
