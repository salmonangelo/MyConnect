from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorContext
from app.core.errors import ConflictError, ForbiddenError, NotFoundError, ValidationDomainError
from app.core.permissions import (
    ALL_ROLES,
    ROLE_BRANCH_ADMIN,
    ROLE_EMPLOYEE,
    ROLE_SUPER_ADMIN,
    ROLE_TEAM_LEADER,
)
from app.core.phone import normalize_e164
from app.core.security import hash_password
from app.models.auth import EmployeeProfile, Role, User, UserSession
from app.models.base import utc_now
from app.models.organization import Branch, Organization, Team, TeamMember
from app.repositories.scope import resolve_branch_id_for_write
from app.schemas.organization import (
    BranchCreate,
    BranchLoadCapUpdate,
    BranchResponse,
    BranchUpdate,
    ExtensionUpdate,
    OrganizationResponse,
    TeamCreate,
    TeamResponse,
    TeamUpdate,
    UserCreate,
    UserLoadCapUpdate,
    UserSummaryResponse,
    UserUpdate,
)
from app.services.audit_service import write_audit_log


async def get_organization(db: AsyncSession, actor: ActorContext) -> OrganizationResponse:
    org = (
        await db.execute(select(Organization).where(Organization.id == actor.organization_id))
    ).scalar_one_or_none()
    if not org:
        raise NotFoundError("Organization not found")
    return OrganizationResponse(
        id=org.id,
        name=org.name,
        slug=org.slug,
        timezone=org.timezone,
        business_hours_json=org.business_hours_json,
        is_active=org.is_active,
    )


async def list_branches(db: AsyncSession, actor: ActorContext) -> list[BranchResponse]:
    stmt = select(Branch).where(Branch.organization_id == actor.organization_id)
    if actor.role != ROLE_SUPER_ADMIN:
        if not actor.branch_id:
            return []
        stmt = stmt.where(Branch.id == actor.branch_id)
    stmt = stmt.order_by(Branch.name.asc())
    branches = (await db.execute(stmt)).scalars().all()
    return [
        BranchResponse(
            id=b.id,
            organization_id=b.organization_id,
            name=b.name,
            code=b.code,
            city=b.city,
            latitude=b.latitude,
            longitude=b.longitude,
            service_radius_km=b.service_radius_km,
            is_default_queue=b.is_default_queue,
            default_caller_load_cap=b.default_caller_load_cap,
            is_active=b.is_active,
            created_at=b.created_at,
        )
        for b in branches
    ]


async def create_branch(db: AsyncSession, actor: ActorContext, payload: BranchCreate) -> BranchResponse:
    if actor.role != ROLE_SUPER_ADMIN:
        raise ForbiddenError("Only Super Admin can create branches")

    branch = Branch(
        organization_id=actor.organization_id,
        name=payload.name.strip(),
        code=payload.code.strip().upper(),
        city=payload.city.strip() if payload.city else None,
        latitude=payload.latitude,
        longitude=payload.longitude,
        service_radius_km=payload.service_radius_km,
        is_default_queue=payload.is_default_queue,
        default_caller_load_cap=payload.default_caller_load_cap,
        is_active=True,
    )
    db.add(branch)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(f"Branch code '{branch.code}' already exists in organization") from exc

    await write_audit_log(
        db,
        organization_id=actor.organization_id,
        branch_id=branch.id,
        actor_user_id=actor.user_id,
        action="branch.created",
        resource_type="branch",
        resource_id=branch.id,
        ip_address=actor.ip_address,
        metadata={"code": branch.code, "name": branch.name},
    )
    await db.commit()
    return BranchResponse(
        id=branch.id,
        organization_id=branch.organization_id,
        name=branch.name,
        code=branch.code,
        city=branch.city,
        latitude=branch.latitude,
        longitude=branch.longitude,
        service_radius_km=branch.service_radius_km,
        is_default_queue=branch.is_default_queue,
        default_caller_load_cap=branch.default_caller_load_cap,
        is_active=branch.is_active,
        created_at=branch.created_at,
    )


