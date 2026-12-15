import hashlib
from collections.abc import Mapping
from datetime import UTC
from ipaddress import ip_address, ip_network
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorContext
from app.core.config import get_settings
from app.core.crypto import decrypt_secret, encrypt_secret, mask_secret
from app.core.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    ValidationDomainError,
)
from app.core.permissions import (
    ROLE_BRANCH_ADMIN,
    ROLE_EMPLOYEE,
    ROLE_SUPER_ADMIN,
    ROLE_TEAM_LEADER,
)
from app.core.phone import normalize_e164
from app.core.security import (
    constant_time_equals,
    create_signed_recording_token,
    verify_signed_recording_token,
)
from app.core.storage import get_recording_storage
from app.integrations.telephony.base import (
    IncomingRouteRequest,
    NormalizedCallEvent,
    OutgoingCallRequest,
)
from app.integrations.telephony.factory import get_telephony_provider
from app.models.auth import EmployeeProfile, User
from app.models.base import new_uuid, utc_now
from app.models.crm import Customer, Lead, LeadActivity
from app.models.operations import FollowUp
from app.models.organization import Organization
from app.models.telephony import (
    Call,
    CallDisposition,
    CallEvent,
    CallLeg,
    CallRecording,
    TelephonyConfig,
    TelephonyNumber,
)
from app.repositories.scope import apply_tenant_scope
from app.schemas.telephony import (
    CallDetailResponse,
    CallDispositionResponse,
    CallEventResponse,
    CallInitiateRequest,
    CallLegResponse,
    CallResponse,
    CallSimulateEventRequest,
    DispositionCreateRequest,
    PaginatedCallsResponse,
    RecordingAccessUrlResponse,
    TelephonyConfigResponse,
    TelephonyConfigUpdate,
    TelephonyHealthResponse,
    TelephonyNumberResponse,
    TelephonyNumbersUpdate,
)
from app.services.audit_service import write_audit_log
from app.services.crm_service import get_lead_in_scope

TERMINAL_CALL_STATES = frozenset({"completed", "missed", "busy", "failed", "no_answer", "cancelled"})

ALLOWED_CALL_TRANSITIONS: dict[str, frozenset[str]] = {
    "queued": frozenset({"ringing", "connected", "completed", "missed", "busy", "failed", "no_answer", "cancelled"}),
    "ringing": frozenset({"connected", "completed", "missed", "busy", "failed", "no_answer", "cancelled"}),
    "connected": frozenset({"completed", "failed", "cancelled"}),
    "completed": frozenset(),
    "missed": frozenset(),
    "busy": frozenset(),
    "failed": frozenset(),
    "no_answer": frozenset(),
    "cancelled": frozenset(),
}

DISPOSITION_TO_LEAD_STATUS = {
    "Interested": "Interested",
    "Not Interested": "Not Interested",
    "Follow-up Required": "Follow-up",
    "Converted": "Converted",
    "Invalid Number": "Lost",
    "Call Back Later": "Follow-up",
}


def _aad(org_id: str) -> str:
    return f"myconnect:telephony:org:{org_id}"


async def _get_or_init_config(db: AsyncSession, org_id: str) -> TelephonyConfig:
    cfg = (
        await db.execute(select(TelephonyConfig).where(TelephonyConfig.organization_id == org_id))
    ).scalar_one_or_none()
    if not cfg:
        cfg = TelephonyConfig(
            organization_id=org_id,
            provider_type=get_settings().TELEPHONY_PROVIDER,
            exotel_region="in",
            recording_enabled=True,
            recording_channels="dual",
            is_active=False,
        )
        db.add(cfg)
        await db.flush()
    return cfg


def _serialize_config(cfg: TelephonyConfig, numbers: list[TelephonyNumber]) -> TelephonyConfigResponse:
    aad = _aad(cfg.organization_id)
    api_key_plain = decrypt_secret(cfg.exotel_api_key_encrypted, associated_data=aad)
    api_token_plain = decrypt_secret(cfg.exotel_api_token_encrypted, associated_data=aad)
    webhook_plain = decrypt_secret(cfg.webhook_token_encrypted, associated_data=aad)

    return TelephonyConfigResponse(
        id=cfg.id,
        organization_id=cfg.organization_id,
        provider_type=cfg.provider_type,  # type: ignore[arg-type]
        exotel_region=cfg.exotel_region,
        exotel_account_sid=cfg.exotel_account_sid,
        exotel_api_key_masked=mask_secret(api_key_plain),
        exotel_api_token_masked=mask_secret(api_token_plain),
        exotel_subdomain=cfg.exotel_subdomain,
        webhook_token_masked=mask_secret(webhook_plain),
        recording_enabled=cfg.recording_enabled,
        recording_channels=cfg.recording_channels,
        is_active=cfg.is_active,
        last_health_check_at=cfg.last_health_check_at,
        last_health_status=cfg.last_health_status,
        numbers=[
            TelephonyNumberResponse(
                id=n.id,
                direction=n.direction,  # type: ignore[arg-type]
                phone_e164=n.phone_e164,
                exophone_sid=n.exophone_sid,
                label=n.label,
                is_active=n.is_active,
            )
            for n in numbers
            if n.is_active
        ],
    )


async def get_telephony_config(db: AsyncSession, actor: ActorContext) -> TelephonyConfigResponse:
    if actor.role != ROLE_SUPER_ADMIN:
        raise ForbiddenError("Only Super Admin may view central telephony configuration")
    cfg = await _get_or_init_config(db, actor.organization_id)
    nums = (
        await db.execute(
            select(TelephonyNumber).where(
                TelephonyNumber.organization_id == actor.organization_id,
                TelephonyNumber.is_active.is_(True),
            )
        )
    ).scalars().all()
    await db.commit()
    return _serialize_config(cfg, list(nums))


