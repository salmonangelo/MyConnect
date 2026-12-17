import asyncio
from datetime import UTC, timedelta

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorContext, extract_client_ip
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal, get_db
from app.core.errors import ForbiddenError, NotFoundError, ValidationDomainError
from app.core.logging import get_logger
from app.core.permissions import ROLE_PERMISSION_MAP, ROLE_SUPER_ADMIN
from app.core.storage import get_recording_storage
from app.models.ai import AIAgentConfig, AICallSession
from app.models.auth import User
from app.models.base import new_uuid, utc_now
from app.models.crm import Customer, Lead
from app.models.organization import Branch
from app.models.telephony import Call, CallRecording, TelephonyNumber
from app.schemas.ai_conversation import (
    AIBrowserVoiceSessionCreateRequest,
    AISendMessageRequest,
    ExotelOutboundCallRequest,
)
from app.schemas.crm import PublicEnquiryRequest, PublicEnquiryResponse
from app.services import (
    ai_conversation_service,
    ai_guardrails,
    ai_voice_service,
    exotel_voice_service,
    routing_service,
)

router = APIRouter(prefix="/public", tags=["public"])
logger = get_logger(__name__)


async def _trigger_zero_pii_exotel_call(lead_id: str) -> None:
    """Place an Exotel + Gemini Live call automatically after trial booking.

    Customer name and phone number remain in MyConnect CRM and Exotel telephony only;
    Gemini Live receives an opaque session ID and the studio Knowledge Base with zero PII.
    """
    try:
        async with AsyncSessionLocal() as bg_db:
            lead, _customer, actor, _branch_name, _caller_name = await _build_public_lead_actor(
                bg_db, lead_id, check_window=False
            )
            cfg = await ai_guardrails.get_or_init_ai_config(bg_db, actor.organization_id)
            if not cfg.kill_switch_active and (not cfg.is_enabled or not cfg.exotel_voice_enabled):
                cfg.is_enabled = True
                cfg.exotel_voice_enabled = True
                await bg_db.flush()
            await exotel_voice_service.initiate_exotel_outbound_call(
                bg_db,
                actor,
                ExotelOutboundCallRequest(lead_id=lead.id),
                bypass_cooldown=True,
            )
    except Exception as exc:
        logger.warning("public_enquiry_exotel_autocall_failed", lead_id=lead_id, error=str(exc))


async def _build_public_lead_actor(
    db: AsyncSession, lead_id: str, *, check_window: bool = True
) -> tuple[Lead, Customer, ActorContext, str | None, str | None]:
    lead = (await db.execute(select(Lead).where(Lead.id == lead_id))).scalar_one_or_none()
    if not lead:
        raise NotFoundError("Enquiry reference not found")
    customer = (
        await db.execute(select(Customer).where(Customer.id == lead.customer_id))
    ).scalar_one_or_none()
    if not customer or customer.do_not_call or not lead.consent_given:
        raise ForbiddenError("Lead is not eligible for AI callback")

    now = utc_now()
    created = (
        lead.created_at.replace(tzinfo=UTC)
        if lead.created_at.tzinfo is None
        else lead.created_at
    )
    if check_window and now - created > timedelta(hours=2):
        raise ForbiddenError("Public demo call window expired for this enquiry")

    branch = (
        await db.execute(select(Branch).where(Branch.id == lead.branch_id))
    ).scalar_one_or_none()
    caller = None
    if lead.assigned_to_user_id:
        caller = (
            await db.execute(select(User).where(User.id == lead.assigned_to_user_id))
        ).scalar_one_or_none()
    actor_user = caller or (
        await db.execute(
            select(User)
            .where(User.organization_id == lead.organization_id, User.is_active.is_(True))
            .limit(1)
        )
    ).scalar_one_or_none()
    if not actor_user:
        raise NotFoundError("No active studio user available")

    actor = ActorContext(
        user_id=actor_user.id,
        organization_id=lead.organization_id,
        branch_id=None,
        role=ROLE_SUPER_ADMIN,
        team_ids=(),
        permissions=frozenset(ROLE_PERMISSION_MAP[ROLE_SUPER_ADMIN]),
        session_id="public-demo-call",
        ip_address="127.0.0.1",
        recording_access_authorized=True,
    )
    return (
        lead,
        customer,
        actor,
        branch.name if branch else None,
        caller.full_name if caller else None,
    )


