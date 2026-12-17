from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorContext, require_permissions
from app.core.database import get_db
from app.schemas.ai_conversation import (
    AIAgentConfigResponse,
    AIAgentConfigUpdateRequest,
    AIBrowserVoiceSessionCreateRequest,
    AIBrowserVoiceSessionResponse,
    AIMessageResponse,
    AISendMessageRequest,
    AISessionCreateRequest,
    AISessionDetailResponse,
    AITakeoverRequest,
    AITurnResponse,
    AIVoiceTurnResponse,
    ExotelOutboundCallRequest,
    ExotelOutboundCallResponse,
    ToneOutboundCallRequest,
    ToneOutboundCallResponse,
    TwilioOutboundCallRequest,
    TwilioOutboundCallResponse,
)
from app.services import (
    ai_conversation_service,
    ai_voice_service,
    exotel_voice_service,
    tone_ws_service,
    twilio_voice_service,
)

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


class KnowledgeBasePayload(BaseModel):
    content: str = Field(..., min_length=1, max_length=25000)


@router.get("/knowledge-base", response_model=KnowledgeBasePayload)
async def get_ai_knowledge_base(
    actor: ActorContext = Depends(require_permissions("ai:config_read")),
):
    return KnowledgeBasePayload(content=exotel_voice_service.get_knowledge_base_text())


@router.put("/knowledge-base", response_model=KnowledgeBasePayload)
async def update_ai_knowledge_base(
    payload: KnowledgeBasePayload,
    actor: ActorContext = Depends(require_permissions("ai:config_write")),
):
    saved = exotel_voice_service.save_knowledge_base_text(payload.content)
    return KnowledgeBasePayload(content=saved)


@router.get("/config", response_model=AIAgentConfigResponse)
async def get_ai_config(
    actor: ActorContext = Depends(require_permissions("ai:config_read")),
    db: AsyncSession = Depends(get_db),
):
    return await ai_voice_service.get_ai_agent_config(db, actor)


@router.put("/config", response_model=AIAgentConfigResponse)
async def update_ai_config(
    payload: AIAgentConfigUpdateRequest,
    actor: ActorContext = Depends(require_permissions("ai:config_write")),
    db: AsyncSession = Depends(get_db),
):
    return await ai_voice_service.update_ai_agent_config(db, actor, payload)


@router.post("/voice/sessions", response_model=AIBrowserVoiceSessionResponse, status_code=201)
async def create_browser_voice_session(
    payload: AIBrowserVoiceSessionCreateRequest,
    actor: ActorContext = Depends(require_permissions("ai:sessions_run")),
    db: AsyncSession = Depends(get_db),
):
    return await ai_voice_service.start_browser_voice_session(db, actor, payload)


@router.post("/voice/sessions/{session_id}/audio-turn", response_model=AIVoiceTurnResponse)
async def send_browser_voice_audio_turn(
    session_id: str,
    audio: UploadFile = File(...),
    idempotency_key: str | None = Form(default=None),
    actor: ActorContext = Depends(require_permissions("ai:sessions_run")),
    db: AsyncSession = Depends(get_db),
):
    audio_bytes = await ai_voice_service.read_bounded_audio_upload(audio)
    return await ai_voice_service.process_browser_voice_turn(
        db,
        actor,
        session_id,
        audio_bytes=audio_bytes,
        filename=audio.filename,
        content_type=audio.content_type,
        idempotency_key=idempotency_key,
    )


@router.post("/voice/tone/calls", response_model=ToneOutboundCallResponse, status_code=201)
async def initiate_tone_ai_call(
    payload: ToneOutboundCallRequest,
    actor: ActorContext = Depends(require_permissions("ai:sessions_run")),
    db: AsyncSession = Depends(get_db),
):
    return await tone_ws_service.initiate_tone_outbound_call(db, actor, payload)


@router.post("/voice/twilio/calls", response_model=TwilioOutboundCallResponse, status_code=201)
async def initiate_twilio_ai_call(
    payload: TwilioOutboundCallRequest,
    actor: ActorContext = Depends(require_permissions("ai:sessions_run")),
    db: AsyncSession = Depends(get_db),
):
    return await twilio_voice_service.initiate_twilio_outbound_call(db, actor, payload)


@router.post("/voice/exotel/calls", response_model=ExotelOutboundCallResponse, status_code=201)
async def initiate_exotel_ai_call(
    payload: ExotelOutboundCallRequest,
    actor: ActorContext = Depends(require_permissions("ai:sessions_run")),
    db: AsyncSession = Depends(get_db),
):
    return await exotel_voice_service.initiate_exotel_outbound_call(db, actor, payload)


@router.api_route("/voice/twilio/twiml", methods=["GET", "POST"])
async def twilio_ai_twiml(token: str = Query(..., min_length=10)):
    """Return TwiML connecting Twilio Media Streams to MyConnect's AI WebSocket."""
    from html import escape
    from app.core.config import get_settings
    from app.integrations.tone.auth import verify_tone_call_auth_token

    verify_tone_call_auth_token(token)
    stream_url = twilio_voice_service._build_twilio_stream_wss_url(get_settings().PUBLIC_BASE_URL)
    twiml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Response><Connect>"
        f'<Stream url="{escape(stream_url)}">'
        f'<Parameter name="call_token" value="{escape(token)}" />'
        "</Stream>"
        "</Connect></Response>"
    )
    return Response(content=twiml, media_type="application/xml")
