import base64
import io
import struct
import wave

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorContext
from app.core.errors import ConflictError, ForbiddenError, ValidationDomainError
from app.core.logging import get_logger
from app.integrations.ai import (
    BaseAIProvider,
    BaseSTTProvider,
    BaseTTSProvider,
    STTRequest,
    TTSRequest,
    get_stt_provider,
    get_tts_provider,
)
from app.models.ai import AIAgentConfig, AICallSession
from app.models.base import utc_now
from app.models.crm import Customer, Lead
from app.schemas.ai_conversation import (
    AIAgentConfigResponse,
    AIAgentConfigUpdateRequest,
    AIBrowserVoiceSessionCreateRequest,
    AIBrowserVoiceSessionResponse,
    AISendMessageRequest,
    AISessionCreateRequest,
    AIVoiceTurnResponse,
)
from app.services import ai_conversation_service
from app.services.ai_guardrails import (
    AIGuardrailError,
    get_or_init_ai_config,
    is_kill_switch_active,
)
from app.services.audit_service import write_audit_log
from app.services.routing_service import CLOSED_LEAD_STATUSES

logger = get_logger(__name__)

_MAX_VOICE_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB cap for single turn upload
_MAX_VOICE_DURATION_SECONDS = 30.0
_UPLOAD_CHUNK_BYTES = 64 * 1024

_MIME_EXPECTED_CONTAINERS: dict[str, frozenset[str]] = {
    "audio/wav": frozenset({"wav"}),
    "audio/x-wav": frozenset({"wav"}),
    "audio/wave": frozenset({"wav"}),
    "audio/webm": frozenset({"webm"}),
    "audio/ogg": frozenset({"ogg"}),
    "audio/mp4": frozenset({"mp4"}),
    "audio/x-m4a": frozenset({"mp4"}),
    "audio/mpeg": frozenset({"mp3"}),
    "audio/mp3": frozenset({"mp3"}),
    "audio/flac": frozenset({"flac"}),
    "audio/aac": frozenset({"aac", "mp4"}),
}
_ALLOWED_AUDIO_MIME_TYPES = frozenset(_MIME_EXPECTED_CONTAINERS.keys())
_CONTAINER_DEFAULT_EXTENSION: dict[str, str] = {
    "wav": "wav",
    "webm": "webm",
    "ogg": "ogg",
    "mp4": "mp4",
    "mp3": "mp3",
    "flac": "flac",
    "aac": "aac",
}


def _normalize_audio_mime(raw_content_type: str | None) -> str:
    base = (raw_content_type or "").split(";")[0].strip().lower()
    if not base or base not in _ALLOWED_AUDIO_MIME_TYPES:
        raise ValidationDomainError(f"Unsupported audio media type: {base or 'unknown'}")
    return base


def _detect_audio_container(audio_bytes: bytes) -> str | None:
    if len(audio_bytes) < 4:
        return None
    if len(audio_bytes) >= 12 and audio_bytes[:4] == b"RIFF" and audio_bytes[8:12] == b"WAVE":
        return "wav"
    if audio_bytes[:4] == b"\x1a\x45\xdf\xa3":
        header_window = audio_bytes[:128].lower()
        if b"matroska" in header_window and b"webm" not in header_window:
            return "matroska"
        return "webm"
    if audio_bytes[:4] == b"OggS":
        return "ogg"
    if len(audio_bytes) >= 12 and audio_bytes[4:8] == b"ftyp":
        return "mp4"
    if audio_bytes[:4] == b"fLaC":
        return "flac"
    if audio_bytes[:3] == b"ID3":
        return "mp3"
    if (
        audio_bytes[0] == 0xFF
        and (audio_bytes[1] & 0xE0) == 0xE0
        and (audio_bytes[1] & 0x06) != 0x00
        and (audio_bytes[2] & 0xF0) != 0xF0
    ):
        return "mp3"
    if audio_bytes[0] == 0xFF and (audio_bytes[1] & 0xF6) == 0xF0:
        return "aac"
    return None


