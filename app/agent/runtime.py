from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI

from app.agent.prompts import SYSTEM_PROMPT
from app.config import Settings
from app.db.audit import AuditRepository
from app.mcp_client import MCPCallResult, MCPToolkit


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                text = item.get("text") or item.get("content")
                if text:
                    parts.append(str(text))
        return "\n".join(parts)
    return str(content or "")


def _preview(value: Any, limit: int = 1800) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[:limit] + "\n…（结果已截断）"


class AgentRuntime:
    """A tool-calling loop with explicit trace events and demo fallback."""

    def __init__(
        self,
        settings: Settings,
        repository: AuditRepository,
        toolkit: MCPToolkit,
    ) -> None:
        self.settings = settings
        self.repository = repository
        self.toolkit = toolkit

    def _build_tools(self):
        from langchain_core.tools import tool

        @tool
        async def list_tables() -> str:
            """列出电商数据库中的业务表及字段结构。"""
            result = await self.toolkit.call_tool("list_tables")
            return result.text

        @tool
        async def get_table_schema(table_name: str) -> str:
            """获取指定业务表的字段、类型、主键和非空约束。"""
            result = await self.toolkit.call_tool(
                "get_table_schema", {"table_name": table_name}
            )
            return result.text

        @tool
        async def run_readonly_sql(sql: str, limit: int = 200) -> str:
            """执行只读 SQL。只允许 SELECT/WITH，结果会自动限制行数。"""
            result = await self.toolkit.call_tool(
                "run_readonly_sql", {"sql": sql, "limit": min(limit, self.settings.sql_max_rows)}
            )
            return result.text

        @tool
        async def profile_column(table_name: str, column_name: str) -> str:
            """统计字段空值、唯一值、最小值和最大值，适合先了解数据分布。"""
            result = await self.toolkit.call_tool(
                "profile_column", {"table_name": table_name, "column_name": column_name}
            )
            return result.text

        @tool
        async def build_chart_spec(
            title: str,
            labels: list[str],
            values: list[float],
            chart_type: str = "bar",
        ) -> str:
            """根据真实查询结果生成前端图表配置。"""
            result = await self.toolkit.call_tool(
                "build_chart_spec",
                {
                    "title": title,
                    "labels": labels,
                    "values": values,
                    "chart_type": chart_type,
                },
            )
            return result.text

        return [list_tables, get_table_schema, run_readonly_sql, profile_column, build_chart_spec]

    async def stream(
        self,
        question: str,
        session_id: str | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        question = question.strip()
        if not question:
            raise ValueError("问题不能为空")

        session = self.repository.get_session(session_id) if session_id else None
        if session is None:
            session = self.repository.create_session(question[:36] or "新分析")
        self.repository.add_message(session.id, "user", question)

        run = self.repository.create_run(session.id, question)
        yield {"type": "session", "data": {"session_id": session.id}}
        yield {"type": "run", "data": {"run_id": run.id, "mode": "llm" if self.settings.llm_configured else "demo"}}

        try:
            if self.settings.llm_configured:
                runner = self._run_llm(run.id, session.id, question)
            elif self.settings.allow_demo_mode:
                runner = self._run_demo(run.id, question)
            else:
                raise RuntimeError("未配置 DEEPSEEK_API_KEY，且演示模式已关闭")

            answer = ""
            mode = "demo"
            async for event in runner:
                if event["type"] == "_final":
                    answer = event["data"]["answer"]
                    mode = event["data"]["mode"]
                else:
                    yield event

            if not answer:
                raise RuntimeError("Agent 未生成最终回答")

            self.repository.add_message(session.id, "assistant", answer)
            self.repository.finish_run(run.id, answer, "completed")
            for index in range(0, len(answer), 24):
                yield {
                    "type": "delta",
                    "data": {"content": answer[index : index + 24]},
                }
            yield {
                "type": "done",
                "data": {
                    "run_id": run.id,
                    "session_id": session.id,
                    "mode": mode,
                },
            }
        except Exception as exc:
            self.repository.finish_run(run.id, "", "error")
            yield {"type": "error", "data": {"message": str(exc), "run_id": run.id}}

    async def _run_llm(
        self,
        run_id: str,
        session_id: str,
        question: str,
    ) -> AsyncIterator[dict[str, Any]]:
        tools = self._build_tools()
        tool_map = {item.name: item for item in tools}
        llm = ChatOpenAI(
            model=self.settings.deepseek_model,
            api_key=self.settings.deepseek_api_key,
            base_url=self.settings.deepseek_base_url,
            temperature=self.settings.temperature,
            timeout=90,
            max_retries=2,
        )
        llm_with_tools = llm.bind_tools(tools)

        records = self.repository.list_messages(session_id, limit=30)
        messages: list[Any] = [SystemMessage(content=SYSTEM_PROMPT)]
        for record in records:
            if record.role == "user":
                messages.append(HumanMessage(content=record.content))
            else:
                messages.append(AIMessage(content=record.content))

        sequence = 0
        final_answer = ""
        for _ in range(self.settings.agent_max_steps):
            response = await llm_with_tools.ainvoke(messages)
            messages.append(response)
            if not getattr(response, "tool_calls", None):
                final_answer = _content_to_text(response.content).strip()
                break

            for tool_call in response.tool_calls:
                sequence += 1
                name = tool_call.get("name", "")
                arguments = tool_call.get("args", {}) or {}
                yield {
                    "type": "tool_start",
                    "data": {
                        "sequence": sequence,
                        "tool_name": name,
                        "arguments": arguments,
                    },
                }
                started = time.perf_counter()
                try:
                    selected = tool_map.get(name)
                    if selected is None:
                        raise RuntimeError(f"模型请求了不存在的工具：{name}")
                    result = await selected.ainvoke(arguments)
                    status = "success"
                except Exception as exc:
                    result = json.dumps({"error": str(exc)}, ensure_ascii=False)
                    status = "error"
                duration_ms = int((time.perf_counter() - started) * 1000)
                result_text = str(result)
                self.repository.add_tool_event(
                    run_id,
                    sequence,
                    name,
                    arguments,
                    result_text,
                    status,
                    duration_ms,
                )
                yield {
                    "type": "tool_result",
                    "data": {
                        "sequence": sequence,
                        "tool_name": name,
                        "status": status,
                        "duration_ms": duration_ms,
                        "result": _preview(result_text),
                    },
                }
                messages.append(
                    ToolMessage(
                        content=result_text,
                        tool_call_id=tool_call.get("id", f"call-{sequence}"),
                        name=name,
                    )
                )

        if not final_answer:
            final_answer = (
                "分析未在允许的工具调用步数内完成。请缩小问题范围，"
                "或明确要分析的表、时间范围与指标。"
            )
        yield {"type": "_final", "data": {"answer": final_answer, "mode": "llm"}}

    async def _run_demo(self, run_id: str, question: str) -> AsyncIterator[dict[str, Any]]:
        sequence = 0
        sequence += 1
        yield {
            "type": "tool_start",
            "data": {"sequence": sequence, "tool_name": "list_tables", "arguments": {}},
        }
        started = time.perf_counter()
        tables = await self.toolkit.call_tool("list_tables")
        duration = int((time.perf_counter() - started) * 1000)
        self.repository.add_tool_event(
            run_id, sequence, "list_tables", {}, tables.text, "success", duration
        )
        yield {
            "type": "tool_result",
            "data": {
                "sequence": sequence,
                "tool_name": "list_tables",
                "status": "success",
                "duration_ms": duration,
                "result": _preview(tables.text),
            },
        }

        sql, title = self._demo_sql(question)
        sequence += 1
        yield {
            "type": "tool_start",
            "data": {
                "sequence": sequence,
                "tool_name": "run_readonly_sql",
                "arguments": {"sql": sql, "limit": self.settings.sql_max_rows},
            },
        }
        started = time.perf_counter()
        query_result = await self.toolkit.call_tool(
            "run_readonly_sql", {"sql": sql, "limit": self.settings.sql_max_rows}
        )
        duration = int((time.perf_counter() - started) * 1000)
        status = "error" if '"error"' in query_result.text else "success"
        self.repository.add_tool_event(
            run_id, sequence, "run_readonly_sql", {"sql": sql}, query_result.text, status, duration
        )
        yield {
            "type": "tool_result",
            "data": {
                "sequence": sequence,
                "tool_name": "run_readonly_sql",
                "status": status,
                "duration_ms": duration,
                "result": _preview(query_result.text),
            },
        }

        parsed = query_result.as_json()
        rows = parsed.get("rows", []) if isinstance(parsed, dict) else []
        numeric_column = None
        for key, value in (rows[0].items() if rows else []):
            if isinstance(value, (int, float)):
                numeric_column = key
                break
        label_column = next(
            (key for key in (rows[0].keys() if rows else []) if key != numeric_column),
            None,
        )
        if rows and label_column and numeric_column:
            sequence += 1
            labels = [str(row.get(label_column, "")) for row in rows[:12]]
            values = [float(row.get(numeric_column, 0) or 0) for row in rows[:12]]
            chart_arguments = {
                "title": title,
                "labels": labels,
                "values": values,
                "chart_type": "bar",
            }
            yield {
                "type": "tool_start",
                "data": {
                    "sequence": sequence,
                    "tool_name": "build_chart_spec",
                    "arguments": chart_arguments,
                },
            }
            started = time.perf_counter()
            chart = await self.toolkit.call_tool("build_chart_spec", chart_arguments)
            duration = int((time.perf_counter() - started) * 1000)
            self.repository.add_tool_event(
                run_id,
                sequence,
                "build_chart_spec",
                chart_arguments,
                chart.text,
                "success",
                duration,
            )
            yield {
                "type": "tool_result",
                "data": {
                    "sequence": sequence,
                    "tool_name": "build_chart_spec",
                    "status": "success",
                    "duration_ms": duration,
                    "result": _preview(chart.text),
                },
            }

        lines = [f"## {title}", "", "当前为本地演示模式：以下结论来自 MCP 工具对样例数据库的真实查询。"]
        if rows:
            columns = list(rows[0].keys())
            lines.append("")
            lines.append("| " + " | ".join(columns) + " |")
            lines.append("| " + " | ".join("---" for _ in columns) + " |")
            for row in rows[:8]:
                lines.append("| " + " | ".join(str(row.get(column, "")) for column in columns) + " |")
            lines.append("")
            lines.append("配置 `DEEPSEEK_API_KEY` 后，DeepSeek 会基于同一批工具结果生成原因分析和建议。")
        else:
            lines.append("")
            lines.append("未查询到可用数据，请检查问题中的时间范围或指标。")
        yield {"type": "_final", "data": {"answer": "\n".join(lines), "mode": "demo"}}

    @staticmethod
    def _demo_sql(question: str) -> tuple[str, str]:
        common_select = """
        SELECT {dimension} AS dimension,
               ROUND(SUM(oi.quantity * oi.unit_price * (1 - oi.discount)), 2) AS revenue,
               SUM(oi.quantity) AS units
        FROM orders o
        JOIN order_items oi ON oi.order_id = o.id
        {joins}
        WHERE o.status = 'completed'
        GROUP BY {dimension}
        ORDER BY revenue DESC
        LIMIT 20
        """
        if "退款" in question or "退货" in question:
            return (
                "SELECT reason AS dimension, ROUND(SUM(amount), 2) AS refund_amount, COUNT(*) AS refund_count "
                "FROM refunds GROUP BY reason ORDER BY refund_amount DESC LIMIT 20",
                "退款原因分析",
            )
        if "库存" in question:
            return (
                "SELECT p.category AS dimension, SUM(i.quantity) AS stock, "
                "ROUND(AVG(p.unit_price), 2) AS avg_price "
                "FROM inventory i JOIN products p ON p.id = i.product_id "
                "GROUP BY p.category ORDER BY stock DESC",
                "品类库存概览",
            )
        if "渠道" in question or "平台" in question:
            sql = common_select.format(
                dimension="ch.name",
                joins="JOIN channels ch ON ch.id = o.channel_id",
            )
            return sql.strip(), "渠道销售额分析"
        if "品类" in question or "商品" in question or "产品" in question:
            sql = common_select.format(
                dimension="p.category",
                joins="JOIN order_items oi_product ON oi_product.order_id = o.id "
                      "JOIN products p ON p.id = oi_product.product_id",
            )
            # Replace duplicated item references with a simpler direct join.
            sql = (
                "SELECT p.category AS dimension, "
                "ROUND(SUM(oi.quantity * oi.unit_price * (1 - oi.discount)), 2) AS revenue, "
                "SUM(oi.quantity) AS units "
                "FROM orders o JOIN order_items oi ON oi.order_id = o.id "
                "JOIN products p ON p.id = oi.product_id "
                "WHERE o.status = 'completed' "
                "GROUP BY p.category ORDER BY revenue DESC"
            )
            return sql, "品类销售分析"
        if "地区" in question or "区域" in question:
            sql = common_select.format(
                dimension="c.region",
                joins="JOIN customers c ON c.id = o.customer_id",
            )
            return sql.strip(), "地区销售额分析"
        return (
            "SELECT substr(o.order_date, 1, 7) AS dimension, "
            "ROUND(SUM(oi.quantity * oi.unit_price * (1 - oi.discount)), 2) AS revenue, "
            "SUM(oi.quantity) AS units "
            "FROM orders o JOIN order_items oi ON oi.order_id = o.id "
            "WHERE o.status = 'completed' "
            "GROUP BY substr(o.order_date, 1, 7) ORDER BY dimension",
            "月度销售趋势",
        )