async def update_branch_load_cap(
    db: AsyncSession, actor: ActorContext, branch_id: str, payload: BranchLoadCapUpdate
) -> BranchResponse:
    if actor.role not in (ROLE_SUPER_ADMIN, ROLE_BRANCH_ADMIN):
        raise ForbiddenError("Insufficient privileges to update studio load cap")
    if actor.role == ROLE_BRANCH_ADMIN and actor.branch_id != branch_id:
        raise ForbiddenError("Cannot update load cap for another studio")

    branch = (
        await db.execute(
            select(Branch).where(Branch.id == branch_id, Branch.organization_id == actor.organization_id)
        )
    ).scalar_one_or_none()
    if not branch:
        raise NotFoundError("Branch not found")

    old_cap = branch.default_caller_load_cap
    branch.default_caller_load_cap = payload.default_caller_load_cap
    await write_audit_log(
        db,
        organization_id=actor.organization_id,
        branch_id=branch.id,
        actor_user_id=actor.user_id,
        action="branch.load_cap_updated",
        resource_type="branch",
        resource_id=branch.id,
        ip_address=actor.ip_address,
        metadata={"old_cap": old_cap, "new_cap": payload.default_caller_load_cap, "reason": payload.reason},
    )
    if payload.default_caller_load_cap > old_cap:
        from app.services.routing_service import drain_queued_leads_for_branch

        await drain_queued_leads_for_branch(db, actor.organization_id, branch.id)
    await db.commit()
    return BranchResponse(
        id=branch.id,
        organization_id=branch.organization_id,
        name=branch.name,
        code=branch.code,
        city=branch.city,
        latitude=branch.latitude,
        longitude=branch.longitude,
        service_radius_km=branch.service_radius_km,
        is_default_queue=branch.is_default_queue,
        default_caller_load_cap=branch.default_caller_load_cap,
        is_active=branch.is_active,
        created_at=branch.created_at,
    )


async def update_branch(
    db: AsyncSession, actor: ActorContext, branch_id: str, payload: BranchUpdate
) -> BranchResponse:
    if actor.role != ROLE_SUPER_ADMIN:
        raise ForbiddenError("Only Super Admin can update branches")

    branch = (
        await db.execute(
            select(Branch).where(Branch.id == branch_id, Branch.organization_id == actor.organization_id)
        )
    ).scalar_one_or_none()
    if not branch:
        raise NotFoundError("Branch not found")

    if payload.name is not None:
        branch.name = payload.name.strip()
    if payload.city is not None:
        branch.city = payload.city.strip()
    if payload.is_active is not None:
        branch.is_active = payload.is_active

    await write_audit_log(
        db,
        organization_id=actor.organization_id,
        branch_id=branch.id,
        actor_user_id=actor.user_id,
        action="branch.updated",
        resource_type="branch",
        resource_id=branch.id,
        ip_address=actor.ip_address,
    )
    await db.commit()
    return BranchResponse(
        id=branch.id,
        organization_id=branch.organization_id,
        name=branch.name,
        code=branch.code,
        city=branch.city,
        latitude=branch.latitude,
        longitude=branch.longitude,
        service_radius_km=branch.service_radius_km,
        is_default_queue=branch.is_default_queue,
        default_caller_load_cap=branch.default_caller_load_cap,
        is_active=branch.is_active,
        created_at=branch.created_at,
    )


