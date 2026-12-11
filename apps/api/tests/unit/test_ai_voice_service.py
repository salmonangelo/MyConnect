import base64
import struct
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import app.models  # noqa: F401
from app.api.deps import ActorContext
from app.core.database import get_db
from app.core.errors import ValidationDomainError
from app.core.permissions import (
    ROLE_BRANCH_ADMIN,
    ROLE_EMPLOYEE,
    ROLE_PERMISSION_MAP,
    ROLE_SUPER_ADMIN,
)
from app.db.seed import SEED_PASSWORD, seed_demo_data
from app.integrations.ai import (
    AIRateLimitError,
    AIUpstreamServerError,
    MockAIProvider,
    MockSTTProvider,
    MockTTSProvider,
)
from app.integrations.ai.mock_speech import generate_mock_wav_bytes
from app.main import app
from app.models.ai import AIAgentConfig, AIMessage
from app.models.auth import Permission, Role, RolePermission, User
from app.models.base import Base
from app.models.crm import Customer, Lead, LeadActivity
from app.models.organization import Branch, Organization, TeamMember
from app.schemas.ai_conversation import AIBrowserVoiceSessionCreateRequest
from app.services import ai_guardrails, ai_voice_service
from app.services.ai_guardrails import AIGuardrailError, clear_ai_kill_switch_cache


@pytest.fixture
async def voice_sqlite_db(tmp_path: Path):
    db_file = tmp_path / "ai_voice_test.db"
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
        cfg.browser_voice_enabled = True
        cfg.respect_business_hours = False

        branch = (
            await session.execute(
                select(Branch).where(Branch.organization_id == org.id, Branch.code == "KLP")
            )
        ).scalar_one()
        lead = (
            await session.execute(
                select(Lead)
                .where(Lead.organization_id == org.id, Lead.branch_id == branch.id)
                .limit(1)
            )
        ).scalar_one()
        aravind = (
            await session.execute(select(User).where(User.email == "aravind.klp@slamfit.example"))
        ).scalar_one()
        aravind_team_id = (
            await session.execute(
                select(TeamMember.team_id).where(TeamMember.user_id == aravind.id).limit(1)
            )
        ).scalar_one()
        lead.consent_given = True
        lead.status = "Assigned"
        lead.assigned_to_user_id = aravind.id
        lead.team_id = aravind_team_id
        lead.goal = None
        lead.location_input = None
        lead_id = lead.id
        customer_id = lead.customer_id

        # Restricted user without AI permissions
        no_ai_role = Role(name="voice_no_ai", description="No AI perms")
        session.add(no_ai_role)
        await session.flush()
        org_read_perm = (
            await session.execute(select(Permission).where(Permission.key == "org:read"))
        ).scalar_one()
        session.add(RolePermission(role_id=no_ai_role.id, permission_id=org_read_perm.id))
        session.add(
            User(
                organization_id=org.id,
                branch_id=branch.id,
                role_id=no_ai_role.id,
                email="noai.voice@slamfit.example",
                full_name="No AI Voice User",
                password_hash="x",
                is_active=True,
            )
        )
        await session.commit()

    clear_ai_kill_switch_cache()

    async def _override_db():
        async with factory() as s:
            yield s

    app.dependency_overrides[get_db] = _override_db
    try:
        yield factory, lead_id, customer_id
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


async def _make_actor(
    db: AsyncSession, *, email: str, role: str
) -> ActorContext:
    user = (await db.execute(select(User).where(User.email == email))).scalar_one()
    team_ids = tuple(
        (
            await db.execute(select(TeamMember.team_id).where(TeamMember.user_id == user.id))
        )
        .scalars()
        .all()
    )
    return ActorContext(
        user_id=user.id,
        organization_id=user.organization_id,
        branch_id=user.branch_id,
        role=role,
        permissions=frozenset(ROLE_PERMISSION_MAP[role]),
        team_ids=team_ids,
        recording_access_authorized=(role == ROLE_SUPER_ADMIN),
        session_id="voice-sess",
        ip_address="127.0.0.1",
    )


