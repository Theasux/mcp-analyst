from __future__ import annotations

import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.api.deps import get_services
from app.container import AppServices
from app.schemas import ChatRequest


router = APIRouter(prefix="/api/chat", tags=["chat"])


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


@router.post("/stream")
async def chat_stream(
    payload: ChatRequest,
    services: AppServices = Depends(get_services),
) -> StreamingResponse:
    async def generate() -> AsyncIterator[str]:
        try:
            async for event in services.agent.stream(payload.message, payload.session_id):
                yield _sse(event["type"], event["data"])
        except Exception as exc:
            yield _sse("error", {"message": str(exc)})

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