async def update_branch_load_cap(
    db: AsyncSession, actor: ActorContext, branch_id: str, payload: BranchLoadCapUpdate
) -> BranchResponse:
    if actor.role not in (ROLE_SUPER_ADMIN, ROLE_BRANCH_ADMIN):
        raise ForbiddenError("Insufficient privileges to update studio load cap")
    if actor.role == ROLE_BRANCH_ADMIN and actor.branch_id != branch_id:
        raise ForbiddenError("Cannot update load cap for another studio")

    branch = (
        await db.execute(
            select(Branch).where(Branch.id == branch_id, Branch.organization_id == actor.organization_id)
        )
    ).scalar_one_or_none()
    if not branch:
        raise NotFoundError("Branch not found")

    old_cap = branch.default_caller_load_cap
    branch.default_caller_load_cap = payload.default_caller_load_cap
    await write_audit_log(
        db,
        organization_id=actor.organization_id,
        branch_id=branch.id,
        actor_user_id=actor.user_id,
        action="branch.load_cap_updated",
        resource_type="branch",
        resource_id=branch.id,
        ip_address=actor.ip_address,
        metadata={"old_cap": old_cap, "new_cap": payload.default_caller_load_cap, "reason": payload.reason},
    )
    if payload.default_caller_load_cap > old_cap:
        from app.services.routing_service import drain_queued_leads_for_branch

        await drain_queued_leads_for_branch(db, actor.organization_id, branch.id)
    await db.commit()
    return BranchResponse(
        id=branch.id,
        organization_id=branch.organization_id,
        name=branch.name,
        code=branch.code,
        city=branch.city,
        latitude=branch.latitude,
        longitude=branch.longitude,
        service_radius_km=branch.service_radius_km,
        is_default_queue=branch.is_default_queue,
        default_caller_load_cap=branch.default_caller_load_cap,
        is_active=branch.is_active,
        created_at=branch.created_at,
    )


async def list_teams(db: AsyncSession, actor: ActorContext) -> list[TeamResponse]:
    stmt = select(Team).where(Team.organization_id == actor.organization_id)
    if actor.role == ROLE_BRANCH_ADMIN:
        stmt = stmt.where(Team.branch_id == actor.branch_id)
    elif actor.role in (ROLE_TEAM_LEADER, ROLE_EMPLOYEE):
        if not actor.team_ids:
            return []
        stmt = stmt.where(Team.id.in_(actor.team_ids))
    teams = (await db.execute(stmt.order_by(Team.name.asc()))).scalars().all()
    if not teams:
        return []

    team_ids = [t.id for t in teams]
    member_rows = (
        await db.execute(
            select(TeamMember.team_id, TeamMember.user_id).where(TeamMember.team_id.in_(team_ids))
        )
    ).all()
    members_by_team: dict[str, list[str]] = {}
    for tid, uid in member_rows:
        members_by_team.setdefault(tid, []).append(uid)

    return [
        TeamResponse(
            id=t.id,
            organization_id=t.organization_id,
            branch_id=t.branch_id,
            leader_user_id=t.leader_user_id,
            name=t.name,
            is_active=t.is_active,
            member_user_ids=members_by_team.get(t.id, []),
        )
        for t in teams
    ]


async def create_team(db: AsyncSession, actor: ActorContext, payload: TeamCreate) -> TeamResponse:
    if actor.role not in (ROLE_SUPER_ADMIN, ROLE_BRANCH_ADMIN):
        raise ForbiddenError("Only Super Admin or Branch Admin can create teams")

    branch_id = resolve_branch_id_for_write(actor, payload.branch_id)
    branch = (
        await db.execute(
            select(Branch).where(Branch.id == branch_id, Branch.organization_id == actor.organization_id)
        )
    ).scalar_one_or_none()
    if not branch:
        raise NotFoundError("Branch not found")

    if payload.leader_user_id:
        leader = (
            await db.execute(
                select(User).where(
                    User.id == payload.leader_user_id,
                    User.organization_id == actor.organization_id,
                    User.branch_id == branch_id,
                )
            )
        ).scalar_one_or_none()
        if not leader:
            raise ValidationDomainError("Team leader must belong to the same organization and branch")

    team = Team(
        organization_id=actor.organization_id,
        branch_id=branch_id,
        leader_user_id=payload.leader_user_id,
        name=payload.name.strip(),
        is_active=True,
    )
    db.add(team)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("Team name already exists in this branch") from exc

    await write_audit_log(
        db,
        organization_id=actor.organization_id,
        branch_id=branch_id,
        actor_user_id=actor.user_id,
        action="team.created",
        resource_type="team",
        resource_id=team.id,
        ip_address=actor.ip_address,
    )
    await db.commit()
    return TeamResponse(
        id=team.id,
        organization_id=team.organization_id,
        branch_id=team.branch_id,
        leader_user_id=team.leader_user_id,
        name=team.name,
        is_active=team.is_active,
        member_user_ids=[],
    )


