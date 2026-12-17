import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import app.models  # noqa: F401
from app.api.deps import ActorContext
from app.core.config import get_settings
from app.core.permissions import ROLE_PERMISSION_MAP, ROLE_SUPER_ADMIN
from app.db.seed import seed_demo_data
from app.models.ai import AIAgentConfig, AICallSession
from app.models.base import Base, new_uuid
from app.models.crm import Lead
from app.models.organization import Organization
from app.models.telephony import Call
from app.schemas.ai_conversation import TwilioOutboundCallRequest
from app.services import twilio_voice_service


@pytest.mark.asyncio
async def test_initiate_twilio_outbound_call_sends_twiml_stream_and_links_call(
    tmp_path, monkeypatch
):
    db_file = tmp_path / "twilio_test.db"
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{db_file}", connect_args={"check_same_thread": False}
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )
    async with factory() as s:
        await seed_demo_data(s)

    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "test_twilio_sid_placeholder")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "twilio_test_auth_token_123456")
    monkeypatch.setenv("TWILIO_PHONE_NUMBER", "+14155550199")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://demo-myconnect.ngrok-free.app")
    get_settings.cache_clear()

    captured_requests: list[dict] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append(
            {
                "url": str(request.url),
                "body": request.content.decode("utf-8"),
            }
        )
        return httpx.Response(
            201,
            json={"sid": "CA9999888877776666", "status": "queued"},
        )

    transport = httpx.MockTransport(_handler)

    try:
        async with factory() as db:
            org = (
                await db.execute(select(Organization).where(Organization.slug == "slam-fitness"))
            ).scalar_one()
            cfg = (
                await db.execute(
                    select(AIAgentConfig).where(AIAgentConfig.organization_id == org.id)
                )
            ).scalar_one_or_none()
            if cfg is None:
                cfg = AIAgentConfig(
                    id=new_uuid(),
                    organization_id=org.id,
                    is_enabled=True,
                    tone_voice_enabled=True,
                    browser_voice_enabled=True,
                    respect_business_hours=False,
                )
                db.add(cfg)
            else:
                cfg.is_enabled = True
                cfg.tone_voice_enabled = True
                cfg.browser_voice_enabled = True
                cfg.respect_business_hours = False

            lead = (
                await db.execute(select(Lead).where(Lead.organization_id == org.id).limit(1))
            ).scalar_one()
            lead.consent_given = True
            await db.commit()

            actor = ActorContext(
                user_id="00000000-0000-0000-0000-000000000001",
                organization_id=org.id,
                branch_id=None,
                role=ROLE_SUPER_ADMIN,
                team_ids=(),
                permissions=frozenset(ROLE_PERMISSION_MAP[ROLE_SUPER_ADMIN]),
                session_id="test-sess",
                ip_address="127.0.0.1",
                recording_access_authorized=True,
            )

            async with httpx.AsyncClient(transport=transport) as client:
                res = await twilio_voice_service.initiate_twilio_outbound_call(
                    db,
                    actor,
                    TwilioOutboundCallRequest(lead_id=lead.id),
                    http_client=client,
                )

            assert res.twilio_call_sid == "CA9999888877776666"
            assert res.twilio_status == "queued"
            assert res.from_number == "+14155550199"
            assert len(captured_requests) == 1
            assert "/Accounts/test_twilio_sid_placeholder/Calls.json" in captured_requests[0]["url"]
            assert "twiml" in captured_requests[0]["body"]
            assert "token" in captured_requests[0]["body"]

            sess = (
                await db.execute(select(AICallSession).where(AICallSession.id == res.session.id))
            ).scalar_one()
            assert sess.tone_call_id == "CA9999888877776666"
            assert sess.call_id is not None
            call = (await db.execute(select(Call).where(Call.id == sess.call_id))).scalar_one()
            assert call.provider == "twilio_voice"
            assert call.provider_call_id == "CA9999888877776666"
    finally:
        get_settings.cache_clear()
        await engine.dispose()
