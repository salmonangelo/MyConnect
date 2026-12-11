from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorContext, require_permissions
from app.core.database import get_db
from app.schemas.ai_conversation import (
    AIMessageResponse,
    AISendMessageRequest,
    AISessionCreateRequest,
    AISessionDetailResponse,
    AITakeoverRequest,
    AITurnResponse,
)
from app.services import ai_conversation_service

router = APIRouter(prefix="/ai", tags=["ai"])


@router.post("/sessions", response_model=AISessionDetailResponse, status_code=201)
async def create_ai_session(
    payload: AISessionCreateRequest,
    actor: ActorContext = Depends(require_permissions("ai:sessions_run")),
    db: AsyncSession = Depends(get_db),
):
    return await ai_conversation_service.start_text_session(db, actor, payload)


@router.post("/sessions/{session_id}/messages", response_model=AITurnResponse)
async def send_ai_session_message(
    session_id: str,
    payload: AISendMessageRequest,
    actor: ActorContext = Depends(require_permissions("ai:sessions_run")),
    db: AsyncSession = Depends(get_db),
):
    return await ai_conversation_service.process_customer_message(db, actor, session_id, payload)


@router.get("/sessions/{session_id}", response_model=AISessionDetailResponse)
async def get_ai_session(
    session_id: str,
    actor: ActorContext = Depends(require_permissions("ai:sessions_read")),
    db: AsyncSession = Depends(get_db),
):
    return await ai_conversation_service.get_session_detail(db, actor, session_id)


@router.get("/sessions/{session_id}/messages", response_model=list[AIMessageResponse])
async def list_ai_session_messages(
    session_id: str,
    actor: ActorContext = Depends(require_permissions("ai:sessions_read")),
    db: AsyncSession = Depends(get_db),
):
    return await ai_conversation_service.list_session_messages(db, actor, session_id)


@router.post("/sessions/{session_id}/takeover", response_model=AISessionDetailResponse)
async def takeover_ai_session(
    session_id: str,
    payload: AITakeoverRequest,
    actor: ActorContext = Depends(require_permissions("ai:takeover")),
    db: AsyncSession = Depends(get_db),
):
    return await ai_conversation_service.takeover_session(db, actor, session_id, payload)
