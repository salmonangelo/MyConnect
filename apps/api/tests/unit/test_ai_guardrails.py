from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.api.deps import ActorContext
from app.core.errors import ForbiddenError
from app.core.permissions import (
    PERMISSIONS_CATALOG,
    ROLE_BRANCH_ADMIN,
    ROLE_EMPLOYEE,
    ROLE_PERMISSION_MAP,
    ROLE_SUPER_ADMIN,
    ROLE_TEAM_LEADER,
)
from app.models import AIAgentConfig, AICallSession, AIMessage, Base, Customer, Lead
from app.models.operations import AuditLog
from app.services import ai_guardrails
from app.services.ai_guardrails import (
    AIGuardrailError,
    clear_ai_kill_switch_cache,
    enforce_ai_call_eligibility,
    is_kill_switch_active,
    is_within_business_hours,
    set_customer_dnc,
    set_global_kill_switch,
    set_org_kill_switch,
    validate_customer_dnc,
    validate_lead_consent,
)


def _make_actor(role: str = ROLE_SUPER_ADMIN, org_id: str = "org-1") -> ActorContext:
    return ActorContext(
        user_id="user-1",
        organization_id=org_id,
        branch_id="br-1" if role != ROLE_SUPER_ADMIN else None,
        role=role,
        permissions=frozenset(ROLE_PERMISSION_MAP[role]),
        team_ids=(),
        recording_access_authorized=role == ROLE_SUPER_ADMIN,
        session_id="sess-1",
        ip_address="127.0.0.1",
    )


def _make_customer(*, org_id: str = "org-1", do_not_call: bool = False) -> Customer:
    return Customer(
        id="cust-1",
        organization_id=org_id,
        full_name="Ananya Krishnan",
        phone_e164="+919840012345",
        do_not_call=do_not_call,
    )


def _make_lead(
    *,
    org_id: str = "org-1",
    customer_id: str = "cust-1",
    consent_given: bool = True,
    status: str = "New",
) -> Lead:
    return Lead(
        id="lead-1",
        organization_id=org_id,
        branch_id="br-1",
        team_id="team-1",
        customer_id=customer_id,
        assigned_to_user_id="user-1",
        consent_given=consent_given,
        status=status,
    )


def _make_config(
    *,
    org_id: str = "org-1",
    is_enabled: bool = True,
    kill_switch_active: bool = False,
    text_enabled: bool = True,
    browser_voice_enabled: bool = False,
    exotel_voice_enabled: bool = False,
    tone_voice_enabled: bool = False,
    respect_business_hours: bool = True,
    max_attempts_per_lead: int = 3,
    cooldown_minutes: int = 60,
) -> AIAgentConfig:
    return AIAgentConfig(
        id="aicfg-1",
        organization_id=org_id,
        is_enabled=is_enabled,
        kill_switch_active=kill_switch_active,
        text_enabled=text_enabled,
        browser_voice_enabled=browser_voice_enabled,
        exotel_voice_enabled=exotel_voice_enabled,
        tone_voice_enabled=tone_voice_enabled,
        respect_business_hours=respect_business_hours,
        max_attempts_per_lead=max_attempts_per_lead,
        cooldown_minutes=cooldown_minutes,
    )


class _FakeScalarResult:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value

    def scalar_one(self):
        return self._value


def test_ai_models_and_permissions_registered():
    tables = Base.metadata.tables
    assert {"ai_agent_configs", "ai_call_sessions", "ai_messages"}.issubset(set(tables.keys()))
    assert {"do_not_call", "dnc_reason", "dnc_marked_at", "dnc_marked_by_user_id"}.issubset(
        set(tables["customers"].columns.keys())
    )
    sess = AICallSession(
        organization_id="org-1",
        branch_id="br-1",
        lead_id="lead-1",
        customer_id="cust-1",
    )
    msg = AIMessage(
        organization_id="org-1",
        session_id="sess-1",
        role="assistant",
        content_text="Hi",
    )
    assert sess.lead_id == "lead-1"
    assert msg.role == "assistant"

    assert "ai:kill_switch" in PERMISSIONS_CATALOG
    assert "ai:kill_switch" in ROLE_PERMISSION_MAP[ROLE_SUPER_ADMIN]
    for role in (ROLE_BRANCH_ADMIN, ROLE_TEAM_LEADER, ROLE_EMPLOYEE):
        assert "ai:kill_switch" not in ROLE_PERMISSION_MAP[role]
        assert "ai:config_write" not in ROLE_PERMISSION_MAP[role]