async def update_telephony_config(
    db: AsyncSession, actor: ActorContext, payload: TelephonyConfigUpdate
) -> TelephonyConfigResponse:
    if actor.role != ROLE_SUPER_ADMIN:
        raise ForbiddenError("Only Super Admin may configure central telephony")

    cfg = await _get_or_init_config(db, actor.organization_id)
    aad = _aad(actor.organization_id)

    cfg.provider_type = payload.provider_type
    cfg.exotel_region = payload.exotel_region
    if payload.exotel_account_sid is not None:
        cfg.exotel_account_sid = payload.exotel_account_sid.strip()
    if payload.exotel_api_key:
        cfg.exotel_api_key_encrypted = encrypt_secret(payload.exotel_api_key.strip(), associated_data=aad)
    if payload.exotel_api_token:
        cfg.exotel_api_token_encrypted = encrypt_secret(payload.exotel_api_token.strip(), associated_data=aad)
    if payload.exotel_subdomain is not None:
        cfg.exotel_subdomain = payload.exotel_subdomain.strip() or None
    if payload.webhook_token:
        cfg.webhook_token_encrypted = encrypt_secret(payload.webhook_token.strip(), associated_data=aad)
        cfg.webhook_token_sha256 = hashlib.sha256(payload.webhook_token.strip().encode("utf-8")).hexdigest()
    cfg.recording_enabled = payload.recording_enabled
    cfg.recording_channels = payload.recording_channels

    await write_audit_log(
        db,
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
        action="telephony.config_updated",
        resource_type="telephony_config",
        resource_id=cfg.id,
        ip_address=actor.ip_address,
        metadata={"provider_type": cfg.provider_type, "region": cfg.exotel_region},
    )
    await db.commit()

    nums = (
        await db.execute(
            select(TelephonyNumber).where(
                TelephonyNumber.organization_id == actor.organization_id,
                TelephonyNumber.is_active.is_(True),
            )
        )
    ).scalars().all()
    return _serialize_config(cfg, list(nums))


async def set_two_virtual_numbers(
    db: AsyncSession, actor: ActorContext, payload: TelephonyNumbersUpdate
) -> TelephonyConfigResponse:
    """Enforce the exact two-number organizational invariant transactionally."""
    if actor.role != ROLE_SUPER_ADMIN:
        raise ForbiddenError("Branches and non-admin roles cannot configure virtual numbers")

    in_e164 = normalize_e164(payload.incoming_phone)
    out_e164 = normalize_e164(payload.outgoing_phone)
    if in_e164 == out_e164:
        raise ValidationDomainError("Incoming and outgoing central virtual numbers must be distinct")

    # Lock parent organization row to prevent InnoDB gap-lock deadlocks
    await db.execute(
        select(Organization).where(Organization.id == actor.organization_id).with_for_update()
    )
    cfg = await _get_or_init_config(db, actor.organization_id)

    existing_active = (
        await db.execute(
            select(TelephonyNumber)
            .where(
                TelephonyNumber.organization_id == actor.organization_id,
                TelephonyNumber.is_active.is_(True),
            )
            .with_for_update()
        )
    ).scalars().all()

    for old in existing_active:
        old.is_active = False
    await db.flush()

    num_in = TelephonyNumber(
        organization_id=actor.organization_id,
        telephony_config_id=cfg.id,
        direction="incoming",
        phone_e164=in_e164,
        exophone_sid=payload.incoming_exophone_sid,
        label=payload.incoming_label,
        is_active=True,
    )
    num_out = TelephonyNumber(
        organization_id=actor.organization_id,
        telephony_config_id=cfg.id,
        direction="outgoing",
        phone_e164=out_e164,
        exophone_sid=payload.outgoing_exophone_sid,
        label=payload.outgoing_label,
        is_active=True,
    )
    db.add_all([num_in, num_out])
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("Virtual number is already active in another configuration") from exc

    cfg.is_active = True
    await write_audit_log(
        db,
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
        action="telephony.numbers_updated",
        resource_type="telephony_config",
        resource_id=cfg.id,
        ip_address=actor.ip_address,
        metadata={"incoming": in_e164, "outgoing": out_e164},
    )
    await db.commit()
    return _serialize_config(cfg, [num_in, num_out])


async def run_health_check(db: AsyncSession, actor: ActorContext) -> TelephonyHealthResponse:
    if actor.role != ROLE_SUPER_ADMIN:
        raise ForbiddenError("Only Super Admin may test telephony connection")
    cfg = await _get_or_init_config(db, actor.organization_id)
    provider = get_telephony_provider(cfg)
    result = await provider.health_check()
    now = utc_now()
    cfg.last_health_check_at = now
    cfg.last_health_status = "ok" if result.healthy else "error"
    await write_audit_log(
        db,
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
        action="telephony.health_check",
        resource_type="telephony_config",
        resource_id=cfg.id,
        status="success" if result.healthy else "failed",
        ip_address=actor.ip_address,
        metadata={"provider": result.provider, "healthy": result.healthy},
    )
    await db.commit()
    return TelephonyHealthResponse(
        provider=result.provider,
        healthy=result.healthy,
        message=result.message,
        checked_at=now,
    )


async def _get_org_two_numbers(
    db: AsyncSession, organization_id: str
) -> tuple[TelephonyConfig, TelephonyNumber, TelephonyNumber]:
    cfg = (
        await db.execute(
            select(TelephonyConfig).where(TelephonyConfig.organization_id == organization_id)
        )
    ).scalar_one_or_none()
    if not cfg or not cfg.is_active:
        raise ValidationDomainError("Organization central telephony is not active")

    nums = (
        await db.execute(
            select(TelephonyNumber).where(
                TelephonyNumber.organization_id == organization_id,
                TelephonyNumber.is_active.is_(True),
            )
        )
    ).scalars().all()
    in_nums = [n for n in nums if n.direction == "incoming"]
    out_nums = [n for n in nums if n.direction == "outgoing"]
    if len(in_nums) != 1 or len(out_nums) != 1:
        raise ValidationDomainError(
            "Two-number invariant violated: organization must have exactly 1 active incoming and 1 active outgoing virtual number"
        )
    return cfg, in_nums[0], out_nums[0]


