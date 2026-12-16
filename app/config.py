from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field


BASE_DIR = Path(__file__).resolve().parent.parent


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Settings(BaseModel):
    app_name: str = "MCP Analyst"
    app_env: str = Field(default_factory=lambda: os.getenv("APP_ENV", "development"))
    host: str = Field(default_factory=lambda: os.getenv("APP_HOST", "127.0.0.1"))
    port: int = Field(default_factory=lambda: int(os.getenv("APP_PORT", "8000")))
    log_level: str = Field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO").upper())
    allow_demo_mode: bool = Field(default_factory=lambda: _env_bool("ALLOW_DEMO_MODE", True))

    deepseek_api_key: str | None = Field(
        default_factory=lambda: os.getenv("DEEPSEEK_API_KEY") or None
    )
    deepseek_base_url: str = Field(
        default_factory=lambda: os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    )
    deepseek_model: str = Field(
        default_factory=lambda: os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
    )
    temperature: float = 0.1
    agent_max_steps: int = Field(default_factory=lambda: int(os.getenv("AGENT_MAX_STEPS", "6")))

    mcp_mode: str = Field(default_factory=lambda: os.getenv("MCP_MODE", "memory").lower())
    mcp_server_url: str = Field(
        default_factory=lambda: os.getenv("MCP_SERVER_URL", "http://127.0.0.1:8766/mcp")
    )
    mcp_timeout_seconds: int = Field(
        default_factory=lambda: int(os.getenv("MCP_TIMEOUT_SECONDS", "30"))
    )

    sql_max_rows: int = Field(default_factory=lambda: int(os.getenv("SQL_MAX_ROWS", "200")))
    sql_timeout_seconds: int = Field(
        default_factory=lambda: int(os.getenv("SQL_TIMEOUT_SECONDS", "5"))
    )

    base_dir: Path = BASE_DIR
    data_dir: Path = BASE_DIR / "data"
    sales_db_path: Path = BASE_DIR / "data" / "sales.db"
    audit_db_path: Path = BASE_DIR / "data" / "analyst.db"

    @property
    def llm_configured(self) -> bool:
        return bool(self.deepseek_api_key)

    def ensure_directories(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env")
    settings = Settings()
    settings.ensure_directories()
    return settings
