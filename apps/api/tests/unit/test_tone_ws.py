import asyncio
import base64
import json
import math
import struct
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from starlette.websockets import WebSocketDisconnect

import app.models  # noqa: F401
from app.api.deps import ActorContext, build_actor_context
from app.core.config import Settings
from app.core.database import get_db
from app.core.errors import ConflictError
from app.db.seed import seed_demo_data
from app.integrations.ai import MockAIProvider, MockSTTProvider, MockTTSProvider
from app.integrations.ai.mock_speech import generate_mock_wav_bytes
from app.integrations.tone import (
    ToneAPIClient,
    ToneAudioUtteranceDetector,
    ToneAuthenticationError,
    ToneComplianceError,
    ToneConfigurationError,
    ToneConnectedEvent,
    ToneDtmfEvent,
    ToneMarkEvent,
    ToneMediaEvent,
    ToneMediaFormat,
    ToneNetworkError,
    ToneProtocolError,
    ToneRateLimitError,
    ToneStartEvent,
    ToneStopEvent,
    ToneTimeoutError,
    ToneTransferEvent,
    build_tone_clear_frame,
    build_tone_mark_frame,
    build_tone_media_frame,
    build_tone_transfer_frame,
    chunk_size_bytes_for_ms,
    clear_consumed_tone_jtis,
    create_tone_call_auth_token,
    decode_mulaw_to_pcm16,
    encode_pcm16_to_mulaw,
    get_tone_api_client,
    normalize_tone_encoding,
    parse_tone_ws_event,
    pcm16_rms,
    pcm16_to_wav_bytes,
    tone_audio_to_wav_bytes,
    validate_tone_media_format,
    verify_tone_call_auth_token,
    wav_bytes_to_tone_frames,
)
from app.integrations.tone import auth as tone_auth
from app.integrations.tone import client as tone_client_mod
from app.main import app
from app.models.ai import AIAgentConfig, AICallSession, AIMessage
from app.models.auth import Permission, Role, RolePermission, User
from app.models.base import Base
from app.models.crm import Customer, Lead, LeadActivity
from app.models.operations import AuditLog, FollowUp
from app.models.organization import Branch, Organization, TeamMember
from app.schemas.ai_conversation import AISessionCreateRequest, ToneOutboundCallRequest
from app.services import ai_conversation_service, ai_guardrails, tone_ws_service
from app.services.ai_guardrails import clear_ai_kill_switch_cache
from app.services.tone_ws_service import (
    ToneCallBridgeConfig,
    ToneStreamSessionState,
    handle_tone_media_websocket,
    initiate_tone_outbound_call,
    verify_tone_ws_auth,
)


