from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    session_id: str | None = None


class SessionOut(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    message_count: int = 0


class MessageOut(BaseModel):
    id: str
    session_id: str
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime


class SessionDetail(SessionOut):
    messages: list[MessageOut] = Field(default_factory=list)


class ToolOut(BaseModel):
    name: str
    description: str
    input_schema: dict[str, Any]


class HealthResponse(BaseModel):
    status: Literal["ok"]
    app: str
    llm_configured: bool
    mcp_mode: str
    tools: list[str]
    database: str


class SampleQuestion(BaseModel):
    title: str
    question: str


class RunOut(BaseModel):
    id: str
    session_id: str
    question: str
    status: str
    answer: str
    created_at: datetime
    finished_at: datetime | None
    events: list[dict[str, Any]]