def test_business_hours_evaluation():
    hours = {"start": "09:00", "end": "20:00", "days": [1, 2, 3, 4, 5]}
    # Monday 2026-12-07 05:00 UTC == 10:30 IST (inside window)
    in_win = datetime(2026, 12, 7, 5, 0, tzinfo=UTC)
    assert is_within_business_hours("Asia/Kolkata", hours, in_win) is True
    # Monday 2026-12-07 16:00 UTC == 21:30 IST (outside window)
    out_win = datetime(2026, 12, 7, 16, 0, tzinfo=UTC)
    assert is_within_business_hours("Asia/Kolkata", hours, out_win) is False
    # Sunday 2026-12-06 05:00 UTC == 10:30 IST (disallowed day 7)
    sun_dt = datetime(2026, 12, 6, 5, 0, tzinfo=UTC)
    assert is_within_business_hours("Asia/Kolkata", hours, sun_dt) is False
    # Overnight window 22:00 - 06:00
    overnight = {"start": "22:00", "end": "06:00", "days": [1, 2, 3, 4, 5, 6, 7]}
    late_dt = datetime(2026, 12, 7, 23, 30, tzinfo=UTC)
    noon_dt = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
    assert is_within_business_hours("UTC", overnight, late_dt) is True
    assert is_within_business_hours("UTC", overnight, noon_dt) is False


def test_consent_and_dnc_validators():
    validate_lead_consent(_make_lead(consent_given=True))
    with pytest.raises(AIGuardrailError) as exc_consent:
        validate_lead_consent(_make_lead(consent_given=False))
    assert exc_consent.value.code == "ai_consent_required"

    validate_customer_dnc(_make_customer(do_not_call=False))
    with pytest.raises(AIGuardrailError) as exc_dnc:
        validate_customer_dnc(_make_customer(do_not_call=True))
    assert exc_dnc.value.code == "ai_customer_dnc"


@pytest.mark.asyncio
async def test_kill_switch_checks_env_redis_and_db():
    clear_ai_kill_switch_cache()
    db = MagicMock()
    cfg = _make_config(kill_switch_active=False)

    # Global config flag disabled
    disabled_settings = SimpleNamespace(APP_ENV="test", AI_AGENT_GLOBAL_ENABLED=False)
    with patch.object(ai_guardrails, "get_settings", return_value=disabled_settings):
        active, reason = await is_kill_switch_active(db, "org-1", config=cfg)
        assert active is True
        assert "globally disabled" in (reason or "").lower()

    # Production fail-closed if Redis raises
    broken_redis = MagicMock()
    broken_redis.get = AsyncMock(side_effect=RuntimeError("redis down"))
    prod_settings = SimpleNamespace(APP_ENV="production", AI_AGENT_GLOBAL_ENABLED=True)
    with (
        patch.object(ai_guardrails, "get_settings", return_value=prod_settings),
        patch.object(ai_guardrails, "get_async_redis", return_value=broken_redis),
    ):
        active, _ = await is_kill_switch_active(db, "org-1", config=cfg)
        assert active is True

    # DB kill switch flag active
    ok_redis = MagicMock()
    ok_redis.get = AsyncMock(return_value=None)
    test_settings = SimpleNamespace(APP_ENV="test", AI_AGENT_GLOBAL_ENABLED=True)
    with (
        patch.object(ai_guardrails, "get_settings", return_value=test_settings),
        patch.object(ai_guardrails, "get_async_redis", return_value=ok_redis),
    ):
        kill_cfg = _make_config(kill_switch_active=True)
        active, _ = await is_kill_switch_active(db, "org-1", config=kill_cfg)
        assert active is True
        active_ok, _ = await is_kill_switch_active(db, "org-1", config=cfg)
        assert active_ok is False