def _publish_call_event_safe(
    *,
    organization_id: str,
    branch_id: str,
    team_id: str | None,
    user_id: str | None,
    event_type: str,
    call: Call,
) -> Any:
    async def _do():
        try:
            from app.services.realtime_service import publish_event

            await publish_event(
                organization_id=organization_id,
                branch_id=branch_id,
                team_id=team_id,
                user_id=user_id,
                event_type=event_type,
                payload={
                    "call_id": call.id,
                    "lead_id": call.lead_id,
                    "customer_id": call.customer_id,
                    "direction": call.direction,
                    "status": call.status,
                    "duration_seconds": call.duration_seconds,
                    "disposition_required": call.disposition_required,
                },
            )
        except Exception:
            pass

    return _do()


def _build_call_response(
    call: Call,
    cust_name: str | None,
    emp_name: str | None,
    rec_exists: bool,
    disp: CallDisposition | None,
    *,
    include_recording_url: bool = False,
) -> CallResponse:
    return CallResponse(
        id=call.id,
        organization_id=call.organization_id,
        branch_id=call.branch_id,
        team_id=call.team_id,
        lead_id=call.lead_id,
        customer_id=call.customer_id,
        customer_name=cust_name,
        employee_user_id=call.employee_user_id,
        employee_name=emp_name,
        direction=call.direction,
        provider=call.provider,
        provider_call_id=call.provider_call_id,
        from_e164=call.from_e164,
        to_e164=call.to_e164,
        caller_id_e164=call.caller_id_e164,
        status=call.status,
        started_at=call.started_at,
        answered_at=call.answered_at,
        ended_at=call.ended_at,
        duration_seconds=call.duration_seconds,
        disposition_required=call.disposition_required,
        disposition_status=call.disposition_status,
        is_ai_call=bool(call.is_ai_call),
        ai_transcript=call.ai_transcript,
        ai_extracted_json=call.ai_extracted_json,
        recording_url=call.recording_url if include_recording_url else None,
        recording_available=rec_exists,
        disposition=(
            CallDispositionResponse(
                id=disp.id,
                disposition=disp.disposition,
                satisfaction_score=disp.satisfaction_score,
                summary=disp.summary,
                notes=disp.notes,
                is_ai_auto_filled=bool(disp.is_ai_auto_filled),
                followup_at=disp.followup_at,
                submitted_by_user_id=disp.submitted_by_user_id,
                created_at=disp.created_at,
            )
            if disp
            else None
        ),
        created_at=call.created_at,
    )


async def _serialize_call(
    db: AsyncSession, call: Call, *, include_recording_url: bool = False
) -> CallResponse:
    cust_name = None
    if call.customer_id:
        cust_name = (
            await db.execute(select(Customer.full_name).where(Customer.id == call.customer_id))
        ).scalar_one_or_none()
    emp_name = None
    if call.employee_user_id:
        emp_name = (
            await db.execute(select(User.full_name).where(User.id == call.employee_user_id))
        ).scalar_one_or_none()
    rec_exists = (
        await db.execute(
            select(CallRecording.id).where(
                CallRecording.call_id == call.id,
                CallRecording.availability_status == "available",
            )
        )
    ).scalar_one_or_none() is not None
    disp = (
        await db.execute(select(CallDisposition).where(CallDisposition.call_id == call.id))
    ).scalar_one_or_none()

    return _build_call_response(
        call,
        cust_name,
        emp_name,
        rec_exists,
        disp,
        include_recording_url=include_recording_url,
    )


