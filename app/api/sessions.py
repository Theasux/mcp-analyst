from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_services
from app.container import AppServices
from app.schemas import MessageOut, SessionDetail, SessionOut


router = APIRouter(prefix="/api/sessions", tags=["sessions"])


def _session_out(record) -> SessionOut:
    return SessionOut(
        id=record.id,
        title=record.title,
        created_at=datetime.fromisoformat(record.created_at),
        updated_at=datetime.fromisoformat(record.updated_at),
        message_count=record.message_count,
    )


@router.get("", response_model=list[SessionOut])
def list_sessions(services: AppServices = Depends(get_services)) -> list[SessionOut]:
    return [_session_out(item) for item in services.repository.list_sessions()]


@router.post("", response_model=SessionOut, status_code=status.HTTP_201_CREATED)
def create_session(services: AppServices = Depends(get_services)) -> SessionOut:
    return _session_out(services.repository.create_session())


@router.get("/{session_id}", response_model=SessionDetail)
def get_session(session_id: str, services: AppServices = Depends(get_services)) -> SessionDetail:
    session = services.repository.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    messages = [
        MessageOut(
            id=item.id,
            session_id=item.session_id,
            role=item.role,
            content=item.content,
            created_at=datetime.fromisoformat(item.created_at),
        )
        for item in services.repository.list_messages(session_id)
    ]
    return SessionDetail(**_session_out(session).model_dump(), messages=messages)


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(session_id: str, services: AppServices = Depends(get_services)) -> None:
    if not services.repository.delete_session(session_id):
        raise HTTPException(status_code=404, detail="会话不存在")
