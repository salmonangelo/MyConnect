from sqlalchemy.ext.asyncio import AsyncSession

from app.models.operations import AuditLog


async def write_audit_log(
    db: AsyncSession,
    *,
    organization_id: str,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    actor_user_id: str | None = None,
    branch_id: str | None = None,
    status: str = "success",
    ip_address: str | None = None,
    metadata: dict | None = None,
) -> AuditLog:
    entry = AuditLog(
        organization_id=organization_id,
        branch_id=branch_id,
        actor_user_id=actor_user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        status=status,
        ip_address=ip_address,
        metadata_json=metadata,
    )
    db.add(entry)
    return entry
