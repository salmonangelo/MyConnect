from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorContext
from app.core.config import get_settings
from app.core.errors import DomainError, ForbiddenError
from app.core.permissions import ROLE_BRANCH_ADMIN, ROLE_SUPER_ADMIN
from app.core.redis import get_async_redis
from app.models.ai import AIAgentConfig, AICallSession
from app.models.base import utc_now
from app.models.crm import Customer, Lead, LeadActivity
from app.models.organization import Organization
from app.services.audit_service import write_audit_log
from app.services.routing_service import CLOSED_LEAD_STATUSES

VALID_AI_CHANNELS = frozenset({"text", "browser_voice", "exotel_voice", "tone_voice"})
_EXCLUDED_ATTEMPT_STATUSES = frozenset({"blocked_dnc", "blocked_no_consent"})

_IN_MEMORY_KILL_SWITCH: dict[str, bool] = {}


class AIGuardrailError(DomainError):
    """Raised when an AI calling safety, consent, DNC, or kill-switch check fails."""

    def __init__(self, detail: str, *, code: str, status_code: int = 409):
        super().__init__(detail, code=code)
        self.status_code = status_code


@dataclass(frozen=True)
class EligibilityResult:
    allowed: bool
    config: AIAgentConfig
    channel: str
    reason: str | None = None


def clear_ai_kill_switch_cache() -> None:
    """Test helper to reset in-memory kill-switch overrides."""
    _IN_MEMORY_KILL_SWITCH.clear()


def _global_kill_key() -> str:
    env = get_settings().APP_ENV
    return f"myconnect:{env}:ai:kill_switch:global"


def _org_kill_key(organization_id: str) -> str:
    env = get_settings().APP_ENV
    return f"myconnect:{env}:ai:kill_switch:org:{organization_id}"


async def _read_redis_kill_flag(key: str) -> bool | None:
    try:
        redis = get_async_redis()
        val = await redis.get(key)
        if val is None:
            return None
        return str(val).strip().lower() in ("1", "true", "on", "yes")
    except Exception:
        if get_settings().APP_ENV == "production":
            # Fail closed in production if Redis is unavailable for emergency kill switch
            return True
        return _IN_MEMORY_KILL_SWITCH.get(key)


async def _write_redis_kill_flag(key: str, active: bool) -> None:
    _IN_MEMORY_KILL_SWITCH[key] = active
    try:
        redis = get_async_redis()
        await redis.set(key, "1" if active else "0")
    except Exception as exc:
        if get_settings().APP_ENV == "production":
            raise AIGuardrailError(
                "Unable to persist kill switch state to Redis",
                code="ai_kill_switch_store_error",
                status_code=503,
            ) from exc


async def get_or_init_ai_config(db: AsyncSession, organization_id: str) -> AIAgentConfig:
    cfg = (
        await db.execute(
            select(AIAgentConfig).where(AIAgentConfig.organization_id == organization_id)
        )
    ).scalar_one_or_none()
    if not cfg:
        settings = get_settings()
        cfg = AIAgentConfig(
            organization_id=organization_id,
            is_enabled=False,
            kill_switch_active=False,
            text_enabled=True,
            browser_voice_enabled=False,
            exotel_voice_enabled=False,
            tts_speaker="shubh",
            max_attempts_per_lead=settings.AI_DEFAULT_MAX_ATTEMPTS_PER_LEAD,
            cooldown_minutes=settings.AI_DEFAULT_COOLDOWN_MINUTES,
        )
        db.add(cfg)
        await db.flush()
    return cfg


async def is_kill_switch_active(
    db: AsyncSession,
    organization_id: str,
    *,
    config: AIAgentConfig | None = None,
) -> tuple[bool, str | None]:
    settings = get_settings()
    if not settings.AI_AGENT_GLOBAL_ENABLED:
        return True, "AI agent is globally disabled by system configuration"

    if await _read_redis_kill_flag(_global_kill_key()) is True:
        return True, "Global AI emergency kill switch is active"

    if await _read_redis_kill_flag(_org_kill_key(organization_id)) is True:
        return True, "Organization AI emergency kill switch is active"

    cfg = config or await get_or_init_ai_config(db, organization_id)
    if cfg.kill_switch_active:
        return True, "Organization AI kill switch is active"

    return False, None


