import asyncio
import audioop
import base64
import json
import sys
from pathlib import Path
from typing import Any

import httpx
import websockets
from fastapi import WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorContext, build_actor_context
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.core.errors import ConflictError, ForbiddenError, ValidationDomainError
from app.core.logging import get_logger
from app.core.permissions import ROLE_PERMISSION_MAP, ROLE_SUPER_ADMIN
from app.core.phone import normalize_e164
from app.core.storage import get_recording_storage
from app.integrations.ai import (
    STTRequest,
    TTSRequest,
    get_ai_provider,
    get_stt_provider,
    get_tts_provider,
)
from app.integrations.tone.audio import (
    ToneAudioUtteranceDetector,
    resample_pcm16,
    tone_audio_to_wav_bytes,
    wav_bytes_to_tone_frames,
)
from app.models.ai import AIAgentConfig, AICallSession, AIMessage
from app.models.auth import User
from app.models.base import new_uuid, utc_now
from app.models.crm import Customer, Lead, LeadActivity
from app.models.telephony import Call, CallRecording, TelephonyNumber
from app.schemas.ai_conversation import (
    AILeadExtraction,
    AISendMessageRequest,
    AISessionCreateRequest,
    ExotelOutboundCallRequest,
    ExotelOutboundCallResponse,
)
from app.services import ai_conversation_service
from app.services.ai_guardrails import enforce_ai_call_eligibility, get_or_init_ai_config
from app.services.audit_service import write_audit_log
from app.services.crm_service import get_lead_in_scope

logger = get_logger(__name__)

_GROQ_HTTP_CLIENT: httpx.AsyncClient | None = None
_SARVAM_HTTP_CLIENT: httpx.AsyncClient | None = None


def _get_groq_client() -> httpx.AsyncClient:
    global _GROQ_HTTP_CLIENT
    if _GROQ_HTTP_CLIENT is None or _GROQ_HTTP_CLIENT.is_closed:
        _GROQ_HTTP_CLIENT = httpx.AsyncClient(timeout=15.0)
    return _GROQ_HTTP_CLIENT


def _get_sarvam_client() -> httpx.AsyncClient:
    global _SARVAM_HTTP_CLIENT
    if _SARVAM_HTTP_CLIENT is None or _SARVAM_HTTP_CLIENT.is_closed:
        _SARVAM_HTTP_CLIENT = httpx.AsyncClient(timeout=15.0)
    return _SARVAM_HTTP_CLIENT


async def _fast_transcribe(wav_bytes: bytes, *, session_id: str, language: str) -> tuple[str, int]:
    import time

    settings = get_settings()
    groq_key = (settings.GROQ_API_KEY or "").strip()
    if groq_key:
        t0 = time.perf_counter()
        client = _get_groq_client()
        resp = await client.post(
            f"{(settings.GROQ_BASE_URL or 'https://api.groq.com/openai/v1').rstrip('/')}/audio/transcriptions",
            headers={"Authorization": f"Bearer {groq_key}"},
            data={"model": "whisper-large-v3-turbo", "language": "en"},
            files={"file": ("exotel.wav", wav_bytes, "audio/wav")},
        )
        if resp.status_code == 200:
            text = str(resp.json().get("text") or "").strip()
            return text, int((time.perf_counter() - t0) * 1000)

    stt = get_stt_provider(http_client=_get_sarvam_client())
    stt_resp = await stt.transcribe(
        STTRequest(
            audio_bytes=wav_bytes,
            filename="exotel.wav",
            content_type="audio/wav",
            language_code=language,
            request_id=session_id,
        )
    )
    return (stt_resp.transcript or "").strip(), stt_resp.latency_ms


def _normalize_exotel_encoding(raw_enc: str | None) -> str:
    enc = (raw_enc or "linear16").strip().lower()
    if enc in ("slin", "pcm", "pcm16", "l16", "audio/l16", "linear16"):
        return "linear16"
    if enc in ("mulaw", "ulaw", "audio/x-mulaw", "audio/mulaw"):
        return "audio/x-mulaw"
    return "linear16"