def _sine_pcm16(*, duration_ms: int, sample_rate: int = 8000, amplitude: int = 6000) -> bytes:
    num_samples = max(1, (sample_rate * duration_ms) // 1000)
    samples = [
        int(amplitude * math.sin(2.0 * math.pi * 440.0 * (i / float(sample_rate))))
        for i in range(num_samples)
    ]
    return struct.pack(f"<{len(samples)}h", *samples)


def _silence_pcm16(*, duration_ms: int, sample_rate: int = 8000) -> bytes:
    num_samples = max(1, (sample_rate * duration_ms) // 1000)
    return b"\x00\x00" * num_samples


@pytest.fixture
async def tone_sqlite_db(tmp_path: Path):
    db_file = tmp_path / "tone_ws_test.db"
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{db_file}", connect_args={"check_same_thread": False}
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )

    async with factory() as session:
        await seed_demo_data(session)
        org = (
            await session.execute(select(Organization).where(Organization.slug == "slam-fitness"))
        ).scalar_one()
        cfg = (
            await session.execute(
                select(AIAgentConfig).where(AIAgentConfig.organization_id == org.id)
            )
        ).scalar_one()
        cfg.is_enabled = True
        cfg.exotel_voice_enabled = False
        cfg.tone_voice_enabled = True
        cfg.browser_voice_enabled = True
        cfg.respect_business_hours = False

        branch = (
            await session.execute(
                select(Branch).where(Branch.organization_id == org.id, Branch.code == "KLP")
            )
        ).scalar_one()
        other_branch = (
            await session.execute(
                select(Branch).where(Branch.organization_id == org.id, Branch.code == "ANR")
            )
        ).scalar_one()
        emp = (
            await session.execute(select(User).where(User.email == "aravind.klp@slamfit.example"))
        ).scalar_one()
        emp_team_id = (
            await session.execute(
                select(TeamMember.team_id).where(TeamMember.user_id == emp.id).limit(1)
            )
        ).scalar_one()
        lead = (
            await session.execute(
                select(Lead)
                .where(Lead.organization_id == org.id, Lead.branch_id == branch.id)
                .limit(1)
            )
        ).scalar_one()
        lead.consent_given = True
        lead.status = "Assigned"
        lead.assigned_to_user_id = emp.id
        lead.team_id = emp_team_id
        lead.goal = None
        lead.location_input = None

        anr_lead = (
            await session.execute(
                select(Lead)
                .where(Lead.organization_id == org.id, Lead.branch_id == other_branch.id)
                .limit(1)
            )
        ).scalar_one()
        anr_lead.consent_given = True
        anr_lead.status = "Assigned"

        # User without AI permissions
        no_ai_role = Role(name="tone_no_ai", description="No AI perms")
        session.add(no_ai_role)
        await session.flush()
        org_read = (
            await session.execute(select(Permission).where(Permission.key == "org:read"))
        ).scalar_one()
        session.add(RolePermission(role_id=no_ai_role.id, permission_id=org_read.id))
        no_ai_user = User(
            organization_id=org.id,
            branch_id=branch.id,
            role_id=no_ai_role.id,
            email="noai.tone@slamfit.example",
            full_name="No AI Tone User",
            password_hash="x",
            is_active=True,
        )
        session.add(no_ai_user)
        await session.commit()

        ids = {
            "org_id": org.id,
            "branch_id": branch.id,
            "emp_id": emp.id,
            "no_ai_id": no_ai_user.id,
            "lead_id": lead.id,
            "customer_id": lead.customer_id,
            "other_branch_lead_id": anr_lead.id,
            "other_branch_id": other_branch.id,
        }

    clear_ai_kill_switch_cache()
    clear_consumed_tone_jtis()
    try:
        yield factory, ids
    finally:
        clear_consumed_tone_jtis()
        await engine.dispose()


def test_tone_event_parser_all_events_and_outbound_builders() -> None:
    connected = parse_tone_ws_event(
        json.dumps({"event": "connected", "protocol": "Call", "version": "1.0.0"})
    )
    assert isinstance(connected, ToneConnectedEvent)
    assert connected.protocol == "Call"

    start = parse_tone_ws_event(
        json.dumps(
            {
                "event": "start",
                "sequenceNumber": "1",
                "streamSid": "ST123",
                "start": {
                    "streamSid": "ST123",
                    "accountSid": "AC001",
                    "callSid": "CA999",
                    "tracks": ["inbound"],
                    "mediaFormat": {
                        "encoding": "audio/x-mulaw",
                        "sampleRate": 8000,
                        "channels": 1,
                    },
                    "customParameters": {"lead_id": "lead-1"},
                },
            }
        )
    )
    assert isinstance(start, ToneStartEvent)
    assert start.start.callSid == "CA999"

    payload_raw = b"\xff\x00\x7f\x80" * 40
    media = parse_tone_ws_event(
        json.dumps(
            {
                "event": "media",
                "sequenceNumber": "2",
                "streamSid": "ST123",
                "media": {
                    "track": "inbound",
                    "chunk": "1",
                    "timestamp": "20",
                    "payload": base64.b64encode(payload_raw).decode("ascii"),
                },
            }
        )
    )
    assert isinstance(media, ToneMediaEvent)
    assert media.media.decode_audio_bytes() == payload_raw

    dtmf = parse_tone_ws_event(
        json.dumps({"event": "dtmf", "streamSid": "ST123", "dtmf": {"digit": "1"}})
    )
    assert isinstance(dtmf, ToneDtmfEvent)

    mark = parse_tone_ws_event(
        json.dumps({"event": "mark", "streamSid": "ST123", "mark": {"name": "turn-1"}})
    )
    assert isinstance(mark, ToneMarkEvent)

    transfer = parse_tone_ws_event(
        json.dumps({"event": "transfer", "streamSid": "ST123", "transfer": {"action": "handover"}})
    )
    assert isinstance(transfer, ToneTransferEvent)

    stop = parse_tone_ws_event(
        json.dumps({"event": "stop", "streamSid": "ST123", "stop": {"callSid": "CA999"}})
    )
    assert isinstance(stop, ToneStopEvent)

    assert base64.b64decode(build_tone_media_frame("ST123", payload_raw)["media"]["payload"]) == (
        payload_raw
    )
    assert build_tone_mark_frame("ST123", "done-1")["mark"]["name"] == "done-1"
    assert build_tone_clear_frame("ST123") == {"event": "clear", "streamSid": "ST123"}
    assert build_tone_transfer_frame("handover", stream_sid="ST123")["transfer"]["action"] == (
        "handover"
    )


def test_tone_protocol_validation_and_audio_conversion_roundtrip() -> None:
    for bad in ("not-json", "[]", "{}", '{"event":"unknown"}', '{"event":"media"}'):
        with pytest.raises(ToneProtocolError):
            parse_tone_ws_event(bad)

    with pytest.raises(ToneProtocolError, match="encoding"):
        validate_tone_media_format(ToneMediaFormat(encoding="audio/mp3", sampleRate=8000))
    with pytest.raises(ToneProtocolError, match="sample rate"):
        validate_tone_media_format(ToneMediaFormat(encoding="linear16", sampleRate=44100))

    # G.711 mu-law <-> PCM16 <-> WAV for Sarvam STT
    pcm_in = _sine_pcm16(duration_ms=40, sample_rate=8000, amplitude=5000)
    mulaw = encode_pcm16_to_mulaw(pcm_in)
    assert len(mulaw) == 320  # 40ms @ 8kHz = 320 bytes mu-law
    wav_in = tone_audio_to_wav_bytes(mulaw, encoding="audio/x-mulaw", sample_rate=8000)
    assert wav_in[:4] == b"RIFF"
    assert wav_in[8:12] == b"WAVE"

    # TTS 22050Hz WAV -> 8000Hz 20ms headerless mu-law frames (160B) and linear16 frames (320B)
    tts_wav_22k = generate_mock_wav_bytes(duration_ms=200, sample_rate=22050)
    mulaw_frames = wav_bytes_to_tone_frames(
        tts_wav_22k, target_encoding="audio/x-mulaw", target_sample_rate=8000, frame_ms=20
    )
    assert len(mulaw_frames) == 10
    assert len(mulaw_frames[0]) == chunk_size_bytes_for_ms(
        encoding="audio/x-mulaw", sample_rate=8000, frame_ms=20
    )
    linear_frames = wav_bytes_to_tone_frames(
        tts_wav_22k, target_encoding="linear16", target_sample_rate=16000, frame_ms=20
    )
    assert len(linear_frames[0]) == 640
    # Decoded output audio retains non-trivial signal
    assert pcm16_rms(decode_mulaw_to_pcm16(mulaw_frames[0])) > 100
    assert pcm16_to_wav_bytes(pcm_in, sample_rate=8000)[:4] == b"RIFF"


def test_tone_vad_speech_and_silence_end_of_utterance() -> None:
    vad = ToneAudioUtteranceDetector(
        encoding="audio/x-mulaw",
        sample_rate=8000,
        speech_rms_threshold=350.0,
        min_speech_ms=200,
        silence_end_ms=400,
        barge_in_min_ms=60,
    )
    speech_chunk = encode_pcm16_to_mulaw(
        _sine_pcm16(duration_ms=20, sample_rate=8000, amplitude=5000)
    )
    silence_chunk = encode_pcm16_to_mulaw(_silence_pcm16(duration_ms=20, sample_rate=8000))

    # 1. Brief 40ms click + silence does NOT emit an utterance
    assert vad.feed_chunk(speech_chunk).utterance_bytes is None
    assert vad.feed_chunk(speech_chunk).utterance_bytes is None
    for _ in range(22):
        assert vad.feed_chunk(silence_chunk).utterance_bytes is None

    # 2. Sustained speech (240ms) + 400ms trailing silence triggers barge-in & emits utterance
    barge_flags: list[bool] = []
    for _ in range(12):
        res = vad.feed_chunk(speech_chunk)
        barge_flags.append(res.barge_in_detected)
        assert res.utterance_bytes is None
    assert any(barge_flags)

    emitted: bytes | None = None
    for _ in range(22):
        res = vad.feed_chunk(silence_chunk)
        if res.utterance_bytes is not None:
            emitted = res.utterance_bytes
            break
    assert emitted is not None
    assert len(emitted) >= 12 * len(speech_chunk)


def test_tone_state_machine_and_auth_verification() -> None:
    assert verify_tone_ws_auth({"Authorization": "Bearer sec"}, expected_secret="") is False
    assert verify_tone_ws_auth({}, expected_secret="my-secret") is False
    assert verify_tone_ws_auth({"Authorization": "my-secret"}, expected_secret="my-secret") is True
    assert (
        verify_tone_ws_auth({"Authorization": "Bearer my-secret"}, expected_secret="my-secret")
        is True
    )

    state = ToneStreamSessionState()
    media_before_start = parse_tone_ws_event(
        json.dumps(
            {
                "event": "media",
                "streamSid": "ST1",
                "media": {"payload": base64.b64encode(b"\xff\xfe").decode("ascii")},
            }
        )
    )
    with pytest.raises(ToneProtocolError, match="before 'start'"):
        state.apply_event(media_before_start)


def test_tone_ws_auth_and_protocol_rejection() -> None:
    secret = "tone-ws-sim-secret-123"
    empty_cfg = Settings(_env_file=None, TONE_WS_AUTH_SECRET="")
    valid_cfg = Settings(_env_file=None, TONE_WS_AUTH_SECRET=secret)

    with patch("app.services.tone_ws_service.get_settings", return_value=empty_cfg):
        with TestClient(app) as client:
            with pytest.raises(WebSocketDisconnect) as exc_unconf:
                with client.websocket_connect(
                    "/api/v1/ws/tone/media", headers={"Authorization": f"Bearer {secret}"}
                ):
                    pass
            assert exc_unconf.value.code == 1008

    with (
        patch("app.services.tone_ws_service.get_settings", return_value=valid_cfg),
        patch("app.services.tone_ws_service.logger", MagicMock()) as mock_logger,
    ):
        with TestClient(app) as client:
            with pytest.raises(WebSocketDisconnect) as exc_bad:
                with client.websocket_connect(
                    "/api/v1/ws/tone/media", headers={"Authorization": "Bearer wrong-token"}
                ):
                    pass
            assert exc_bad.value.code == 1008
        assert secret not in repr(mock_logger.mock_calls)

    with patch("app.services.tone_ws_service.get_settings", return_value=valid_cfg):
        with TestClient(app) as client:
            with client.websocket_connect(
                "/api/v1/ws/tone/media", headers={"Authorization": secret}
            ) as ws:
                ws.send_text("not-valid-json")
                with pytest.raises(WebSocketDisconnect) as exc_proto:
                    ws.receive_text()
                assert exc_proto.value.code == 1003


class _SimulatedWebSocket:
    """In-memory bidirectional async WebSocket test double for deterministic call tests."""

    def __init__(self, *, auth_header: str, incoming_messages: list[str]) -> None:
        self.headers = {"Authorization": auth_header}
        self._in_queue: asyncio.Queue[object] = asyncio.Queue()
        for msg in incoming_messages:
            self._in_queue.put_nowait(msg)
        self.accepted = False
        self.closed_code: int | None = None
        self.closed_reason: str | None = None
        self.sent_frames: list[dict] = []
        self.frame_event = asyncio.Event()

    async def accept(self) -> None:
        self.accepted = True

    async def push_text(self, text: str) -> None:
        await self._in_queue.put(text)

    def push_disconnect(self, code: int = 1000) -> None:
        self._in_queue.put_nowait(WebSocketDisconnect(code=code))

    async def receive_text(self) -> str:
        item = await self._in_queue.get()
        if isinstance(item, WebSocketDisconnect):
            raise item
        return str(item)

    async def send_text(self, data: str) -> None:
        self.sent_frames.append(json.loads(data))
        self.frame_event.set()

    async def close(self, code: int = 1000, reason: str | None = None) -> None:
        self.closed_code = code
        self.closed_reason = reason
        self._in_queue.put_nowait(WebSocketDisconnect(code=code))


def _make_start_json(
    *,
    stream_sid: str,
    custom_parameters: dict,
    encoding: str = "audio/x-mulaw",
    sample_rate: int = 8000,
) -> str:
    return json.dumps(
        {
            "event": "start",
            "sequenceNumber": "1",
            "streamSid": stream_sid,
            "start": {
                "streamSid": stream_sid,
                "accountSid": "AC_SIM",
                "callSid": f"CA_{stream_sid}",
                "tracks": ["inbound"],
                "mediaFormat": {
                    "encoding": encoding,
                    "sampleRate": sample_rate,
                    "channels": 1,
                },
                "customParameters": custom_parameters,
            },
        }
    )


def _make_media_json(stream_sid: str, chunk: bytes, seq: int) -> str:
    return json.dumps(
        {
            "event": "media",
            "sequenceNumber": str(seq),
            "streamSid": stream_sid,
            "media": {
                "track": "inbound",
                "chunk": str(seq),
                "timestamp": str(seq * 20),
                "payload": base64.b64encode(chunk).decode("ascii"),
            },
        }
    )


@contextmanager
def _patch_tone_runtime(cfg: Settings, fake_redis: MagicMock | None = None):
    redis_mock = fake_redis
    if redis_mock is None:
        redis_mock = MagicMock()
        redis_mock.get = AsyncMock(return_value=None)
        jti_store: set[str] = set()

        async def _set(key: str, _val: str, ex: int | None = None, nx: bool = False):
            del ex
            if nx and key in jti_store:
                return False
            jti_store.add(key)
            return True

        redis_mock.set = AsyncMock(side_effect=_set)

    with (
        patch.object(tone_ws_service, "get_settings", return_value=cfg),
        patch.object(tone_auth, "get_settings", return_value=cfg),
        patch.object(ai_guardrails, "get_settings", return_value=cfg),
        patch.object(tone_auth, "get_async_redis", return_value=redis_mock),
        patch.object(ai_guardrails, "get_async_redis", return_value=redis_mock),
    ):
        yield redis_mock


async def _create_tone_session_and_token(
    factory: async_sessionmaker[AsyncSession],
    *,
    org_id: str,
    actor_user_id: str,
    branch_id: str | None,
    lead_id: str,
    tone_call_id: str | None = None,
    ttl_seconds: int = 180,
) -> tuple[str, str]:
    async with factory() as db:
        actor = await build_actor_context(db, user_id=actor_user_id, session_id="")
        detail, _, _, _ = await ai_conversation_service._start_ai_session(
            db,
            actor,
            AISessionCreateRequest(lead_id=lead_id),
            channel="tone_voice",
            provider=MockAIProvider(),
            auto_commit=False,
        )
        if tone_call_id is not None:
            row = (
                await db.execute(select(AICallSession).where(AICallSession.id == detail.id))
            ).scalar_one()
            row.tone_call_id = tone_call_id
        await db.commit()
    token = create_tone_call_auth_token(
        organization_id=org_id,
        actor_user_id=actor_user_id,
        branch_id=branch_id,
        lead_id=lead_id,
        session_id=detail.id,
        channel="tone_voice",
        ttl_seconds=ttl_seconds,
    )
    return detail.id, token


@pytest.mark.asyncio
async def test_tone_complete_stt_llm_tts_turn_and_mark_flow(tone_sqlite_db) -> None:
    factory, ids = tone_sqlite_db
    secret = "tone-bridge-secret"
    cfg = Settings(_env_file=None, TONE_VOICE_ENABLED=True, TONE_WS_AUTH_SECRET=secret)

    speech_chunk = encode_pcm16_to_mulaw(
        _sine_pcm16(duration_ms=20, sample_rate=8000, amplitude=5000)
    )
    silence_chunk = encode_pcm16_to_mulaw(_silence_pcm16(duration_ms=20, sample_rate=8000))

    with _patch_tone_runtime(cfg):
        session_id, call_token = await _create_tone_session_and_token(
            factory,
            org_id=ids["org_id"],
            actor_user_id=ids["emp_id"],
            branch_id=ids["branch_id"],
            lead_id=ids["lead_id"],
        )

        ws = _SimulatedWebSocket(
            auth_header=f"Bearer {secret}",
            incoming_messages=[
                json.dumps({"event": "connected", "protocol": "Call", "version": "1.0.0"}),
                _make_start_json(
                    stream_sid="MZ_TURN_1",
                    custom_parameters={"call_token": call_token},
                ),
            ],
        )
        mock_stt = MockSTTProvider(
            canned_transcripts=["I want weight loss training in Kilpauk at 7am."]
        )
        mock_chat = MockAIProvider()
        mock_tts = MockTTSProvider()

        bridge_cfg = ToneCallBridgeConfig(
            min_speech_ms=100,
            silence_end_ms=160,
            barge_in_min_ms=60,
            frame_pacing_seconds=0.0,
            mark_wait_timeout_seconds=1.0,
        )

        task = asyncio.create_task(
            handle_tone_media_websocket(
                ws,  # type: ignore[arg-type]
                session_factory=factory,
                chat_provider=mock_chat,
                stt_provider=mock_stt,
                tts_provider=mock_tts,
                bridge_config=bridge_cfg,
            )
        )

        # Wait for greeting media + mark
        for _ in range(50):
            if any(f.get("event") == "mark" for f in ws.sent_frames):
                break
            await asyncio.sleep(0.02)
        greeting_marks = [f for f in ws.sent_frames if f.get("event") == "mark"]
        assert len(greeting_marks) == 1
        greeting_media = [f for f in ws.sent_frames if f.get("event") == "media"]
        assert len(greeting_media) > 0
        # Raw headerless mu-law chunk (160B per 20ms, never a RIFF WAV header)
        first_chunk_bytes = base64.b64decode(greeting_media[0]["media"]["payload"])
        assert first_chunk_bytes[:4] != b"RIFF"
        assert len(first_chunk_bytes) == 160

        # Echo mark so greeting playback concludes cleanly
        await ws.push_text(
            json.dumps(
                {
                    "event": "mark",
                    "streamSid": "MZ_TURN_1",
                    "mark": {"name": greeting_marks[0]["mark"]["name"]},
                }
            )
        )

        # Stream speech (140ms) + trailing silence (200ms) -> triggers STT -> LLM -> TTS
        seq = 2
        for _ in range(7):
            await ws.push_text(_make_media_json("MZ_TURN_1", speech_chunk, seq))
            seq += 1
        for _ in range(10):
            await ws.push_text(_make_media_json("MZ_TURN_1", silence_chunk, seq))
            seq += 1

        # Wait for turn 1 mark frame
        for _ in range(100):
            if len([f for f in ws.sent_frames if f.get("event") == "mark"]) >= 2:
                break
            await asyncio.sleep(0.02)
        all_marks = [f for f in ws.sent_frames if f.get("event") == "mark"]
        assert len(all_marks) == 2

        await ws.push_text(
            json.dumps(
                {
                    "event": "mark",
                    "streamSid": "MZ_TURN_1",
                    "mark": {"name": all_marks[1]["mark"]["name"]},
                }
            )
        )
        await ws.push_text(json.dumps({"event": "stop", "streamSid": "MZ_TURN_1"}))
        state = await asyncio.wait_for(task, timeout=5.0)

    assert state.turns_completed == 1
    assert state.ack_marks == [all_marks[0]["mark"]["name"], all_marks[1]["mark"]["name"]]
    assert state.ai_session_id == session_id

    async with factory() as db:
        sess = (
            await db.execute(select(AICallSession).where(AICallSession.id == state.ai_session_id))
        ).scalar_one()
        assert sess.channel == "tone_voice"
        assert sess.turn_count == 1
        msgs = (
            await db.execute(
                select(AIMessage)
                .where(AIMessage.session_id == sess.id)
                .order_by(AIMessage.created_at.asc())
            )
        ).scalars().all()
        assert len(msgs) == 3  # greeting + customer STT + AI reply
        assert msgs[1].content_text == "I want weight loss training in Kilpauk at 7am."
        assert msgs[1].stt_latency_ms == 12
        assert msgs[2].tts_latency_ms == 15
        lead = (await db.execute(select(Lead).where(Lead.id == ids["lead_id"]))).scalar_one()
        assert lead.goal == "Weight Loss"
        assert lead.location_input == "Kilpauk"


@pytest.mark.asyncio
async def test_tone_barge_in_interrupts_playback_and_sends_clear(tone_sqlite_db) -> None:
    factory, ids = tone_sqlite_db
    secret = "tone-barge-secret"
    cfg = Settings(_env_file=None, TONE_VOICE_ENABLED=True, TONE_WS_AUTH_SECRET=secret)

    speech_chunk = encode_pcm16_to_mulaw(
        _sine_pcm16(duration_ms=20, sample_rate=8000, amplitude=5500)
    )
    silence_chunk = encode_pcm16_to_mulaw(_silence_pcm16(duration_ms=20, sample_rate=8000))

    with _patch_tone_runtime(cfg):
        _, call_token = await _create_tone_session_and_token(
            factory,
            org_id=ids["org_id"],
            actor_user_id=ids["emp_id"],
            branch_id=ids["branch_id"],
            lead_id=ids["lead_id"],
        )
        ws = _SimulatedWebSocket(
            auth_header=f"Bearer {secret}",
            incoming_messages=[
                json.dumps({"event": "connected", "protocol": "Call", "version": "1.0.0"}),
                _make_start_json(
                    stream_sid="MZ_BARGE_1",
                    custom_parameters={"call_token": call_token},
                ),
            ],
        )
        mock_stt = MockSTTProvider(canned_transcripts=["Wait, I prefer Anna Nagar."])
        mock_chat = MockAIProvider()
        mock_tts = MockTTSProvider()

        bridge_cfg = ToneCallBridgeConfig(
            min_speech_ms=100,
            silence_end_ms=140,
            barge_in_min_ms=40,
            frame_pacing_seconds=0.05,  # Keep greeting streaming active long enough to interrupt
            mark_wait_timeout_seconds=1.0,
        )

        task = asyncio.create_task(
            handle_tone_media_websocket(
                ws,  # type: ignore[arg-type]
                session_factory=factory,
                chat_provider=mock_chat,
                stt_provider=mock_stt,
                tts_provider=mock_tts,
                bridge_config=bridge_cfg,
            )
        )

        # Wait until at least 2 outbound greeting media chunks were sent (still actively playing)
        for _ in range(50):
            if len([f for f in ws.sent_frames if f.get("event") == "media"]) >= 2:
                break
            await asyncio.sleep(0.02)

        # Caller interrupts mid-greeting with speech + trailing silence
        seq = 2
        for _ in range(7):
            await ws.push_text(_make_media_json("MZ_BARGE_1", speech_chunk, seq))
            seq += 1
        for _ in range(8):
            await ws.push_text(_make_media_json("MZ_BARGE_1", silence_chunk, seq))
            seq += 1

        # Expect immediate clear frame AND then reply turn completion
        for _ in range(100):
            if any(f.get("event") == "clear" for f in ws.sent_frames) and len(
                [f for f in ws.sent_frames if f.get("event") == "mark"]
            ) >= 1:
                break
            await asyncio.sleep(0.03)

        clear_frames = [f for f in ws.sent_frames if f.get("event") == "clear"]
        assert len(clear_frames) == 1
        assert clear_frames[0]["streamSid"] == "MZ_BARGE_1"

        await ws.push_text(json.dumps({"event": "stop", "streamSid": "MZ_BARGE_1"}))
        state = await asyncio.wait_for(task, timeout=6.0)

    assert state.barge_in_count >= 1
    assert state.turns_completed == 1


@pytest.mark.asyncio
async def test_tone_guardrails_takeover_dnc_and_provider_failures(tone_sqlite_db) -> None:
    factory, ids = tone_sqlite_db
    secret = "tone-guard-secret"
    cfg = Settings(_env_file=None, TONE_VOICE_ENABLED=True, TONE_WS_AUTH_SECRET=secret)
    bridge_cfg = ToneCallBridgeConfig(
        min_speech_ms=80,
        silence_end_ms=100,
        frame_pacing_seconds=0.0,
        mark_wait_timeout_seconds=0.0,
    )
    speech_chunk = encode_pcm16_to_mulaw(
        _sine_pcm16(duration_ms=20, sample_rate=8000, amplitude=5000)
    )
    silence_chunk = encode_pcm16_to_mulaw(_silence_pcm16(duration_ms=20, sample_rate=8000))

    # Create a baseline active tone_voice session on ids["lead_id"] to test signed spoofing defenses
    with _patch_tone_runtime(cfg):
        base_session_id, _ = await _create_tone_session_and_token(
            factory,
            org_id=ids["org_id"],
            actor_user_id=ids["emp_id"],
            branch_id=ids["branch_id"],
            lead_id=ids["lead_id"],
        )

        # 1. Cross-branch signed token still rejected by get_lead_in_scope (1008)
        cross_token = create_tone_call_auth_token(
            organization_id=ids["org_id"],
            actor_user_id=ids["emp_id"],
            branch_id=ids["other_branch_id"],
            lead_id=ids["other_branch_lead_id"],
            session_id=base_session_id,
            channel="tone_voice",
        )
        ws_cross = _SimulatedWebSocket(
            auth_header=f"Bearer {secret}",
            incoming_messages=[
                _make_start_json(
                    stream_sid="MZ_CROSS",
                    custom_parameters={"call_token": cross_token},
                )
            ],
        )
        state_cross = await handle_tone_media_websocket(
            ws_cross,  # type: ignore[arg-type]
            session_factory=factory,
            chat_provider=MockAIProvider(),
            stt_provider=MockSTTProvider(),
            tts_provider=MockTTSProvider(),
            bridge_config=bridge_cfg,
        )
        assert ws_cross.closed_code == 1008
        assert state_cross.ai_session_id is None

        # 2. User without ai:sessions_run permission rejected cleanly (1008)
        noperms_token = create_tone_call_auth_token(
            organization_id=ids["org_id"],
            actor_user_id=ids["no_ai_id"],
            branch_id=ids["branch_id"],
            lead_id=ids["lead_id"],
            session_id=base_session_id,
            channel="tone_voice",
        )
        ws_noperms = _SimulatedWebSocket(
            auth_header=f"Bearer {secret}",
            incoming_messages=[
                _make_start_json(
                    stream_sid="MZ_NOPERM",
                    custom_parameters={"call_token": noperms_token},
                )
            ],
        )
        await handle_tone_media_websocket(
            ws_noperms,  # type: ignore[arg-type]
            session_factory=factory,
            chat_provider=MockAIProvider(),
            stt_provider=MockSTTProvider(),
            tts_provider=MockTTSProvider(),
            bridge_config=bridge_cfg,
        )
        assert ws_noperms.closed_code == 1008

        # 3. Transient STT/TTS failures roll back safely; spoken takeover triggers transfer
        flow_token = create_tone_call_auth_token(
            organization_id=ids["org_id"],
            actor_user_id=ids["emp_id"],
            branch_id=ids["branch_id"],
            lead_id=ids["lead_id"],
            session_id=base_session_id,
            channel="tone_voice",
        )
        mock_stt = MockSTTProvider(
            canned_transcripts=[
                "I want weight loss",  # Turn 1 (TTS fails -> rollback)
                "Please connect me to a human specialist",  # Turn 2 -> awaiting_human + transfer
            ]
        )
        mock_tts = MockTTSProvider()

        ws_flow = _SimulatedWebSocket(
            auth_header=f"Bearer {secret}",
            incoming_messages=[
                _make_start_json(
                    stream_sid="MZ_FLOW",
                    custom_parameters={"call_token": flow_token},
                )
            ],
        )

        task = asyncio.create_task(
            handle_tone_media_websocket(
                ws_flow,  # type: ignore[arg-type]
                session_factory=factory,
                chat_provider=MockAIProvider(),
                stt_provider=mock_stt,
                tts_provider=mock_tts,
                bridge_config=bridge_cfg,
            )
        )
        for _ in range(40):
            if any(f.get("event") == "mark" for f in ws_flow.sent_frames):
                break
            await asyncio.sleep(0.02)

        # Transient STT rate limit -> does not crash connection
        mock_stt.configure_failure("rate_limit")
        seq = 2
        for _ in range(5):
            await ws_flow.push_text(_make_media_json("MZ_FLOW", speech_chunk, seq))
            seq += 1
        for _ in range(6):
            await ws_flow.push_text(_make_media_json("MZ_FLOW", silence_chunk, seq))
            seq += 1
        await asyncio.sleep(0.15)
        mock_stt.configure_failure(None)

        # TTS server error on turn -> _process_ai_turn rolls back DB safely
        mock_tts.configure_failure("server_error")
        for _ in range(5):
            await ws_flow.push_text(_make_media_json("MZ_FLOW", speech_chunk, seq))
            seq += 1
        for _ in range(6):
            await ws_flow.push_text(_make_media_json("MZ_FLOW", silence_chunk, seq))
            seq += 1
        await asyncio.sleep(0.15)
        mock_tts.configure_failure(None)

        # Spoken takeover turn -> streams handoff audio + emits transfer event + closes
        for _ in range(5):
            await ws_flow.push_text(_make_media_json("MZ_FLOW", speech_chunk, seq))
            seq += 1
        for _ in range(6):
            await ws_flow.push_text(_make_media_json("MZ_FLOW", silence_chunk, seq))
            seq += 1

        state_flow = await asyncio.wait_for(task, timeout=6.0)

    transfer_frames = [f for f in ws_flow.sent_frames if f.get("event") == "transfer"]
    assert len(transfer_frames) == 1
    assert transfer_frames[0]["transfer"]["action"] == "handover"
    assert state_flow.turns_completed == 1

    async with factory() as db:
        sess = (
            await db.execute(
                select(AICallSession).where(AICallSession.id == state_flow.ai_session_id)
            )
        ).scalar_one()
        assert sess.status == "awaiting_human"
        assert sess.turn_count == 1
        fus = (
            await db.execute(select(FollowUp).where(FollowUp.lead_id == ids["lead_id"]))
        ).scalars().all()
        assert len(fus) >= 1
        msgs = (
            await db.execute(select(AIMessage).where(AIMessage.session_id == sess.id))
        ).scalars().all()
        assert len(msgs) == 3

    # 4. Spoken DNC on fresh lead blocks subsequent sessions
    async with factory() as db:
        klp_branch = (
            await db.execute(
                select(Branch).where(
                    Branch.organization_id == ids["org_id"], Branch.code == "KLP"
                )
            )
        ).scalar_one()
        dnc_lead = (
            await db.execute(
                select(Lead)
                .where(
                    Lead.organization_id == ids["org_id"],
                    Lead.branch_id == klp_branch.id,
                    Lead.id != ids["lead_id"],
                )
                .limit(1)
            )
        ).scalar_one()
        dnc_lead.consent_given = True
        dnc_lead.status = "Assigned"
        dnc_lead.assigned_to_user_id = ids["emp_id"]
        await db.commit()
        dnc_lead_id = dnc_lead.id
        dnc_customer_id = dnc_lead.customer_id

    with _patch_tone_runtime(cfg):
        dnc_session_id, dnc_token = await _create_tone_session_and_token(
            factory,
            org_id=ids["org_id"],
            actor_user_id=ids["emp_id"],
            branch_id=ids["branch_id"],
            lead_id=dnc_lead_id,
        )
        ws_dnc = _SimulatedWebSocket(
            auth_header=f"Bearer {secret}",
            incoming_messages=[
                _make_start_json(
                    stream_sid="MZ_DNC",
                    custom_parameters={"call_token": dnc_token},
                )
            ],
        )
        task_dnc = asyncio.create_task(
            handle_tone_media_websocket(
                ws_dnc,  # type: ignore[arg-type]
                session_factory=factory,
                chat_provider=MockAIProvider(),
                stt_provider=MockSTTProvider(canned_transcripts=["Stop calling me now."]),
                tts_provider=MockTTSProvider(),
                bridge_config=bridge_cfg,
            )
        )
        for _ in range(40):
            if any(f.get("event") == "mark" for f in ws_dnc.sent_frames):
                break
            await asyncio.sleep(0.02)
        seq = 2
        for _ in range(5):
            await ws_dnc.push_text(_make_media_json("MZ_DNC", speech_chunk, seq))
            seq += 1
        for _ in range(6):
            await ws_dnc.push_text(_make_media_json("MZ_DNC", silence_chunk, seq))
            seq += 1
        state_dnc = await asyncio.wait_for(task_dnc, timeout=6.0)

        assert state_dnc.turns_completed == 1
        async with factory() as db:
            cust = (
                await db.execute(select(Customer).where(Customer.id == dnc_customer_id))
            ).scalar_one()
            assert cust.do_not_call is True
            sess_dnc = (
                await db.execute(
                    select(AICallSession).where(AICallSession.id == state_dnc.ai_session_id)
                )
            ).scalar_one()
            assert sess_dnc.status == "blocked_dnc"

        # Re-connecting to same DNC session / lead fails at start with 1008
        dnc_retry_token = create_tone_call_auth_token(
            organization_id=ids["org_id"],
            actor_user_id=ids["emp_id"],
            branch_id=ids["branch_id"],
            lead_id=dnc_lead_id,
            session_id=dnc_session_id,
            channel="tone_voice",
        )
        ws_dnc_retry = _SimulatedWebSocket(
            auth_header=f"Bearer {secret}",
            incoming_messages=[
                _make_start_json(
                    stream_sid="MZ_DNC_2",
                    custom_parameters={"call_token": dnc_retry_token},
                )
            ],
        )
        await handle_tone_media_websocket(
            ws_dnc_retry,  # type: ignore[arg-type]
            session_factory=factory,
            chat_provider=MockAIProvider(),
            stt_provider=MockSTTProvider(),
            tts_provider=MockTTSProvider(),
            bridge_config=bridge_cfg,
        )
        assert ws_dnc_retry.closed_code == 1008


@pytest.mark.asyncio
async def test_tone_disconnect_mid_playback_cancels_cleanly(tone_sqlite_db) -> None:
    factory, ids = tone_sqlite_db
    secret = "tone-disc-secret"
    cfg = Settings(_env_file=None, TONE_VOICE_ENABLED=True, TONE_WS_AUTH_SECRET=secret)

    with _patch_tone_runtime(cfg):
        _, call_token = await _create_tone_session_and_token(
            factory,
            org_id=ids["org_id"],
            actor_user_id=ids["emp_id"],
            branch_id=ids["branch_id"],
            lead_id=ids["lead_id"],
        )
        ws = _SimulatedWebSocket(
            auth_header=f"Bearer {secret}",
            incoming_messages=[
                _make_start_json(
                    stream_sid="MZ_DISC",
                    custom_parameters={"call_token": call_token},
                )
            ],
        )
        bridge_cfg = ToneCallBridgeConfig(frame_pacing_seconds=0.05)

        task = asyncio.create_task(
            handle_tone_media_websocket(
                ws,  # type: ignore[arg-type]
                session_factory=factory,
                chat_provider=MockAIProvider(),
                stt_provider=MockSTTProvider(),
                tts_provider=MockTTSProvider(),
                bridge_config=bridge_cfg,
            )
        )
        for _ in range(40):
            if any(f.get("event") == "media" for f in ws.sent_frames):
                break
            await asyncio.sleep(0.02)
        ws.push_disconnect(code=1001)
        state = await asyncio.wait_for(task, timeout=5.0)

    assert state.phase == "stopped"
    assert state.close_reason == "client_disconnect:1001"


# --- Phase 3: Security, Configuration Independence, REST Client & Outbound API Tests ---


@pytest.mark.asyncio
async def test_tone_signed_call_token_security_and_replay_protection(tone_sqlite_db) -> None:
    factory, ids = tone_sqlite_db
    secret = "tone-sec-ws-secret"
    cfg = Settings(_env_file=None, TONE_VOICE_ENABLED=True, TONE_WS_AUTH_SECRET=secret)
    bridge_cfg = ToneCallBridgeConfig(frame_pacing_seconds=0.0, mark_wait_timeout_seconds=0.0)

    async with factory() as db:
        cfg_row = (
            await db.execute(
                select(AIAgentConfig).where(AIAgentConfig.organization_id == ids["org_id"])
            )
        ).scalar_one()
        cfg_row.cooldown_minutes = 0
        await db.commit()

    with _patch_tone_runtime(cfg):
        session_id, valid_token = await _create_tone_session_and_token(
            factory,
            org_id=ids["org_id"],
            actor_user_id=ids["emp_id"],
            branch_id=ids["branch_id"],
            lead_id=ids["lead_id"],
            tone_call_id="tone_call_expected_1",
        )
        claims = verify_tone_call_auth_token(valid_token)
        assert claims.session_id == session_id
        assert claims.lead_id == ids["lead_id"]

        # 1. Unsigned raw customParameters (even with valid org/actor/lead/session IDs) MUST fail
        ws_unsigned = _SimulatedWebSocket(
            auth_header=f"Bearer {secret}",
            incoming_messages=[
                _make_start_json(
                    stream_sid="MZ_UNSIGNED",
                    custom_parameters={
                        "organization_id": ids["org_id"],
                        "actor_user_id": ids["emp_id"],
                        "lead_id": ids["lead_id"],
                        "session_id": session_id,
                    },
                )
            ],
        )
        state_unsigned = await handle_tone_media_websocket(
            ws_unsigned,  # type: ignore[arg-type]
            session_factory=factory,
            bridge_config=bridge_cfg,
        )
        assert ws_unsigned.closed_code == 1008
        assert state_unsigned.ai_session_id is None

        # 2. Tampered signature rejected
        parts = valid_token.split(".")
        tampered = f"{parts[0]}.{parts[1]}.tampered_sig"
        ws_tampered = _SimulatedWebSocket(
            auth_header=f"Bearer {secret}",
            incoming_messages=[
                _make_start_json(
                    stream_sid="MZ_TAMP",
                    custom_parameters={"call_token": tampered},
                )
            ],
        )
        await handle_tone_media_websocket(
            ws_tampered,  # type: ignore[arg-type]
            session_factory=factory,
            bridge_config=bridge_cfg,
        )
        assert ws_tampered.closed_code == 1008

        # 3. Expired token rejected
        expired_token = create_tone_call_auth_token(
            organization_id=ids["org_id"],
            actor_user_id=ids["emp_id"],
            branch_id=ids["branch_id"],
            lead_id=ids["lead_id"],
            session_id=session_id,
            channel="tone_voice",
            ttl_seconds=-10,
        )
        # Note: create_tone_call_auth_token clamps ttl<=0; mint raw expired JWT directly
        assert verify_tone_call_auth_token(expired_token).session_id == session_id
        import jwt as pyjwt

        raw_expired = pyjwt.encode(
            {
                "type": "tone_call_auth",
                "iss": "myconnect-api",
                "aud": "myconnect-tone-ws",
                "org": ids["org_id"],
                "uid": ids["emp_id"],
                "br": ids["branch_id"],
                "lead": ids["lead_id"],
                "sess": session_id,
                "ch": "tone_voice",
                "jti": "expired-jti-1",
                "iat": 1000,
                "exp": 1005,
            },
            cfg.JWT_SECRET_KEY,
            algorithm=cfg.JWT_ALGORITHM,
        )
        ws_expired = _SimulatedWebSocket(
            auth_header=f"Bearer {secret}",
            incoming_messages=[
                _make_start_json(
                    stream_sid="MZ_EXP",
                    custom_parameters={"call_token": raw_expired},
                )
            ],
        )
        await handle_tone_media_websocket(
            ws_expired,  # type: ignore[arg-type]
            session_factory=factory,
            bridge_config=bridge_cfg,
        )
        assert ws_expired.closed_code == 1008

        # 4. CallId mismatch between ?callId= and bound session.tone_call_id rejected
        token_for_callid = create_tone_call_auth_token(
            organization_id=ids["org_id"],
            actor_user_id=ids["emp_id"],
            branch_id=ids["branch_id"],
            lead_id=ids["lead_id"],
            session_id=session_id,
            channel="tone_voice",
        )
        ws_bad_callid = _SimulatedWebSocket(
            auth_header=f"Bearer {secret}",
            incoming_messages=[
                _make_start_json(
                    stream_sid="MZ_CID_MISMATCH",
                    custom_parameters={"call_token": token_for_callid},
                )
            ],
        )
        await handle_tone_media_websocket(
            ws_bad_callid,  # type: ignore[arg-type]
            query_call_id="tone_call_WRONG",
            session_factory=factory,
            bridge_config=bridge_cfg,
        )
        assert ws_bad_callid.closed_code == 1008

        # 4b. Bound session rejects start frame with missing callId/callSid
        token_missing_cid = create_tone_call_auth_token(
            organization_id=ids["org_id"],
            actor_user_id=ids["emp_id"],
            branch_id=ids["branch_id"],
            lead_id=ids["lead_id"],
            session_id=session_id,
            channel="tone_voice",
        )
        start_empty_cid = _make_start_json(
            stream_sid="MZ_NO_CID",
            custom_parameters={"call_token": token_missing_cid},
        ).replace('"CA_MZ_NO_CID"', '""')
        ws_missing_cid = _SimulatedWebSocket(
            auth_header=f"Bearer {secret}",
            incoming_messages=[start_empty_cid],
        )
        await handle_tone_media_websocket(
            ws_missing_cid,  # type: ignore[arg-type]
            session_factory=factory,
            bridge_config=bridge_cfg,
        )
        assert ws_missing_cid.closed_code == 1008

        # 5. Replaying token_for_callid is blocked even with valid session
        ws_replay = _SimulatedWebSocket(
            auth_header=f"Bearer {secret}",
            incoming_messages=[
                _make_start_json(
                    stream_sid="MZ_REPLAY",
                    custom_parameters={"call_token": token_for_callid},
                )
            ],
        )
        await handle_tone_media_websocket(
            ws_replay,  # type: ignore[arg-type]
            query_call_id="tone_call_expected_1",
            session_factory=factory,
            bridge_config=bridge_cfg,
        )
        assert ws_replay.closed_code == 1008

        # 6. Cross-tenant token (forged org claim) rejected before loading session
        cross_org_token = create_tone_call_auth_token(
            organization_id="other-org-999",
            actor_user_id=ids["emp_id"],
            branch_id=ids["branch_id"],
            lead_id=ids["lead_id"],
            session_id=session_id,
            channel="tone_voice",
        )
        ws_cross_org = _SimulatedWebSocket(
            auth_header=f"Bearer {secret}",
            incoming_messages=[
                _make_start_json(
                    stream_sid="MZ_ORG",
                    custom_parameters={"call_token": cross_org_token},
                )
            ],
        )
        await handle_tone_media_websocket(
            ws_cross_org,  # type: ignore[arg-type]
            session_factory=factory,
            bridge_config=bridge_cfg,
        )
        assert ws_cross_org.closed_code == 1008

        # 7. Lead substitution inside signed token rejected against session.lead_id
        subst_token = create_tone_call_auth_token(
            organization_id=ids["org_id"],
            actor_user_id=ids["emp_id"],
            branch_id=ids["other_branch_id"],
            lead_id=ids["other_branch_lead_id"],
            session_id=session_id,
            channel="tone_voice",
        )
        ws_subst = _SimulatedWebSocket(
            auth_header=f"Bearer {secret}",
            incoming_messages=[
                _make_start_json(
                    stream_sid="MZ_SUB",
                    custom_parameters={"call_token": subst_token},
                )
            ],
        )
        await handle_tone_media_websocket(
            ws_subst,  # type: ignore[arg-type]
            session_factory=factory,
            bridge_config=bridge_cfg,
        )
        assert ws_subst.closed_code == 1008


def test_tone_encoding_aliases_and_ws_query_call_id() -> None:
    assert normalize_tone_encoding("mulaw") == "audio/x-mulaw"
    assert normalize_tone_encoding("audio/mulaw") == "audio/x-mulaw"
    fmt = validate_tone_media_format(
        ToneMediaFormat(encoding="mulaw", sampleRate=8000, channels=1)
    )
    assert fmt.encoding == "mulaw"
    assert chunk_size_bytes_for_ms(encoding="mulaw", sample_rate=8000, frame_ms=20) == 160


@pytest.mark.asyncio
async def test_tone_api_client_contract_errors_and_secret_redaction() -> None:
    captured_requests: list[tuple[str, dict, dict]] = []
    secret_key = "tone_test_supersecret_do_not_leak"

    async def _handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        captured_requests.append((str(request.url), dict(request.headers), body))
        if body["toE164"] == "+919840011111":
            return httpx.Response(201, json={"data": {"id": "call_ok_1", "status": "queued"}})
        if body["toE164"] == "+919840022222":
            return httpx.Response(
                401, json={"error": {"type": "authentication", "code": "invalid_key"}}
            )
        if body["toE164"] == "+919840033333":
            return httpx.Response(
                422, json={"error": {"type": "compliance", "code": "dnc_blocked"}}
            )
        if body["toE164"] == "+919840044444":
            return httpx.Response(
                429, headers={"Retry-After": "12"}, json={"error": {"type": "rate_limit"}}
            )
        if body["toE164"] == "+919840055555":
            return httpx.Response(
                409, json={"error": {"type": "conflict", "code": "duplicate_idempotency"}}
            )
        if body["toE164"] == "+919840066666":
            raise httpx.ReadTimeout("timed out", request=request)
        raise httpx.ConnectError("dns down", request=request)

    transport = httpx.MockTransport(_handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = ToneAPIClient(
            api_key=secret_key,
            base_url="https://api.usetone.ai",
            timeout_seconds=5.0,
            client=http_client,
        )
        res = await client.create_byo_call(
            number_id="num_123",
            to_e164="+919840011111",
            variables={"call_token": "jwt.abc.xyz", "language": "en-IN"},
            idempotency_key="idem-ok-1",
        )
        assert res.call_id == "call_ok_1"
        assert res.status == "queued"

        req_url, req_headers, req_body = captured_requests[0]
        assert req_url == "https://api.usetone.ai/v1/calls"
        assert req_headers["authorization"] == f"Bearer {secret_key}"
        assert req_headers["idempotency-key"] == "idem-ok-1"
        assert req_body == {
            "numberId": "num_123",
            "toE164": "+919840011111",
            "variables": {"call_token": "jwt.abc.xyz", "language": "en-IN"},
        }
        assert "agentId" not in req_body

        with pytest.raises(ToneAuthenticationError) as e_auth:
            await client.create_byo_call(
                number_id="num_123",
                to_e164="+919840022222",
                variables={},
                idempotency_key="idem-auth-1",
            )
        assert secret_key not in e_auth.value.detail

        with pytest.raises(ToneComplianceError):
            await client.create_byo_call(
                number_id="num_123",
                to_e164="+919840033333",
                variables={},
                idempotency_key="idem-comp-1",
            )

        with pytest.raises(ToneRateLimitError) as e_rate:
            await client.create_byo_call(
                number_id="num_123",
                to_e164="+919840044444",
                variables={},
                idempotency_key="idem-rate-1",
            )
        assert e_rate.value.retry_after_seconds == 12.0

        with pytest.raises(ConflictError):
            await client.create_byo_call(
                number_id="num_123",
                to_e164="+919840055555",
                variables={},
                idempotency_key="idem-conf-1",
            )

        with pytest.raises(ToneTimeoutError) as e_to:
            await client.create_byo_call(
                number_id="num_123",
                to_e164="+919840066666",
                variables={},
                idempotency_key="idem-to-1",
            )
        assert secret_key not in e_to.value.detail

        with pytest.raises(ToneNetworkError):
            await client.create_byo_call(
                number_id="num_123",
                to_e164="+919840077777",
                variables={},
                idempotency_key="idem-net-1",
            )

    with pytest.raises(ToneConfigurationError):
        ToneAPIClient(api_key=secret_key, base_url="http://api.usetone.ai")
    with pytest.raises(ToneConfigurationError):
        ToneAPIClient(api_key=secret_key, base_url="https://127.0.0.1:8080")


@pytest.mark.asyncio
async def test_tone_outbound_call_initiation_idempotency_rollback_and_api_rbac(
    tone_sqlite_db,
) -> None:
    factory, ids = tone_sqlite_db
    tone_api_key = "tone_test_outbound_secret_123"
    ws_secret = "tone-ws-outbound-secret"
    cfg = Settings(
        _env_file=None,
        TONE_VOICE_ENABLED=True,
        TONE_ENVIRONMENT="test",
        TONE_API_KEY=tone_api_key,
        TONE_BASE_URL="https://api.usetone.ai",
        TONE_DEFAULT_NUMBER_ID="num_default_klp",
        TONE_WS_AUTH_SECRET=ws_secret,
    )

    api_calls: list[dict] = []
    should_fail = True

    async def _mock_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        api_calls.append({"headers": dict(request.headers), "body": body})
        if should_fail:
            return httpx.Response(503, json={"error": {"type": "server", "code": "upstream_down"}})
        return httpx.Response(201, json={"data": {"id": "tone_call_abc_123", "status": "queued"}})

    transport = httpx.MockTransport(_mock_handler)

    with (
        _patch_tone_runtime(cfg),
        patch.object(tone_client_mod, "get_settings", return_value=cfg),
    ):
        async with httpx.AsyncClient(transport=transport) as http_client:
            tone_client = get_tone_api_client(http_client=http_client)

            async with factory() as db:
                emp_actor = await build_actor_context(db, user_id=ids["emp_id"], session_id="")

                # 1. Transient Tone API failure rolls back session (no orphan active session)
                with pytest.raises(tone_client_mod.ToneUpstreamError):
                    await initiate_tone_outbound_call(
                        db,
                        emp_actor,
                        ToneOutboundCallRequest(
                            lead_id=ids["lead_id"], idempotency_key="out-retry-key-1"
                        ),
                        tone_client=tone_client,
                        chat_provider=MockAIProvider(),
                    )
                orphan_sessions = (await db.execute(select(AICallSession))).scalars().all()
                assert orphan_sessions == []

                # 2. Retry with the SAME idempotency_key succeeds once upstream recovers
                should_fail = False
                resp1 = await initiate_tone_outbound_call(
                    db,
                    emp_actor,
                    ToneOutboundCallRequest(
                        lead_id=ids["lead_id"], idempotency_key="out-retry-key-1"
                    ),
                    tone_client=tone_client,
                    chat_provider=MockAIProvider(),
                )
                assert resp1.tone_call_id == "tone_call_abc_123"
                assert resp1.tone_status == "queued"
                assert resp1.number_id == "num_default_klp"
                assert resp1.idempotent_replay is False
                assert resp1.session.tone_call_id == "tone_call_abc_123"

                # Verify compact (<=500 char) call_token without exposing secrets in body
                sent_vars = api_calls[-1]["body"]["variables"]
                assert set(sent_vars.keys()) == {"call_token", "language"}
                assert len(sent_vars["call_token"]) <= 500
                assert tone_api_key not in json.dumps(api_calls[-1]["body"])
                assert ws_secret not in json.dumps(api_calls[-1]["body"])
                claims = verify_tone_call_auth_token(sent_vars["call_token"])
                assert claims.session_id == resp1.session.id
                assert claims.lead_id == ids["lead_id"]

                # 3. Repeating same idempotency_key replays stored result without new Tone API call
                calls_before_replay = len(api_calls)
                resp2 = await initiate_tone_outbound_call(
                    db,
                    emp_actor,
                    ToneOutboundCallRequest(
                        lead_id=ids["lead_id"], idempotency_key="out-retry-key-1"
                    ),
                    tone_client=tone_client,
                    chat_provider=MockAIProvider(),
                )
                assert resp2.idempotent_replay is True
                assert resp2.tone_call_id == "tone_call_abc_123"
                assert len(api_calls) == calls_before_replay

                # 4. Reusing idempotency_key with different parameters raises ConflictError
                with pytest.raises(ConflictError):
                    await initiate_tone_outbound_call(
                        db,
                        emp_actor,
                        ToneOutboundCallRequest(
                            lead_id=ids["lead_id"],
                            number_id="num_different_999",
                            idempotency_key="out-retry-key-1",
                        ),
                        tone_client=tone_client,
                        chat_provider=MockAIProvider(),
                    )

                # Verify LeadActivity & AuditLog recorded tone_call_id cleanly without tokens
                activities = (
                    await db.execute(
                        select(LeadActivity).where(
                            LeadActivity.activity_type == "ai_tone_call_queued"
                        )
                    )
                ).scalars().all()
                assert len(activities) == 1
                assert activities[0].metadata_json["tone_call_id"] == "tone_call_abc_123"
                audits = (
                    await db.execute(
                        select(AuditLog).where(AuditLog.action == "ai.tone_call_queued")
                    )
                ).scalars().all()
                assert len(audits) == 1
                assert audits[0].metadata_json["tone_call_id"] == "tone_call_abc_123"

                # 5. Verify Tone WS accepts ?callId=tone_call_abc_123 with that signed token
                ws_ok = _SimulatedWebSocket(
                    auth_header=f"Bearer {ws_secret}",
                    incoming_messages=[
                        _make_start_json(
                            stream_sid="MZ_OUTBOUND_1",
                            custom_parameters={"call_token": sent_vars["call_token"]},
                        )
                    ],
                )
                # Override callSid to match Tone's queued callId
                ws_ok._in_queue._queue[0] = ws_ok._in_queue._queue[0].replace(
                    '"CA_MZ_OUTBOUND_1"', '"tone_call_abc_123"'
                )
                task_ok = asyncio.create_task(
                    handle_tone_media_websocket(
                        ws_ok,  # type: ignore[arg-type]
                        query_call_id="tone_call_abc_123",
                        session_factory=factory,
                        chat_provider=MockAIProvider(),
                        stt_provider=MockSTTProvider(),
                        tts_provider=MockTTSProvider(),
                        bridge_config=ToneCallBridgeConfig(frame_pacing_seconds=0.0),
                    )
                )
                for _ in range(40):
                    if any(f.get("event") == "mark" for f in ws_ok.sent_frames):
                        break
                    await asyncio.sleep(0.02)
                await ws_ok.push_text(json.dumps({"event": "stop", "streamSid": "MZ_OUTBOUND_1"}))
                state_ok = await asyncio.wait_for(task_ok, timeout=5.0)
                assert state_ok.ai_session_id == resp1.session.id

        # 6. Verify HTTP API endpoint RBAC + cross-branch rejection + disabled flag handling
        async def _override_get_db():
            async with factory() as session:
                yield session

        current_actor: list[ActorContext] = []
        app.dependency_overrides[get_db] = _override_get_db
        from app.api.deps import get_current_actor

        app.dependency_overrides[get_current_actor] = lambda: current_actor[0]
        try:
            with TestClient(app) as client:
                async with factory() as db:
                    emp_actor = await build_actor_context(db, user_id=ids["emp_id"], session_id="")
                    no_ai_actor = await build_actor_context(
                        db, user_id=ids["no_ai_id"], session_id=""
                    )

                current_actor[:] = [no_ai_actor]
                r_unauth = client.post(
                    "/api/v1/ai/voice/tone/calls", json={"lead_id": ids["lead_id"]}
                )
                assert r_unauth.status_code == 403

                current_actor[:] = [emp_actor]
                r_cross = client.post(
                    "/api/v1/ai/voice/tone/calls",
                    json={"lead_id": ids["other_branch_lead_id"]},
                )
                assert r_cross.status_code == 404

                cfg_disabled = Settings(_env_file=None, TONE_VOICE_ENABLED=False)
                with patch.object(tone_ws_service, "get_settings", return_value=cfg_disabled):
                    r_off = client.post(
                        "/api/v1/ai/voice/tone/calls", json={"lead_id": ids["lead_id"]}
                    )
                    assert r_off.status_code == 422
        finally:
            app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_tone_sandbox_magic_number_allowed_in_test_only(tone_sqlite_db) -> None:
    factory, ids = tone_sqlite_db
    tone_calls: list[dict] = []

    async def _handler(request: httpx.Request) -> httpx.Response:
        tone_calls.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(201, json={"data": {"id": "tone_magic_1", "status": "queued"}})

    cfg_test = Settings(
        _env_file=None,
        APP_ENV="test",
        TONE_VOICE_ENABLED=True,
        TONE_ENVIRONMENT="test",
        TONE_API_KEY="tone_test_magic_123",
        TONE_DEFAULT_NUMBER_ID="num_magic_1",
        TONE_WS_AUTH_SECRET="ws-magic-secret",
    )
    cfg_live = Settings(
        _env_file=None,
        APP_ENV="test",
        TONE_VOICE_ENABLED=True,
        TONE_ENVIRONMENT="live",
        TONE_API_KEY="tone_live_magic_123",
        TONE_DEFAULT_NUMBER_ID="num_magic_1",
        TONE_WS_AUTH_SECRET="ws-magic-secret",
    )

    async with httpx.AsyncClient(transport=httpx.MockTransport(_handler)) as http_client:
        client = ToneAPIClient(
            api_key="tone_test_magic_123",
            base_url="https://api.usetone.ai",
            client=http_client,
        )
        async with factory() as db:
            cust = (
                await db.execute(select(Customer).where(Customer.id == ids["customer_id"]))
            ).scalar_one()
            cust.phone_e164 = "+915555000001"
            await db.commit()
            actor = await build_actor_context(db, user_id=ids["emp_id"], session_id="")

            with _patch_tone_runtime(cfg_live):
                from app.core.errors import ValidationDomainError

                with pytest.raises(ValidationDomainError, match="not valid"):
                    await initiate_tone_outbound_call(
                        db,
                        actor,
                        ToneOutboundCallRequest(lead_id=ids["lead_id"]),
                        tone_client=client,
                        chat_provider=MockAIProvider(),
                    )

            with _patch_tone_runtime(cfg_test):
                res = await initiate_tone_outbound_call(
                    db,
                    actor,
                    ToneOutboundCallRequest(lead_id=ids["lead_id"]),
                    tone_client=client,
                    chat_provider=MockAIProvider(),
                )
                assert res.tone_call_id == "tone_magic_1"
                assert tone_calls[0]["toE164"] == "+915555000001"


@pytest.mark.asyncio
async def test_tone_opening_tts_failure_closes_session_and_stop_finalizes_completed(
    tone_sqlite_db,
) -> None:
    factory, ids = tone_sqlite_db
    secret = "tone-cleanup-secret"
    cfg = Settings(_env_file=None, TONE_VOICE_ENABLED=True, TONE_WS_AUTH_SECRET=secret)
    bridge_cfg = ToneCallBridgeConfig(frame_pacing_seconds=0.0, mark_wait_timeout_seconds=0.0)

    async with factory() as db:
        cfg_row = (
            await db.execute(
                select(AIAgentConfig).where(AIAgentConfig.organization_id == ids["org_id"])
            )
        ).scalar_one()
        cfg_row.cooldown_minutes = 0
        await db.commit()

    with _patch_tone_runtime(cfg):
        failed_sess_id, fail_tok = await _create_tone_session_and_token(
            factory,
            org_id=ids["org_id"],
            actor_user_id=ids["emp_id"],
            branch_id=ids["branch_id"],
            lead_id=ids["lead_id"],
        )
        failing_tts = MockTTSProvider(failure_mode="server_error")
        ws_fail = _SimulatedWebSocket(
            auth_header=f"Bearer {secret}",
            incoming_messages=[
                _make_start_json(
                    stream_sid="MZ_TTS_FAIL",
                    encoding="linear16",
                    sample_rate=8000,
                    custom_parameters={"call_token": fail_tok},
                )
            ],
        )
        state_fail = await handle_tone_media_websocket(
            ws_fail,  # type: ignore[arg-type]
            session_factory=factory,
            chat_provider=MockAIProvider(),
            stt_provider=MockSTTProvider(),
            tts_provider=failing_tts,
            bridge_config=bridge_cfg,
        )
        assert ws_fail.closed_code == 1008
        assert state_fail.ai_session_id is None

        async with factory() as db:
            row_fail = (
                await db.execute(select(AICallSession).where(AICallSession.id == failed_sess_id))
            ).scalar_one()
            assert row_fail.status == "failed"
            assert row_fail.ended_at is not None

        # Next session can be started and cleanly finalized to 'completed' on stop event
        ok_sess_id, ok_tok = await _create_tone_session_and_token(
            factory,
            org_id=ids["org_id"],
            actor_user_id=ids["emp_id"],
            branch_id=ids["branch_id"],
            lead_id=ids["lead_id"],
        )
        ws_ok = _SimulatedWebSocket(
            auth_header=f"Bearer {secret}",
            incoming_messages=[
                json.dumps({"event": "connected", "protocol": "Call", "version": "1.0.0"}),
                _make_start_json(
                    stream_sid="MZ_OK_LINEAR16",
                    encoding="linear16",
                    sample_rate=8000,
                    custom_parameters={"call_token": ok_tok},
                ),
            ],
        )
        task_ok = asyncio.create_task(
            handle_tone_media_websocket(
                ws_ok,  # type: ignore[arg-type]
                session_factory=factory,
                chat_provider=MockAIProvider(),
                stt_provider=MockSTTProvider(),
                tts_provider=MockTTSProvider(),
                bridge_config=bridge_cfg,
            )
        )
        for _ in range(40):
            if any(f.get("event") == "mark" for f in ws_ok.sent_frames):
                break
            await asyncio.sleep(0.02)
        await ws_ok.push_text(json.dumps({"event": "stop", "streamSid": "MZ_OK_LINEAR16"}))
        await asyncio.wait_for(task_ok, timeout=5.0)

        async with factory() as db:
            row_ok = (
                await db.execute(select(AICallSession).where(AICallSession.id == ok_sess_id))
            ).scalar_one()
            assert row_ok.status == "completed"
            assert row_ok.ended_at is not None

        # close_abandoned_ai_session closes an orphaned active session with audit trail
        orphan_id, _ = await _create_tone_session_and_token(
            factory,
            org_id=ids["org_id"],
            actor_user_id=ids["emp_id"],
            branch_id=ids["branch_id"],
            lead_id=ids["lead_id"],
        )
        async with factory() as db:
            emp_actor = await build_actor_context(db, user_id=ids["emp_id"], session_id="")
            closed_detail = await ai_conversation_service.close_abandoned_ai_session(
                db, emp_actor, orphan_id, reason="Abandoned upstream TTS failure"
            )
            assert closed_detail.status == "failed"
            assert closed_detail.ended_at is not None