async def update_team(
    db: AsyncSession, actor: ActorContext, team_id: str, payload: TeamUpdate
) -> TeamResponse:
    if actor.role not in (ROLE_SUPER_ADMIN, ROLE_BRANCH_ADMIN):
        raise ForbiddenError("Only Super Admin or Branch Admin can update teams")

    stmt = select(Team).where(Team.id == team_id, Team.organization_id == actor.organization_id)
    if actor.role == ROLE_BRANCH_ADMIN:
        stmt = stmt.where(Team.branch_id == actor.branch_id)
    team = (await db.execute(stmt)).scalar_one_or_none()
    if not team:
        raise NotFoundError("Team not found")

    if payload.name is not None:
        team.name = payload.name.strip()
    if payload.leader_user_id is not None:
        leader = (
            await db.execute(
                select(User).where(
                    User.id == payload.leader_user_id,
                    User.organization_id == actor.organization_id,
                    User.branch_id == team.branch_id,
                )
            )
        ).scalar_one_or_none()
        if not leader:
            raise ValidationDomainError("Team leader must belong to the same branch")
        team.leader_user_id = payload.leader_user_id
    if payload.is_active is not None:
        team.is_active = payload.is_active

    await db.commit()
    members = (
        await db.execute(select(TeamMember.user_id).where(TeamMember.team_id == team.id))
    ).scalars().all()
    return TeamResponse(
        id=team.id,
        organization_id=team.organization_id,
        branch_id=team.branch_id,
        leader_user_id=team.leader_user_id,
        name=team.name,
        is_active=team.is_active,
        member_user_ids=list(members),
    )


async def add_team_member(
    db: AsyncSession, actor: ActorContext, team_id: str, user_id: str
) -> TeamResponse:
    if actor.role not in (ROLE_SUPER_ADMIN, ROLE_BRANCH_ADMIN):
        raise ForbiddenError("Insufficient privileges to assign team members")

    stmt = select(Team).where(Team.id == team_id, Team.organization_id == actor.organization_id)
    if actor.role == ROLE_BRANCH_ADMIN:
        stmt = stmt.where(Team.branch_id == actor.branch_id)
    team = (await db.execute(stmt)).scalar_one_or_none()
    if not team:
        raise NotFoundError("Team not found")

    target_user = (
        await db.execute(
            select(User).where(
                User.id == user_id,
                User.organization_id == actor.organization_id,
                User.branch_id == team.branch_id,
            )
        )
    ).scalar_one_or_none()
    if not target_user:
        raise ValidationDomainError("User must belong to the same organization and branch as the team")

    existing = (
        await db.execute(
            select(TeamMember).where(TeamMember.team_id == team.id, TeamMember.user_id == user_id)
        )
    ).scalar_one_or_none()
    if not existing:
        db.add(
            TeamMember(
                organization_id=actor.organization_id,
                team_id=team.id,
                user_id=user_id,
            )
        )
        await db.commit()

    members = (
        await db.execute(select(TeamMember.user_id).where(TeamMember.team_id == team.id))
    ).scalars().all()
    return TeamResponse(
        id=team.id,
        organization_id=team.organization_id,
        branch_id=team.branch_id,
        leader_user_id=team.leader_user_id,
        name=team.name,
        is_active=team.is_active,
        member_user_ids=list(members),
    )


async def _serialize_user(db: AsyncSession, user: User, role_name: str) -> UserSummaryResponse:
    branch_name = None
    if user.branch_id:
        branch_name = (
            await db.execute(select(Branch.name).where(Branch.id == user.branch_id))
        ).scalar_one_or_none()
    emp = (
        await db.execute(select(EmployeeProfile).where(EmployeeProfile.user_id == user.id))
    ).scalar_one_or_none()
    team_ids = list(
        (await db.execute(select(TeamMember.team_id).where(TeamMember.user_id == user.id))).scalars().all()
    )
    return UserSummaryResponse(
        id=user.id,
        organization_id=user.organization_id,
        branch_id=user.branch_id,
        branch_name=branch_name,
        role=role_name,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        recording_access_authorized=user.recording_access_authorized,
        extension=emp.extension if emp else None,
        phone_e164=emp.phone_e164 if emp else None,
        availability_status=emp.availability_status if emp else None,
        is_on_leave=emp.is_on_leave if emp else False,
        max_load_cap=emp.max_load_cap if emp else None,
        team_ids=team_ids,
        created_at=user.created_at,
    )