def _extract_mp4_mvhd_duration_seconds(audio_bytes: bytes) -> float | None:
    offset = 0
    total_len = len(audio_bytes)
    while offset + 8 <= total_len:
        box_size, box_type = struct.unpack_from(">I4s", audio_bytes, offset)
        header_size = 8
        if box_size == 1:
            if offset + 16 > total_len:
                return None
            box_size = struct.unpack_from(">Q", audio_bytes, offset + 8)[0]
            header_size = 16
        elif box_size == 0:
            box_size = total_len - offset
        if box_size < header_size or offset + box_size > total_len:
            return None
        if box_type == b"moov":
            child_off = offset + header_size
            moov_end = offset + box_size
            while child_off + 8 <= moov_end:
                c_size, c_type = struct.unpack_from(">I4s", audio_bytes, child_off)
                c_hdr = 8
                if c_size == 1:
                    if child_off + 16 > moov_end:
                        return None
                    c_size = struct.unpack_from(">Q", audio_bytes, child_off + 8)[0]
                    c_hdr = 16
                elif c_size == 0:
                    c_size = moov_end - child_off
                if c_size < c_hdr or child_off + c_size > moov_end:
                    return None
                if c_type == b"mvhd":
                    mvhd_start = child_off + c_hdr
                    if mvhd_start + 4 > child_off + c_size:
                        return None
                    version = audio_bytes[mvhd_start]
                    if version == 0 and mvhd_start + 20 <= child_off + c_size:
                        timescale, duration = struct.unpack_from(
                            ">II", audio_bytes, mvhd_start + 12
                        )
                    elif version == 1 and mvhd_start + 32 <= child_off + c_size:
                        timescale, duration = struct.unpack_from(
                            ">IQ", audio_bytes, mvhd_start + 20
                        )
                    else:
                        return None
                    if timescale > 0 and duration > 0:
                        return duration / float(timescale)
                    return None
                child_off += c_size
            return None
        offset += box_size
    return None


def _extract_ogg_opus_duration_seconds(audio_bytes: bytes) -> float | None:
    opus_idx = audio_bytes.find(b"OpusHead", 0, 256)
    if opus_idx == -1 or opus_idx + 12 > len(audio_bytes):
        return None
    pre_skip = struct.unpack_from("<H", audio_bytes, opus_idx + 10)[0]
    last_page = audio_bytes.rfind(b"OggS")
    if last_page == -1 or last_page + 14 > len(audio_bytes):
        return None
    granule_pos = struct.unpack_from("<q", audio_bytes, last_page + 6)[0]
    if granule_pos <= pre_skip:
        return None
    return (granule_pos - pre_skip) / 48000.0


def _extract_reliable_audio_duration_seconds(audio_bytes: bytes, container: str) -> float | None:
    if container == "wav":
        try:
            with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
                rate = wf.getframerate()
                frames = wf.getnframes()
        except (wave.Error, EOFError, struct.error) as exc:
            raise ValidationDomainError("Invalid or corrupted WAV audio file") from exc
        if rate <= 0 or frames <= 0:
            raise ValidationDomainError("WAV audio contains no playable frames")
        return frames / float(rate)
    if container == "flac" and len(audio_bytes) >= 42 and (audio_bytes[4] & 0x7F) == 0:
        packed = int.from_bytes(audio_bytes[18:26], "big")
        sample_rate = (packed >> 44) & 0xFFFFF
        total_samples = packed & ((1 << 36) - 1)
        if sample_rate > 0 and total_samples > 0:
            return total_samples / float(sample_rate)
        return None
    if container == "mp4":
        return _extract_mp4_mvhd_duration_seconds(audio_bytes)
    if container == "ogg":
        return _extract_ogg_opus_duration_seconds(audio_bytes)
    return None