async def set_global_kill_switch(
    db: AsyncSession,
    actor: ActorContext,
    *,
    active: bool,
    reason: str | None = None,
) -> dict[str, object]:
    if actor.role != ROLE_SUPER_ADMIN or "ai:kill_switch" not in actor.permissions:
        raise ForbiddenError("Only Super Admin may toggle the AI kill switch")

    await _write_redis_kill_flag(_global_kill_key(), active)
    cfg = await get_or_init_ai_config(db, actor.organization_id)

    await write_audit_log(
        db,
        organization_id=actor.organization_id,
        branch_id=actor.branch_id,
        actor_user_id=actor.user_id,
        action="ai.global_kill_switch_toggled",
        resource_type="ai_agent_config",
        resource_id=cfg.id,
        ip_address=actor.ip_address,
        metadata={"active": active, "reason": reason},
    )
    return {"scope": "global", "active": active, "organization_id": actor.organization_id}


async def set_org_kill_switch(
    db: AsyncSession,
    actor: ActorContext,
    *,
    active: bool,
    reason: str | None = None,
) -> AIAgentConfig:
    if actor.role != ROLE_SUPER_ADMIN or "ai:kill_switch" not in actor.permissions:
        raise ForbiddenError("Only Super Admin may toggle the AI kill switch")

    await _write_redis_kill_flag(_org_kill_key(actor.organization_id), active)
    cfg = await get_or_init_ai_config(db, actor.organization_id)
    cfg.kill_switch_active = active
    cfg.updated_by_user_id = actor.user_id

    await write_audit_log(
        db,
        organization_id=actor.organization_id,
        branch_id=actor.branch_id,
        actor_user_id=actor.user_id,
        action="ai.org_kill_switch_toggled",
        resource_type="ai_agent_config",
        resource_id=cfg.id,
        ip_address=actor.ip_address,
        metadata={"active": active, "reason": reason},
    )
    return cfg


def validate_customer_dnc(customer: Customer) -> None:
    if customer.do_not_call:
        raise AIGuardrailError(
            "Customer is marked Do-Not-Call (DNC) and cannot be contacted by AI",
            code="ai_customer_dnc",
            status_code=403,
        )


def validate_lead_consent(lead: Lead) -> None:
    if not lead.consent_given:
        raise AIGuardrailError(
            "Lead has not granted calling/contact consent",
            code="ai_consent_required",
            status_code=422,
        )


def _parse_hhmm(raw: str) -> time | None:
    parts = raw.strip().split(":")
    if len(parts) != 2:
        return None
    try:
        hour = int(parts[0])
        minute = int(parts[1])
        return time(hour=hour, minute=minute)
    except ValueError:
        return None


def is_within_business_hours(
    timezone_name: str,
    business_hours_json: dict | None,
    now_utc: datetime | None = None,
) -> bool:
    if not business_hours_json:
        return True

    try:
        tz = ZoneInfo(timezone_name or "Asia/Kolkata")
    except ZoneInfoNotFoundError:
        tz = ZoneInfo("UTC")

    ref_utc = now_utc or utc_now()
    if ref_utc.tzinfo is None:
        ref_utc = ref_utc.replace(tzinfo=UTC)
    local_dt = ref_utc.astimezone(tz)

    allowed_days = business_hours_json.get("days")
    if isinstance(allowed_days, list) and allowed_days:
        normalized_days = {int(d) for d in allowed_days if isinstance(d, int) or str(d).isdigit()}
        if normalized_days and local_dt.isoweekday() not in normalized_days:
            return False

    start_raw = business_hours_json.get("start")
    end_raw = business_hours_json.get("end")
    if isinstance(start_raw, str) and isinstance(end_raw, str):
        start_t = _parse_hhmm(start_raw)
        end_t = _parse_hhmm(end_raw)
        if start_t is not None and end_t is not None:
            now_t = local_dt.time().replace(tzinfo=None)
            if start_t <= end_t:
                return start_t <= now_t <= end_t
            return now_t >= start_t or now_t <= end_t

    return True


