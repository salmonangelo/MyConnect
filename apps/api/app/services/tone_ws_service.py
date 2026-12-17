import asyncio
import hmac
import json
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

from fastapi import WebSocket, WebSocketDisconnect, WebSocketException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorContext, build_actor_context
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.core.errors import (
    ConflictError,
    DomainError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    ValidationDomainError,
)
from app.core.logging import get_logger
from app.core.phone import normalize_e164
from app.core.storage import get_recording_storage
from app.integrations.ai import (
    AIAuthenticationError,
    AIConfigurationError,
    AIProviderError,
    BaseAIProvider,
    BaseSTTProvider,
    BaseTTSProvider,
    STTRequest,
    TTSRequest,
    get_stt_provider,
    get_tts_provider,
)
from app.integrations.tone.audio import (
    ToneAudioUtteranceDetector,
    tone_audio_to_wav_bytes,
    wav_bytes_to_tone_frames,
)
from app.integrations.tone.auth import (
    consume_tone_call_token_jti,
    create_tone_call_auth_token,
    verify_tone_call_auth_token,
)
from app.integrations.tone.client import ToneAPIClient, get_tone_api_client
from app.integrations.tone.protocol import (
    ToneConnectedEvent,
    ToneDtmfEvent,
    ToneInboundEvent,
    ToneMarkEvent,
    ToneMediaEvent,
    ToneMediaFormat,
    ToneProtocolError,
    ToneStartEvent,
    ToneStopEvent,
    ToneTransferEvent,
    build_tone_clear_frame,
    build_tone_mark_frame,
    build_tone_media_frame,
    build_tone_transfer_frame,
    parse_tone_ws_event,
    validate_tone_media_format,
)
from app.models.ai import AIAgentConfig, AICallSession, AIMessage
from app.models.base import new_uuid, utc_now
from app.models.crm import Customer, Lead, LeadActivity
from app.models.telephony import Call, CallRecording
from app.schemas.ai_conversation import (
    AIChannel,
    AISendMessageRequest,
    AISessionCreateRequest,
    ToneOutboundCallRequest,
    ToneOutboundCallResponse,
)
from app.services import ai_conversation_service
from app.services.ai_guardrails import AIGuardrailError, enforce_ai_call_eligibility
from app.services.audit_service import write_audit_log
from app.services.crm_service import get_lead_in_scope

logger = get_logger(__name__)

_MAX_TEXT_FRAME_BYTES = 256 * 1024  # 256 KB guard on raw JSON text frames
_UTTERANCE_QUEUE_MAX = 8
_TONE_SANDBOX_MAGIC_NUMBERS = frozenset({"+915555000001", "+915555000002", "+915555000003"})

ToneStreamPhase = Literal["awaiting_connect", "connected", "streaming", "stopped"]


@dataclass(frozen=True)
class ToneCallBridgeConfig:
    """Tuning parameters for VAD buffering and outbound chunk pacing."""

    speech_rms_threshold: float = 350.0
    min_speech_ms: int = 200
    silence_end_ms: int = 600
    barge_in_min_ms: int = 60
    pre_roll_ms: int = 160
    max_utterance_ms: int = 20_000
    outbound_frame_ms: int = 20
    frame_pacing_seconds: float = 0.015
    mark_wait_timeout_seconds: float = 8.0


@dataclass(frozen=True)
class ToneResolvedSession:
    actor: ActorContext
    session_id: str
    channel: AIChannel
    language: str
    greeting_audio: bytes | None = None


@dataclass
class ToneStreamSessionState:
    """In-memory lifecycle state for a single Tone BYO Media Streams WebSocket call."""

    phase: ToneStreamPhase = "awaiting_connect"
    protocol: str | None = None
    version: str | None = None
    stream_sid: str | None = None
    call_sid: str | None = None
    account_sid: str | None = None
    tracks: list[str] = field(default_factory=list)
    media_format: ToneMediaFormat | None = None
    custom_parameters: dict[str, Any] = field(default_factory=dict)
    received_frames: int = 0
    inbound_media_chunks: int = 0
    inbound_audio_bytes: int = 0
    outbound_media_chunks: int = 0
    barge_in_count: int = 0
    turns_completed: int = 0
    dtmf_digits: list[str] = field(default_factory=list)
    ack_marks: list[str] = field(default_factory=list)
    connected_at: datetime | None = None
    started_at: datetime | None = None
    stopped_at: datetime | None = None
    close_reason: str | None = None
    ai_session_id: str | None = None
    recorded_inbound_chunks: list[bytes] = field(default_factory=list)
    recorded_inbound_bytes: int = 0

    def apply_event(self, event: ToneInboundEvent) -> bytes | None:
        """Update connection state from a parsed Tone event and return decoded audio bytes."""
        self.received_frames += 1

        if isinstance(event, ToneConnectedEvent):
            self.phase = "connected"
            self.protocol = event.protocol
            self.version = event.version
            self.connected_at = utc_now()
            return None

        if isinstance(event, ToneStartEvent):
            if self.phase == "streaming":
                raise ToneProtocolError("Duplicate Tone 'start' event on active stream")
            media_fmt = validate_tone_media_format(event.start.mediaFormat)
            self.phase = "streaming"
            self.stream_sid = event.start.streamSid
            self.call_sid = event.start.callSid
            self.account_sid = event.start.accountSid
            self.tracks = list(event.start.tracks)
            self.media_format = media_fmt
            self.custom_parameters = dict(event.start.customParameters)
            self.started_at = utc_now()
            return None

        if isinstance(event, ToneMediaEvent):
            if self.phase != "streaming" or not self.stream_sid:
                raise ToneProtocolError("Received Tone 'media' event before 'start'")
            if event.streamSid and event.streamSid != self.stream_sid:
                raise ToneProtocolError("Tone 'media' event streamSid mismatch")
            audio_bytes = event.media.decode_audio_bytes()
            self.inbound_media_chunks += 1
            self.inbound_audio_bytes += len(audio_bytes)
            return audio_bytes

        if isinstance(event, ToneDtmfEvent):
            self.dtmf_digits.append(event.dtmf.digit)
            return None

        if isinstance(event, ToneMarkEvent):
            self.ack_marks.append(event.mark.name)
            return None

        if isinstance(event, ToneStopEvent):
            self.phase = "stopped"
            self.stopped_at = utc_now()
            self.close_reason = "tone_stop_event"
            return None

        if isinstance(event, ToneTransferEvent):
            return None

        return None


