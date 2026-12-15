from datetime import UTC, datetime
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorContext
from app.core.config import get_settings
from app.core.crypto import decrypt_secret
from app.core.errors import ConflictError, NotFoundError, ValidationDomainError
from app.core.logging import get_logger
from app.core.security import hash_password_sync  # noqa: F401
from app.core.storage import get_recording_storage
from app.integrations.ai.sarvam import (
    build_ai_call_prompt,
    extract_fields_with_sarvam,
    generate_simulated_transcript,
    parse_preferred_callback_time,
)
from app.integrations.telephony.exotel import ExotelProvider
from app.integrations.telephony.simulator import generate_synthetic_wav
from app.models.auth import EmployeeProfile, Role, User
from app.models.base import new_uuid, utc_now
from app.models.crm import Customer, Lead, LeadActivity
from app.models.operations import FollowUp
from app.models.organization import Branch
from app.models.telephony import (
    Call,
    CallDisposition,
    CallLeg,
    CallRecording,
    TelephonyConfig,
)
from app.schemas.telephony import AICallInitiateResponse
from app.services.audit_service import write_audit_log
from app.services.crm_service import get_lead_in_scope
from app.services.realtime_service import publish_event
from app.services.routing_service import drain_queued_leads_for_branch
from app.services.telephony_service import _aad, _get_org_two_numbers

logger = get_logger(__name__)


async def _publish_ai_events_safe(
    *,
    organization_id: str,
    branch_id: str,
    team_id: str | None,
    user_id: str | None,
    event_type: str,
    payload: dict[str, Any],
) -> None:
    try:
        await publish_event(
            organization_id=organization_id,
            branch_id=branch_id,
            team_id=team_id,
            user_id=user_id,
            event_type=event_type,
            payload=payload,
        )
    except Exception as exc:
        logger.warning("ai_ws_publish_skipped", event_type=event_type, error=str(exc))