async def set_customer_dnc(
    db: AsyncSession,
    *,
    organization_id: str,
    customer: Customer,
    do_not_call: bool,
    actor: ActorContext | None = None,
    reason: str | None = None,
    branch_id: str | None = None,
    lead_id: str | None = None,
) -> Customer:
    if customer.organization_id != organization_id:
        raise ForbiddenError("Cross-organization customer DNC modification denied")
    if actor is None and not do_not_call:
        raise ForbiddenError("System workflow cannot clear Do-Not-Call status")
    if actor is not None:
        if actor.organization_id != organization_id:
            raise ForbiddenError("Cross-organization actor DNC modification denied")
        if "customers:dnc_write" not in actor.permissions:
            raise ForbiddenError("Missing required permission: customers:dnc_write")
        if not do_not_call and actor.role not in (ROLE_SUPER_ADMIN, ROLE_BRANCH_ADMIN):
            raise ForbiddenError("Only Super Admin or Branch Admin may clear Do-Not-Call status")

    now = utc_now()
    customer.do_not_call = do_not_call
    if do_not_call:
        customer.dnc_reason = (reason or "Customer opted out").strip()[:255]
        customer.dnc_marked_at = now
        customer.dnc_marked_by_user_id = actor.user_id if actor else None
    else:
        customer.dnc_reason = None
        customer.dnc_marked_at = None
        customer.dnc_marked_by_user_id = None

    if lead_id and branch_id:
        db.add(
            LeadActivity(
                organization_id=organization_id,
                branch_id=branch_id,
                lead_id=lead_id,
                customer_id=customer.id,
                actor_user_id=actor.user_id if actor else None,
                activity_type="dnc_updated",
                summary=(
                    f"Customer marked Do-Not-Call ({customer.dnc_reason})"
                    if do_not_call
                    else "Customer Do-Not-Call flag cleared"
                ),
                metadata_json={"do_not_call": do_not_call, "reason": reason},
            )
        )

    await write_audit_log(
        db,
        organization_id=organization_id,
        branch_id=branch_id or (actor.branch_id if actor else None),
        actor_user_id=actor.user_id if actor else None,
        action="customer.dnc_marked" if do_not_call else "customer.dnc_cleared",
        resource_type="customer",
        resource_id=customer.id,
        ip_address=actor.ip_address if actor else None,
        metadata={"do_not_call": do_not_call, "reason": reason, "lead_id": lead_id},
    )
    return customer


def _is_channel_enabled(cfg: AIAgentConfig, channel: str) -> bool:
    if channel == "text":
        return cfg.text_enabled
    if channel == "browser_voice":
        return cfg.browser_voice_enabled
    if channel == "exotel_voice":
        return cfg.exotel_voice_enabled
    if channel == "tone_voice":
        settings = get_settings()
        twilio_ready = bool(
            getattr(settings, "TWILIO_ACCOUNT_SID", "")
            and getattr(settings, "TWILIO_AUTH_TOKEN", "")
            and getattr(settings, "TWILIO_PHONE_NUMBER", "")
        )
        return (settings.TONE_VOICE_ENABLED and cfg.tone_voice_enabled) or (
            twilio_ready and (cfg.tone_voice_enabled or cfg.browser_voice_enabled)
        )
    return False


