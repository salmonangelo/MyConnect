from html import escape
from urllib.parse import quote, urlparse

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorContext
from app.core.config import get_settings
from app.core.errors import ConflictError, ForbiddenError, ValidationDomainError
from app.core.logging import get_logger
from app.core.phone import normalize_e164
from app.integrations.tone.auth import create_tone_call_auth_token
from app.models.ai import AICallSession
from app.models.base import new_uuid, utc_now
from app.models.crm import Customer, Lead, LeadActivity
from app.models.telephony import Call, TelephonyNumber
from app.schemas.ai_conversation import (
    AISessionCreateRequest,
    TwilioOutboundCallRequest,
    TwilioOutboundCallResponse,
)
from app.services import ai_conversation_service
from app.services.ai_guardrails import enforce_ai_call_eligibility
from app.services.audit_service import write_audit_log
from app.services.crm_service import get_lead_in_scope

logger = get_logger(__name__)


def _build_twilio_stream_wss_url(public_base_url: str) -> str:
    parsed = urlparse((public_base_url or "").strip())
    if not parsed.netloc:
        raise ValidationDomainError(
            "PUBLIC_BASE_URL must be configured (e.g. https://<your-id>.ngrok-free.app) for Twilio Media Streams"
        )
    ws_scheme = "wss" if parsed.scheme == "https" else "ws"
    return f"{ws_scheme}://{parsed.netloc}/api/v1/ws/twilio/media"


async def initiate_twilio_outbound_call(
    db: AsyncSession,
    actor: ActorContext,
    payload: TwilioOutboundCallRequest,
    *,
    http_client: httpx.AsyncClient | None = None,
) -> TwilioOutboundCallResponse:
    """Initiate a real outbound Twilio phone call wired to MyConnect's AI Media Streams WebSocket."""
    if "ai:sessions_run" not in actor.permissions:
        raise ForbiddenError("Missing required permission: ai:sessions_run")

    settings = get_settings()
    account_sid = (settings.TWILIO_ACCOUNT_SID or "").strip()
    auth_token = (settings.TWILIO_AUTH_TOKEN or "").strip()
    raw_from = (settings.TWILIO_PHONE_NUMBER or "").strip()
    if not account_sid or not auth_token or not raw_from:
        raise ValidationDomainError(
            "TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, and TWILIO_PHONE_NUMBER must be configured in .env"
        )
    from_number = normalize_e164(raw_from)
    stream_wss_url = _build_twilio_stream_wss_url(settings.PUBLIC_BASE_URL)

    lead, customer = await get_lead_in_scope(db, actor, payload.lead_id)
    await enforce_ai_call_eligibility(
        db,
        organization_id=actor.organization_id,
        lead=lead,
        customer=customer,
        channel="browser_voice",
        actor=actor,
    )

    detail, _, _, _ = await ai_conversation_service._start_ai_session(
        db,
        actor,
        AISessionCreateRequest(lead_id=payload.lead_id, language=payload.language),
        channel="tone_voice",
        auto_commit=False,
    )
    session = (
        await db.execute(select(AICallSession).where(AICallSession.id == detail.id))
    ).scalar_one()

    # Link a Call row if the organization has an active virtual number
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
            provider="twilio_voice",
            from_e164=from_number,
            to_e164=customer.phone_e164,
            caller_id_e164=from_number,
            status="queued",
            started_at=now,
            disposition_required=False,
            disposition_status="not_required",
        )
        db.add(call)
        await db.flush()
        session.call_id = call.id

    call_token = create_tone_call_auth_token(
        session_id=session.id,
        organization_id=actor.organization_id,
        branch_id=lead.branch_id,
        lead_id=lead.id,
        actor_user_id=actor.user_id,
        channel="tone_voice",
        ttl_seconds=settings.TONE_CALL_TOKEN_TTL_SECONDS,
    )
    twiml_url = (
        f"{settings.PUBLIC_BASE_URL.rstrip('/')}/api/v1/ai/voice/twilio/twiml"
        f"?token={quote(call_token, safe='')}"
    )

    twilio_url = f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Calls.json"
    form_data = {
        "To": customer.phone_e164,
        "From": from_number,
        "Url": twiml_url,
    }
    try:
        if http_client is not None:
            resp = await http_client.post(
                twilio_url,
                data=form_data,
                auth=(account_sid, auth_token),
                timeout=15.0,
            )
        else:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    twilio_url,
                    data=form_data,
                    auth=(account_sid, auth_token),
                )
    except httpx.RequestError as exc:
        await db.rollback()
        raise ConflictError(f"Twilio API request failed: {exc}") from exc

    if resp.status_code >= 400:
        await db.rollback()
        err_msg = resp.text[:240]
        try:
            err_msg = str(resp.json().get("message") or err_msg)
        except ValueError:
            pass
        raise ValidationDomainError(f"Twilio rejected outbound call ({resp.status_code}): {err_msg}")

    twilio_data = resp.json()
    call_sid = str(twilio_data.get("sid") or "")
    twilio_status = str(twilio_data.get("status") or "queued")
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
            activity_type="ai_twilio_call_initiated",
            summary=f"Initiated Twilio AI voice call ({call_sid})",
            metadata_json={"session_id": session.id, "twilio_call_sid": call_sid},
        )
    )
    await write_audit_log(
        db,
        organization_id=actor.organization_id,
        branch_id=lead.branch_id,
        actor_user_id=actor.user_id,
        action="ai.twilio_call_initiated",
        resource_type="ai_call_session",
        resource_id=session.id,
        ip_address=actor.ip_address,
        metadata={"lead_id": lead.id, "twilio_call_sid": call_sid},
    )
    await db.commit()

    detail = await ai_conversation_service.get_session_detail(db, actor, session.id)
    logger.info(
        "twilio_outbound_ai_call_initiated",
        session_id=session.id,
        twilio_call_sid=call_sid,
        status=twilio_status,
    )
    return TwilioOutboundCallResponse(
        session=detail,
        twilio_call_sid=call_sid,
        twilio_status=twilio_status,
        from_number=from_number,
        to_number=customer.phone_e164,
    )