@router.post("/enquiries", response_model=PublicEnquiryResponse, status_code=201)
async def submit_public_enquiry(
    payload: PublicEnquiryRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    res = await routing_service.intake_public_enquiry(
        db,
        payload,
        client_ip=extract_client_ip(request),
    )
    settings = get_settings()
    exotel_ready = bool(
        settings.APP_ENV != "test"
        and settings.EXOTEL_ACCOUNT_SID
        and settings.EXOTEL_API_KEY
        and settings.EXOTEL_API_TOKEN
        and settings.EXOTEL_FLOW_ID
        and settings.EXOTEL_CALLER_ID
    )
    if exotel_ready and res.reference_id:
        asyncio.create_task(_trigger_zero_pii_exotel_call(res.reference_id))
        res.ai_call_triggered = True
    return res


@router.post("/enquiries/{lead_id}/voice/start")
async def start_public_enquiry_voice_call(
    lead_id: str,
    db: AsyncSession = Depends(get_db),
):
    lead, customer, actor, branch_name, caller_name = await _build_public_lead_actor(db, lead_id)

    cfg = (
        await db.execute(
            select(AIAgentConfig).where(AIAgentConfig.organization_id == lead.organization_id)
        )
    ).scalar_one_or_none()
    if cfg is None:
        cfg = AIAgentConfig(
            id=new_uuid(),
            organization_id=lead.organization_id,
            is_enabled=True,
            browser_voice_enabled=True,
            respect_business_hours=False,
        )
        db.add(cfg)
        await db.commit()
    elif not cfg.is_enabled or not cfg.browser_voice_enabled or cfg.respect_business_hours:
        cfg.is_enabled = True
        cfg.browser_voice_enabled = True
        cfg.respect_business_hours = False
        await db.commit()

    res = await ai_voice_service.start_browser_voice_session(
        db,
        actor,
        AIBrowserVoiceSessionCreateRequest(lead_id=lead.id),
    )

    # Ensure a linked Call row exists for recording & CRM tracking
    sess = (
        await db.execute(select(AICallSession).where(AICallSession.id == res.session.id))
    ).scalar_one()
    if not sess.call_id:
        out_num = (
            await db.execute(
                select(TelephonyNumber)
                .where(
                    TelephonyNumber.organization_id == lead.organization_id,
                    TelephonyNumber.is_active.is_(True),
                )
                .order_by(TelephonyNumber.direction.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if out_num:
            now = utc_now()
            if lead.first_called_at is None:
                lead.first_called_at = now
            call = Call(
                id=new_uuid(),
                organization_id=lead.organization_id,
                branch_id=lead.branch_id,
                team_id=lead.team_id,
                lead_id=lead.id,
                customer_id=customer.id,
                employee_user_id=lead.assigned_to_user_id,
                telephony_number_id=out_num.id,
                direction="outgoing",
                provider="browser_voice",
                provider_call_id=f"ai_{sess.id}",
                from_e164=out_num.phone_e164,
                to_e164=customer.phone_e164,
                caller_id_e164=out_num.phone_e164,
                status="connected",
                started_at=now,
                answered_at=now,
                disposition_required=False,
                disposition_status="not_required",
            )
            db.add(call)
            await db.flush()
            sess.call_id = call.id
            await db.commit()

    return {
        "session_id": res.session.id,
        "greeting_text": res.greeting_text,
        "audio_base64": res.audio_base64,
        "audio_mime_type": res.audio_mime_type,
        "branch_name": branch_name,
        "caller_name": caller_name,
        "extraction": res.session.extracted_intent_json or {},
    }


@router.post("/enquiries/{lead_id}/voice/turn")
async def public_enquiry_voice_turn(
    lead_id: str,
    session_id: str = Form(...),
    transcript: str | None = Form(default=None),
    audio: UploadFile | None = File(default=None),
    db: AsyncSession = Depends(get_db),
):
    lead, customer, actor, _, _ = await _build_public_lead_actor(db, lead_id)
    sess = (
        await db.execute(
            select(AICallSession).where(
                AICallSession.id == session_id,
                AICallSession.lead_id == lead.id,
                AICallSession.organization_id == lead.organization_id,
            )
        )
    ).scalar_one_or_none()
    if not sess:
        raise NotFoundError("AI voice session not found for this enquiry")

    clean_text = (transcript or "").strip()
    audio_bytes = b""
    audio_mime = "audio/wav"
    if audio is not None:
        audio_bytes = await ai_voice_service.read_bounded_audio_upload(audio)
        audio_mime = (audio.content_type or "audio/webm").split(";")[0].strip().lower()

    if not clean_text and audio_bytes:
        # Use configured STT if not provided by browser SpeechRecognition
        from app.integrations.ai import STTRequest, get_stt_provider

        stt = get_stt_provider()
        stt_resp = await stt.transcribe(
            STTRequest(
                audio_bytes=audio_bytes,
                filename=audio.filename if audio else "turn.webm",
                content_type=audio_mime,
                language_code=sess.language,
                request_id=sess.id,
            )
        )
        clean_text = (stt_resp.transcript or "").strip()

    if not clean_text:
        raise ValidationDomainError("No speech detected; please speak clearly or type a message")

    turn, reply_audio, reply_mime, _ = await ai_conversation_service._process_ai_turn(
        db,
        actor,
        sess.id,
        AISendMessageRequest(message=clean_text),
        expected_channel="browser_voice",
    )

    # Save real audio recording onto CallRecording if audio was captured
    if audio_bytes and sess.call_id:
        storage = get_recording_storage()
        ext = "webm" if "webm" in audio_mime else "wav"
        obj_key = f"orgs/{lead.organization_id}/calls/{sess.call_id}/recording.{ext}"
        storage.put_bytes(obj_key, audio_bytes, audio_mime)
        rec = (
            await db.execute(select(CallRecording).where(CallRecording.call_id == sess.call_id))
        ).scalar_one_or_none()
        if rec:
            rec.object_key = obj_key
            rec.mime_type = audio_mime
            rec.file_size_bytes = len(audio_bytes)
            rec.availability_status = "available"
        else:
            db.add(
                CallRecording(
                    id=new_uuid(),
                    organization_id=lead.organization_id,
                    branch_id=lead.branch_id,
                    call_id=sess.call_id,
                    storage_backend=storage.backend_name(),
                    object_key=obj_key,
                    mime_type=audio_mime,
                    duration_seconds=max(1, len(audio_bytes) // 8000),
                    file_size_bytes=len(audio_bytes),
                    availability_status="available",
                )
            )
        await db.commit()

    return {
        "user_text": turn.user_message.content_text,
        "reply_text": turn.assistant_message.content_text,
        "extraction": turn.extraction.model_dump(),
        "session_status": turn.session.status,
    }


@router.post("/enquiries/{lead_id}/voice/complete")
async def complete_public_enquiry_voice_call(
    lead_id: str,
    session_id: str = Form(...),
    db: AsyncSession = Depends(get_db),
):
    lead, _, _, _, _ = await _build_public_lead_actor(db, lead_id)
    sess = (
        await db.execute(
            select(AICallSession).where(
                AICallSession.id == session_id,
                AICallSession.lead_id == lead.id,
                AICallSession.organization_id == lead.organization_id,
            )
        )
    ).scalar_one_or_none()
    if not sess:
        raise NotFoundError("AI voice session not found")

    now = utc_now()
    if sess.status == "active":
        sess.status = "completed"
        sess.ended_at = now
    if sess.call_id:
        call = (await db.execute(select(Call).where(Call.id == sess.call_id))).scalar_one_or_none()
        if call:
            call.status = "completed"
            call.ended_at = now
            if call.started_at:
                started = (
                    call.started_at.replace(tzinfo=now.tzinfo)
                    if call.started_at.tzinfo is None
                    else call.started_at
                )
                call.duration_seconds = max(1, int((now - started).total_seconds()))
    await db.commit()
    return {"status": "completed", "summary": sess.summary}
