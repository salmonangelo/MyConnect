from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorContext, require_permissions
from app.core.database import get_db
from app.schemas.operations import (
    AuditLogResponse,
    FollowUpCreate,
    FollowUpReassignRequest,
    FollowUpResponse,
    FollowUpUpdate,
    NotificationResponse,
)
from app.services import followup_service

router = APIRouter(tags=["operations"])


@router.get("/follow-ups", response_model=list[FollowUpResponse])
async def list_followups(
    status: str | None = Query(default=None),
    branch_id: str | None = Query(default=None),
    actor: ActorContext = Depends(require_permissions("followups:read")),
    db: AsyncSession = Depends(get_db),
):
    return await followup_service.list_followups(db, actor, status=status, branch_id=branch_id)


@router.post("/follow-ups", response_model=FollowUpResponse, status_code=201)
async def create_followup(
    payload: FollowUpCreate,
    actor: ActorContext = Depends(require_permissions("followups:manage")),
    db: AsyncSession = Depends(get_db),
):
    return await followup_service.create_followup(db, actor, payload)


@router.patch("/follow-ups/{followup_id}", response_model=FollowUpResponse)
async def update_followup(
    followup_id: str,
    payload: FollowUpUpdate,
    actor: ActorContext = Depends(require_permissions("followups:manage")),
    db: AsyncSession = Depends(get_db),
):
    return await followup_service.update_followup(db, actor, followup_id, payload)


@router.post("/follow-ups/{followup_id}/complete", response_model=FollowUpResponse)
async def complete_followup(
    followup_id: str,
    actor: ActorContext = Depends(require_permissions("followups:manage")),
    db: AsyncSession = Depends(get_db),
):
    return await followup_service.complete_followup(db, actor, followup_id)


@router.post("/follow-ups/{followup_id}/reassign", response_model=FollowUpResponse)
async def reassign_followup(
    followup_id: str,
    payload: FollowUpReassignRequest,
    actor: ActorContext = Depends(require_permissions("followups:manage")),
    db: AsyncSession = Depends(get_db),
):
    return await followup_service.reassign_followup(
        db, actor, followup_id, payload.assigned_to_user_id
    )


@router.get("/notifications", response_model=list[NotificationResponse])
async def list_notifications(
    actor: ActorContext = Depends(require_permissions("followups:read")),
    db: AsyncSession = Depends(get_db),
):
    return await followup_service.list_notifications(db, actor)


@router.post("/notifications/{notification_id}/read")
async def mark_notification_read(
    notification_id: str,
    actor: ActorContext = Depends(require_permissions("followups:read")),
    db: AsyncSession = Depends(get_db),
):
    return await followup_service.mark_notification_read(db, actor, notification_id)


@router.post("/notifications/read-all")
async def mark_all_notifications_read(
    actor: ActorContext = Depends(require_permissions("followups:read")),
    db: AsyncSession = Depends(get_db),
):
    return await followup_service.mark_all_notifications_read(db, actor)


@router.get("/audit-logs", response_model=list[AuditLogResponse])
async def list_audit_logs(
    action: str | None = Query(default=None),
    actor: ActorContext = Depends(require_permissions("audit_logs:read")),
    db: AsyncSession = Depends(get_db),
):
    return await followup_service.list_audit_logs(db, actor, action=action)