@pytest.mark.asyncio
async def test_browser_voice_session_turn_latencies_rollback_and_dnc(voice_sqlite_db) -> None:
    factory, lead_id, customer_id = voice_sqlite_db
    sample_wav = generate_mock_wav_bytes(300)

    fake_redis = MagicMock()
    fake_redis.get = AsyncMock(return_value=None)
    with patch.object(ai_guardrails, "get_async_redis", return_value=fake_redis):
        async with factory() as db:
            emp_actor = await _make_actor(
                db, email="aravind.klp@slamfit.example", role=ROLE_EMPLOYEE
            )
            mock_chat = MockAIProvider()
            mock_stt = MockSTTProvider(
                canned_transcripts=[
                    "I want weight loss training in Kilpauk at 7am.",
                    "Please stop calling me right now.",
                ]
            )
            mock_tts = MockTTSProvider()

            # 1. Start browser_voice session -> greeting synthesized + persisted
            started = await ai_voice_service.start_browser_voice_session(
                db,
                emp_actor,
                AIBrowserVoiceSessionCreateRequest(lead_id=lead_id),
                provider=mock_chat,
                tts_provider=mock_tts,
            )
            assert started.session.channel == "browser_voice"
            assert started.session.status == "active"
            assert started.tts_latency_ms > 0
            assert base64.b64decode(started.audio_base64)[:4] == b"RIFF"

            # 2. STT failure leaves DB untouched and turn_count=0
            mock_stt.configure_failure("rate_limit")
            with pytest.raises(AIRateLimitError):
                await ai_voice_service.process_browser_voice_turn(
                    db,
                    emp_actor,
                    started.session.id,
                    audio_bytes=sample_wav,
                    filename="t1.wav",
                    content_type="audio/wav",
                    idempotency_key="v-turn-1",
                    provider=mock_chat,
                    stt_provider=mock_stt,
                    tts_provider=mock_tts,
                )
            mock_stt.configure_failure(None)

            # 3. TTS failure rolls back entire turn so idempotency_key can be retried cleanly
            mock_tts.configure_failure("server_error")
            with pytest.raises(AIUpstreamServerError):
                await ai_voice_service.process_browser_voice_turn(
                    db,
                    emp_actor,
                    started.session.id,
                    audio_bytes=sample_wav,
                    filename="t1.wav",
                    content_type="audio/wav",
                    idempotency_key="v-turn-1",
                    provider=mock_chat,
                    stt_provider=mock_stt,
                    tts_provider=mock_tts,
                )
            mock_tts.configure_failure(None)

            msgs_after_fail = (
                await db.execute(
                    select(AIMessage).where(AIMessage.session_id == started.session.id)
                )
            ).scalars().all()
            assert len(msgs_after_fail) == 1  # Only initial greeting persisted

            # 4. Retry turn with same idempotency_key -> succeeds, persists STT/LLM/TTS latencies
            mock_stt._turn_idx = 0
            turn1 = await ai_voice_service.process_browser_voice_turn(
                db,
                emp_actor,
                started.session.id,
                audio_bytes=sample_wav,
                filename="t1.wav",
                content_type="audio/wav",
                idempotency_key="v-turn-1",
                provider=mock_chat,
                stt_provider=mock_stt,
                tts_provider=mock_tts,
            )
            assert turn1.transcript == "I want weight loss training in Kilpauk at 7am."
            assert turn1.stt_latency_ms > 0
            assert turn1.llm_latency_ms >= 0
            assert turn1.tts_latency_ms > 0
            assert turn1.user_message.stt_latency_ms == turn1.stt_latency_ms
            assert turn1.assistant_message.tts_latency_ms == turn1.tts_latency_ms
            assert base64.b64decode(turn1.audio_base64)[:4] == b"RIFF"

            lead = (await db.execute(select(Lead).where(Lead.id == lead_id))).scalar_one()
            assert lead.goal == "Weight Loss"
            assert lead.location_input == "Kilpauk"
            assert lead.status == "Assigned"  # Preserved

            activities = (
                await db.execute(
                    select(LeadActivity).where(
                        LeadActivity.lead_id == lead_id,
                        LeadActivity.activity_type == "ai_browser_voice_session_started",
                    )
                )
            ).scalars().all()
            assert len(activities) == 1

            # 5. Spoken DNC opt-out updates customer.do_not_call and blocks future turns
            turn_dnc = await ai_voice_service.process_browser_voice_turn(
                db,
                emp_actor,
                started.session.id,
                audio_bytes=sample_wav,
                filename="t2.wav",
                content_type="audio/wav",
                provider=mock_chat,
                stt_provider=mock_stt,
                tts_provider=mock_tts,
            )
            assert turn_dnc.session.status == "blocked_dnc"
            customer = (
                await db.execute(select(Customer).where(Customer.id == customer_id))
            ).scalar_one()
            assert customer.do_not_call is True

            # Attempting another session for DNC lead fails with ai_customer_dnc
            with pytest.raises(AIGuardrailError) as exc_dnc:
                await ai_voice_service.start_browser_voice_session(
                    db,
                    emp_actor,
                    AIBrowserVoiceSessionCreateRequest(lead_id=lead_id),
                    provider=mock_chat,
                    tts_provider=mock_tts,
                )
            assert exc_dnc.value.code == "ai_customer_dnc"