def validate_voice_audio_upload(
    *,
    audio_bytes: bytes,
    content_type: str | None,
    filename: str | None,
) -> tuple[str, str]:
    """Validate audio upload size, MIME header, container signature, and reliable duration."""
    if not audio_bytes:
        raise ValidationDomainError("Audio recording cannot be empty")
    if len(audio_bytes) > _MAX_VOICE_AUDIO_BYTES:
        raise ValidationDomainError("Audio recording exceeds 10 MB maximum size")

    normalized_mime = _normalize_audio_mime(content_type)
    detected_container = _detect_audio_container(audio_bytes)
    if detected_container is None:
        raise ValidationDomainError("Unrecognized or unsupported audio container data")

    expected_containers = _MIME_EXPECTED_CONTAINERS[normalized_mime]
    if detected_container not in expected_containers:
        raise ValidationDomainError(
            f"Audio container '{detected_container}' does not match declared "
            f"media type '{normalized_mime}'"
        )

    duration_s = _extract_reliable_audio_duration_seconds(audio_bytes, detected_container)
    if duration_s is not None and duration_s > _MAX_VOICE_DURATION_SECONDS:
        raise ValidationDomainError(
            f"Audio recording exceeds {int(_MAX_VOICE_DURATION_SECONDS)}-second maximum duration"
        )

    default_ext = _CONTAINER_DEFAULT_EXTENSION.get(detected_container, "bin")
    safe_filename = (filename or "").strip() or f"turn.{default_ext}"
    return normalized_mime, safe_filename


