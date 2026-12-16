from __future__ import annotations

from dataclasses import dataclass

from app.agent.runtime import AgentRuntime
from app.config import Settings, get_settings
from app.db.audit import AuditRepository
from app.mcp_client import MCPToolkit
from mcp_servers.sales_server import create_sales_server


@dataclass(slots=True)
class AppServices:
    settings: Settings
    repository: AuditRepository
    toolkit: MCPToolkit
    agent: AgentRuntime


def build_services(settings: Settings | None = None) -> AppServices:
    settings = settings or get_settings()
    settings.ensure_directories()
    repository = AuditRepository(settings.audit_db_path)
    if settings.mcp_mode == "http":
        transport = settings.mcp_server_url
    else:
        transport = create_sales_server(
            settings.sales_db_path,
            max_rows=settings.sql_max_rows,
            timeout_seconds=settings.sql_timeout_seconds,
        )
    toolkit = MCPToolkit(transport, timeout_seconds=settings.mcp_timeout_seconds)
    agent = AgentRuntime(settings, repository, toolkit)
    return AppServices(settings, repository, toolkit, agent)