@pytest.mark.asyncio
async def test_kill_switch_rbac_orthogonality_and_audit_log():
    clear_ai_kill_switch_cache()
    db = MagicMock()
    db.add = MagicMock()
    db.flush = AsyncMock()
    cfg = _make_config(kill_switch_active=True)
    db.execute = AsyncMock(return_value=_FakeScalarResult(cfg))

    with pytest.raises(ForbiddenError):
        await set_org_kill_switch(db, _make_actor(ROLE_EMPLOYEE), active=True, reason="unauth")

    with pytest.raises(ForbiddenError):
        await set_global_kill_switch(
            db, _make_actor(ROLE_BRANCH_ADMIN), active=True, reason="unauth"
        )

    fake_redis = MagicMock()
    fake_redis.set = AsyncMock()
    with patch.object(ai_guardrails, "get_async_redis", return_value=fake_redis):
        # Toggling global kill switch on/off must not clobber org-level kill_switch_active
        res_on = await set_global_kill_switch(
            db, _make_actor(ROLE_SUPER_ADMIN), active=True, reason="Incident response"
        )
        res_off = await set_global_kill_switch(
            db, _make_actor(ROLE_SUPER_ADMIN), active=False, reason="Incident resolved"
        )
        assert res_on["active"] is True
        assert res_off["active"] is False
        assert cfg.kill_switch_active is True

        await set_org_kill_switch(
            db, _make_actor(ROLE_SUPER_ADMIN), active=False, reason="Org resume"
        )
        assert cfg.kill_switch_active is False
        assert any(isinstance(call.args[0], AuditLog) for call in db.add.call_args_list)


@pytest.mark.asyncio
async def test_set_customer_dnc_tenant_scope_rbac_and_audit():
    db = MagicMock()
    db.add = MagicMock()
    emp = _make_actor(ROLE_EMPLOYEE, org_id="org-1")
    branch_admin = _make_actor(ROLE_BRANCH_ADMIN, org_id="org-1")

    foreign_customer = _make_customer(org_id="org-2")
    with pytest.raises(ForbiddenError):
        await set_customer_dnc(
            db, organization_id="org-1", customer=foreign_customer, do_not_call=True, actor=emp
        )

    customer = _make_customer(org_id="org-1")
    with pytest.raises(ForbiddenError):
        await set_customer_dnc(
            db,
            organization_id="org-1",
            customer=customer,
            do_not_call=True,
            actor=_make_actor(ROLE_EMPLOYEE, org_id="org-2"),
        )

    await set_customer_dnc(
        db,
        organization_id="org-1",
        customer=customer,
        do_not_call=True,
        actor=emp,
        reason="Lead requested opt-out",
        branch_id="br-1",
        lead_id="lead-1",
    )
    assert customer.do_not_call is True
    assert customer.dnc_reason == "Lead requested opt-out"
    assert customer.dnc_marked_by_user_id == emp.user_id
    assert db.add.call_count == 2  # LeadActivity + AuditLog

    # Employee cannot clear DNC; Branch Admin can
    with pytest.raises(ForbiddenError):
        await set_customer_dnc(
            db, organization_id="org-1", customer=customer, do_not_call=False, actor=emp
        )

    await set_customer_dnc(
        db,
        organization_id="org-1",
        customer=customer,
        do_not_call=False,
        actor=branch_admin,
        reason="Verified opt-in",
    )
    assert customer.do_not_call is False
    assert customer.dnc_reason is None