@pytest.mark.asyncio
async def test_voice_api_endpoints_auth_guardrails_and_multipart_turn(voice_sqlite_db) -> None:
    factory, lead_id, _ = voice_sqlite_db
    sample_wav = generate_mock_wav_bytes(250)

    # Set browser_voice_enabled=False initially to confirm guardrail enforcement + config toggle
    async with factory() as db:
        cfg = (await db.execute(select(AIAgentConfig))).scalar_one()
        cfg.browser_voice_enabled = False
        # Set password for noai user so we can log in
        from app.core.security import hash_password_sync

        noai_user = (
            await db.execute(select(User).where(User.email == "noai.voice@slamfit.example"))
        ).scalar_one()
        noai_user.password_hash = hash_password_sync(SEED_PASSWORD)
        await db.commit()

    fake_redis = MagicMock()
    fake_redis.get = AsyncMock(return_value=None)
    with patch.object(ai_guardrails, "get_async_redis", return_value=fake_redis):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # Unauthenticated -> 401
            assert (
                await client.post("/api/v1/ai/voice/sessions", json={"lead_id": lead_id})
            ).status_code == 401

            async def _login(email: str) -> dict[str, str]:
                r = await client.post(
                    "/api/v1/auth/login", json={"email": email, "password": SEED_PASSWORD}
                )
                assert r.status_code == 200, r.text
                return {"Authorization": f"Bearer {r.json()['access_token']}"}

            emp_h = await _login("aravind.klp@slamfit.example")
            noai_h = await _login("noai.voice@slamfit.example")
            other_branch_h = await _login("annanagar.manager@slamfit.example")
            super_h = await _login("headoffice@slamfit.example")

            # Missing permissions -> 403
            assert (
                await client.post(
                    "/api/v1/ai/voice/sessions", headers=noai_h, json={"lead_id": lead_id}
                )
            ).status_code == 403
            assert (
                await client.put(
                    "/api/v1/ai/config",
                    headers=emp_h,
                    json={"browser_voice_enabled": True},
                )
            ).status_code == 403

            # Disabled browser_voice_enabled -> 409 guardrail block
            disabled_resp = await client.post(
                "/api/v1/ai/voice/sessions", headers=emp_h, json={"lead_id": lead_id}
            )
            assert disabled_resp.status_code == 409
            assert disabled_resp.json()["code"] == "ai_channel_disabled"

            # Super admin enables browser_voice_enabled via PUT /ai/config
            cfg_resp = await client.put(
                "/api/v1/ai/config",
                headers=super_h,
                json={"browser_voice_enabled": True, "tts_speaker": "anushka"},
            )
            assert cfg_resp.status_code == 200
            assert cfg_resp.json()["browser_voice_enabled"] is True

            # Start browser voice session
            start_resp = await client.post(
                "/api/v1/ai/voice/sessions", headers=emp_h, json={"lead_id": lead_id}
            )
            assert start_resp.status_code == 201, start_resp.text
            sess_id = start_resp.json()["session"]["id"]

            # Cross-branch admin cannot submit audio turn -> 404
            cross_resp = await client.post(
                f"/api/v1/ai/voice/sessions/{sess_id}/audio-turn",
                headers=other_branch_h,
                files={"audio": ("turn.wav", sample_wav, "audio/wav")},
            )
            assert cross_resp.status_code == 404

            # User without AI perms -> 403
            assert (
                await client.post(
                    f"/api/v1/ai/voice/sessions/{sess_id}/audio-turn",
                    headers=noai_h,
                    files={"audio": ("turn.wav", sample_wav, "audio/wav")},
                )
            ).status_code == 403

            # Valid multipart audio turn succeeds with transcript + playable WAV + latencies
            turn_resp = await client.post(
                f"/api/v1/ai/voice/sessions/{sess_id}/audio-turn",
                headers=emp_h,
                files={"audio": ("turn.wav", sample_wav, "audio/wav")},
                data={"idempotency_key": "api-voice-1"},
            )
            assert turn_resp.status_code == 200, turn_resp.text
            body = turn_resp.json()
            assert body["transcript"]
            assert body["stt_latency_ms"] > 0
            assert body["tts_latency_ms"] > 0
            assert base64.b64decode(body["audio_base64"])[:4] == b"RIFF"
            assert "metadata_json" not in turn_resp.text

            # Reject role outside allowed branch/permissions sanity check
            _ = ROLE_BRANCH_ADMIN

            # Unsupported video/webm MIME is rejected (never blindly relabeled to audio/webm)
            webm_bytes = b"\x1a\x45\xdf\xa3\x9f\x42\x86\x81\x01webm_payload_here"
            bad_video_resp = await client.post(
                f"/api/v1/ai/voice/sessions/{sess_id}/audio-turn",
                headers=emp_h,
                files={"audio": ("turn.webm", webm_bytes, "video/webm")},
            )
            assert bad_video_resp.status_code == 422

            # Mismatched container vs declared MIME rejected (MP4 bytes labeled audio/webm)
            mp4_bytes = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom"
            mismatch_resp = await client.post(
                f"/api/v1/ai/voice/sessions/{sess_id}/audio-turn",
                headers=emp_h,
                files={"audio": ("turn.webm", mp4_bytes, "audio/webm")},
            )
            assert mismatch_resp.status_code == 422

            # Valid MP4 upload accepted without relabeling as WebM
            mp4_resp = await client.post(
                f"/api/v1/ai/voice/sessions/{sess_id}/audio-turn",
                headers=emp_h,
                files={"audio": ("turn.mp4", mp4_bytes, "audio/mp4")},
                data={"idempotency_key": "api-voice-mp4-1"},
            )
            assert mp4_resp.status_code == 200, mp4_resp.text

            # Oversized (>10 MB) upload rejected with 422
            oversized_wav = generate_mock_wav_bytes(100) + (b"\x00" * (10 * 1024 * 1024 + 128))
            oversized_resp = await client.post(
                f"/api/v1/ai/voice/sessions/{sess_id}/audio-turn",
                headers=emp_h,
                files={"audio": ("big.wav", oversized_wav, "audio/wav")},
            )
            assert oversized_resp.status_code == 422