async def enforce_ai_call_eligibility(
    db: AsyncSession,
    *,
    organization_id: str,
    lead: Lead,
    customer: Customer,
    channel: str,
    actor: ActorContext | None = None,
    now_utc: datetime | None = None,
    audit_on_block: bool = True,
    exclude_session_id: str | None = None,
) -> EligibilityResult:
    """Run tenant-scoped kill-switch, channel, DNC, consent, business-hours, and cap checks."""
    if channel not in VALID_AI_CHANNELS:
        raise AIGuardrailError(
            f"Unsupported AI channel '{channel}'",
            code="ai_invalid_channel",
            status_code=422,
        )

    if actor is not None and actor.organization_id != organization_id:
        raise ForbiddenError("Cross-tenant AI operation denied")
    if lead.organization_id != organization_id or customer.organization_id != organization_id:
        raise ForbiddenError("Cross-tenant AI operation denied")
    if lead.customer_id != customer.id:
        raise ForbiddenError("Lead and customer mismatch")

    cfg = await get_or_init_ai_config(db, organization_id)

    async def _block(err: AIGuardrailError) -> EligibilityResult:
        if audit_on_block:
            await write_audit_log(
                db,
                organization_id=organization_id,
                branch_id=lead.branch_id,
                actor_user_id=actor.user_id if actor else None,
                action="ai.session_blocked",
                resource_type="lead",
                resource_id=lead.id,
                status="blocked",
                ip_address=actor.ip_address if actor else None,
                metadata={"code": err.code, "reason": err.detail, "channel": channel},
            )
        raise err

    kill_active, kill_reason = await is_kill_switch_active(db, organization_id, config=cfg)
    if kill_active:
        await _block(
            AIGuardrailError(
                kill_reason or "AI agent kill switch is active",
                code="ai_kill_switch_active",
                status_code=503,
            )
        )

    if not cfg.is_enabled:
        await _block(
            AIGuardrailError(
                "AI lead-calling agent is disabled for this organization",
                code="ai_agent_disabled",
                status_code=409,
            )
        )

    if not _is_channel_enabled(cfg, channel):
        await _block(
            AIGuardrailError(
                f"AI channel '{channel}' is disabled for this organization",
                code="ai_channel_disabled",
                status_code=409,
            )
        )

    try:
        validate_customer_dnc(customer)
        validate_lead_consent(lead)
    except AIGuardrailError as exc:
        await _block(exc)

    if lead.status in CLOSED_LEAD_STATUSES:
        await _block(
            AIGuardrailError(
                f"Lead is closed ({lead.status}) and ineligible for AI calling",
                code="ai_lead_closed",
                status_code=409,
            )
        )

    if cfg.respect_business_hours:
        org = (
            await db.execute(select(Organization).where(Organization.id == organization_id))
        ).scalar_one_or_none()
        if org and not is_within_business_hours(
            org.timezone, org.business_hours_json, now_utc=now_utc
        ):
            await _block(
                AIGuardrailError(
                    "AI outreach is outside organization business hours",
                    code="ai_outside_business_hours",
                    status_code=409,
                )
            )

    attempt_filters = [
        AICallSession.organization_id == organization_id,
        AICallSession.lead_id == lead.id,
        AICallSession.status.notin_(_EXCLUDED_ATTEMPT_STATUSES),
    ]
    if exclude_session_id:
        attempt_filters.append(AICallSession.id != exclude_session_id)

    attempts = int(
        (
            await db.execute(select(func.count(AICallSession.id)).where(*attempt_filters))
        ).scalar_one()
    )
    if attempts >= cfg.max_attempts_per_lead:
        await _block(
            AIGuardrailError(
                f"AI attempt limit ({cfg.max_attempts_per_lead}) reached for this lead",
                code="ai_attempt_limit_reached",
                status_code=429,
            )
        )

    if cfg.cooldown_minutes > 0 and attempts > 0:
        last_created = (
            await db.execute(
                select(AICallSession.created_at)
                .where(*attempt_filters)
                .order_by(AICallSession.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if last_created is not None:
            ref_now = now_utc or utc_now()
            if ref_now.tzinfo is None:
                ref_now = ref_now.replace(tzinfo=UTC)
            last_utc = (
                last_created.replace(tzinfo=UTC)
                if last_created.tzinfo is None
                else last_created
            )
            if (ref_now - last_utc) < timedelta(minutes=cfg.cooldown_minutes):
                await _block(
                    AIGuardrailError(
                        f"AI outreach cooldown ({cfg.cooldown_minutes} min) is still active",
                        code="ai_cooldown_active",
                        status_code=429,
                    )
                )

    return EligibilityResult(allowed=True, config=cfg, channel=channel)