async def _resolve_submitter_user_id(
    db: AsyncSession,
    *,
    org_id: str,
    branch_id: str,
    preferred_user_id: str | None,
) -> str:
    if preferred_user_id:
        return preferred_user_id
    fallback_user = (
        await db.execute(
            select(User.id)
            .where(
                User.organization_id == org_id,
                User.branch_id == branch_id,
                User.is_active.is_(True),
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if fallback_user:
        return fallback_user
    org_admin = (
        await db.execute(
            select(User.id)
            .join(Role, User.role_id == Role.id)
            .where(User.organization_id == org_id, User.is_active.is_(True))
            .limit(1)
        )
    ).scalar_one()
    return org_admin


async def finalize_ai_call(
    db: AsyncSession,
    *,
    call: Call,
    lead: Lead | None,
    customer_name: str,
    transcript: str,
    recording_ref: str | None = None,
    actor_user_id: str | None = None,
) -> dict[str, Any]:
    """Extract structured disposition fields, update CRM, clear lock, drain queue, and emit events."""
    now = utc_now()
    extracted = await extract_fields_with_sarvam(
        transcript,
        default_goal=lead.goal if lead else None,
        reference_dt=now,
    )
    interest_level: int = int(extracted["interest_level"])
    suggested_disposition: str = str(extracted["suggested_disposition"])
    mapped_lead_status: str = str(extracted["lead_status"])
    notes: str = str(extracted["notes"])
    goal_confirmed: str = str(extracted["goal_confirmed"])

    callback_dt: datetime | None = None
    if extracted.get("preferred_callback_time"):
        try:
            callback_dt = datetime.fromisoformat(str(extracted["preferred_callback_time"]))
            if callback_dt.tzinfo is None:
                callback_dt = callback_dt.replace(tzinfo=UTC)
        except ValueError:
            callback_dt = parse_preferred_callback_time(transcript, reference_dt=now)

    call.is_ai_call = True
    call.ai_transcript = transcript
    call.ai_extracted_json = extracted
    if recording_ref and not call.recording_url:
        call.recording_url = recording_ref
    call.status = "completed"
    if call.answered_at is None:
        call.answered_at = now
    if call.ended_at is None:
        call.ended_at = now
    if call.duration_seconds <= 0:
        call.duration_seconds = 38
    call.disposition_required = False
    call.disposition_status = "completed"

    submitter_id = await _resolve_submitter_user_id(
        db,
        org_id=call.organization_id,
        branch_id=call.branch_id,
        preferred_user_id=actor_user_id or call.employee_user_id,
    )

    existing_disp = (
        await db.execute(select(CallDisposition).where(CallDisposition.call_id == call.id))
    ).scalar_one_or_none()
    if existing_disp:
        existing_disp.disposition = suggested_disposition
        existing_disp.satisfaction_score = interest_level
        existing_disp.summary = f"AI confirmed goal: {goal_confirmed}"
        existing_disp.notes = notes
        existing_disp.is_ai_auto_filled = True
        existing_disp.followup_at = callback_dt
        disp = existing_disp
    else:
        disp = CallDisposition(
            organization_id=call.organization_id,
            branch_id=call.branch_id,
            call_id=call.id,
            lead_id=call.lead_id,
            submitted_by_user_id=submitter_id,
            disposition=suggested_disposition,
            satisfaction_score=interest_level,
            summary=f"AI confirmed goal: {goal_confirmed}",
            notes=notes,
            is_ai_auto_filled=True,
            followup_at=callback_dt,
        )
        db.add(disp)
        await db.flush()

    if lead:
        lead.status = mapped_lead_status
        lead.last_contacted_at = now
        if lead.first_called_at is None:
            lead.first_called_at = now

        if callback_dt is not None:
            fu = FollowUp(
                organization_id=call.organization_id,
                branch_id=call.branch_id,
                team_id=call.team_id or lead.team_id,
                lead_id=lead.id,
                customer_id=lead.customer_id,
                assigned_to_user_id=call.employee_user_id or submitter_id,
                created_by_user_id=submitter_id,
                title=f"AI Callback — {goal_confirmed}",
                notes=notes,
                due_at=callback_dt,
                status="Pending",
            )
            db.add(fu)

        db.add(
            LeadActivity(
                organization_id=call.organization_id,
                branch_id=call.branch_id,
                lead_id=lead.id,
                customer_id=lead.customer_id,
                actor_user_id=submitter_id,
                activity_type="ai_call_completed",
                summary="AI call completed — disposition auto-filled",
                metadata_json={
                    "call_id": call.id,
                    "disposition_id": disp.id,
                    "is_ai_call": True,
                    "interest_level": interest_level,
                    "disposition": suggested_disposition,
                },
            )
        )

    await write_audit_log(
        db,
        organization_id=call.organization_id,
        branch_id=call.branch_id,
        actor_user_id=submitter_id,
        action="call.ai_completed",
        resource_type="call",
        resource_id=call.id,
        metadata={
            "is_ai_call": True,
            "lead_id": call.lead_id,
            "interest_level": interest_level,
            "disposition": suggested_disposition,
            "recording_saved": bool(call.recording_url),
        },
    )

    await drain_queued_leads_for_branch(db, call.organization_id, call.branch_id)
    await db.commit()

    await _publish_ai_events_safe(
        organization_id=call.organization_id,
        branch_id=call.branch_id,
        team_id=call.team_id,
        user_id=call.employee_user_id,
        event_type="call.ai_completed",
        payload={
            "call_id": call.id,
            "lead_id": call.lead_id,
            "customer_name": customer_name,
            "provider": call.provider,
            "duration_seconds": call.duration_seconds,
            "disposition_status": call.disposition_status,
            "recording_saved": bool(call.recording_url),
            "extracted": extracted,
            "transcript": transcript,
            "followup_at": callback_dt.isoformat() if callback_dt else None,
        },
    )
    await _publish_ai_events_safe(
        organization_id=call.organization_id,
        branch_id=call.branch_id,
        team_id=call.team_id,
        user_id=call.employee_user_id,
        event_type="disposition.auto_filled",
        payload={
            "call_id": call.id,
            "lead_id": call.lead_id,
            "disposition_id": disp.id,
            "disposition": disp.disposition,
            "satisfaction_score": disp.satisfaction_score,
            "notes": disp.notes,
            "followup_at": callback_dt.isoformat() if callback_dt else None,
            "extracted": extracted,
        },
    )
    if lead:
        await _publish_ai_events_safe(
            organization_id=call.organization_id,
            branch_id=call.branch_id,
            team_id=call.team_id,
            user_id=lead.assigned_to_user_id,
            event_type="lead.updated",
            payload={
                "lead_id": lead.id,
                "status": lead.status,
                "assignment_status": lead.assignment_status,
            },
        )

    return extracted


async def _persist_simulator_recording(
    db: AsyncSession,
    *,
    org_id: str,
    branch_id: str,
    call_id: str,
    provider_call_id: str,
    duration_seconds: int,
) -> str:
    wav_bytes = generate_synthetic_wav(duration_seconds=3)
    storage = get_recording_storage()
    obj_key = f"orgs/{org_id}/calls/{call_id}/recording.wav"
    storage.put_bytes(obj_key, wav_bytes, "audio/wav")
    db.add(
        CallRecording(
            organization_id=org_id,
            branch_id=branch_id,
            call_id=call_id,
            storage_backend=storage.backend_name(),
            object_key=obj_key,
            mime_type="audio/wav",
            duration_seconds=duration_seconds,
            file_size_bytes=len(wav_bytes),
            availability_status="available",
            provider_source_ref=f"sim://ai-recording/{provider_call_id}",
        )
    )
    return obj_key


async def initiate_ai_call(
    db: AsyncSession,
    lead_id: str,
    org_id: str,
    branch_id: str,
    *,
    actor: ActorContext | None = None,
    initiated_by_user_id: str | None = None,
) -> AICallInitiateResponse:
    """Place an outbound AI call via Exotel Connect Voice AI or deterministic Simulator fallback."""
    if actor is not None:
        lead, customer = await get_lead_in_scope(db, actor, lead_id)
        caller_user_id = actor.user_id
    else:
        lead = (
            await db.execute(
                select(Lead).where(
                    Lead.id == lead_id,
                    Lead.organization_id == org_id,
                    Lead.branch_id == branch_id,
                )
            )
        ).scalar_one_or_none()
        if not lead:
            raise NotFoundError("Lead not found in scope")
        customer = (
            await db.execute(select(Customer).where(Customer.id == lead.customer_id))
        ).scalar_one()
        caller_user_id = initiated_by_user_id or lead.assigned_to_user_id

    pending_clauses = [Call.lead_id == lead.id]
    if caller_user_id:
        pending_clauses.append(Call.employee_user_id == caller_user_id)
    pending_disp_call = (
        await db.execute(
            select(Call.id)
            .where(
                Call.organization_id == org_id,
                Call.disposition_required.is_(True),
                Call.disposition_status == "pending",
                or_(*pending_clauses),
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if pending_disp_call:
        raise ConflictError(
            "Submit your pending call disposition before starting a new call",
            code="DISPOSITION_PENDING",
        )

    branch = (await db.execute(select(Branch).where(Branch.id == lead.branch_id))).scalar_one_or_none()
    cfg, _, out_num = await _get_org_two_numbers(db, org_id)
    settings = get_settings()

    emp = (
        await db.execute(select(EmployeeProfile).where(EmployeeProfile.user_id == caller_user_id))
        if caller_user_id
        else None
    )
    emp_profile = emp.scalar_one_or_none() if emp is not None else None
    from_phone = (
        emp_profile.phone_e164
        if emp_profile and emp_profile.phone_e164
        else out_num.phone_e164
    )

    ai_prompt = build_ai_call_prompt(
        lead_name=customer.full_name,
        phone=customer.phone_e164,
        goal=lead.goal,
        branch_name=branch.name if branch else None,
    )

    exotel_requested = (
        settings.TELEPHONY_PROVIDER.lower() == "exotel" or cfg.provider_type == "exotel"
    )
    exotel_sid = settings.EXOTEL_ACCOUNT_SID or cfg.exotel_account_sid or ""
    exotel_api_key = settings.EXOTEL_API_KEY or (
        decrypt_secret(cfg.exotel_api_key_encrypted, associated_data=_aad(org_id))
        if cfg.exotel_api_key_encrypted
        else ""
    )
    exotel_api_token = settings.EXOTEL_API_TOKEN or (
        decrypt_secret(cfg.exotel_api_token_encrypted, associated_data=_aad(org_id))
        if cfg.exotel_api_token_encrypted
        else ""
    )
    stream_url = settings.EXOTEL_STREAM_URL
    exotel_voice_ai_ready = bool(
        exotel_sid and exotel_api_key and exotel_api_token and stream_url and settings.EXOTEL_VOICE_AI_ENABLED
    )

    fallback_used = False
    fallback_msg: str | None = None
    can_fallback_sim = settings.APP_ENV in ("development", "test") and settings.ALLOW_SIMULATED_TELEPHONY

    if exotel_requested and not exotel_voice_ai_ready:
        if not can_fallback_sim:
            raise ValidationDomainError(
                "Exotel Connect Voice AI is not enabled on this account "
                "(requires EXOTEL_ACCOUNT_SID, EXOTEL_STREAM_URL, and EXOTEL_VOICE_AI_ENABLED=true)."
            )
        fallback_used = True
        fallback_msg = "Exotel Connect Voice AI is not enabled on this account; fell back to simulator in dev/test."

    if exotel_requested and exotel_voice_ai_ready:
        now = utc_now()
        call_id = new_uuid()
        if lead.first_called_at is None:
            lead.first_called_at = now
        call = Call(
            id=call_id,
            organization_id=org_id,
            branch_id=lead.branch_id,
            team_id=lead.team_id,
            lead_id=lead.id,
            customer_id=customer.id,
            employee_user_id=caller_user_id or lead.assigned_to_user_id,
            telephony_number_id=out_num.id,
            direction="outgoing",
            provider="exotel",
            from_e164=from_phone,
            to_e164=customer.phone_e164,
            caller_id_e164=out_num.phone_e164,
            status="queued",
            started_at=now,
            disposition_required=False,
            disposition_status="not_required",
            is_ai_call=True,
        )
        db.add(call)
        db.add_all(
            [
                CallLeg(
                    organization_id=org_id,
                    call_id=call_id,
                    leg_type="agent",
                    party_e164=from_phone,
                    status="queued",
                    started_at=now,
                ),
                CallLeg(
                    organization_id=org_id,
                    call_id=call_id,
                    leg_type="customer",
                    party_e164=customer.phone_e164,
                    status="queued",
                    started_at=now,
                ),
            ]
        )
        await db.commit()

        webhook_tok = decrypt_secret(cfg.webhook_token_encrypted, associated_data=_aad(org_id))
        callback_url = f"{settings.PUBLIC_BASE_URL}/api/v1/telephony/webhooks/exotel/status?token={webhook_tok}"
        provider = ExotelProvider(
            account_sid=exotel_sid,
            api_key=exotel_api_key,
            api_token=exotel_api_token,
            region=settings.EXOTEL_REGION or cfg.exotel_region,
            subdomain=cfg.exotel_subdomain,
        )
        try:
            res = await provider.initiate_voice_ai_call(
                from_e164=from_phone,
                to_e164=customer.phone_e164,
                caller_id_e164=out_num.phone_e164,
                stream_url=stream_url,
                status_callback_url=callback_url,
                custom_field=lead.id,
                recording_enabled=True,
                recording_channels=cfg.recording_channels,
            )
            call.provider_call_id = res.provider_call_id
            call.status = res.initial_status or "ringing"
            db.add(
                LeadActivity(
                    organization_id=org_id,
                    branch_id=lead.branch_id,
                    lead_id=lead.id,
                    customer_id=customer.id,
                    actor_user_id=caller_user_id,
                    activity_type="ai_call_initiated",
                    summary=f"Initiated Exotel Voice AI call ({out_num.phone_e164})",
                    metadata_json={"call_id": call_id, "prompt": ai_prompt},
                )
            )
            await write_audit_log(
                db,
                organization_id=org_id,
                branch_id=lead.branch_id,
                actor_user_id=caller_user_id,
                action="call.ai_initiated",
                resource_type="call",
                resource_id=call_id,
                metadata={"is_ai_call": True, "lead_id": lead.id, "provider": "exotel"},
            )
            await db.commit()
            return AICallInitiateResponse(
                call_id=call.id,
                status="initiated",
                provider="exotel",
                call_status=call.status,
                disposition_status=call.disposition_status,
                recording_saved=False,
            )
        except Exception as exc:
            if not can_fallback_sim:
                call.status = "failed"
                call.ended_at = utc_now()
                await db.commit()
                raise ValidationDomainError(
                    f"Exotel Connect Voice AI call failed: {exc}"
                ) from exc
            fallback_used = True
            fallback_msg = f"Exotel Connect Voice AI unavailable ({exc}); fell back to simulator."

    # Simulator AI call path (default in dev/test or dev fallback)
    now = utc_now()
    call_id = new_uuid()
    provider_call_id = f"sim_ai_{new_uuid()}"
    if lead.first_called_at is None:
        lead.first_called_at = now

    call = Call(
        id=call_id,
        organization_id=org_id,
        branch_id=lead.branch_id,
        team_id=lead.team_id,
        lead_id=lead.id,
        customer_id=customer.id,
        employee_user_id=caller_user_id or lead.assigned_to_user_id,
        telephony_number_id=out_num.id,
        direction="outgoing",
        provider="simulator",
        provider_call_id=provider_call_id,
        from_e164=from_phone,
        to_e164=customer.phone_e164,
        caller_id_e164=out_num.phone_e164,
        status="completed",
        started_at=now,
        answered_at=now,
        ended_at=now,
        duration_seconds=38,
        disposition_required=False,
        disposition_status="pending",
        is_ai_call=True,
    )
    db.add(call)
    db.add_all(
        [
            CallLeg(
                organization_id=org_id,
                call_id=call_id,
                leg_type="agent",
                party_e164=from_phone,
                status="completed",
                started_at=now,
                answered_at=now,
                ended_at=now,
                duration_seconds=38,
            ),
            CallLeg(
                organization_id=org_id,
                call_id=call_id,
                leg_type="customer",
                party_e164=customer.phone_e164,
                status="completed",
                started_at=now,
                answered_at=now,
                ended_at=now,
                duration_seconds=38,
            ),
        ]
    )
    await db.flush()

    rec_key = await _persist_simulator_recording(
        db,
        org_id=org_id,
        branch_id=lead.branch_id,
        call_id=call_id,
        provider_call_id=provider_call_id,
        duration_seconds=38,
    )
    call.recording_url = rec_key

    transcript = generate_simulated_transcript(lead_name=customer.full_name, goal=lead.goal)
    extracted = await finalize_ai_call(
        db,
        call=call,
        lead=lead,
        customer_name=customer.full_name,
        transcript=transcript,
        recording_ref=rec_key,
        actor_user_id=caller_user_id,
    )

    return AICallInitiateResponse(
        call_id=call.id,
        status="initiated",
        provider="simulator",
        call_status=call.status,
        disposition_status=call.disposition_status,
        recording_saved=True,
        extracted=extracted,
        fallback_used=fallback_used,
        message=fallback_msg,
    )