async def read_bounded_audio_upload(upload: UploadFile) -> bytes:
    """Read an uploaded audio file in bounded chunks so oversized payloads fail early."""
    if upload.size is not None and upload.size > _MAX_VOICE_AUDIO_BYTES:
        raise ValidationDomainError("Audio recording exceeds 10 MB maximum size")
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(_UPLOAD_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > _MAX_VOICE_AUDIO_BYTES:
            raise ValidationDomainError("Audio recording exceeds 10 MB maximum size")
        chunks.append(chunk)
    return b"".join(chunks)


def _serialize_ai_config(cfg: AIAgentConfig) -> AIAgentConfigResponse:
    return AIAgentConfigResponse(
        id=cfg.id,
        organization_id=cfg.organization_id,
        is_enabled=cfg.is_enabled,
        kill_switch_active=cfg.kill_switch_active,
        text_enabled=cfg.text_enabled,
        browser_voice_enabled=cfg.browser_voice_enabled,
        exotel_voice_enabled=cfg.exotel_voice_enabled,
        tone_voice_enabled=cfg.tone_voice_enabled,
        default_language=cfg.default_language,
        tts_speaker=cfg.tts_speaker,
        respect_business_hours=cfg.respect_business_hours,
        max_attempts_per_lead=cfg.max_attempts_per_lead,
        cooldown_minutes=cfg.cooldown_minutes,
    )


async def get_ai_agent_config(db: AsyncSession, actor: ActorContext) -> AIAgentConfigResponse:
    if "ai:config_read" not in actor.permissions:
        raise ForbiddenError("Missing required permission: ai:config_read")
    cfg = await get_or_init_ai_config(db, actor.organization_id)
    await db.commit()
    return _serialize_ai_config(cfg)


async def update_ai_agent_config(
    db: AsyncSession, actor: ActorContext, payload: AIAgentConfigUpdateRequest
) -> AIAgentConfigResponse:
    if "ai:config_write" not in actor.permissions:
        raise ForbiddenError("Missing required permission: ai:config_write")
    cfg = await get_or_init_ai_config(db, actor.organization_id)
    updates: dict[str, object] = {}
    for field_name in (
        "is_enabled",
        "text_enabled",
        "browser_voice_enabled",
        "exotel_voice_enabled",
        "tone_voice_enabled",
        "default_language",
        "tts_speaker",
        "respect_business_hours",
        "max_attempts_per_lead",
        "cooldown_minutes",
    ):
        val = getattr(payload, field_name)
        if val is not None:
            setattr(cfg, field_name, val)
            updates[field_name] = val
    cfg.updated_by_user_id = actor.user_id

    await write_audit_log(
        db,
        organization_id=actor.organization_id,
        branch_id=actor.branch_id,
        actor_user_id=actor.user_id,
        action="ai.config_updated",
        resource_type="ai_agent_config",
        resource_id=cfg.id,
        ip_address=actor.ip_address,
        metadata={"updated_fields": sorted(updates.keys())},
    )
    await db.commit()
    await db.refresh(cfg)
    return _serialize_ai_config(cfg)


async def start_browser_voice_session(
    db: AsyncSession,
    actor: ActorContext,
    payload: AIBrowserVoiceSessionCreateRequest,
    *,
    provider: BaseAIProvider | None = None,
    tts_provider: BaseTTSProvider | None = None,
) -> AIBrowserVoiceSessionResponse:
    async def _synthesize_greeting(
        text: str, language: str, cfg: AIAgentConfig
    ) -> tuple[bytes, str, int]:
        resolved_tts = tts_provider or get_tts_provider(speaker_override=cfg.tts_speaker)
        tts_resp = await resolved_tts.synthesize(
            TTSRequest(
                text=text,
                language_code=language,
                speaker=cfg.tts_speaker,
                request_id=None,
            )
        )
        return tts_resp.audio_bytes, tts_resp.mime_type, tts_resp.latency_ms

    try:
        detail, audio_bytes, audio_mime, tts_ms = await ai_conversation_service._start_ai_session(
            db,
            actor,
            AISessionCreateRequest(lead_id=payload.lead_id, language=payload.language),
            channel="browser_voice",
            provider=provider,
            greeting_tts_callback=_synthesize_greeting,
        )
    except ConflictError:
        existing = (
            await db.execute(
                select(AICallSession)
                .where(
                    AICallSession.organization_id == actor.organization_id,
                    AICallSession.lead_id == payload.lead_id,
                    AICallSession.channel == "browser_voice",
                    AICallSession.status == "active",
                )
                .order_by(AICallSession.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if not existing:
            raise
        detail = await ai_conversation_service.get_session_detail(db, actor, existing.id)
        last_assistant = next(
            (m.content_text for m in reversed(detail.messages) if m.role == "assistant"),
            detail.messages[0].content_text if detail.messages else "",
        )
        return AIBrowserVoiceSessionResponse(
            session=detail,
            greeting_text=last_assistant,
            audio_base64="",
            audio_mime_type="audio/wav",
            tts_latency_ms=0,
        )
    greeting_text = detail.messages[0].content_text if detail.messages else ""
    encoded_audio = base64.b64encode(audio_bytes or b"").decode("ascii")
    return AIBrowserVoiceSessionResponse(
        session=detail,
        greeting_text=greeting_text,
        audio_base64=encoded_audio,
        audio_mime_type=audio_mime or "audio/wav",
        tts_latency_ms=tts_ms or 0,
    )


async def process_browser_voice_turn(
    db: AsyncSession,
    actor: ActorContext,
    session_id: str,
    *,
    audio_bytes: bytes,
    filename: str | None = None,
    content_type: str | None = "audio/wav",
    idempotency_key: str | None = None,
    provider: BaseAIProvider | None = None,
    stt_provider: BaseSTTProvider | None = None,
    tts_provider: BaseTTSProvider | None = None,
) -> AIVoiceTurnResponse:
    if "ai:sessions_run" not in actor.permissions:
        raise ForbiddenError("Missing required permission: ai:sessions_run")
    normalized_mime, safe_filename = validate_voice_audio_upload(
        audio_bytes=audio_bytes,
        content_type=content_type,
        filename=filename,
    )

    # Pre-flight validation BEFORE calling paid STT APIs
    session = await ai_conversation_service._get_session_in_scope(
        db, actor, session_id, for_update=False
    )
    if session.channel != "browser_voice":
        raise ConflictError(
            f"Session '{session_id}' is channel '{session.channel}', not 'browser_voice'"
        )
    if session.status != "active":
        raise ConflictError(f"AI voice session is not active (current status: {session.status})")

    lead = (
        await db.execute(
            select(Lead).where(
                Lead.id == session.lead_id, Lead.organization_id == actor.organization_id
            )
        )
    ).scalar_one()
    customer = (
        await db.execute(
            select(Customer).where(
                Customer.id == session.customer_id,
                Customer.organization_id == actor.organization_id,
            )
        )
    ).scalar_one()
    cfg = await get_or_init_ai_config(db, actor.organization_id)

    kill_active, kill_reason = await is_kill_switch_active(db, actor.organization_id, config=cfg)
    if kill_active:
        session.status = "terminated_kill_switch"
        session.ended_at = utc_now()
        await db.commit()
        raise AIGuardrailError(
            kill_reason or "AI kill switch is active",
            code="ai_kill_switch_active",
            status_code=503,
        )
    if not cfg.is_enabled:
        raise AIGuardrailError(
            "AI lead-calling agent is disabled for this organization",
            code="ai_agent_disabled",
            status_code=409,
        )
    if not cfg.browser_voice_enabled:
        raise AIGuardrailError(
            "AI channel 'browser_voice' is disabled for this organization",
            code="ai_channel_disabled",
            status_code=409,
        )
    if customer.do_not_call:
        session.status = "blocked_dnc"
        session.ended_at = utc_now()
        await db.commit()
        raise AIGuardrailError(
            "Customer is marked Do-Not-Call (DNC) and cannot be contacted by AI",
            code="ai_customer_dnc",
            status_code=403,
        )
    if not lead.consent_given:
        session.status = "blocked_no_consent"
        session.ended_at = utc_now()
        await db.commit()
        raise AIGuardrailError(
            "Lead consent has not been granted for AI outreach",
            code="ai_no_consent",
            status_code=403,
        )
    if lead.status in CLOSED_LEAD_STATUSES:
        raise AIGuardrailError(
            f"Lead is closed ({lead.status}) and ineligible for AI calling",
            code="ai_lead_closed",
            status_code=409,
        )

    resolved_stt = stt_provider or get_stt_provider()
    stt_resp = await resolved_stt.transcribe(
        STTRequest(
            audio_bytes=audio_bytes,
            filename=safe_filename,
            content_type=normalized_mime,
            language_code=session.language,
            request_id=session.id,
        )
    )
    transcript = (stt_resp.transcript or "").strip()
    if not transcript:
        raise ValidationDomainError(
            "No intelligible speech detected in audio; please speak clearly and try again"
        )

    async def _synthesize_reply(
        reply_text: str, language: str, active_cfg: AIAgentConfig
    ) -> tuple[bytes, str, int]:
        resolved_tts = tts_provider or get_tts_provider(speaker_override=active_cfg.tts_speaker)
        tts_resp = await resolved_tts.synthesize(
            TTSRequest(
                text=reply_text,
                language_code=language,
                speaker=active_cfg.tts_speaker,
                request_id=session.id,
            )
        )
        return tts_resp.audio_bytes, tts_resp.mime_type, tts_resp.latency_ms

    turn, reply_audio, reply_mime, tts_ms = await ai_conversation_service._process_ai_turn(
        db,
        actor,
        session_id,
        AISendMessageRequest(message=transcript, idempotency_key=idempotency_key),
        expected_channel="browser_voice",
        provider=provider,
        stt_latency_ms=stt_resp.latency_ms,
        reply_tts_callback=_synthesize_reply,
    )

    logger.info(
        "ai_browser_voice_turn_completed",
        organization_id=actor.organization_id,
        session_id=session_id,
        stt_latency_ms=stt_resp.latency_ms,
        llm_latency_ms=turn.assistant_message.llm_latency_ms or 0,
        tts_latency_ms=tts_ms or 0,
    )
    return AIVoiceTurnResponse(
        session=turn.session,
        user_message=turn.user_message,
        assistant_message=turn.assistant_message,
        extraction=turn.extraction,
        transcript=transcript,
        stt_latency_ms=stt_resp.latency_ms,
        llm_latency_ms=turn.assistant_message.llm_latency_ms or 0,
        tts_latency_ms=tts_ms or 0,
        audio_base64=base64.b64encode(reply_audio or b"").decode("ascii"),
        audio_mime_type=reply_mime or "audio/wav",
        idempotent_replay=turn.idempotent_replay,
    )