async def update_user_load_cap(
    db: AsyncSession, actor: ActorContext, user_id: str, payload: UserLoadCapUpdate
) -> UserSummaryResponse:
    if actor.role not in (ROLE_SUPER_ADMIN, ROLE_BRANCH_ADMIN):
        raise ForbiddenError("Insufficient privileges to update caller load cap or leave")

    row = (
        await db.execute(
            select(User, Role.name)
            .join(Role, User.role_id == Role.id)
            .where(User.id == user_id, User.organization_id == actor.organization_id)
        )
    ).first()
    if not row:
        raise NotFoundError("User not found")
    user, role_name = row
    if actor.role == ROLE_BRANCH_ADMIN and user.branch_id != actor.branch_id:
        raise ForbiddenError("Cannot modify caller in another studio")

    emp = (
        await db.execute(select(EmployeeProfile).where(EmployeeProfile.user_id == user.id))
    ).scalar_one_or_none()
    if not emp:
        raise ValidationDomainError("User does not have a caller profile")

    old_cap = emp.max_load_cap
    old_leave = emp.is_on_leave
    if "max_load_cap" in payload.model_fields_set:
        emp.max_load_cap = payload.max_load_cap
    if payload.is_on_leave is not None:
        emp.is_on_leave = payload.is_on_leave

    await write_audit_log(
        db,
        organization_id=actor.organization_id,
        branch_id=user.branch_id,
        actor_user_id=actor.user_id,
        action="user.load_cap_updated",
        resource_type="user",
        resource_id=user.id,
        ip_address=actor.ip_address,
        metadata={
            "old_cap": old_cap,
            "new_cap": emp.max_load_cap,
            "old_leave": old_leave,
            "new_leave": emp.is_on_leave,
            "reason": payload.reason,
        },
    )
    if user.branch_id and (not emp.is_on_leave) and (
        (old_leave and not emp.is_on_leave) or (emp.max_load_cap is not None and (old_cap is None or emp.max_load_cap > old_cap))
    ):
        from app.services.routing_service import drain_queued_leads_for_branch

        await drain_queued_leads_for_branch(db, actor.organization_id, user.branch_id)
    await db.commit()
    return await _serialize_user(db, user, role_name)


async def list_users(
    db: AsyncSession, actor: ActorContext, branch_id: str | None = None
) -> list[UserSummaryResponse]:
    stmt = (
        select(User, Role.name, Branch.name, EmployeeProfile)
        .join(Role, User.role_id == Role.id)
        .outerjoin(Branch, User.branch_id == Branch.id)
        .outerjoin(EmployeeProfile, EmployeeProfile.user_id == User.id)
        .where(User.organization_id == actor.organization_id)
    )
    if actor.role == ROLE_SUPER_ADMIN:
        if branch_id:
            stmt = stmt.where(User.branch_id == branch_id)
    elif actor.role == ROLE_BRANCH_ADMIN:
        stmt = stmt.where(User.branch_id == actor.branch_id)
    elif actor.role == ROLE_TEAM_LEADER:
        if not actor.team_ids:
            stmt = stmt.where(User.id == actor.user_id)
        else:
            member_ids = (
                await db.execute(
                    select(TeamMember.user_id).where(TeamMember.team_id.in_(actor.team_ids))
                )
            ).scalars().all()
            allowed_ids = set(member_ids) | {actor.user_id}
            stmt = stmt.where(User.id.in_(allowed_ids))
    else:
        stmt = stmt.where(User.id == actor.user_id)

    rows = (await db.execute(stmt.order_by(User.created_at.desc()))).all()
    if not rows:
        return []

    user_ids = [u.id for u, _, _, _ in rows]
    tm_rows = (
        await db.execute(
            select(TeamMember.user_id, TeamMember.team_id).where(TeamMember.user_id.in_(user_ids))
        )
    ).all()
    teams_by_user: dict[str, list[str]] = {}
    for uid, tid in tm_rows:
        teams_by_user.setdefault(uid, []).append(tid)

    return [
        UserSummaryResponse(
            id=u.id,
            organization_id=u.organization_id,
            branch_id=u.branch_id,
            branch_name=branch_name,
            role=role_name,
            email=u.email,
            full_name=u.full_name,
            is_active=u.is_active,
            recording_access_authorized=u.recording_access_authorized,
            extension=emp.extension if emp else None,
            phone_e164=emp.phone_e164 if emp else None,
            availability_status=emp.availability_status if emp else None,
            is_on_leave=emp.is_on_leave if emp else False,
            max_load_cap=emp.max_load_cap if emp else None,
            team_ids=teams_by_user.get(u.id, []),
            created_at=u.created_at,
        )
        for u, role_name, branch_name, emp in rows
    ]