def _build_mp4_with_mvhd(*, timescale: int, duration: int) -> bytes:
    ftyp = struct.pack(">I4s4sI4s", 20, b"ftyp", b"mp42", 0, b"isom")
    # Minimal version-0 mvhd box (fullbox header, ctime/mtime, timescale, duration, rate)
    mvhd_body = struct.pack(">IIIIII", 0, 0, 0, timescale, duration, 0)
    mvhd = struct.pack(">I4s", 8 + len(mvhd_body), b"mvhd") + mvhd_body
    moov = struct.pack(">I4s", 8 + len(mvhd), b"moov") + mvhd
    return ftyp + moov


def _build_ogg_opus(*, granule_pos: int, pre_skip: int = 312) -> bytes:
    opus_head = b"OpusHead" + struct.pack("<BBHIHB", 1, 1, pre_skip, 48000, 0, 0)
    first_page = b"OggS" + (b"\x00" * 23) + opus_head
    last_page = b"OggS\x00\x04" + struct.pack("<q", granule_pos) + (b"\x00" * 13)
    return first_page + last_page


def test_voice_audio_format_signature_and_mismatch_validation() -> None:
    wav_bytes = generate_mock_wav_bytes(200)
    webm_bytes = b"\x1a\x45\xdf\xa3\x9f\x42\x86\x81\x01\x42\x82\x84webm"
    ogg_bytes = _build_ogg_opus(granule_pos=48000 * 5)
    mp4_bytes = _build_mp4_with_mvhd(timescale=1000, duration=5000)

    assert ai_voice_service.validate_voice_audio_upload(
        audio_bytes=wav_bytes, content_type="audio/wav", filename="a.wav"
    ) == ("audio/wav", "a.wav")
    assert ai_voice_service.validate_voice_audio_upload(
        audio_bytes=webm_bytes, content_type="audio/webm;codecs=opus", filename=None
    ) == ("audio/webm", "turn.webm")
    assert ai_voice_service.validate_voice_audio_upload(
        audio_bytes=ogg_bytes, content_type="audio/ogg;codecs=opus", filename=""
    ) == ("audio/ogg", "turn.ogg")
    assert ai_voice_service.validate_voice_audio_upload(
        audio_bytes=mp4_bytes, content_type="audio/mp4", filename=""
    ) == ("audio/mp4", "turn.mp4")

    # Reject video/webm, missing MIME, and unknown MIME
    for bad_mime in ("video/webm", None, "", "application/octet-stream", "video/mp4"):
        with pytest.raises(ValidationDomainError):
            ai_voice_service.validate_voice_audio_upload(
                audio_bytes=webm_bytes, content_type=bad_mime, filename="turn.webm"
            )

    # Reject container mismatch and Matroska masquerading as WebM
    with pytest.raises(ValidationDomainError, match="does not match"):
        ai_voice_service.validate_voice_audio_upload(
            audio_bytes=mp4_bytes, content_type="audio/webm", filename="turn.webm"
        )
    with pytest.raises(ValidationDomainError, match="does not match"):
        ai_voice_service.validate_voice_audio_upload(
            audio_bytes=wav_bytes, content_type="audio/ogg", filename="turn.ogg"
        )
    mkv_bytes = b"\x1a\x45\xdf\xa3\x42\x82\x88matroska_payload"
    with pytest.raises(ValidationDomainError, match="does not match"):
        ai_voice_service.validate_voice_audio_upload(
            audio_bytes=mkv_bytes, content_type="audio/webm", filename="turn.webm"
        )

    # Reject unrecognised binary bytes
    with pytest.raises(ValidationDomainError):
        ai_voice_service.validate_voice_audio_upload(
            audio_bytes=b"not-real-audio-data", content_type="audio/wav", filename="bad.wav"
        )


