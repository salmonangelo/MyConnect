from typing import Any

from sqlalchemy import Select, false

from app.api.deps import ActorContext
from app.core.errors import ForbiddenError
from app.core.permissions import (
    ROLE_BRANCH_ADMIN,
    ROLE_EMPLOYEE,
    ROLE_SUPER_ADMIN,
    ROLE_TEAM_LEADER,
)


def apply_tenant_scope(
    stmt: Select[Any],
    model: type[Any],
    actor: ActorContext,
    *,
    owner_column: str = "assigned_to_user_id",
) -> Select[Any]:
    """Force organization, branch, team, or personal scoping from validated ActorContext."""
    stmt = stmt.where(model.organization_id == actor.organization_id)

    if actor.role == ROLE_SUPER_ADMIN:
        return stmt

    if actor.role == ROLE_BRANCH_ADMIN:
        if not actor.branch_id or not hasattr(model, "branch_id"):
            return stmt.where(false())
        return stmt.where(model.branch_id == actor.branch_id)

    if actor.role == ROLE_TEAM_LEADER:
        if not actor.branch_id:
            return stmt.where(false())
        if hasattr(model, "branch_id"):
            stmt = stmt.where(model.branch_id == actor.branch_id)
        if hasattr(model, "team_id"):
            if actor.team_ids:
                return stmt.where(model.team_id.in_(actor.team_ids))
            if hasattr(model, owner_column):
                return stmt.where(getattr(model, owner_column) == actor.user_id)
            return stmt.where(false())
        return stmt

    if actor.role == ROLE_EMPLOYEE:
        if hasattr(model, "branch_id") and actor.branch_id:
            stmt = stmt.where(model.branch_id == actor.branch_id)
        if hasattr(model, owner_column):
            return stmt.where(getattr(model, owner_column) == actor.user_id)
        return stmt.where(false())

    return stmt.where(false())


def resolve_branch_id_for_write(actor: ActorContext, requested_branch_id: str | None) -> str:
    """Never trust frontend-supplied branch_id for non-super-admin roles."""
    if actor.role == ROLE_SUPER_ADMIN:
        if not requested_branch_id:
            raise ForbiddenError("branch_id is required for Super Admin scoped write")
        return requested_branch_id
    if not actor.branch_id:
        raise ForbiddenError("User is not bound to a branch")
    if requested_branch_id and requested_branch_id != actor.branch_id:
        raise ForbiddenError("Cross-branch write denied")
    return actor.branch_id