async def initiate_outgoing_call(
    db: AsyncSession, actor: ActorContext, payload: CallInitiateRequest
) -> CallResponse:
    pending_disp_call = (
        await db.execute(
            select(Call.id)
            .where(
                Call.organization_id == actor.organization_id,
                Call.employee_user_id == actor.user_id,
                Call.disposition_required.is_(True),
                Call.disposition_status == "pending",
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if pending_disp_call:
        raise ConflictError("Submit your pending call disposition before starting a new call")

    lead, customer = await get_lead_in_scope(db, actor, payload.lead_id)
    emp = (
        await db.execute(select(EmployeeProfile).where(EmployeeProfile.user_id == actor.user_id))
    ).scalar_one_or_none()
    if not emp or not emp.phone_e164:
        raise ValidationDomainError("Calling user must have an active employee extension and phone endpoint")

    cfg, _, out_num = await _get_org_two_numbers(db, actor.organization_id)
    provider = get_telephony_provider(cfg)
    settings = get_settings()

    now = utc_now()
    if lead.first_called_at is None:
        lead.first_called_at = now
    call_id = new_uuid()
    call = Call(
        id=call_id,
        organization_id=actor.organization_id,
        branch_id=lead.branch_id,
        team_id=lead.team_id,
        lead_id=lead.id,
        customer_id=customer.id,
        employee_user_id=actor.user_id,
        telephony_number_id=out_num.id,
        direction="outgoing",
        provider=cfg.provider_type,
        from_e164=emp.phone_e164,
        to_e164=customer.phone_e164,
        caller_id_e164=out_num.phone_e164,
        status="queued",
        started_at=now,
        disposition_required=False,
        disposition_status="not_required",
    )
    db.add(call)
    db.add_all([
        CallLeg(
            organization_id=actor.organization_id,
            call_id=call_id,
            leg_type="agent",
            party_e164=emp.phone_e164,
            status="queued",
            started_at=now,
        ),
        CallLeg(
            organization_id=actor.organization_id,
            call_id=call_id,
            leg_type="customer",
            party_e164=customer.phone_e164,
            status="queued",
            started_at=now,
        ),
    ])
    # Commit Tx1 before external provider I/O
    await db.commit()

    webhook_tok = decrypt_secret(cfg.webhook_token_encrypted, associated_data=_aad(actor.organization_id))
    callback_url = f"{settings.PUBLIC_BASE_URL}/api/v1/telephony/webhooks/exotel/status?token={webhook_tok}"

    try:
        provider_res = await provider.initiate_outgoing_call(
            OutgoingCallRequest(
                call_id=call_id,
                organization_id=actor.organization_id,
                employee_phone_e164=emp.phone_e164,
                customer_phone_e164=customer.phone_e164,
                caller_id_e164=out_num.phone_e164,
                recording_enabled=cfg.recording_enabled,
                recording_channels=cfg.recording_channels,
                status_callback_url=callback_url,
                custom_field=call_id,
            )
        )
    except Exception as exc:
        locked = (
            await db.execute(
                select(Call)
                .where(Call.id == call_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        ).scalar_one()
        locked.status = "failed"
        locked.ended_at = utc_now()
        await db.commit()
        raise ValidationDomainError(f"Telephony provider failed to initiate call: {exc}") from exc

    # Tx2: attach provider_call_id and advance state monotonically using fresh locked DB row
    locked = (
        await db.execute(
            select(Call)
            .where(Call.id == call_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    locked.provider_call_id = provider_res.provider_call_id
    if locked.status == "queued" and provider_res.initial_status in ALLOWED_CALL_TRANSITIONS["queued"]:
        locked.status = provider_res.initial_status

    db.add(
        LeadActivity(
            organization_id=actor.organization_id,
            branch_id=lead.branch_id,
            lead_id=lead.id,
            customer_id=customer.id,
            actor_user_id=actor.user_id,
            activity_type="call_logged",
            summary=f"Initiated outgoing call via {out_num.phone_e164}",
            metadata_json={"call_id": call_id, "provider": cfg.provider_type},
        )
    )
    await db.commit()

    await _publish_call_event_safe(
        organization_id=actor.organization_id,
        branch_id=locked.branch_id,
        team_id=locked.team_id,
        user_id=locked.employee_user_id,
        event_type=f"call.{locked.status}",
        call=locked,
    )
    return await _serialize_call(db, locked)


async def apply_normalized_call_event(
    db: AsyncSession,
    *,
    call: Call,
    event: NormalizedCallEvent,
) -> dict[str, Any]:
    dedup_raw = f"{event.provider}:{event.provider_call_id}:{event.normalized_status}:{event.event_timestamp}"
    dedup_key = hashlib.sha256(dedup_raw.encode("utf-8")).hexdigest()

    # SAVEPOINT ensures duplicate webhook IntegrityError never aborts outer session
    try:
        async with db.begin_nested():
            ev_row = CallEvent(
                organization_id=call.organization_id,
                call_id=call.id,
                provider=event.provider,
                provider_call_id=event.provider_call_id,
                event_type=event.event_type,
                dedup_key=dedup_key,
                raw_payload_json=event.raw_payload,
                processed_at=utc_now(),
            )
            db.add(ev_row)
            await db.flush()
    except IntegrityError:
        return {"status": "duplicate_ignored", "call_id": call.id}

    locked_call = (
        await db.execute(
            select(Call)
            .where(Call.id == call.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one()

    target_status = event.normalized_status
    now = utc_now()
    transition_applied = False

    if target_status == locked_call.status:
        transition_applied = False
    elif target_status in ALLOWED_CALL_TRANSITIONS.get(locked_call.status, frozenset()):
        locked_call.status = target_status
        transition_applied = True
        if target_status == "connected" and locked_call.answered_at is None:
            locked_call.answered_at = now
        if target_status in TERMINAL_CALL_STATES:
            locked_call.ended_at = now
            if target_status == "completed":
                locked_call.duration_seconds = max(1, event.duration_seconds)
                locked_call.disposition_required = True
                if locked_call.disposition_status == "not_required":
                    locked_call.disposition_status = "pending"
            else:
                locked_call.disposition_required = False
                locked_call.disposition_status = "not_required"
    else:
        # Out-of-order stale event after terminal state -> recorded in call_events without regressing state
        await db.commit()
        return {"status": "stale_event_ignored", "call_id": locked_call.id, "current_status": locked_call.status}

    if locked_call.lead_id and target_status in TERMINAL_CALL_STATES:
        lead = (await db.execute(select(Lead).where(Lead.id == locked_call.lead_id))).scalar_one_or_none()
        if lead:
            lead.last_contacted_at = now
            if target_status == "completed" and lead.status in ("New", "Assigned"):
                lead.status = "Contacted"

    # Persist recording artifact privately on completed calls
    if target_status == "completed":
        existing_rec = (
            await db.execute(select(CallRecording).where(CallRecording.call_id == locked_call.id))
        ).scalar_one_or_none()
        if not existing_rec:
            cfg = (
                await db.execute(
                    select(TelephonyConfig).where(TelephonyConfig.organization_id == locked_call.organization_id)
                )
            ).scalar_one_or_none()
            if cfg and cfg.recording_enabled:
                provider = get_telephony_provider(cfg)
                try:
                    rec_fetch = await provider.get_recording_reference(
                        locked_call.provider_call_id or locked_call.id,
                        event.recording_source_url,
                    )
                    storage = get_recording_storage()
                    obj_key = f"orgs/{locked_call.organization_id}/calls/{locked_call.id}/recording.{rec_fetch.extension}"
                    storage.put_bytes(obj_key, rec_fetch.audio_bytes, rec_fetch.mime_type)
                    locked_call.recording_url = event.recording_source_url or obj_key
                    db.add(
                        CallRecording(
                            organization_id=locked_call.organization_id,
                            branch_id=locked_call.branch_id,
                            call_id=locked_call.id,
                            storage_backend=storage.backend_name(),
                            object_key=obj_key,
                            mime_type=rec_fetch.mime_type,
                            duration_seconds=locked_call.duration_seconds,
                            file_size_bytes=len(rec_fetch.audio_bytes),
                            availability_status="available",
                            provider_source_ref=event.recording_source_url,
                        )
                    )
                except Exception:
                    db.add(
                        CallRecording(
                            organization_id=locked_call.organization_id,
                            branch_id=locked_call.branch_id,
                            call_id=locked_call.id,
                            storage_backend="local",
                            object_key="",
                            mime_type="audio/wav",
                            duration_seconds=locked_call.duration_seconds,
                            file_size_bytes=0,
                            availability_status="failed",
                            provider_source_ref=event.recording_source_url,
                        )
                    )

    if transition_applied and target_status == "completed" and locked_call.is_ai_call:
        from app.integrations.ai.sarvam import generate_simulated_transcript
        from app.services.ai_call_service import finalize_ai_call

        ai_lead = (
            await db.execute(select(Lead).where(Lead.id == locked_call.lead_id))
            if locked_call.lead_id
            else None
        )
        lead_obj = ai_lead.scalar_one_or_none() if ai_lead is not None else None
        cust_name = "Lead"
        if lead_obj:
            cust_obj = (
                await db.execute(select(Customer).where(Customer.id == lead_obj.customer_id))
            ).scalar_one_or_none()
            if cust_obj:
                cust_name = cust_obj.full_name
        raw_transcript = str(
            event.raw_payload.get("Transcript")
            or event.raw_payload.get("transcript")
            or locked_call.ai_transcript
            or generate_simulated_transcript(
                lead_name=cust_name,
                goal=lead_obj.goal if lead_obj else None,
            )
        )
        await finalize_ai_call(
            db,
            call=locked_call,
            lead=lead_obj,
            customer_name=cust_name,
            transcript=raw_transcript,
            recording_ref=locked_call.recording_url or event.recording_source_url,
            actor_user_id=locked_call.employee_user_id,
        )
    else:
        await db.commit()

    if transition_applied:
        ws_event = "call.answered" if target_status == "connected" else f"call.{target_status}"
        await _publish_call_event_safe(
            organization_id=locked_call.organization_id,
            branch_id=locked_call.branch_id,
            team_id=locked_call.team_id,
            user_id=locked_call.employee_user_id,
            event_type=ws_event,
            call=locked_call,
        )

    return {
        "status": "processed",
        "call_id": locked_call.id,
        "call_status": locked_call.status,
    }


async def simulate_call_event(
    db: AsyncSession,
    actor: ActorContext,
    call_id: str,
    payload: CallSimulateEventRequest,
) -> CallResponse:
    stmt = apply_tenant_scope(
        select(Call).where(Call.id == call_id),
        Call,
        actor,
        owner_column="employee_user_id",
    )
    call = (await db.execute(stmt)).scalar_one_or_none()
    if not call:
        raise NotFoundError("Call not found in scope")
    if call.provider != "simulator":
        raise ValidationDomainError("Simulation events are only allowed for simulator calls")

    cfg = (
        await db.execute(select(TelephonyConfig).where(TelephonyConfig.organization_id == call.organization_id))
    ).scalar_one()
    if not get_settings().ALLOW_SIMULATED_TELEPHONY or cfg.provider_type != "simulator":
        raise ForbiddenError("Simulation events are disabled when simulator provider is not active")
    provider = get_telephony_provider(cfg)
    event = provider.process_status_callback(
        {
            "CallSid": call.provider_call_id or call.id,
            "Status": payload.status,
            "ConversationDuration": payload.duration_seconds,
            "Direction": call.direction,
            "DateUpdated": utc_now().isoformat(),
        },
        {},
        {},
    )
    await apply_normalized_call_event(db, call=call, event=event)
    refreshed = (await db.execute(select(Call).where(Call.id == call.id))).scalar_one()
    return await _serialize_call(db, refreshed)


def _validate_webhook_ip(client_ip: str | None) -> None:
    allowed = get_settings().exotel_allowed_ip_list
    if not allowed:
        return
    if not client_ip:
        raise ForbiddenError("Client IP missing for webhook allowlist check")
    try:
        addr = ip_address(client_ip)
    except ValueError as exc:
        raise ForbiddenError("Invalid webhook client IP") from exc
    for cidr in allowed:
        if addr in ip_network(cidr, strict=False):
            return
    raise ForbiddenError("Webhook source IP not in allowlist")


async def handle_exotel_status_webhook(
    db: AsyncSession,
    *,
    payload: Mapping[str, Any],
    headers: Mapping[str, str],
    query_params: Mapping[str, str],
    client_ip: str | None,
) -> dict[str, Any]:
    _validate_webhook_ip(client_ip)
    token = query_params.get("token") or headers.get("x-webhook-token") or ""
    if not token:
        raise UnauthorizedError("Missing webhook authentication token")

    call_sid = str(payload.get("CallSid") or "")
    custom_field = str(payload.get("CustomField") or "")
    if not call_sid and not custom_field:
        raise ValidationDomainError("Missing CallSid or CustomField in callback payload")

    call: Call | None = None
    if call_sid:
        call = (
            await db.execute(select(Call).where(Call.provider_call_id == call_sid).limit(1))
        ).scalar_one_or_none()
    if not call and custom_field:
        call = (
            await db.execute(select(Call).where(Call.id == custom_field).limit(1))
        ).scalar_one_or_none()
    if not call and custom_field:
        call = (
            await db.execute(
                select(Call)
                .where(Call.lead_id == custom_field, Call.is_ai_call.is_(True))
                .order_by(Call.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
    if not call:
        raise UnauthorizedError("Invalid webhook call reference or token")

    cfg = (
        await db.execute(select(TelephonyConfig).where(TelephonyConfig.organization_id == call.organization_id))
    ).scalar_one_or_none()
    if not cfg or not cfg.webhook_token_encrypted:
        raise UnauthorizedError("Invalid webhook call reference or token")

    expected = decrypt_secret(cfg.webhook_token_encrypted, associated_data=_aad(call.organization_id))
    if not constant_time_equals(token, expected):
        raise UnauthorizedError("Invalid webhook call reference or token")

    provider = get_telephony_provider(cfg)
    event = provider.process_status_callback(payload, headers, query_params)
    return await apply_normalized_call_event(db, call=call, event=event)


async def resolve_incoming_call_route(
    db: AsyncSession,
    *,
    to_number: str,
    caller_number: str,
    provider_call_id: str,
    token: str | None,
    require_token: bool = True,
    client_ip: str | None = None,
) -> tuple[int, str, Call | None]:
    if require_token:
        _validate_webhook_ip(client_ip)
    to_e164 = normalize_e164(to_number)
    from_e164 = normalize_e164(caller_number)

    in_num = (
        await db.execute(
            select(TelephonyNumber).where(
                TelephonyNumber.phone_e164 == to_e164,
                TelephonyNumber.direction == "incoming",
                TelephonyNumber.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if not in_num:
        raise NotFoundError("Active incoming virtual number not found")

    cfg = (
        await db.execute(select(TelephonyConfig).where(TelephonyConfig.id == in_num.telephony_config_id))
    ).scalar_one()
    if require_token:
        if not token or not cfg.webhook_token_encrypted:
            raise UnauthorizedError("Missing webhook token")
        expected = decrypt_secret(cfg.webhook_token_encrypted, associated_data=_aad(cfg.organization_id))
        if not constant_time_equals(token, expected):
            raise UnauthorizedError("Invalid webhook token")

    # Idempotent handling if Exotel retries incoming-route for the same CallSid
    existing_call = (
        await db.execute(select(Call).where(Call.provider_call_id == provider_call_id).limit(1))
    ).scalar_one_or_none()
    if existing_call:
        return 200, existing_call.to_e164, existing_call

    customer = (
        await db.execute(
            select(Customer).where(
                Customer.organization_id == cfg.organization_id,
                Customer.phone_e164 == from_e164,
            )
        )
    ).scalar_one_or_none()

    # Check if customer has an existing lead with an assigned available employee
    target_emp: EmployeeProfile | None = None
    target_lead: Lead | None = None
    if customer:
        lead_row = (
            await db.execute(
                select(Lead)
                .where(Lead.organization_id == cfg.organization_id, Lead.customer_id == customer.id)
                .order_by(Lead.updated_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if lead_row:
            target_lead = lead_row
            if lead_row.assigned_to_user_id:
                target_emp = (
                    await db.execute(
                        select(EmployeeProfile)
                        .join(User, EmployeeProfile.user_id == User.id)
                        .where(
                            EmployeeProfile.user_id == lead_row.assigned_to_user_id,
                            EmployeeProfile.availability_status == "available",
                            User.is_active.is_(True),
                        )
                    )
                ).scalar_one_or_none()

    if not target_emp:
        fallback_stmt = (
            select(EmployeeProfile)
            .join(User, EmployeeProfile.user_id == User.id)
            .where(
                EmployeeProfile.organization_id == cfg.organization_id,
                EmployeeProfile.availability_status == "available",
                User.is_active.is_(True),
            )
        )
        # Keep branch isolation: if matched to a branch lead, only route within that branch
        if target_lead:
            fallback_stmt = fallback_stmt.where(EmployeeProfile.branch_id == target_lead.branch_id)
        target_emp = (
            await db.execute(
                fallback_stmt.order_by(EmployeeProfile.last_call_assigned_at.asc()).limit(1)
            )
        ).scalar_one_or_none()

    provider = get_telephony_provider(cfg)
    if not target_emp:
        res = await provider.configure_or_resolve_incoming_route(
            IncomingRouteRequest(
                organization_id=cfg.organization_id,
                provider_call_id=provider_call_id,
                caller_e164=from_e164,
                incoming_virtual_number_e164=to_e164,
                candidate_agent_phones=[],
            )
        )
        return res.http_status, res.plain_text_body, None

    now = utc_now()
    target_emp.last_call_assigned_at = now

    call = Call(
        organization_id=cfg.organization_id,
        branch_id=target_lead.branch_id if target_lead else target_emp.branch_id,
        team_id=target_lead.team_id if target_lead else None,
        lead_id=target_lead.id if target_lead else None,
        customer_id=customer.id if customer else None,
        employee_user_id=target_emp.user_id,
        telephony_number_id=in_num.id,
        direction="incoming",
        provider=cfg.provider_type,
        provider_call_id=provider_call_id,
        from_e164=from_e164,
        to_e164=target_emp.phone_e164,
        caller_id_e164=in_num.phone_e164,
        status="ringing",
        started_at=now,
        disposition_required=False,
        disposition_status="not_required",
    )
    db.add(call)
    await db.commit()

    await _publish_call_event_safe(
        organization_id=call.organization_id,
        branch_id=call.branch_id,
        team_id=call.team_id,
        user_id=call.employee_user_id,
        event_type="call.ringing",
        call=call,
    )

    res = await provider.configure_or_resolve_incoming_route(
        IncomingRouteRequest(
            organization_id=cfg.organization_id,
            provider_call_id=provider_call_id,
            caller_e164=from_e164,
            incoming_virtual_number_e164=to_e164,
            candidate_agent_phones=[target_emp.phone_e164],
        )
    )
    return res.http_status, res.plain_text_body, call


async def simulate_incoming_call(
    db: AsyncSession, actor: ActorContext, caller_phone: str
) -> CallResponse:
    cfg, in_num, _ = await _get_org_two_numbers(db, actor.organization_id)
    if not get_settings().ALLOW_SIMULATED_TELEPHONY or cfg.provider_type != "simulator":
        raise ForbiddenError("Simulated incoming calls are disabled when simulator provider is not active")
    provider_call_id = f"sim_in_{new_uuid()}"
    status_code, _, call = await resolve_incoming_call_route(
        db,
        to_number=in_num.phone_e164,
        caller_number=caller_phone,
        provider_call_id=provider_call_id,
        token=None,
        require_token=False,
    )
    if status_code != 200 or not call:
        raise ValidationDomainError("No available employee endpoints to route simulated incoming call")
    return await _serialize_call(db, call)


async def list_calls(
    db: AsyncSession,
    actor: ActorContext,
    *,
    direction: str | None = None,
    status: str | None = None,
    branch_id: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> PaginatedCallsResponse:
    base_stmt = apply_tenant_scope(
        select(Call),
        Call,
        actor,
        owner_column="employee_user_id",
    )
    if branch_id and actor.role == ROLE_SUPER_ADMIN:
        base_stmt = base_stmt.where(Call.branch_id == branch_id)
    if direction:
        base_stmt = base_stmt.where(Call.direction == direction)
    if status:
        base_stmt = base_stmt.where(Call.status == status)

    total = int((await db.execute(select(func.count()).select_from(base_stmt.subquery()))).scalar_one())
    data_stmt = (
        base_stmt.add_columns(
            Customer.full_name,
            User.full_name,
            CallRecording.id,
            CallDisposition,
        )
        .outerjoin(Customer, Call.customer_id == Customer.id)
        .outerjoin(User, Call.employee_user_id == User.id)
        .outerjoin(
            CallRecording,
            (CallRecording.call_id == Call.id) & (CallRecording.availability_status == "available"),
        )
        .outerjoin(CallDisposition, CallDisposition.call_id == Call.id)
        .order_by(Call.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(data_stmt)).all()
    include_rec_url = (
        actor.role in (ROLE_SUPER_ADMIN, ROLE_BRANCH_ADMIN)
        and actor.recording_access_authorized
        and "recordings:read" in actor.permissions
    )
    items = [
        _build_call_response(
            call,
            cust_name,
            emp_name,
            rec_id is not None,
            disp,
            include_recording_url=include_rec_url,
        )
        for call, cust_name, emp_name, rec_id, disp in rows
    ]
    return PaginatedCallsResponse(items=items, total=total, page=page, page_size=page_size)


async def get_call_detail(db: AsyncSession, actor: ActorContext, call_id: str) -> CallDetailResponse:
    stmt = apply_tenant_scope(
        select(Call).where(Call.id == call_id),
        Call,
        actor,
        owner_column="employee_user_id",
    )
    call = (await db.execute(stmt)).scalar_one_or_none()
    if not call:
        raise NotFoundError("Call not found in scope")

    include_rec_url = (
        actor.role in (ROLE_SUPER_ADMIN, ROLE_BRANCH_ADMIN)
        and actor.recording_access_authorized
        and "recordings:read" in actor.permissions
    )
    base = await _serialize_call(db, call, include_recording_url=include_rec_url)
    legs = (
        await db.execute(select(CallLeg).where(CallLeg.call_id == call.id))
    ).scalars().all()
    events = (
        await db.execute(
            select(CallEvent).where(CallEvent.call_id == call.id).order_by(CallEvent.created_at.asc())
        )
    ).scalars().all()
    return CallDetailResponse(
        **base.model_dump(),
        legs=[
            CallLegResponse(
                id=l.id,
                leg_type=l.leg_type,
                party_e164=l.party_e164,
                status=l.status,
                duration_seconds=l.duration_seconds,
            )
            for l in legs
        ],
        events=[
            CallEventResponse(
                id=e.id,
                event_type=e.event_type,
                provider=e.provider,
                created_at=e.created_at,
            )
            for e in events
        ],
    )


async def submit_disposition(
    db: AsyncSession, actor: ActorContext, call_id: str, payload: DispositionCreateRequest
) -> CallResponse:
    stmt = apply_tenant_scope(
        select(Call).where(Call.id == call_id),
        Call,
        actor,
        owner_column="employee_user_id",
    )
    call = (await db.execute(stmt)).scalar_one_or_none()
    if not call:
        raise ForbiddenError("Cannot save disposition for a call outside your scope")

    if actor.role == ROLE_EMPLOYEE and call.employee_user_id != actor.user_id:
        raise ForbiddenError("Employees may only save dispositions on their own calls")

    if call.status != "completed":
        raise ValidationDomainError("Disposition can only be saved after a call is completed")
    if payload.satisfaction_score is not None and call.duration_seconds <= 0:
        raise ValidationDomainError("Satisfaction score is only allowed on connected completed calls")

    existing = (
        await db.execute(select(CallDisposition).where(CallDisposition.call_id == call.id))
    ).scalar_one_or_none()
    if existing and not existing.is_ai_auto_filled:
        raise ConflictError("Disposition has already been recorded for this call")

    followup_dt = payload.follow_up.due_at if payload.follow_up else None
    if followup_dt and followup_dt.tzinfo is None:
        followup_dt = followup_dt.replace(tzinfo=UTC)

    if existing:
        existing.disposition = payload.disposition
        existing.satisfaction_score = payload.satisfaction_score
        existing.summary = payload.summary
        existing.notes = payload.notes
        existing.submitted_by_user_id = actor.user_id
        if followup_dt is not None:
            existing.followup_at = followup_dt
    else:
        disp = CallDisposition(
            organization_id=call.organization_id,
            branch_id=call.branch_id,
            call_id=call.id,
            lead_id=call.lead_id,
            submitted_by_user_id=actor.user_id,
            disposition=payload.disposition,
            satisfaction_score=payload.satisfaction_score,
            summary=payload.summary,
            notes=payload.notes,
            followup_at=followup_dt,
        )
        db.add(disp)
    call.disposition_status = "completed"
    call.disposition_required = False

    if call.lead_id:
        lead = (await db.execute(select(Lead).where(Lead.id == call.lead_id))).scalar_one_or_none()
        if lead:
            new_lead_status = DISPOSITION_TO_LEAD_STATUS[payload.disposition]
            lead.status = new_lead_status
            if new_lead_status == "Converted":
                lead.converted_at = utc_now()
            if new_lead_status in ("Converted", "Not Interested", "Lost"):
                from app.services.routing_service import drain_queued_leads_for_branch

                await drain_queued_leads_for_branch(db, call.organization_id, call.branch_id)
            db.add(
                LeadActivity(
                    organization_id=call.organization_id,
                    branch_id=call.branch_id,
                    lead_id=lead.id,
                    customer_id=lead.customer_id,
                    actor_user_id=actor.user_id,
                    activity_type="disposition_saved",
                    summary=f"Call disposition: {payload.disposition}",
                    metadata_json={"call_id": call.id, "disposition": payload.disposition},
                )
            )

            if payload.follow_up:
                due_utc = payload.follow_up.due_at
                if due_utc.tzinfo is None:
                    due_utc = due_utc.replace(tzinfo=UTC)
                fu = FollowUp(
                    organization_id=call.organization_id,
                    branch_id=call.branch_id,
                    team_id=call.team_id,
                    lead_id=lead.id,
                    customer_id=lead.customer_id,
                    assigned_to_user_id=call.employee_user_id or actor.user_id,
                    created_by_user_id=actor.user_id,
                    title=payload.follow_up.title,
                    notes=payload.follow_up.notes,
                    due_at=due_utc,
                    status="Pending",
                )
                db.add(fu)
                db.add(
                    LeadActivity(
                        organization_id=call.organization_id,
                        branch_id=call.branch_id,
                        lead_id=lead.id,
                        customer_id=lead.customer_id,
                        actor_user_id=actor.user_id,
                        activity_type="followup_scheduled",
                        summary=f"Follow-up scheduled: {payload.follow_up.title}",
                    )
                )

    await db.commit()
    return await _serialize_call(db, call)


async def issue_recording_access_url(
    db: AsyncSession, actor: ActorContext, call_id: str
) -> RecordingAccessUrlResponse:
    # Hard defense-in-depth: employees and team leaders are ALWAYS denied recording access
    if actor.role in (ROLE_EMPLOYEE, ROLE_TEAM_LEADER):
        raise ForbiddenError("Employees and Team Leaders are prohibited from accessing recordings")
    if "recordings:read" not in actor.permissions or not actor.recording_access_authorized:
        raise ForbiddenError("Recording access is not authorized for your account")

    stmt = apply_tenant_scope(
        select(Call).where(Call.id == call_id),
        Call,
        actor,
        owner_column="employee_user_id",
    )
    call = (await db.execute(stmt)).scalar_one_or_none()
    if not call:
        raise NotFoundError("Call not found in scope")

    rec = (
        await db.execute(
            select(CallRecording).where(
                CallRecording.call_id == call.id,
                CallRecording.availability_status == "available",
            )
        )
    ).scalar_one_or_none()
    if not rec:
        raise NotFoundError("Recording not available for this call")

    token = create_signed_recording_token(
        call_id=call.id,
        organization_id=call.organization_id,
        actor_user_id=actor.user_id,
        ttl_seconds=60,
    )
    await write_audit_log(
        db,
        organization_id=actor.organization_id,
        branch_id=call.branch_id,
        actor_user_id=actor.user_id,
        action="recording.accessed",
        resource_type="call_recording",
        resource_id=rec.id,
        ip_address=actor.ip_address,
        metadata={"call_id": call.id},
    )
    await db.commit()

    return RecordingAccessUrlResponse(
        call_id=call.id,
        stream_url=f"/api/v1/recordings/stream/{token}",
        expires_in_seconds=60,
        mime_type=rec.mime_type,
    )


async def stream_recording_bytes(db: AsyncSession, token: str) -> tuple[bytes, str]:
    from app.models.auth import Role

    claims = verify_signed_recording_token(token)
    call_id = claims["call_id"]
    org_id = claims["org"]
    actor_uid = claims["uid"]

    row = (
        await db.execute(
            select(User, Role.name)
            .join(Role, User.role_id == Role.id)
            .where(User.id == actor_uid, User.organization_id == org_id)
        )
    ).first()
    if not row:
        raise ForbiddenError("Recording access revoked")
    user, role_name = row
    if (
        not user.is_active
        or not user.recording_access_authorized
        or role_name not in (ROLE_SUPER_ADMIN, ROLE_BRANCH_ADMIN)
    ):
        raise ForbiddenError("Recording access revoked")

    rec_row = (
        await db.execute(
            select(CallRecording, Call.provider)
            .join(Call, CallRecording.call_id == Call.id)
            .where(
                CallRecording.call_id == call_id,
                CallRecording.organization_id == org_id,
                CallRecording.availability_status == "available",
            )
        )
    ).first()
    if not rec_row:
        raise NotFoundError("Recording not found")
    rec, call_provider = rec_row
    if role_name == ROLE_BRANCH_ADMIN and rec.branch_id != user.branch_id:
        raise ForbiddenError("Cross-branch recording access denied")

    storage = get_recording_storage()
    try:
        data = storage.get_bytes(rec.object_key)
    except Exception as exc:
        if call_provider != "simulator":
            raise NotFoundError("Recording media unavailable in storage") from exc
        from app.integrations.telephony.simulator import generate_synthetic_wav

        data = generate_synthetic_wav(duration_seconds=2)
    return data, rec.mime_type