def test_voice_audio_duration_validation_enforces_30s_without_size_guessing() -> None:
    # 31-second WAV is ~992 KB (under 10 MB) -> must still fail 30s limit
    wav_31s = generate_mock_wav_bytes(31_000, sample_rate=8000)
    assert len(wav_31s) < 10 * 1024 * 1024
    with pytest.raises(ValidationDomainError, match="30-second"):
        ai_voice_service.validate_voice_audio_upload(
            audio_bytes=wav_31s, content_type="audio/wav", filename="long.wav"
        )

    # 31-second MP4 via mvhd atom -> rejected
    mp4_31s = _build_mp4_with_mvhd(timescale=1000, duration=31_000)
    with pytest.raises(ValidationDomainError, match="30-second"):
        ai_voice_service.validate_voice_audio_upload(
            audio_bytes=mp4_31s, content_type="audio/mp4", filename="long.mp4"
        )

    # 31-second OGG Opus via granule_position -> rejected
    ogg_31s = _build_ogg_opus(granule_pos=48000 * 32, pre_skip=312)
    with pytest.raises(ValidationDomainError, match="30-second"):
        ai_voice_service.validate_voice_audio_upload(
            audio_bytes=ogg_31s, content_type="audio/ogg", filename="long.ogg"
        )

    # WebM without duration metadata is NOT falsely rejected by file-size heuristics
    large_valid_webm = b"\x1a\x45\xdf\xa3\x42\x82\x84webm" + (b"\x00" * (2 * 1024 * 1024))
    assert ai_voice_service.validate_voice_audio_upload(
        audio_bytes=large_valid_webm, content_type="audio/webm", filename="stream.webm"
    ) == ("audio/webm", "stream.webm")


@pytest.mark.asyncio
async def test_read_bounded_audio_upload_stops_early_on_oversized_stream() -> None:
    # Simulate an unbuffered chunked upload with size=None where reading too much must abort early
    chunk_calls = 0

    class FakeUpload:
        size = None

        async def read(self, n: int = -1) -> bytes:
            nonlocal chunk_calls
            chunk_calls += 1
            return b"A" * (64 * 1024 if n <= 0 else n)

    with pytest.raises(ValidationDomainError, match="10 MB"):
        await ai_voice_service.read_bounded_audio_upload(FakeUpload())  # type: ignore[arg-type]

    # Stops cleanly right after exceeding 10 MB (161 x 64 KB chunks), never reads infinitely
    assert chunk_calls == 161

    # Immediate fast-fail when UploadFile.size already exceeds cap
    fast_fail_upload = MagicMock()
    fast_fail_upload.size = 10 * 1024 * 1024 + 1
    fast_fail_upload.read = AsyncMock()
    with pytest.raises(ValidationDomainError, match="10 MB"):
        await ai_voice_service.read_bounded_audio_upload(fast_fail_upload)
    fast_fail_upload.read.assert_not_called()