async def initiate_exotel_outbound_call(
    db: AsyncSession,
    actor: ActorContext,
    payload: ExotelOutboundCallRequest,
    *,
    http_client: httpx.AsyncClient | None = None,
    bypass_cooldown: bool = False,
) -> ExotelOutboundCallResponse:
    """Place a real outbound call via Exotel Calls/connect.json wired to the Voicebot Flow."""
    if "ai:sessions_run" not in actor.permissions:
        raise ForbiddenError("Missing required permission: ai:sessions_run")

    settings = get_settings()
    account_sid = (settings.EXOTEL_ACCOUNT_SID or "").strip()
    api_key = (settings.EXOTEL_API_KEY or "").strip()
    api_token = (settings.EXOTEL_API_TOKEN or "").strip()
    subdomain = (settings.EXOTEL_SUBDOMAIN or "api.exotel.com").strip()
    flow_id = (settings.EXOTEL_FLOW_ID or "").strip()
    caller_id = (settings.EXOTEL_CALLER_ID or "").strip()

    if not all([account_sid, api_key, api_token, flow_id, caller_id]):
        raise ValidationDomainError(
            "EXOTEL_ACCOUNT_SID, EXOTEL_API_KEY, EXOTEL_API_TOKEN, EXOTEL_FLOW_ID, and EXOTEL_CALLER_ID must be configured"
        )

    lead, customer = await get_lead_in_scope(db, actor, payload.lead_id)
    if bypass_cooldown:
        if customer.do_not_call or not lead.consent_given:
            raise ForbiddenError("Lead is not eligible for AI callback")
    else:
        await enforce_ai_call_eligibility(
            db,
            organization_id=actor.organization_id,
            lead=lead,
            customer=customer,
            channel="exotel_voice",
            actor=actor,
        )

    detail, _, _, _ = await ai_conversation_service._start_ai_session(
        db,
        actor,
        AISessionCreateRequest(lead_id=payload.lead_id, language=payload.language),
        channel="exotel_voice",
        auto_commit=False,
        bypass_cooldown=bypass_cooldown,
    )
    session = (
        await db.execute(select(AICallSession).where(AICallSession.id == detail.id))
    ).scalar_one()

    out_num = (
        await db.execute(
            select(TelephonyNumber)
            .where(
                TelephonyNumber.organization_id == actor.organization_id,
                TelephonyNumber.is_active.is_(True),
            )
            .order_by(TelephonyNumber.direction.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    call: Call | None = None
    if out_num:
        now = utc_now()
        if lead.first_called_at is None:
            lead.first_called_at = now
        call = Call(
            id=new_uuid(),
            organization_id=actor.organization_id,
            branch_id=lead.branch_id,
            team_id=lead.team_id,
            lead_id=lead.id,
            customer_id=customer.id,
            employee_user_id=lead.assigned_to_user_id or actor.user_id,
            telephony_number_id=out_num.id,
            direction="outgoing",
            provider="exotel_voice",
            from_e164=caller_id,
            to_e164=customer.phone_e164,
            caller_id_e164=caller_id,
            status="queued",
            started_at=now,
            disposition_required=False,
            disposition_status="not_required",
        )
        db.add(call)
        await db.flush()
        session.call_id = call.id

    flow_url = f"http://my.exotel.com/{account_sid}/exoml/start_voice/{flow_id}"
    connect_url = f"https://{subdomain}/v1/Accounts/{account_sid}/Calls/connect.json"
    form_data = {
        "From": customer.phone_e164,
        "CallerId": caller_id,
        "Url": flow_url,
        "CustomField": f"ai_session:{session.id}",
        "Record": "true",
    }

    try:
        if http_client is not None:
            resp = await http_client.post(
                connect_url,
                data=form_data,
                auth=(api_key, api_token),
                timeout=15.0,
            )
        else:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    connect_url,
                    data=form_data,
                    auth=(api_key, api_token),
                )
    except httpx.RequestError as exc:
        await db.rollback()
        raise ConflictError(f"Exotel API request failed: {exc}") from exc

    if resp.status_code >= 400:
        await db.rollback()
        err_msg = resp.text[:240]
        try:
            err_msg = str(resp.json().get("RestException", {}).get("Message") or err_msg)
        except ValueError:
            pass
        raise ValidationDomainError(f"Exotel rejected outbound call ({resp.status_code}): {err_msg}")

    data = resp.json()
    call_obj = data.get("Call") if isinstance(data, dict) else {}
    if not isinstance(call_obj, dict):
        call_obj = {}
    call_sid = str(call_obj.get("Sid") or "")
    exotel_status = str(call_obj.get("Status") or "in-progress")

    session.tone_call_id = call_sid
    if call is not None and call_sid:
        call.provider_call_id = call_sid

    db.add(
        LeadActivity(
            organization_id=actor.organization_id,
            branch_id=lead.branch_id,
            lead_id=lead.id,
            customer_id=customer.id,
            actor_user_id=actor.user_id,
            activity_type="ai_exotel_call_initiated",
            summary=f"Initiated Exotel AI voice call ({call_sid})",
            metadata_json={"session_id": session.id, "exotel_call_sid": call_sid},
        )
    )
    await write_audit_log(
        db,
        organization_id=actor.organization_id,
        branch_id=lead.branch_id,
        actor_user_id=actor.user_id,
        action="ai.exotel_call_initiated",
        resource_type="ai_call_session",
        resource_id=session.id,
        ip_address=actor.ip_address,
        metadata={"lead_id": lead.id, "exotel_call_sid": call_sid},
    )
    await db.commit()

    detail = await ai_conversation_service.get_session_detail(db, actor, session.id)
    logger.info(
        "exotel_outbound_ai_call_initiated",
        session_id=session.id,
        exotel_call_sid=call_sid,
        status=exotel_status,
    )
    return ExotelOutboundCallResponse(
        session=detail,
        exotel_call_sid=call_sid,
        exotel_status=exotel_status,
        caller_id=caller_id,
        to_number=customer.phone_e164,
    )


async def _resolve_exotel_ws_session(
    db: AsyncSession,
    *,
    call_sid: str | None,
    from_number: str | None,
    custom_params: dict[str, Any],
) -> tuple[AICallSession, ActorContext, AIAgentConfig] | None:
    sess: AICallSession | None = None

    # 1. Exact match by Exotel CallSid
    if call_sid:
        sess = (
            await db.execute(
                select(AICallSession)
                .where(AICallSession.tone_call_id == call_sid)
                .order_by(AICallSession.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()

    # 2. Match by CustomField / custom_parameters
    if sess is None:
        raw_cf = str(
            custom_params.get("CustomField")
            or custom_params.get("custom_field")
            or custom_params.get("session_id")
            or ""
        ).strip()
        if raw_cf.startswith("ai_session:"):
            raw_cf = raw_cf.split(":", 1)[1].strip()
        if raw_cf:
            sess = (
                await db.execute(select(AICallSession).where(AICallSession.id == raw_cf))
            ).scalar_one_or_none()

    # 3. Fallback to most recent unbound active exotel_voice session (never steal another CallSid's session)
    if sess is None:
        sess = (
            await db.execute(
                select(AICallSession)
                .where(
                    AICallSession.channel == "exotel_voice",
                    AICallSession.status == "active",
                    AICallSession.tone_call_id.is_(None),
                )
                .order_by(AICallSession.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()

    # 4. Inbound call: match caller phone to latest lead or fallback to org's latest lead
    if sess is None:
        customer = None
        if from_number:
            try:
                norm = normalize_e164(from_number)
                customer = (
                    await db.execute(
                        select(Customer).where(Customer.phone_e164 == norm).limit(1)
                    )
                ).scalar_one_or_none()
            except Exception:
                customer = None
        lead_stmt = select(Lead).order_by(Lead.created_at.desc()).limit(1)
        if customer:
            lead_stmt = (
                select(Lead)
                .where(Lead.customer_id == customer.id)
                .order_by(Lead.created_at.desc())
                .limit(1)
            )
        lead = (await db.execute(lead_stmt)).scalar_one_or_none()
        if not lead:
            return None
        call_id: str | None = None
        tn = (
            await db.execute(
                select(TelephonyNumber)
                .where(TelephonyNumber.organization_id == lead.organization_id)
                .limit(1)
            )
        ).scalar_one_or_none()
        if tn:
            caller_e164 = customer.phone_e164 if customer else "+910000000000"
            if from_number:
                try:
                    caller_e164 = normalize_e164(from_number)
                except Exception:
                    pass
            existing_call = None
            if call_sid:
                existing_call = (
                    await db.execute(select(Call).where(Call.provider_call_id == call_sid))
                ).scalar_one_or_none()
            if existing_call:
                call_id = existing_call.id
            else:
                inbound_call = Call(
                    id=new_uuid(),
                    organization_id=lead.organization_id,
                    branch_id=lead.branch_id,
                    team_id=lead.team_id,
                    lead_id=lead.id,
                    customer_id=lead.customer_id,
                    employee_user_id=lead.assigned_to_user_id,
                    telephony_number_id=tn.id,
                    direction="incoming",
                    provider="exotel_voice",
                    provider_call_id=call_sid,
                    from_e164=caller_e164,
                    to_e164=tn.phone_e164,
                    caller_id_e164=tn.phone_e164,
                    status="in_progress",
                    started_at=utc_now(),
                    disposition_required=False,
                )
                db.add(inbound_call)
                await db.flush()
                call_id = inbound_call.id
        sess = AICallSession(
            id=new_uuid(),
            organization_id=lead.organization_id,
            branch_id=lead.branch_id,
            team_id=lead.team_id,
            lead_id=lead.id,
            customer_id=lead.customer_id,
            call_id=call_id,
            assigned_user_id=lead.assigned_to_user_id,
            tone_call_id=call_sid,
            channel="exotel_voice",
            direction="inbound",
            provider="gemini_live" if (get_settings().GEMINI_API_KEY or "").strip() else "sarvam",
            status="active",
            language="ta-IN",
            started_at=utc_now(),
        )
        db.add(sess)
        await db.flush()
        db.add(
            AIMessage(
                organization_id=lead.organization_id,
                session_id=sess.id,
                role="assistant",
                content_text="Hi! Thanks for calling SLAM Fitness Studio. How can I help you with your fitness goals today?",
                metadata_json={"greeting": True},
            )
        )
        await db.commit()

    user_id = sess.assigned_user_id
    if not user_id:
        u = (
            await db.execute(
                select(User)
                .where(User.organization_id == sess.organization_id, User.is_active.is_(True))
                .limit(1)
            )
        ).scalar_one_or_none()
        user_id = u.id if u else new_uuid()

    actor = ActorContext(
        user_id=user_id,
        organization_id=sess.organization_id,
        branch_id=None,
        role=ROLE_SUPER_ADMIN,
        team_ids=(),
        permissions=frozenset(ROLE_PERMISSION_MAP[ROLE_SUPER_ADMIN]),
        session_id="exotel-ws",
        ip_address="127.0.0.1",
        recording_access_authorized=True,
    )
    cfg = await get_or_init_ai_config(db, sess.organization_id)
    return sess, actor, cfg


async def _persist_gemini_tool_form(
    *,
    session_id: str,
    actor: ActorContext,
    args: dict[str, Any],
) -> None:
    """Persist CRM form fields extracted by Gemini Live's save_lead_form tool call."""
    from datetime import timedelta
    from app.models.operations import FollowUp

    async with AsyncSessionLocal() as db:
        sess = (
            await db.execute(select(AICallSession).where(AICallSession.id == session_id))
        ).scalar_one_or_none()
        if not sess:
            return
        lead = (
            await db.execute(select(Lead).where(Lead.id == sess.lead_id))
        ).scalar_one_or_none()
        customer = (
            await db.execute(select(Customer).where(Customer.id == sess.customer_id))
        ).scalar_one_or_none()
        if not lead or not customer:
            return

        ext = ai_conversation_service._merge_extractions(
            sess.extracted_intent_json,
            AILeadExtraction(
                fitness_goal=args.get("fitness_goal"),
                preferred_time=args.get("preferred_time"),
                preferred_days=args.get("preferred_days"),
                location_preference=args.get("location_preference"),
                trial_interest=args.get("trial_interest"),
                budget=args.get("budget"),
                satisfaction_score=args.get("satisfaction_score"),
                followup_preference=args.get("followup_preference"),
                customer_notes=args.get("customer_notes"),
                qualification_status="qualified"
                if args.get("trial_interest") is not None or args.get("fitness_goal")
                else "in_progress",
                next_recommended_action="schedule_trial"
                if args.get("trial_interest")
                else "schedule_followup",
            ),
        )
        followup_pref = str(args.get("followup_preference") or "").strip() or None
        satisfaction_score = args.get("satisfaction_score")
        customer_notes = str(args.get("customer_notes") or "").strip() or None
        intent_dump = ext.model_dump()
        if followup_pref is not None:
            intent_dump["followup_preference"] = followup_pref
        if satisfaction_score is not None:
            intent_dump["satisfaction_score"] = satisfaction_score
        if customer_notes is not None:
            intent_dump["customer_notes"] = customer_notes
        sess.extracted_intent_json = intent_dump
        sess.summary = ai_conversation_service._build_conversation_summary(
            customer.full_name, ext, max(2, sess.turn_count)
        )
        if not lead.goal and ext.fitness_goal:
            lead.goal = ext.fitness_goal[:160]
        if not lead.location_input and ext.location_preference:
            lead.location_input = ext.location_preference[:160]

        followup_scheduled = bool(followup_pref or ext.trial_interest)
        if followup_scheduled and (lead.assigned_to_user_id or actor.user_id):
            db.add(
                FollowUp(
                    organization_id=sess.organization_id,
                    branch_id=lead.branch_id,
                    team_id=lead.team_id,
                    lead_id=lead.id,
                    customer_id=customer.id,
                    assigned_to_user_id=lead.assigned_to_user_id or actor.user_id,
                    created_by_user_id=actor.user_id,
                    title=f"AI Live Call Follow-up: {customer.full_name}",
                    notes=sess.summary or followup_pref,
                    due_at=utc_now() + timedelta(hours=2),
                    status="Pending",
                )
            )
        rec_disp = ai_conversation_service._map_recommended_disposition(ext)
        if rec_disp:
            sess.recommended_disposition = rec_disp
        if lead.status in {"New", "Assigned"}:
            lead.status = "Trial scheduled" if ext.trial_interest else "Follow-up"
        db.add(
            LeadActivity(
                organization_id=sess.organization_id,
                branch_id=lead.branch_id,
                lead_id=lead.id,
                customer_id=customer.id,
                actor_user_id=actor.user_id,
                activity_type="ai_qualification_updated",
                summary=(sess.summary or "Gemini Live updated lead qualification")[:500],
                metadata_json={"session_id": sess.id, "tool": "save_lead_form", **intent_dump},
            )
        )
        await db.commit()
        print(f"\n[EXOTEL] CRM Form Saved: {intent_dump}", flush=True)


_KB_PATH = Path(__file__).resolve().parent.parent / "data" / "slam_knowledge_base.md"


def get_knowledge_base_text() -> str:
    """Load the editable studio knowledge base Markdown for Gemini Live calls."""
    try:
        if _KB_PATH.is_file():
            return _KB_PATH.read_text(encoding="utf-8").strip()
    except Exception as exc:
        logger.warning("knowledge_base_read_failed", error=str(exc))
    return ""


def save_knowledge_base_text(content: str) -> str:
    """Persist studio knowledge base Markdown so live calls pick up edits immediately."""
    cleaned = content.strip()
    if not cleaned:
        raise ValidationDomainError("Knowledge base content cannot be empty")
    _KB_PATH.parent.mkdir(parents=True, exist_ok=True)
    _KB_PATH.write_text(cleaned + "\n", encoding="utf-8")
    return cleaned


def _load_knowledge_base_text() -> str:
    return get_knowledge_base_text()


async def _run_gemini_live_bridge(
    *,
    exotel_ws: WebSocket,
    gemini_key: str,
    stream_sid: str,
    call_sid: str | None,
    from_num: str | None,
    custom_params: dict[str, Any],
    sample_rate: int,
    inbound_chunks: list[bytes],
    ctx_holder: dict[str, Any],
) -> None:
    """Bidirectional real-time audio bridge between Exotel Voicebot and Gemini Live."""
    gemini_url = (
        "wss://generativelanguage.googleapis.com/ws/"
        f"google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent?key={gemini_key}"
    )
    inbound_bytes = 0
    pcm_out_buf = bytearray()
    sent_first_audio = False
    in_ratecv_state: Any = None
    exotel_out_q: asyncio.Queue[str | None] = asyncio.Queue(maxsize=200)

    async def _bg_resolve_session() -> None:
        try:
            async with AsyncSessionLocal() as db:
                resolved = await _resolve_exotel_ws_session(
                    db,
                    call_sid=call_sid,
                    from_number=from_num,
                    custom_params=custom_params,
                )
                if resolved:
                    sess, actor, _ = resolved
                    ctx_holder["session_id"] = sess.id
                    ctx_holder["actor"] = actor
                    print(f"[EXOTEL-GEMINI] DB session linked: {sess.id}", flush=True)
        except Exception as exc:
            print(f"[EXOTEL-GEMINI] DB resolve error: {exc}", flush=True)

    bg_task = asyncio.create_task(_bg_resolve_session())

    async def _flush_exotel_audio(force: bool = False) -> None:
        nonlocal pcm_out_buf, sent_first_audio
        # Send 3200-byte (200ms @ 8kHz PCM16) frames (Exotel requirement: 3.2KB - 100KB, multiple of 320)
        while len(pcm_out_buf) >= 3200:
            chunk = bytes(pcm_out_buf[:3200])
            del pcm_out_buf[:3200]
            if not sent_first_audio:
                sent_first_audio = True
                logger.info("exotel_gemini_streaming_audio", call_sid=call_sid)
            await exotel_out_q.put(
                json.dumps(
                    {
                        "event": "media",
                        "stream_sid": stream_sid,
                        "media": {"payload": base64.b64encode(chunk).decode("ascii")},
                    }
                )
            )
        if force and pcm_out_buf:
            rem = len(pcm_out_buf) % 320
            if rem != 0:
                pcm_out_buf.extend(b"\x00" * (320 - rem))
            if len(pcm_out_buf) < 3200:
                pcm_out_buf.extend(b"\x00" * (3200 - len(pcm_out_buf)))
            chunk = bytes(pcm_out_buf)
            pcm_out_buf.clear()
            await exotel_out_q.put(
                json.dumps(
                    {
                        "event": "media",
                        "stream_sid": stream_sid,
                        "media": {"payload": base64.b64encode(chunk).decode("ascii")},
                    }
                )
            )

    async def _to_exotel() -> None:
        try:
            while True:
                payload = await exotel_out_q.get()
                if payload is None:
                    break
                await exotel_ws.send_text(payload)
        except (WebSocketDisconnect, RuntimeError):
            pass

    async with websockets.connect(gemini_url, max_size=8 * 1024 * 1024, ping_interval=None) as gemini_ws:
        kb_text = _load_knowledge_base_text()
        system_prompt_text = (
            "You are a chill, friendly, everyday voice assistant for SLAM Fitness Studio in Chennai. "
            "Speak casually and naturally like a real gym front-desk buddy—never robotic, scripted, or overly formal. "
            "MAIN LANGUAGE — TAMIL: Your primary default language is natural everyday spoken Chennai Tamil (pechu Tamil / Tanglish). "
            "Start EVERY call in Tamil and continue in casual spoken Tamil by default! "
            "Only switch to English (or Hindi) if the caller explicitly speaks full English or asks you to speak English. "
            "If they mix Tamil and English words (Tanglish), always reply in natural spoken Chennai Tamil. "
            "Keep every reply super short (1-2 casual spoken sentences). "
            "During the chat, naturally find out: "
            "1) their fitness goal, 2) preferred area/branch, "
            "3) preferred workout days & time, 4) if they'd like a free trial, "
            "5) their quick rating (1-5) and when we should follow up. "
            "Answer caller questions strictly using the Studio Knowledge Base below; never invent prices or fake facts. "
            "As soon as you gather details, call save_lead_form with values normalized into English."
        )
        if kb_text:
            system_prompt_text += f"\n\n--- STUDIO KNOWLEDGE BASE ---\n{kb_text}"

        setup_msg = {
            "setup": {
                "model": "models/gemini-4-live",
                "generationConfig": {
                    "responseModalities": ["AUDIO"],
                    "thinkingConfig": {"thinkingLevel": "minimal"},
                    "speechConfig": {
                        "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Zephyr"}}
                    },
                },
                "realtimeInputConfig": {
                    "automaticActivityDetection": {
                        "startOfSpeechSensitivity": "START_SENSITIVITY_LOW",
                        "endOfSpeechSensitivity": "END_SENSITIVITY_HIGH",
                        "silenceDurationMs": 400,
                        "prefixPaddingMs": 80,
                    }
                },
                "inputAudioTranscription": {},
                "outputAudioTranscription": {},
                "systemInstruction": {
                    "parts": [{"text": system_prompt_text}]
                },
                "tools": [
                    {
                        "functionDeclarations": [
                            {
                                "name": "save_lead_form",
                                "description": "Save the customer's fitness enquiry details, satisfaction score, and follow-up preference to the CRM.",
                                "parameters": {
                                    "type": "OBJECT",
                                    "properties": {
                                        "fitness_goal": {"type": "STRING"},
                                        "location_preference": {"type": "STRING"},
                                        "preferred_time": {"type": "STRING"},
                                        "preferred_days": {"type": "STRING"},
                                        "trial_interest": {"type": "BOOLEAN"},
                                        "budget": {"type": "STRING"},
                                        "satisfaction_score": {"type": "INTEGER"},
                                        "followup_preference": {"type": "STRING"},
                                        "customer_notes": {"type": "STRING"},
                                    },
                                },
                            }
                        ]
                    }
                ],
            }
        }
        await gemini_ws.send(json.dumps(setup_msg))
        await asyncio.wait_for(gemini_ws.recv(), timeout=10.0)
        print(f"[EXOTEL-GEMINI] Gemini Live connected for call_sid={call_sid}", flush=True)

        greeting_ready = asyncio.Event()

        async def _release_greeting_guard() -> None:
            await asyncio.sleep(3.5)
            greeting_ready.set()

        greeting_guard_task = asyncio.create_task(_release_greeting_guard())

        # Trigger immediate spoken greeting
        await gemini_ws.send(
            json.dumps(
                {
                    "clientContent": {
                        "turns": [
                            {
                                "role": "user",
                                "parts": [
                                    {
                                        "text": "Greet the caller warmly right away in natural spoken Chennai Tamil (pechu Tamil / Tanglish)—for example: 'வணக்கம்! SLAM Fitness-ல இருந்து பேசுறேன், உங்களுக்கு இன்னைக்கு என்ன fitness goal-க்கு help வேணும்?'—chill and friendly, not formal Tamil."
                                    }
                                ],
                            }
                        ],
                        "turnComplete": True,
                    }
                }
            )
        )

        async def _from_gemini() -> None:
            active_speaker: str | None = None
            out_ratecv_state: Any = None

            def _end_transcript_line() -> None:
                nonlocal active_speaker
                if active_speaker is not None:
                    sys.stdout.write("\n")
                    sys.stdout.flush()
                    active_speaker = None

            def _stream_transcript(speaker: str, chunk_text: str) -> None:
                nonlocal active_speaker
                if not chunk_text:
                    return
                if active_speaker != speaker:
                    _end_transcript_line()
                    sys.stdout.write(f"[EXOTEL-GEMINI] {speaker}: ")
                    active_speaker = speaker
                sys.stdout.write(chunk_text)
                sys.stdout.flush()

            try:
                async for raw in gemini_ws:
                    data = json.loads(raw)
                    sc = data.get("serverContent") or {}
                    if sc.get("interrupted"):
                        _end_transcript_line()
                        pcm_out_buf.clear()
                        out_ratecv_state = None
                        while not exotel_out_q.empty():
                            try:
                                exotel_out_q.get_nowait()
                            except asyncio.QueueEmpty:
                                break
                        await exotel_out_q.put(
                            json.dumps({"event": "clear", "stream_sid": stream_sid})
                        )
                    in_tr = sc.get("inputTranscription") or {}
                    if in_tr.get("text"):
                        _stream_transcript("Customer", in_tr["text"])
                    out_tr = sc.get("outputTranscription") or {}
                    if out_tr.get("text"):
                        _stream_transcript("AI", out_tr["text"])

                    mt = sc.get("modelTurn") or {}
                    for part in mt.get("parts") or []:
                        if active_speaker == "Customer":
                            _end_transcript_line()
                        inline = part.get("inlineData")
                        if inline and inline.get("data"):
                            pcm24k = base64.b64decode(inline["data"])
                            if sample_rate != 24000:
                                pcm8k, out_ratecv_state = audioop.ratecv(
                                    pcm24k, 2, 1, 24000, sample_rate, out_ratecv_state
                                )
                            else:
                                pcm8k = pcm24k
                            pcm_out_buf.extend(pcm8k)
                            await _flush_exotel_audio(force=False)

                    if sc.get("turnComplete"):
                        greeting_ready.set()
                        _end_transcript_line()
                        await _flush_exotel_audio(force=True)

                    tc = data.get("toolCall") or {}
                    for fc in tc.get("functionCalls") or []:
                        if fc.get("name") == "save_lead_form":
                            sid = ctx_holder.get("session_id")
                            act = ctx_holder.get("actor")
                            tool_status = "saved"
                            if sid and act:
                                try:
                                    await _persist_gemini_tool_form(
                                        session_id=sid,
                                        actor=act,
                                        args=fc.get("args") or {},
                                    )
                                except Exception as exc:
                                    tool_status = "error"
                                    _end_transcript_line()
                                    print(f"[EXOTEL] CRM Save error (call kept live): {exc}", flush=True)
                            await gemini_ws.send(
                                json.dumps(
                                    {
                                        "toolResponse": {
                                            "functionResponses": [
                                                {
                                                    "id": fc.get("id"),
                                                    "name": "save_lead_form",
                                                    "response": {"status": tool_status},
                                                }
                                            ]
                                        }
                                    }
                                )
                            )
            except websockets.ConnectionClosed as exc:
                print(
                    f"[EXOTEL-GEMINI] Gemini WS closed (code={exc.code}, reason={exc.reason})",
                    flush=True,
                )
            except (WebSocketDisconnect, RuntimeError):
                pass
            except Exception as exc:
                print(f"[EXOTEL-GEMINI] Receiver error: {exc}", flush=True)
            finally:
                _end_transcript_line()

        send_task = asyncio.create_task(_to_exotel())
        recv_task = asyncio.create_task(_from_gemini())
        try:
            while True:
                raw_text = await exotel_ws.receive_text()
                try:
                    msg = json.loads(raw_text)
                except ValueError:
                    continue
                ev = str(msg.get("event") or "").lower()
                if ev == "media":
                    b64 = (msg.get("media") or {}).get("payload")
                    if not b64:
                        continue
                    chunk = base64.b64decode(b64)
                    if inbound_bytes < 5 * 1024 * 1024:
                        inbound_chunks.append(chunk)
                        inbound_bytes += len(chunk)
                    if not greeting_ready.is_set():
                        continue
                    if sample_rate != 16000:
                        pcm16k, in_ratecv_state = audioop.ratecv(
                            chunk, 2, 1, sample_rate, 16000, in_ratecv_state
                        )
                    else:
                        pcm16k = chunk
                    await gemini_ws.send(
                        json.dumps(
                            {
                                "realtimeInput": {
                                    "audio": {
                                        "mimeType": "audio/pcm;rate=16000",
                                        "data": base64.b64encode(pcm16k).decode("ascii"),
                                    }
                                }
                            }
                        )
                    )
                elif ev == "stop":
                    print(f"[EXOTEL-GEMINI] Call ended: call_sid={call_sid}", flush=True)
                    break
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            greeting_guard_task.cancel()
            recv_task.cancel()
            await exotel_out_q.put(None)
            send_task.cancel()
            if not bg_task.done():
                try:
                    await asyncio.wait_for(bg_task, timeout=3.0)
                except Exception:
                    pass


async def handle_exotel_voicebot_websocket(websocket: WebSocket) -> None:
    """Handle Exotel Voicebot bidirectional WebSocket media stream."""
    await websocket.accept()
    logger.info("exotel_ws_accepted")
    stream_sid: str | None = None
    call_sid: str | None = None
    encoding = "linear16"
    sample_rate = 8000
    session_id: str | None = None
    actor: ActorContext | None = None
    tts_speaker = "shubh"
    language = "en-IN"
    inbound_chunks: list[bytes] = []
    inbound_bytes = 0
    vad: ToneAudioUtteranceDetector | None = None
    turn_lock = asyncio.Lock()
    is_bot_speaking = False
    bot_speaking_until = 0.0

    async def _send_audio_wav(wav_bytes: bytes) -> None:
        nonlocal is_bot_speaking, bot_speaking_until
        if not wav_bytes or not stream_sid:
            return
        # Exotel Voicebot requires chunks between 3.2 KB and 100 KB, and a multiple of 320 bytes
        frames = wav_bytes_to_tone_frames(
            wav_bytes,
            target_encoding=encoding,
            target_sample_rate=sample_rate,
            frame_ms=200,
        )
        is_bot_speaking = True
        bot_speaking_until = asyncio.get_running_loop().time() + (len(frames) * 0.2) + 0.3
        try:
            for frame in frames:
                rem = len(frame) % 320
                if rem != 0:
                    frame = frame + (b"\x00" * (320 - rem))
                payload_b64 = base64.b64encode(frame).decode("ascii")
                await websocket.send_text(
                    json.dumps(
                        {
                            "event": "media",
                            "stream_sid": stream_sid,
                            "media": {"payload": payload_b64},
                        }
                    )
                )
                await asyncio.sleep(0.02)
            print(f"[EXOTEL] Audio sent ({len(frames) * 0.2:.1f}s, {len(frames)} frames)", flush=True)
            logger.info("exotel_ws_audio_sent", frames=len(frames), stream_sid=stream_sid)
        finally:
            is_bot_speaking = False

    try:
        while True:
            raw_text = await websocket.receive_text()
            try:
                msg = json.loads(raw_text)
            except ValueError:
                continue
            ev = str(msg.get("event") or "").lower()

            if ev == "connected":
                logger.info("exotel_ws_connected")
                continue

            if ev == "start":
                start_obj = msg.get("start") if isinstance(msg.get("start"), dict) else {}
                stream_sid = str(
                    start_obj.get("stream_sid")
                    or start_obj.get("streamSid")
                    or msg.get("stream_sid")
                    or msg.get("streamSid")
                    or ""
                )
                call_sid = str(
                    start_obj.get("call_sid") or start_obj.get("callSid") or ""
                ).strip() or None
                from_num = str(start_obj.get("from") or "").strip() or None
                custom_params = start_obj.get("custom_parameters") or start_obj.get("customParameters") or {}
                mf = start_obj.get("media_format") or start_obj.get("mediaFormat") or {}
                encoding = _normalize_exotel_encoding(mf.get("encoding"))
                try:
                    sample_rate = int(mf.get("sample_rate") or mf.get("sampleRate") or 8000)
                except (TypeError, ValueError):
                    sample_rate = 8000

                vad = ToneAudioUtteranceDetector(
                    encoding=encoding,
                    sample_rate=sample_rate,
                    speech_rms_threshold=550.0,
                    min_speech_ms=400,
                    silence_end_ms=700,
                )

                gemini_key = (get_settings().GEMINI_API_KEY or "").strip()
                if gemini_key:
                    ctx_holder: dict[str, Any] = {}
                    await _run_gemini_live_bridge(
                        exotel_ws=websocket,
                        gemini_key=gemini_key,
                        stream_sid=stream_sid,
                        call_sid=call_sid,
                        from_num=from_num,
                        custom_params=custom_params if isinstance(custom_params, dict) else {},
                        sample_rate=sample_rate,
                        inbound_chunks=inbound_chunks,
                        ctx_holder=ctx_holder,
                    )
                    session_id = ctx_holder.get("session_id")
                    actor = ctx_holder.get("actor")
                    break

                async with AsyncSessionLocal() as db:
                    resolved = await _resolve_exotel_ws_session(
                        db,
                        call_sid=call_sid,
                        from_number=from_num,
                        custom_params=custom_params if isinstance(custom_params, dict) else {},
                    )
                    if not resolved:
                        await websocket.close(code=1008, reason="No matching lead/session")
                        break
                    sess, actor, cfg = resolved
                    session_id = sess.id
                    tts_speaker = cfg.tts_speaker
                    language = sess.language
                    msgs = await ai_conversation_service._load_session_messages(db, sess.id)
                    greeting_text = (
                        msgs[0].content_text
                        if msgs
                        else "Hi! Thanks for connecting with SLAM Fitness Studio. How can I help you?"
                    )

                print(f"[EXOTEL] Call connected: from={from_num} call_sid={call_sid} session={session_id}", flush=True)
                logger.info(
                    "exotel_ws_started",
                    session_id=session_id,
                    stream_sid=stream_sid,
                    call_sid=call_sid,
                    encoding=encoding,
                    sample_rate=sample_rate,
                    raw_start=raw_text[:400],
                )
                try:
                    tts = get_tts_provider(
                        speaker_override=tts_speaker, http_client=_get_sarvam_client()
                    )
                    tts_resp = await tts.synthesize(
                        TTSRequest(
                            text=greeting_text,
                            language_code=language,
                            speaker=tts_speaker,
                            sample_rate=sample_rate,
                        )
                    )
                    await _send_audio_wav(tts_resp.audio_bytes)
                except Exception as exc:
                    logger.warning("exotel_ws_greeting_tts_failed", error=str(exc))

            elif ev == "media" and vad is not None and session_id and actor:
                media_obj = msg.get("media") if isinstance(msg.get("media"), dict) else {}
                b64 = media_obj.get("payload")
                if not b64:
                    continue
                try:
                    chunk = base64.b64decode(b64)
                except Exception:
                    continue
                if inbound_bytes < 5 * 1024 * 1024:
                    inbound_chunks.append(chunk)
                    inbound_bytes += len(chunk)

                if is_bot_speaking or asyncio.get_running_loop().time() < bot_speaking_until:
                    continue
                vad_res = vad.feed_chunk(chunk)
                if vad_res.utterance_bytes is not None:
                    utt_bytes = vad_res.utterance_bytes
                    if len(utt_bytes) < 8000:
                        continue
                    async with turn_lock:
                        async def _keepalive() -> None:
                            silent_b64 = base64.b64encode(b"\x00" * 3200).decode("ascii")
                            while True:
                                await asyncio.sleep(3.0)
                                if stream_sid:
                                    await websocket.send_text(
                                        json.dumps(
                                            {
                                                "event": "media",
                                                "stream_sid": stream_sid,
                                                "media": {"payload": silent_b64},
                                            }
                                        )
                                    )

                        ka_task = asyncio.create_task(_keepalive())
                        try:
                            wav_in = tone_audio_to_wav_bytes(
                                utt_bytes, encoding=encoding, sample_rate=sample_rate
                            )
                            transcript, stt_ms = await _fast_transcribe(
                                wav_in, session_id=session_id, language=language
                            )
                            if not transcript or transcript in (".", "..", "..."):
                                continue
                            print(f"[EXOTEL] Customer ({stt_ms}ms): {transcript}", flush=True)
                            async with AsyncSessionLocal() as db:
                                fast_llm = (
                                    get_ai_provider(
                                        provider_override="groq", http_client=_get_groq_client()
                                    )
                                    if (get_settings().GROQ_API_KEY or "").strip()
                                    else None
                                )
                                turn, _, _, _ = await ai_conversation_service._process_ai_turn(
                                    db,
                                    actor,
                                    session_id,
                                    AISendMessageRequest(message=transcript),
                                    expected_channel="exotel_voice",
                                    provider=fast_llm,
                                    stt_latency_ms=stt_ms,
                                )
                                reply_text = turn.assistant_message.content_text
                            print(f"[EXOTEL] AI Reply: {reply_text}", flush=True)
                            tts = get_tts_provider(
                                speaker_override=tts_speaker, http_client=_get_sarvam_client()
                            )
                            tts_resp = await tts.synthesize(
                                TTSRequest(
                                    text=reply_text,
                                    language_code=language,
                                    speaker=tts_speaker,
                                    sample_rate=sample_rate,
                                    request_id=session_id,
                                )
                            )
                            ka_task.cancel()
                            await _send_audio_wav(tts_resp.audio_bytes)
                        except Exception as exc:
                            logger.warning("exotel_ws_turn_failed", error=str(exc))
                        finally:
                            ka_task.cancel()

            elif ev == "stop":
                print(f"[EXOTEL] Call ended: call_sid={call_sid}", flush=True)
                break
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        if session_id and actor:
            async with AsyncSessionLocal() as db:
                sess = (
                    await db.execute(select(AICallSession).where(AICallSession.id == session_id))
                ).scalar_one_or_none()
                if sess:
                    now = utc_now()
                    if sess.status == "active":
                        sess.status = "completed"
                        sess.ended_at = now
                    if inbound_chunks and sess.call_id:
                        try:
                            wav_bytes = tone_audio_to_wav_bytes(
                                b"".join(inbound_chunks),
                                encoding=encoding,
                                sample_rate=sample_rate,
                            )
                            storage = get_recording_storage()
                            obj_key = f"orgs/{sess.organization_id}/calls/{sess.call_id}/recording.wav"
                            storage.put_bytes(obj_key, wav_bytes, "audio/wav")
                            print(f"[EXOTEL-GEMINI] Recording saved: {obj_key} ({len(wav_bytes)} bytes)", flush=True)
                            rec = (
                                await db.execute(
                                    select(CallRecording).where(CallRecording.call_id == sess.call_id)
                                )
                            ).scalar_one_or_none()
                            if rec:
                                rec.file_size_bytes = len(wav_bytes)
                                rec.duration_seconds = max(1, len(wav_bytes) // 16000)
                                rec.availability_status = "available"
                            else:
                                db.add(
                                    CallRecording(
                                        id=new_uuid(),
                                        organization_id=sess.organization_id,
                                        branch_id=sess.branch_id,
                                        call_id=sess.call_id,
                                        storage_backend=storage.backend_name(),
                                        object_key=obj_key,
                                        mime_type="audio/wav",
                                        duration_seconds=max(1, len(wav_bytes) // 16000),
                                        file_size_bytes=len(wav_bytes),
                                        availability_status="available",
                                    )
                                )
                            await db.flush()
                        except Exception as exc:
                            await db.rollback()
                            logger.warning("exotel_ws_recording_save_failed", error=str(exc))
                    if sess.call_id:
                        call = (
                            await db.execute(select(Call).where(Call.id == sess.call_id))
                        ).scalar_one_or_none()
                        if call:
                            call.status = "completed"
                            call.ended_at = now
                    await db.commit()