async def create_user(db: AsyncSession, actor: ActorContext, payload: UserCreate) -> UserSummaryResponse:
    if payload.role not in ALL_ROLES:
        raise ValidationDomainError(f"Unknown role: {payload.role}")

    if actor.role == ROLE_BRANCH_ADMIN:
        if payload.role in (ROLE_SUPER_ADMIN, ROLE_BRANCH_ADMIN):
            raise ForbiddenError("Branch Admin cannot create Super Admin or Branch Admin accounts")
        if payload.recording_access_authorized:
            raise ForbiddenError("Only Super Admin can authorize recording access")
    elif actor.role != ROLE_SUPER_ADMIN:
        raise ForbiddenError("Insufficient privileges to create users")

    target_branch_id: str | None = None
    if payload.role != ROLE_SUPER_ADMIN:
        target_branch_id = resolve_branch_id_for_write(actor, payload.branch_id)
        branch = (
            await db.execute(
                select(Branch).where(
                    Branch.id == target_branch_id,
                    Branch.organization_id == actor.organization_id,
                )
            )
        ).scalar_one_or_none()
        if not branch:
            raise NotFoundError("Branch not found")

    if payload.role in (ROLE_EMPLOYEE, ROLE_TEAM_LEADER):
        if not payload.extension or not payload.phone:
            raise ValidationDomainError("extension and phone are required for employees and team leaders")

    role_obj = (await db.execute(select(Role).where(Role.name == payload.role))).scalar_one_or_none()
    if not role_obj:
        raise ValidationDomainError("Role catalog is not seeded")

    pw_hash = await hash_password(payload.password)
    rec_auth = bool(payload.recording_access_authorized) and payload.role in (ROLE_SUPER_ADMIN, ROLE_BRANCH_ADMIN)

    user = User(
        organization_id=actor.organization_id,
        branch_id=target_branch_id,
        role_id=role_obj.id,
        email=payload.email.lower().strip(),
        full_name=payload.full_name.strip(),
        password_hash=pw_hash,
        is_active=True,
        recording_access_authorized=rec_auth,
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("User email already exists in organization") from exc

    if payload.extension or payload.phone:
        if not target_branch_id:
            await db.rollback()
            raise ValidationDomainError("Employee profile requires a branch_id")
        if not payload.extension or not payload.phone:
            await db.rollback()
            raise ValidationDomainError("Both extension and phone are required")
        phone_e164 = normalize_e164(payload.phone)
        ext = payload.extension.strip().upper()
        emp = EmployeeProfile(
            organization_id=actor.organization_id,
            branch_id=target_branch_id,
            user_id=user.id,
            extension=ext,
            phone_e164=phone_e164,
            availability_status="available",
        )
        db.add(emp)
        try:
            await db.flush()
        except IntegrityError as exc:
            await db.rollback()
            raise ConflictError(f"Extension '{ext}' is already assigned in this organization") from exc

    if payload.team_id:
        team = (
            await db.execute(
                select(Team).where(
                    Team.id == payload.team_id,
                    Team.organization_id == actor.organization_id,
                    Team.branch_id == target_branch_id,
                )
            )
        ).scalar_one_or_none()
        if not team:
            await db.rollback()
            raise ValidationDomainError("team_id does not belong to user's branch")
        db.add(
            TeamMember(
                organization_id=actor.organization_id,
                team_id=team.id,
                user_id=user.id,
            )
        )

    await write_audit_log(
        db,
        organization_id=actor.organization_id,
        branch_id=target_branch_id,
        actor_user_id=actor.user_id,
        action="user.created",
        resource_type="user",
        resource_id=user.id,
        ip_address=actor.ip_address,
        metadata={"role": payload.role, "email": user.email},
    )
    await db.commit()
    return await _serialize_user(db, user, payload.role)


async def update_user(
    db: AsyncSession, actor: ActorContext, user_id: str, payload: UserUpdate
) -> UserSummaryResponse:
    stmt = (
        select(User, Role.name)
        .join(Role, User.role_id == Role.id)
        .where(User.id == user_id, User.organization_id == actor.organization_id)
    )
    if actor.role == ROLE_BRANCH_ADMIN:
        stmt = stmt.where(User.branch_id == actor.branch_id)
    elif actor.role != ROLE_SUPER_ADMIN:
        raise ForbiddenError("Insufficient privileges to update users")

    row = (await db.execute(stmt)).first()
    if not row:
        raise NotFoundError("User not found")
    target_user, role_name = row

    if actor.role == ROLE_BRANCH_ADMIN and role_name in (ROLE_SUPER_ADMIN, ROLE_BRANCH_ADMIN):
        raise ForbiddenError("Branch Admin cannot modify admin accounts")

    if payload.recording_access_authorized is not None:
        if actor.role != ROLE_SUPER_ADMIN:
            raise ForbiddenError("Only Super Admin can change recording access authorization")
        if role_name in (ROLE_EMPLOYEE, ROLE_TEAM_LEADER) and payload.recording_access_authorized:
            raise ForbiddenError("Employees and Team Leaders can never be granted recording access")
        target_user.recording_access_authorized = payload.recording_access_authorized

    if payload.full_name is not None:
        target_user.full_name = payload.full_name.strip()

    if payload.is_active is not None and payload.is_active != target_user.is_active:
        target_user.is_active = payload.is_active
        if not payload.is_active:
            target_user.token_version += 1
            await db.execute(
                update(UserSession)
                .where(UserSession.user_id == target_user.id, UserSession.revoked_at.is_(None))
                .values(revoked_at=utc_now())
            )
            await write_audit_log(
                db,
                organization_id=actor.organization_id,
                branch_id=target_user.branch_id,
                actor_user_id=actor.user_id,
                action="user.deactivated",
                resource_type="user",
                resource_id=target_user.id,
                ip_address=actor.ip_address,
            )

    if payload.extension is not None or payload.phone is not None or payload.availability_status is not None:
        emp = (
            await db.execute(select(EmployeeProfile).where(EmployeeProfile.user_id == target_user.id))
        ).scalar_one_or_none()
        if not emp:
            raise ValidationDomainError("User does not have an employee profile")
        if payload.extension is not None:
            emp.extension = payload.extension.strip().upper()
        if payload.phone is not None:
            emp.phone_e164 = normalize_e164(payload.phone)
        if payload.availability_status is not None:
            if payload.availability_status not in ("available", "on_call", "busy", "offline"):
                raise ValidationDomainError("Invalid availability status")
            emp.availability_status = payload.availability_status
        try:
            await db.flush()
        except IntegrityError as exc:
            await db.rollback()
            raise ConflictError("Extension is already assigned in this organization") from exc

    await db.commit()
    return await _serialize_user(db, target_user, role_name)


async def update_employee_extension(
    db: AsyncSession, actor: ActorContext, user_id: str, payload: ExtensionUpdate
) -> UserSummaryResponse:
    return await update_user(
        db,
        actor,
        user_id,
        UserUpdate(extension=payload.extension, phone=payload.phone),
    )
