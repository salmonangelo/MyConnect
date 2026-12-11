from dataclasses import dataclass
from ipaddress import ip_address, ip_network

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import and_, literal, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.permissions import ROLE_PERMISSION_MAP
from app.core.security import decode_access_token
from app.models.auth import EmployeeProfile, Permission, Role, RolePermission, User, UserSession
from app.models.organization import Organization, Team, TeamMember

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class ActorContext:
    user_id: str
    organization_id: str
    branch_id: str | None
    role: str
    permissions: frozenset[str]
    team_ids: tuple[str, ...]
    recording_access_authorized: bool
    session_id: str
    ip_address: str | None


def _is_trusted_proxy(peer_ip: str) -> bool:
    try:
        addr = ip_address(peer_ip)
    except ValueError:
        return False
    for cidr in get_settings().trusted_proxy_ip_list:
        try:
            if addr in ip_network(cidr, strict=False):
                return True
        except ValueError:
            continue
    return False


def extract_client_ip(request: Request) -> str | None:
    peer = request.client.host if request.client else None
    if peer and _is_trusted_proxy(peer):
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            candidate = forwarded.split(",")[0].strip()
            try:
                ip_address(candidate)
                return candidate
            except ValueError:
                return peer
    return peer


async def build_actor_context(
    db: AsyncSession,
    *,
    user_id: str,
    session_id: str,
    token_version: int | None = None,
    ip_address_str: str | None = None,
) -> ActorContext:
    if session_id:
        stmt = (
            select(
                User,
                Role.name,
                Organization.is_active,
                UserSession.id,
                UserSession.revoked_at,
            )
            .join(Role, User.role_id == Role.id)
            .join(Organization, User.organization_id == Organization.id)
            .outerjoin(
                UserSession,
                and_(UserSession.id == session_id, UserSession.user_id == User.id),
            )
            .where(User.id == user_id)
        )
    else:
        stmt = (
            select(
                User,
                Role.name,
                Organization.is_active,
                literal(None),
                literal(None),
            )
            .join(Role, User.role_id == Role.id)
            .join(Organization, User.organization_id == Organization.id)
            .where(User.id == user_id)
        )
    row = (await db.execute(stmt)).first()
    if not row:
        raise UnauthorizedError("Account not found")

    user, role_name, org_active, sess_id, sess_revoked_at = row
    if not user.is_active or not org_active:
        raise UnauthorizedError("Account or organization is deactivated")
    if token_version is not None and user.token_version != token_version:
        raise UnauthorizedError("Session has been revoked")

    if session_id and (sess_id is None or sess_revoked_at is not None):
        raise UnauthorizedError("Session has been logged out or revoked")

    perm_q = (
        select(literal("perm").label("kind"), Permission.key.label("val"))
        .join(RolePermission, Permission.id == RolePermission.permission_id)
        .where(RolePermission.role_id == user.role_id)
    )
    member_team_q = select(literal("team").label("kind"), TeamMember.team_id.label("val")).where(
        TeamMember.user_id == user.id
    )
    led_team_q = select(literal("team").label("kind"), Team.id.label("val")).where(
        Team.organization_id == user.organization_id,
        Team.leader_user_id == user.id,
    )
    meta_rows = (await db.execute(union_all(perm_q, member_team_q, led_team_q))).all()
    db_perms = {val for kind, val in meta_rows if kind == "perm" and val is not None}
    if not db_perms:
        db_perms = set(ROLE_PERMISSION_MAP.get(role_name, ()))

    # Hard security guard: employees and team_leaders NEVER hold recordings:read
    if role_name in ("employee", "team_leader"):
        db_perms.discard("recordings:read")
    elif not user.recording_access_authorized:
        db_perms.discard("recordings:read")

    all_teams = tuple(sorted({val for kind, val in meta_rows if kind == "team" and val is not None}))

    return ActorContext(
        user_id=user.id,
        organization_id=user.organization_id,
        branch_id=user.branch_id,
        role=role_name,
        permissions=frozenset(db_perms),
        team_ids=all_teams,
        recording_access_authorized=bool(user.recording_access_authorized),
        session_id=session_id,
        ip_address=ip_address_str,
    )


async def get_current_actor(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> ActorContext:
    if not credentials or not credentials.credentials:
        raise UnauthorizedError("Authentication required")
    payload = decode_access_token(credentials.credentials)
    return await build_actor_context(
        db,
        user_id=payload["sub"],
        session_id=payload.get("sid", ""),
        token_version=payload.get("tv"),
        ip_address_str=extract_client_ip(request),
    )


def require_permissions(*required_perms: str):
    async def _guard(actor: ActorContext = Depends(get_current_actor)) -> ActorContext:
        missing = [p for p in required_perms if p not in actor.permissions]
        if missing:
            raise ForbiddenError(f"Missing required permission: {', '.join(missing)}")
        return actor

    return _guard


def require_roles(*allowed_roles: str):
    async def _guard(actor: ActorContext = Depends(get_current_actor)) -> ActorContext:
        if actor.role not in allowed_roles:
            raise ForbiddenError("Insufficient role privileges")
        return actor

    return _guard


async def get_employee_profile(db: AsyncSession, user_id: str) -> EmployeeProfile | None:
    res = await db.execute(select(EmployeeProfile).where(EmployeeProfile.user_id == user_id))
    return res.scalar_one_or_none()
