from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from fastmcp import Client, FastMCP


@dataclass(slots=True)
class MCPCallResult:
    tool_name: str
    text: str
    structured: Any = None
    is_error: bool = False

    def as_json(self) -> Any:
        try:
            return json.loads(self.text)
        except (json.JSONDecodeError, TypeError):
            return self.text


class MCPToolkit:
    """Persistent FastMCP client used by the application for tool discovery/calls."""

    def __init__(
        self,
        transport: FastMCP | str,
        *,
        timeout_seconds: int = 30,
    ) -> None:
        self._client = Client(transport, timeout=timeout_seconds)
        self._tools: list[Any] = []

    async def __aenter__(self) -> "MCPToolkit":
        await self._client.__aenter__()
        self._tools = await self._client.list_tools()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self._client.__aexit__(exc_type, exc, tb)

    async def list_tools(self, refresh: bool = False) -> list[Any]:
        if refresh or not self._tools:
            self._tools = await self._client.list_tools()
        return self._tools

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> MCPCallResult:
        result = await self._client.call_tool(name, arguments or {}, raise_on_error=False)
        text = ""
        if result.content:
            parts: list[str] = []
            for item in result.content:
                item_text = getattr(item, "text", None)
                if item_text:
                    parts.append(item_text)
            text = "\n".join(parts)
        if not text and result.structured_content is not None:
            structured = result.structured_content
            if isinstance(structured, dict) and set(structured) == {"result"}:
                text = str(structured["result"])
            else:
                text = json.dumps(structured, ensure_ascii=False, default=str)
        return MCPCallResult(
            tool_name=name,
            text=text,
            structured=result.structured_content,
            is_error=bool(getattr(result, "is_error", False)),
        )