@pytest.mark.asyncio
async def test_enforce_ai_call_eligibility_blocks_and_allows():
    clear_ai_kill_switch_cache()
    fake_redis = MagicMock()
    fake_redis.get = AsyncMock(return_value=None)
    org = SimpleNamespace(
        id="org-1",
        timezone="Asia/Kolkata",
        business_hours_json={"start": "06:00", "end": "22:00", "days": [1, 2, 3, 4, 5, 6, 7]},
    )
    midday_utc = datetime(2026, 12, 7, 6, 0, tzinfo=UTC)  # 11:30 IST

    def _build_db(cfg: AIAgentConfig, attempts: int = 0, last_created: datetime | None = None):
        results = [
            _FakeScalarResult(cfg),
            _FakeScalarResult(org),
            _FakeScalarResult(attempts),
        ]
        if attempts > 0 and cfg.cooldown_minutes > 0:
            results.append(_FakeScalarResult(last_created))
        db = MagicMock()
        db.add = MagicMock()
        db.flush = AsyncMock()
        db.execute = AsyncMock(side_effect=results)
        return db

    settings_ns = SimpleNamespace(
        APP_ENV="test",
        AI_AGENT_GLOBAL_ENABLED=True,
        AI_DEFAULT_MAX_ATTEMPTS_PER_LEAD=3,
        AI_DEFAULT_COOLDOWN_MINUTES=60,
        TONE_VOICE_ENABLED=True,
    )
    with (
        patch.object(ai_guardrails, "get_settings", return_value=settings_ns),
        patch.object(ai_guardrails, "get_async_redis", return_value=fake_redis),
    ):
        # 1. Cross-tenant blocked
        with pytest.raises(ForbiddenError):
            await enforce_ai_call_eligibility(
                MagicMock(),
                organization_id="org-1",
                lead=_make_lead(org_id="org-2"),
                customer=_make_customer(org_id="org-1"),
                channel="text",
            )

        # 2. DNC blocked
        with pytest.raises(AIGuardrailError) as exc_dnc:
            await enforce_ai_call_eligibility(
                _build_db(_make_config(is_enabled=True)),
                organization_id="org-1",
                lead=_make_lead(consent_given=True),
                customer=_make_customer(do_not_call=True),
                channel="text",
                now_utc=midday_utc,
            )
        assert exc_dnc.value.code == "ai_customer_dnc"

        # 3. Missing consent blocked
        with pytest.raises(AIGuardrailError) as exc_consent:
            await enforce_ai_call_eligibility(
                _build_db(_make_config(is_enabled=True)),
                organization_id="org-1",
                lead=_make_lead(consent_given=False),
                customer=_make_customer(do_not_call=False),
                channel="text",
                now_utc=midday_utc,
            )
        assert exc_consent.value.code == "ai_consent_required"

        # 4. Closed lead blocked
        with pytest.raises(AIGuardrailError) as exc_closed:
            await enforce_ai_call_eligibility(
                _build_db(_make_config(is_enabled=True)),
                organization_id="org-1",
                lead=_make_lead(consent_given=True, status="Converted"),
                customer=_make_customer(do_not_call=False),
                channel="text",
                now_utc=midday_utc,
            )
        assert exc_closed.value.code == "ai_lead_closed"

        # 5. Cooldown blocked
        with pytest.raises(AIGuardrailError) as exc_cd:
            await enforce_ai_call_eligibility(
                _build_db(
                    _make_config(is_enabled=True, cooldown_minutes=60),
                    attempts=1,
                    last_created=midday_utc - timedelta(minutes=10),
                ),
                organization_id="org-1",
                lead=_make_lead(consent_given=True),
                customer=_make_customer(do_not_call=False),
                channel="text",
                now_utc=midday_utc,
            )
        assert exc_cd.value.code == "ai_cooldown_active"

        # 6. Valid lead passes
        res = await enforce_ai_call_eligibility(
            _build_db(_make_config(is_enabled=True), attempts=0),
            organization_id="org-1",
            lead=_make_lead(consent_given=True),
            customer=_make_customer(do_not_call=False),
            channel="text",
            now_utc=midday_utc,
        )
        assert res.allowed is True

        # 7. tone_voice channel flag is independent of exotel_voice_enabled
        cfg_tone_only = _make_config(
            is_enabled=True, exotel_voice_enabled=False, tone_voice_enabled=True
        )
        res_tone = await enforce_ai_call_eligibility(
            _build_db(cfg_tone_only, attempts=0),
            organization_id="org-1",
            lead=_make_lead(consent_given=True),
            customer=_make_customer(do_not_call=False),
            channel="tone_voice",
            now_utc=midday_utc,
        )
        assert res_tone.allowed is True

        cfg_exotel_only = _make_config(
            is_enabled=True, exotel_voice_enabled=True, tone_voice_enabled=False
        )
        with pytest.raises(AIGuardrailError) as exc_tone_off:
            await enforce_ai_call_eligibility(
                _build_db(cfg_exotel_only, attempts=0),
                organization_id="org-1",
                lead=_make_lead(consent_given=True),
                customer=_make_customer(do_not_call=False),
                channel="tone_voice",
                now_utc=midday_utc,
            )
        assert exc_tone_off.value.code == "ai_channel_disabled"

        settings_ns.TONE_VOICE_ENABLED = False
        with pytest.raises(AIGuardrailError) as exc_tone_env_off:
            await enforce_ai_call_eligibility(
                _build_db(cfg_tone_only, attempts=0),
                organization_id="org-1",
                lead=_make_lead(consent_given=True),
                customer=_make_customer(do_not_call=False),
                channel="tone_voice",
                now_utc=midday_utc,
            )
        assert exc_tone_env_off.value.code == "ai_channel_disabled"