def get_session_factory() -> Callable[[], AsyncSession]:
    """Return the async session factory used for short-lived Tone turn DB transactions."""
    return AsyncSessionLocal


def verify_tone_ws_auth(
    headers: Mapping[str, str],
    *,
    expected_secret: str | None = None,
) -> bool:
    """Validate Tone WebSocket Authorization header using constant-time comparison.

    Tone sends the configured `authSecretId` value verbatim in the `Authorization` header
    (either raw token or prefixed with `Bearer `). Fails closed when unconfigured.
    """
    secret = (
        expected_secret if expected_secret is not None else get_settings().TONE_WS_AUTH_SECRET
    ).strip()
    if not secret:
        return False

    auth_header = ""
    for key, value in headers.items():
        if key.lower() == "authorization":
            auth_header = value.strip()
            break
    if not auth_header:
        return False

    if hmac.compare_digest(auth_header, secret):
        return True

    if auth_header.lower().startswith("bearer "):
        bearer_token = auth_header[7:].strip()
        if bearer_token and not secret.lower().startswith("bearer "):
            return hmac.compare_digest(bearer_token, secret)

    return False


async def _resolve_tone_session(
    db: AsyncSession,
    *,
    start_event: ToneStartEvent,
    query_call_id: str | None = None,
    target_sample_rate: int,
    chat_provider: BaseAIProvider | None,
    tts_provider: BaseTTSProvider | None,
) -> ToneResolvedSession:
    """Verify signed call_token + jti, enforce scope & guardrails, and load AICallSession.

    Never trusts raw org/actor/lead/session IDs passed directly in start.customParameters.
    """
    del chat_provider  # Opening greeting is precomputed; live turns use chat_provider.
    params = start_event.start.customParameters
    raw_token = str(params.get("call_token") or "").strip()
    if not raw_token:
        raise UnauthorizedError("Missing signed call_token in Tone start customParameters")

    claims = verify_tone_call_auth_token(raw_token)
    remaining_ttl = max(30, claims.exp - int(time.time()))
    acquired = await consume_tone_call_token_jti(claims.jti, ttl_seconds=remaining_ttl)
    if not acquired:
        raise UnauthorizedError("Tone call authorization token has already been used")

    if claims.channel != "tone_voice":
        raise ForbiddenError("Tone WebSocket requires a tone_voice signed call token")

    actor = await build_actor_context(db, user_id=claims.actor_user_id, session_id="")
    if actor.organization_id != claims.organization_id:
        raise ForbiddenError("Cross-tenant Tone session denied")
    if "ai:sessions_run" not in actor.permissions:
        raise ForbiddenError("Missing required permission: ai:sessions_run")

    # Re-verify lead scope (organization, branch, and team isolation) at stream start.
    lead, customer = await get_lead_in_scope(db, actor, claims.lead_id)
    if lead.organization_id != claims.organization_id:
        raise ForbiddenError("Cross-tenant lead access denied")
    if claims.branch_id is not None and lead.branch_id != claims.branch_id:
        raise ForbiddenError("Tone call token branch mismatch")

    session = await ai_conversation_service._get_session_in_scope(
        db, actor, claims.session_id, for_update=True
    )
    if session.organization_id != claims.organization_id:
        raise ForbiddenError("Cross-tenant Tone session denied")
    if session.lead_id != claims.lead_id:
        raise ForbiddenError("Tone call token lead mismatch")
    if session.customer_id != customer.id:
        raise ForbiddenError("Tone call customer mismatch")
    if session.channel != "tone_voice":
        raise ConflictError("Cannot attach Tone voice stream to non-Tone AI session")
    if session.status != "active":
        raise ConflictError(f"AI session is not active (current status: {session.status})")

    query_cid = (query_call_id or "").strip() or None
    sid_cid = (start_event.start.callSid or "").strip() or None
    param_cid = str(params.get("callId") or "").strip() or None
    present_cids = {c for c in (query_cid, sid_cid, param_cid) if c is not None}
    if len(present_cids) > 1:
        raise ForbiddenError("Tone callId mismatch across query parameter and start metadata")

    inbound_call_id = next(iter(present_cids), None)
    if session.tone_call_id:
        if not inbound_call_id or inbound_call_id != session.tone_call_id:
            raise ForbiddenError("Tone callId missing or does not match authorized outbound call")
    elif inbound_call_id:
        session.tone_call_id = inbound_call_id
        await db.commit()

    try:
        eligibility = await enforce_ai_call_eligibility(
            db,
            organization_id=actor.organization_id,
            lead=lead,
            customer=customer,
            channel="tone_voice",
            actor=actor,
            exclude_session_id=session.id,
        )
    except AIGuardrailError:
        await db.commit()
        raise

    greeting_audio: bytes | None = None
    if session.turn_count == 0:
        first_msg = (
            await db.execute(
                select(AIMessage)
                .where(
                    AIMessage.session_id == session.id,
                    AIMessage.organization_id == actor.organization_id,
                    AIMessage.role == "assistant",
                )
                .order_by(AIMessage.created_at.asc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if first_msg and first_msg.content_text.strip():
            resolved_tts = tts_provider or get_tts_provider(
                speaker_override=eligibility.config.tts_speaker
            )
            try:
                tts_resp = await resolved_tts.synthesize(
                    TTSRequest(
                        text=first_msg.content_text,
                        language_code=session.language,
                        speaker=eligibility.config.tts_speaker,
                        sample_rate=target_sample_rate,
                        request_id=session.id,
                    )
                )
                greeting_audio = tts_resp.audio_bytes
                logger.info(
                    "tone_ws_greeting_synthesized",
                    session_id=session.id,
                    model=tts_resp.model,
                    speaker=tts_resp.speaker,
                    audio_bytes=len(greeting_audio),
                    latency_ms=tts_resp.latency_ms,
                )
            except AIProviderError as exc:
                session.status = "failed"
                session.ended_at = utc_now()
                session.summary = f"Tone opening greeting TTS failed ({exc.code})"
                await write_audit_log(
                    db,
                    organization_id=actor.organization_id,
                    branch_id=session.branch_id,
                    actor_user_id=actor.user_id,
                    action="ai.session_failed",
                    resource_type="ai_call_session",
                    resource_id=session.id,
                    ip_address=actor.ip_address,
                    metadata={"stage": "opening_tts", "error_code": exc.code},
                )
                await db.commit()
                raise

    return ToneResolvedSession(
        actor=actor,
        session_id=session.id,
        channel="tone_voice",
        language=session.language,
        greeting_audio=greeting_audio,
    )


async def initiate_tone_outbound_call(
    db: AsyncSession,
    actor: ActorContext,
    payload: ToneOutboundCallRequest,
    *,
    tone_client: ToneAPIClient | None = None,
    chat_provider: BaseAIProvider | None = None,
) -> ToneOutboundCallResponse:
    """Validate eligibility, queue an outbound Tone BYO WS call, and persist call state."""
    if "ai:sessions_run" not in actor.permissions:
        raise ForbiddenError("Missing required permission: ai:sessions_run")

    settings = get_settings()
    if not settings.TONE_VOICE_ENABLED:
        raise ValidationDomainError(
            "Tone outbound voice calling is disabled (TONE_VOICE_ENABLED=false)",
            code="tone_voice_disabled",
        )

    number_id = (payload.number_id or settings.TONE_DEFAULT_NUMBER_ID or "").strip()
    if not number_id:
        raise ValidationDomainError(
            "A Tone number_id is required (pass number_id or configure TONE_DEFAULT_NUMBER_ID)",
            code="tone_number_required",
        )

    lead, customer = await get_lead_in_scope(db, actor, payload.lead_id)
    await db.execute(select(Lead.id).where(Lead.id == lead.id).with_for_update())

    explicit_idem = payload.idempotency_key.strip() if payload.idempotency_key else None
    if explicit_idem:
        existing_idem = (
            await db.execute(
                select(AICallSession)
                .where(
                    AICallSession.organization_id == actor.organization_id,
                    AICallSession.tone_idempotency_key == explicit_idem,
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        if existing_idem is not None:
            if existing_idem.lead_id != lead.id or (
                existing_idem.tone_number_id and existing_idem.tone_number_id != number_id
            ):
                raise ConflictError(
                    "Idempotency key has already been used for a different lead or number",
                    code="idempotency_conflict",
                )
            if not existing_idem.tone_call_id:
                raise ConflictError(
                    "Outbound Tone call initiation for this key is incomplete or in progress",
                    code="idempotency_in_progress",
                )
            detail = await ai_conversation_service.get_session_detail(db, actor, existing_idem.id)
            return ToneOutboundCallResponse(
                session=detail,
                tone_call_id=existing_idem.tone_call_id,
                tone_status="queued",
                number_id=existing_idem.tone_number_id or number_id,
                idempotent_replay=True,
            )

    idem_key = explicit_idem or f"tone-out-{uuid.uuid4().hex[:24]}"
    raw_phone = (customer.phone_e164 or customer.alternate_phone_e164 or "").strip()
    if (
        settings.APP_ENV in ("development", "test")
        and settings.TONE_ENVIRONMENT == "test"
        and raw_phone in _TONE_SANDBOX_MAGIC_NUMBERS
    ):
        to_e164 = raw_phone
    else:
        to_e164 = normalize_e164(raw_phone)
    resolved_tone = tone_client or get_tone_api_client()

    detail, _, _, _ = await ai_conversation_service._start_ai_session(
        db,
        actor,
        AISessionCreateRequest(lead_id=lead.id, language=payload.language),
        channel="tone_voice",
        provider=chat_provider,
        tone_number_id=number_id,
        tone_idempotency_key=idem_key,
        auto_commit=False,
    )

    call_token = create_tone_call_auth_token(
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
        branch_id=lead.branch_id,
        lead_id=lead.id,
        session_id=detail.id,
        channel="tone_voice",
    )

    try:
        tone_result = await resolved_tone.create_byo_call(
            number_id=number_id,
            to_e164=to_e164,
            variables={
                "call_token": call_token,
                "language": detail.language,
            },
            idempotency_key=idem_key,
        )
    except Exception:
        await db.rollback()
        raise

    session_row = (
        await db.execute(
            select(AICallSession).where(
                AICallSession.id == detail.id,
                AICallSession.organization_id == actor.organization_id,
            )
        )
    ).scalar_one()
    session_row.tone_call_id = tone_result.call_id

    db.add(
        LeadActivity(
            organization_id=actor.organization_id,
            branch_id=lead.branch_id,
            lead_id=lead.id,
            customer_id=customer.id,
            actor_user_id=actor.user_id,
            activity_type="ai_tone_call_queued",
            summary="Queued outbound Tone AI voice call",
            metadata_json={
                "session_id": detail.id,
                "tone_call_id": tone_result.call_id,
                "tone_status": tone_result.status,
                "number_id": number_id,
            },
        )
    )
    await write_audit_log(
        db,
        organization_id=actor.organization_id,
        branch_id=lead.branch_id,
        actor_user_id=actor.user_id,
        action="ai.tone_call_queued",
        resource_type="ai_call_session",
        resource_id=detail.id,
        ip_address=actor.ip_address,
        metadata={
            "lead_id": lead.id,
            "tone_call_id": tone_result.call_id,
            "tone_status": tone_result.status,
            "number_id": number_id,
        },
    )
    await db.commit()

    await ai_conversation_service._publish_ws_safe(
        organization_id=actor.organization_id,
        branch_id=lead.branch_id,
        team_id=lead.team_id,
        user_id=detail.assigned_user_id,
        event_type="ai.session_started",
        payload={
            "session_id": detail.id,
            "lead_id": lead.id,
            "status": detail.status,
            "channel": "tone_voice",
            "tone_call_id": tone_result.call_id,
        },
    )

    updated_detail = await ai_conversation_service.get_session_detail(db, actor, detail.id)
    return ToneOutboundCallResponse(
        session=updated_detail,
        tone_call_id=tone_result.call_id,
        tone_status=tone_result.status,
        number_id=number_id,
        idempotent_replay=False,
    )


class ToneCallOrchestrator:
    """Bridges one Tone BYO WebSocket call to STT, _process_ai_turn, and TTS."""

    def __init__(
        self,
        websocket: WebSocket,
        *,
        state: ToneStreamSessionState,
        resolved: ToneResolvedSession,
        media_format: ToneMediaFormat,
        config: ToneCallBridgeConfig,
        session_factory: Callable[[], AsyncSession],
        chat_provider: BaseAIProvider | None = None,
        stt_provider: BaseSTTProvider | None = None,
        tts_provider: BaseTTSProvider | None = None,
    ) -> None:
        self.websocket = websocket
        self.state = state
        self.resolved = resolved
        self.media_format = media_format
        self.config = config
        self.session_factory = session_factory
        self.chat_provider = chat_provider
        self.stt_provider = stt_provider
        self.tts_provider = tts_provider

        self.vad = ToneAudioUtteranceDetector(
            encoding=media_format.encoding,
            sample_rate=media_format.sampleRate,
            speech_rms_threshold=config.speech_rms_threshold,
            min_speech_ms=config.min_speech_ms,
            silence_end_ms=config.silence_end_ms,
            barge_in_min_ms=config.barge_in_min_ms,
            pre_roll_ms=config.pre_roll_ms,
            max_utterance_ms=config.max_utterance_ms,
        )
        self._ws_send_lock = asyncio.Lock()
        self._turn_lock = asyncio.Lock()
        self._utterance_queue: asyncio.Queue[bytes] = asyncio.Queue(
            maxsize=_UTTERANCE_QUEUE_MAX
        )
        self._stop_event = asyncio.Event()
        self._playback_task: asyncio.Task[None] | None = None
        self._turn_worker_task: asyncio.Task[None] | None = None
        self._pending_mark: str | None = None
        self._mark_event = asyncio.Event()
        self._turn_seq = 0
        self._playback_seq = 0

    def is_playback_active(self) -> bool:
        task_running = self._playback_task is not None and not self._playback_task.done()
        return task_running or self._pending_mark is not None

    async def _send_json(self, payload: dict[str, Any]) -> None:
        if self._stop_event.is_set():
            return
        async with self._ws_send_lock:
            await self.websocket.send_text(json.dumps(payload))

    def on_mark_received(self, mark_name: str) -> None:
        if self._pending_mark and mark_name == self._pending_mark:
            self._pending_mark = None
            self._mark_event.set()

    async def handle_barge_in(self) -> None:
        if not self.is_playback_active() or not self.state.stream_sid:
            return
        self.state.barge_in_count += 1
        logger.info(
            "tone_ws_barge_in_interrupt",
            stream_sid=self.state.stream_sid,
            session_id=self.resolved.session_id,
            pending_mark=self._pending_mark,
        )
        if self._playback_task is not None and not self._playback_task.done():
            self._playback_task.cancel()
            try:
                await self._playback_task
            except asyncio.CancelledError:
                pass
        self._playback_task = None
        self._pending_mark = None
        self._mark_event.set()
        try:
            await self._send_json(build_tone_clear_frame(self.state.stream_sid))
        except Exception:
            pass

    async def _stream_audio_and_wait(
        self,
        wav_bytes: bytes,
        *,
        wait_for_mark: bool = True,
    ) -> None:
        stream_sid = self.state.stream_sid
        if not stream_sid or not wav_bytes:
            return

        frames = wav_bytes_to_tone_frames(
            wav_bytes,
            target_encoding=self.media_format.encoding,
            target_sample_rate=self.media_format.sampleRate,
            frame_ms=self.config.outbound_frame_ms,
        )
        if not frames:
            return

        self._playback_seq += 1
        mark_name = f"tone-turn-{self._playback_seq}"
        self._pending_mark = mark_name
        self._mark_event.clear()

        try:
            for chunk in frames:
                if self._stop_event.is_set():
                    return
                await self._send_json(build_tone_media_frame(stream_sid, chunk))
                self.state.outbound_media_chunks += 1
                if self.config.frame_pacing_seconds > 0:
                    await asyncio.sleep(self.config.frame_pacing_seconds)

            if self._stop_event.is_set():
                return
            await self._send_json(build_tone_mark_frame(stream_sid, mark_name))
            logger.info(
                "tone_ws_outbound_audio_sent",
                stream_sid=stream_sid,
                session_id=self.resolved.session_id,
                frames_sent=len(frames),
                mark_name=mark_name,
            )
            if wait_for_mark and self.config.mark_wait_timeout_seconds > 0:
                try:
                    await asyncio.wait_for(
                        self._mark_event.wait(),
                        timeout=self.config.mark_wait_timeout_seconds,
                    )
                except TimeoutError:
                    if self._pending_mark == mark_name:
                        self._pending_mark = None
        finally:
            if self._pending_mark == mark_name:
                self._pending_mark = None

    def start_background_tasks(self) -> None:
        self._turn_worker_task = asyncio.create_task(self._turn_worker())
        if self.resolved.greeting_audio:
            self._start_playback(self.resolved.greeting_audio)

    def _start_playback(self, wav_bytes: bytes) -> None:
        if self._playback_task is not None and not self._playback_task.done():
            self._playback_task.cancel()
        self._playback_task = asyncio.create_task(self._stream_audio_and_wait(wav_bytes))

    async def feed_audio_chunk(self, raw_chunk: bytes) -> None:
        if self._stop_event.is_set():
            return
        if raw_chunk and self.state.recorded_inbound_bytes < 5 * 1024 * 1024:
            self.state.recorded_inbound_chunks.append(raw_chunk)
            self.state.recorded_inbound_bytes += len(raw_chunk)
        vad_result = self.vad.feed_chunk(raw_chunk)
        if vad_result.barge_in_detected and self.is_playback_active():
            await self.handle_barge_in()
        if vad_result.utterance_bytes is not None:
            logger.info(
                "tone_ws_vad_utterance_emitted",
                stream_sid=self.state.stream_sid,
                session_id=self.resolved.session_id,
                utterance_bytes=len(vad_result.utterance_bytes),
                rms=round(vad_result.rms, 1),
            )
            if self._utterance_queue.full():
                logger.warning(
                    "tone_ws_utterance_dropped_queue_full",
                    stream_sid=self.state.stream_sid,
                    session_id=self.resolved.session_id,
                )
                return
            self._utterance_queue.put_nowait(vad_result.utterance_bytes)

    async def _run_single_turn(self, raw_utterance: bytes) -> None:
        async with self._turn_lock:
            if self._stop_event.is_set():
                return
            self._turn_seq += 1
            turn_idx = self._turn_seq

            wav_in = tone_audio_to_wav_bytes(
                raw_utterance,
                encoding=self.media_format.encoding,
                sample_rate=self.media_format.sampleRate,
            )
            stt = self.stt_provider or get_stt_provider()
            try:
                stt_resp = await stt.transcribe(
                    STTRequest(
                        audio_bytes=wav_in,
                        filename="tone-turn.wav",
                        content_type="audio/wav",
                        language_code=self.resolved.language,
                        request_id=self.resolved.session_id,
                    )
                )
            except (AIConfigurationError, AIAuthenticationError) as exc:
                logger.error(
                    "tone_ws_stt_fatal_error",
                    stream_sid=self.state.stream_sid,
                    session_id=self.resolved.session_id,
                    error_code=exc.code,
                )
                await self.close_with_reason(
                    code=status.WS_1011_INTERNAL_ERROR, reason="STT configuration failure"
                )
                return
            except AIProviderError as exc:
                logger.warning(
                    "tone_ws_stt_transient_error",
                    stream_sid=self.state.stream_sid,
                    session_id=self.resolved.session_id,
                    error_code=exc.code,
                )
                return

            transcript = (stt_resp.transcript or "").strip()
            logger.info(
                "tone_ws_stt_completed",
                stream_sid=self.state.stream_sid,
                session_id=self.resolved.session_id,
                transcript_chars=len(transcript),
                model=stt_resp.model,
                latency_ms=stt_resp.latency_ms,
            )
            if not transcript:
                return

            async with self.session_factory() as db:

                async def _synthesize_reply(
                    reply_text: str, language: str, active_cfg: AIAgentConfig
                ) -> tuple[bytes, str, int]:
                    tts = self.tts_provider or get_tts_provider(
                        speaker_override=active_cfg.tts_speaker
                    )
                    tts_resp = await tts.synthesize(
                        TTSRequest(
                            text=reply_text,
                            language_code=language,
                            speaker=active_cfg.tts_speaker,
                            sample_rate=self.media_format.sampleRate,
                            request_id=self.resolved.session_id,
                        )
                    )
                    return tts_resp.audio_bytes, tts_resp.mime_type, tts_resp.latency_ms

                try:
                    turn, reply_audio, _, tts_ms = await ai_conversation_service._process_ai_turn(
                        db,
                        self.resolved.actor,
                        self.resolved.session_id,
                        AISendMessageRequest(
                            message=transcript,
                            idempotency_key=f"tone-{self.state.stream_sid}-{turn_idx}",
                        ),
                        expected_channel=self.resolved.channel,
                        provider=self.chat_provider,
                        stt_latency_ms=stt_resp.latency_ms,
                        reply_tts_callback=_synthesize_reply,
                    )
                except (AIGuardrailError, ConflictError, ForbiddenError, NotFoundError) as exc:
                    logger.warning(
                        "tone_ws_turn_terminated_by_guardrail",
                        stream_sid=self.state.stream_sid,
                        session_id=self.resolved.session_id,
                        error_code=exc.code,
                    )
                    await self.close_with_reason(
                        code=status.WS_1000_NORMAL_CLOSURE,
                        reason=exc.code,
                    )
                    return
                except (AIConfigurationError, AIAuthenticationError) as exc:
                    logger.error(
                        "tone_ws_provider_fatal_error",
                        stream_sid=self.state.stream_sid,
                        session_id=self.resolved.session_id,
                        error_code=exc.code,
                    )
                    await self.close_with_reason(
                        code=status.WS_1011_INTERNAL_ERROR,
                        reason="AI provider configuration failure",
                    )
                    return
                except AIProviderError as exc:
                    logger.warning(
                        "tone_ws_provider_transient_error",
                        stream_sid=self.state.stream_sid,
                        session_id=self.resolved.session_id,
                        error_code=exc.code,
                    )
                    return

            self.state.turns_completed += 1
            logger.info(
                "tone_ws_turn_completed",
                stream_sid=self.state.stream_sid,
                session_id=self.resolved.session_id,
                turn_count=turn.session.turn_count,
                session_status=turn.session.status,
                stt_latency_ms=stt_resp.latency_ms,
                llm_latency_ms=turn.assistant_message.llm_latency_ms or 0,
                tts_latency_ms=tts_ms or 0,
            )

            if self._stop_event.is_set():
                return

            if turn.session.status in ("awaiting_human", "blocked_dnc"):
                if reply_audio:
                    await self._stream_audio_and_wait(reply_audio, wait_for_mark=False)
                if turn.session.status == "awaiting_human":
                    await self._send_json(
                        build_tone_transfer_frame(
                            "handover",
                            stream_sid=self.state.stream_sid,
                            reason=turn.session.takeover_reason
                            or "Customer requested human specialist",
                        )
                    )
                await self.close_with_reason(
                    code=status.WS_1000_NORMAL_CLOSURE,
                    reason=f"session_{turn.session.status}",
                )
                return

            if reply_audio:
                self._start_playback(reply_audio)

    async def _turn_worker(self) -> None:
        try:
            while not self._stop_event.is_set():
                utterance = await self._utterance_queue.get()
                try:
                    await self._run_single_turn(utterance)
                finally:
                    self._utterance_queue.task_done()
        except asyncio.CancelledError:
            pass

    async def close_with_reason(self, *, code: int, reason: str) -> None:
        if self._stop_event.is_set():
            return
        self._stop_event.set()
        self.state.close_reason = reason
        self.state.phase = "stopped"
        self.state.stopped_at = utc_now()
        self._mark_event.set()
        try:
            async with self._ws_send_lock:
                await self.websocket.close(code=code, reason=reason[:120])
        except Exception:
            pass

    async def shutdown(self) -> None:
        self._stop_event.set()
        self._mark_event.set()
        tasks: list[asyncio.Task[Any]] = []
        if self._playback_task is not None and not self._playback_task.done():
            self._playback_task.cancel()
            tasks.append(self._playback_task)
        if self._turn_worker_task is not None and not self._turn_worker_task.done():
            self._turn_worker_task.cancel()
            tasks.append(self._turn_worker_task)
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)


async def _finalize_tone_ws_session(
    session_factory: Callable[[], AsyncSession],
    *,
    resolved: ToneResolvedSession,
    state: ToneStreamSessionState,
) -> None:
    """Close any remaining active AICallSession cleanly when the WebSocket finishes."""
    reason = (state.close_reason or "stream_ended").strip()
    is_failure = reason.startswith(
        ("protocol_error", "frame_too_large", "stt_config", "provider_config", "error:")
    ) or "failure" in reason.lower()
    target_status = "failed" if is_failure else "completed"
    async with session_factory() as db:
        row = (
            await db.execute(
                select(AICallSession).where(
                    AICallSession.id == resolved.session_id,
                    AICallSession.organization_id == resolved.actor.organization_id,
                )
            )
        ).scalar_one_or_none()
        if row is not None and state.recorded_inbound_chunks and row.call_id:
            try:
                call = (
                    await db.execute(select(Call).where(Call.id == row.call_id))
                ).scalar_one_or_none()
                if call:
                    raw_audio = b"".join(state.recorded_inbound_chunks)
                    fmt_enc = (
                        state.media_format.encoding if state.media_format else "audio/x-mulaw"
                    )
                    fmt_rate = state.media_format.sampleRate if state.media_format else 8000
                    wav_bytes = tone_audio_to_wav_bytes(
                        raw_audio, encoding=fmt_enc, sample_rate=fmt_rate
                    )
                    storage = get_recording_storage()
                    obj_key = f"orgs/{call.organization_id}/calls/{call.id}/recording.wav"
                    storage.put_bytes(obj_key, wav_bytes, "audio/wav")
                    existing_rec = (
                        await db.execute(
                            select(CallRecording).where(CallRecording.call_id == call.id)
                        )
                    ).scalar_one_or_none()
                    if not existing_rec:
                        db.add(
                            CallRecording(
                                id=new_uuid(),
                                organization_id=call.organization_id,
                                branch_id=call.branch_id,
                                call_id=call.id,
                                storage_backend=storage.backend_name(),
                                object_key=obj_key,
                                mime_type="audio/wav",
                                duration_seconds=max(1, len(wav_bytes) // 16000),
                                file_size_bytes=len(wav_bytes),
                                availability_status="available",
                            )
                        )
                    call.status = "completed" if target_status == "completed" else "failed"
                    call.ended_at = utc_now()
                    await db.commit()
            except Exception as exc:
                logger.warning(
                    "ws_recording_persist_failed",
                    session_id=resolved.session_id,
                    error=str(exc),
                )

        if row is not None and row.status == "active":
            row.status = target_status
            row.ended_at = utc_now()
            if not row.summary:
                row.summary = (
                    f"Tone voice call {target_status} ({reason}; turns={state.turns_completed})"
                )[:500]
            await write_audit_log(
                db,
                organization_id=resolved.actor.organization_id,
                branch_id=row.branch_id,
                actor_user_id=resolved.actor.user_id,
                action=f"ai.session_{target_status}",
                resource_type="ai_call_session",
                resource_id=row.id,
                ip_address=resolved.actor.ip_address,
                metadata={
                    "reason": reason[:120],
                    "turns_completed": state.turns_completed,
                    "inbound_chunks": state.inbound_media_chunks,
                    "outbound_chunks": state.outbound_media_chunks,
                },
            )
            await db.commit()
            logger.info(
                "tone_ws_session_finalized",
                session_id=row.id,
                status=target_status,
                reason=reason[:80],
            )


async def handle_tone_media_websocket(
    websocket: WebSocket,
    *,
    query_call_id: str | None = None,
    session_factory: Callable[[], AsyncSession] | None = None,
    chat_provider: BaseAIProvider | None = None,
    stt_provider: BaseSTTProvider | None = None,
    tts_provider: BaseTTSProvider | None = None,
    bridge_config: ToneCallBridgeConfig | None = None,
) -> ToneStreamSessionState:
    """Authenticate and run the Tone BYO Media Streams WebSocket call loop."""
    if not verify_tone_ws_auth(websocket.headers):
        logger.warning("tone_ws_auth_rejected")
        raise WebSocketException(
            code=status.WS_1008_POLICY_VIOLATION,
            reason="Unauthorized Tone WebSocket connection",
        )

    await websocket.accept()
    state = ToneStreamSessionState()
    resolved_factory = session_factory or get_session_factory()
    cfg = bridge_config or ToneCallBridgeConfig()
    resolved: ToneResolvedSession | None = None
    orchestrator: ToneCallOrchestrator | None = None
    logger.info("tone_ws_accepted")

    try:
        while True:
            raw_text = await websocket.receive_text()
            if len(raw_text.encode("utf-8")) > _MAX_TEXT_FRAME_BYTES:
                logger.warning(
                    "tone_ws_oversized_frame",
                    stream_sid=state.stream_sid,
                    call_sid=state.call_sid,
                )
                await websocket.close(
                    code=status.WS_1009_MESSAGE_TOO_BIG,
                    reason="Frame too large",
                )
                state.close_reason = "frame_too_large"
                break

            try:
                event = parse_tone_ws_event(raw_text)
                audio_chunk = state.apply_event(event)
            except ToneProtocolError as exc:
                logger.warning(
                    "tone_ws_protocol_error",
                    stream_sid=state.stream_sid,
                    call_sid=state.call_sid,
                    error=str(exc),
                )
                await websocket.close(
                    code=status.WS_1003_UNSUPPORTED_DATA,
                    reason=str(exc)[:120],
                )
                state.close_reason = "protocol_error"
                break

            if isinstance(event, ToneConnectedEvent):
                logger.info(
                    "tone_ws_connected_event",
                    protocol=event.protocol,
                    version=event.version,
                )

            if isinstance(event, ToneStartEvent):
                assert state.media_format is not None
                async with resolved_factory() as db:
                    try:
                        resolved = await _resolve_tone_session(
                            db,
                            start_event=event,
                            query_call_id=query_call_id,
                            target_sample_rate=state.media_format.sampleRate,
                            chat_provider=chat_provider,
                            tts_provider=tts_provider,
                        )
                    except DomainError as exc:
                        logger.warning(
                            "tone_ws_session_rejected",
                            stream_sid=state.stream_sid,
                            call_sid=state.call_sid,
                            error_code=exc.code,
                        )
                        await websocket.close(
                            code=status.WS_1008_POLICY_VIOLATION,
                            reason=exc.detail[:120],
                        )
                        state.close_reason = f"session_rejected:{exc.code}"
                        break

                state.ai_session_id = resolved.session_id
                orchestrator = ToneCallOrchestrator(
                    websocket,
                    state=state,
                    resolved=resolved,
                    media_format=state.media_format,
                    config=cfg,
                    session_factory=resolved_factory,
                    chat_provider=chat_provider,
                    stt_provider=stt_provider,
                    tts_provider=tts_provider,
                )
                orchestrator.start_background_tasks()
                logger.info(
                    "tone_ws_stream_started",
                    stream_sid=state.stream_sid,
                    call_sid=state.call_sid,
                    session_id=resolved.session_id,
                    encoding=state.media_format.encoding,
                    sample_rate=state.media_format.sampleRate,
                    custom_param_keys=sorted(str(k) for k in state.custom_parameters.keys()),
                )

            elif isinstance(event, ToneMediaEvent) and audio_chunk is not None:
                if orchestrator is not None:
                    await orchestrator.feed_audio_chunk(audio_chunk)

            elif isinstance(event, ToneMarkEvent):
                logger.info(
                    "tone_ws_mark_received",
                    stream_sid=state.stream_sid,
                    mark_name=event.mark.name,
                )
                if orchestrator is not None:
                    orchestrator.on_mark_received(event.mark.name)

            elif isinstance(event, ToneStopEvent):
                logger.info(
                    "tone_ws_stream_stopped",
                    stream_sid=state.stream_sid,
                    call_sid=state.call_sid,
                    session_id=state.ai_session_id,
                    inbound_chunks=state.inbound_media_chunks,
                    outbound_chunks=state.outbound_media_chunks,
                    turns_completed=state.turns_completed,
                    barge_ins=state.barge_in_count,
                )
                await websocket.close(code=status.WS_1000_NORMAL_CLOSURE)
                break
    except WebSocketDisconnect as exc:
        if state.close_reason is None:
            state.close_reason = f"client_disconnect:{exc.code}"
        if state.phase != "stopped":
            state.phase = "stopped"
            state.stopped_at = utc_now()
        logger.info(
            "tone_ws_disconnected",
            stream_sid=state.stream_sid,
            call_sid=state.call_sid,
            session_id=state.ai_session_id,
            close_code=exc.code,
            inbound_chunks=state.inbound_media_chunks,
            outbound_chunks=state.outbound_media_chunks,
            turns_completed=state.turns_completed,
        )
    finally:
        if orchestrator is not None:
            await orchestrator.shutdown()
        if resolved is not None:
            try:
                await _finalize_tone_ws_session(
                    resolved_factory, resolved=resolved, state=state
                )
            except Exception as exc:
                logger.warning(
                    "tone_ws_session_finalize_failed",
                    session_id=resolved.session_id,
                    error_type=type(exc).__name__,
                )

    return state
