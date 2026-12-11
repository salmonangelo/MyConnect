import json
from datetime import UTC, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorContext
from app.core.config import get_settings
from app.core.errors import RateLimitError, UnauthorizedError
from app.core.permissions import ROLE_PERMISSION_MAP
from app.core.redis import get_async_redis
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_refresh_token,
    needs_password_rehash,
    verify_password,
)
from app.models.auth import EmployeeProfile, Role, User, UserSession
from app.models.base import new_uuid, utc_now
from app.models.organization import Branch, Organization, Team, TeamMember
from app.schemas.auth import TokenResponse, UserProfileResponse, WsTicketResponse
from app.services.audit_service import write_audit_log


async def _check_rate_limit(bucket: str, limit: int) -> None:
    try:
        redis = get_async_redis()
        count = await redis.incr(bucket)
        if count == 1:
            await redis.expire(bucket, 60)
        if count > limit:
            raise RateLimitError("Too many requests. Please wait a minute.")
    except RateLimitError:
        raise
    except Exception as exc:
        if get_settings().APP_ENV == "production":
            raise RateLimitError("Authentication rate limiter unavailable. Please retry shortly.") from exc


async def _build_user_profile(db: AsyncSession, user: User, role_name: str, org: Organization) -> UserProfileResponse:
    branch_name: str | None = None
    if user.branch_id:
        branch_name = (
            await db.execute(select(Branch.name).where(Branch.id == user.branch_id))
        ).scalar_one_or_none()

    emp = (
        await db.execute(select(EmployeeProfile).where(EmployeeProfile.user_id == user.id))
    ).scalar_one_or_none()

    team_ids_member = set(
        (await db.execute(select(TeamMember.team_id).where(TeamMember.user_id == user.id))).scalars().all()
    )
    team_ids_led = set(
        (
            await db.execute(
                select(Team.id).where(
                    Team.organization_id == user.organization_id,
                    Team.leader_user_id == user.id,
                )
            )
        )
        .scalars()
        .all()
    )
    perms = list(ROLE_PERMISSION_MAP.get(role_name, ()))
    if role_name in ("employee", "team_leader") or not user.recording_access_authorized:
        perms = [p for p in perms if p != "recordings:read"]

    return UserProfileResponse(
        id=user.id,
        organization_id=user.organization_id,
        organization_name=org.name,
        organization_slug=org.slug,
        branch_id=user.branch_id,
        branch_name=branch_name,
        role=role_name,
        permissions=perms,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        recording_access_authorized=user.recording_access_authorized,
        extension=emp.extension if emp else None,
        phone_e164=emp.phone_e164 if emp else None,
        team_ids=sorted(team_ids_member | team_ids_led),
    )


async def login_user(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    organization_slug: str | None,
    ip_address: str | None,
    user_agent: str | None,
) -> TokenResponse:
    settings = get_settings()
    await _check_rate_limit(f"rl:login:{ip_address or 'unknown'}", settings.RATE_LIMIT_LOGIN_PER_MIN)
    await _check_rate_limit(f"rl:login_email:{email.lower()}", settings.RATE_LIMIT_LOGIN_PER_MIN)

    stmt = (
        select(User, Role.name, Organization)
        .join(Role, User.role_id == Role.id)
        .join(Organization, User.organization_id == Organization.id)
        .where(User.email == email.lower())
    )
    if organization_slug:
        stmt = stmt.where(Organization.slug == organization_slug.strip().lower())

    rows = (await db.execute(stmt)).all()
    if not rows:
        raise UnauthorizedError("Invalid email or password")

    if len(rows) > 1 and not organization_slug:
        raise UnauthorizedError("Multiple organizations match this email; specify organization_slug")

    user, role_name, org = rows[0]

    if not user.is_active or not org.is_active:
        await write_audit_log(
            db,
            organization_id=org.id,
            branch_id=user.branch_id,
            actor_user_id=user.id,
            action="auth.login_failed_inactive",
            resource_type="user",
            resource_id=user.id,
            status="denied",
            ip_address=ip_address,
        )
        await db.commit()
        raise UnauthorizedError("Account or organization is inactive")

    ok = await verify_password(password, user.password_hash)
    if not ok:
        await write_audit_log(
            db,
            organization_id=org.id,
            branch_id=user.branch_id,
            actor_user_id=user.id,
            action="auth.login_failed",
            resource_type="user",
            resource_id=user.id,
            status="denied",
            ip_address=ip_address,
        )
        await db.commit()
        raise UnauthorizedError("Invalid email or password")

    if needs_password_rehash(user.password_hash):
        user.password_hash = await hash_password(password)

    now = utc_now()
    family_id = new_uuid()
    raw_refresh = generate_opaque_token(32)
    session_id = new_uuid()

    session_row = UserSession(
        id=session_id,
        user_id=user.id,
        family_id=family_id,
        refresh_token_hash=hash_refresh_token(raw_refresh),
        expires_at=now + timedelta(days=settings.JWT_REFRESH_EXPIRE_DAYS),
        user_agent=(user_agent or "")[:255] or None,
        ip_address=ip_address,
    )
    user.last_login_at = now
    db.add(session_row)
    await write_audit_log(
        db,
        organization_id=org.id,
        branch_id=user.branch_id,
        actor_user_id=user.id,
        action="auth.login_success",
        resource_type="user_session",
        resource_id=session_id,
        ip_address=ip_address,
    )
    await db.commit()

    access_token = create_access_token(
        user_id=user.id,
        organization_id=org.id,
        branch_id=user.branch_id,
        role=role_name,
        token_version=user.token_version,
        session_id=session_id,
    )
    profile = await _build_user_profile(db, user, role_name, org)
    return TokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=settings.JWT_ACCESS_EXPIRE_MINUTES * 60,
        user=profile,
    )


async def refresh_session(
    db: AsyncSession,
    *,
    raw_refresh_token: str,
    ip_address: str | None,
    user_agent: str | None,
) -> TokenResponse:
    settings = get_settings()
    token_hash = hash_refresh_token(raw_refresh_token)

    sess_stmt = select(UserSession).where(UserSession.refresh_token_hash == token_hash).with_for_update()
    session_row = (await db.execute(sess_stmt)).scalar_one_or_none()
    if not session_row:
        raise UnauthorizedError("Invalid refresh token")

    user_row = (
        await db.execute(
            select(User, Role.name, Organization)
            .join(Role, User.role_id == Role.id)
            .join(Organization, User.organization_id == Organization.id)
            .where(User.id == session_row.user_id)
        )
    ).first()
    if not user_row:
        raise UnauthorizedError("Account not found")
    user, role_name, org = user_row

    now = utc_now()
    # Refresh token reuse detection -> revoke entire family and bump token_version
    if session_row.revoked_at is not None:
        await db.execute(
            update(UserSession)
            .where(UserSession.family_id == session_row.family_id, UserSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        user.token_version += 1
        await write_audit_log(
            db,
            organization_id=org.id,
            branch_id=user.branch_id,
            actor_user_id=user.id,
            action="auth.refresh_replay_detected",
            resource_type="user_session",
            resource_id=session_row.id,
            status="denied",
            ip_address=ip_address,
            metadata={"family_id": session_row.family_id},
        )
        await db.commit()
        raise UnauthorizedError("Refresh token reuse detected; session family revoked")

    expires_at = session_row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at <= now or not user.is_active or not org.is_active:
        session_row.revoked_at = now
        await db.commit()
        raise UnauthorizedError("Refresh token expired or user inactive")

    new_session_id = new_uuid()
    new_raw_refresh = generate_opaque_token(32)
    session_row.revoked_at = now
    session_row.replaced_by_session_id = new_session_id

    new_session = UserSession(
        id=new_session_id,
        user_id=user.id,
        family_id=session_row.family_id,
        refresh_token_hash=hash_refresh_token(new_raw_refresh),
        expires_at=now + timedelta(days=settings.JWT_REFRESH_EXPIRE_DAYS),
        user_agent=(user_agent or "")[:255] or None,
        ip_address=ip_address,
    )
    db.add(new_session)
    await db.commit()

    access_token = create_access_token(
        user_id=user.id,
        organization_id=org.id,
        branch_id=user.branch_id,
        role=role_name,
        token_version=user.token_version,
        session_id=new_session_id,
    )
    profile = await _build_user_profile(db, user, role_name, org)
    return TokenResponse(
        access_token=access_token,
        refresh_token=new_raw_refresh,
        expires_in=settings.JWT_ACCESS_EXPIRE_MINUTES * 60,
        user=profile,
    )


async def logout_session(
    db: AsyncSession,
    *,
    actor: ActorContext,
    raw_refresh_token: str | None,
) -> None:
    now = utc_now()
    if raw_refresh_token:
        token_hash = hash_refresh_token(raw_refresh_token)
        sess = (
            await db.execute(select(UserSession).where(UserSession.refresh_token_hash == token_hash))
        ).scalar_one_or_none()
        if sess and sess.user_id == actor.user_id:
            await db.execute(
                update(UserSession)
                .where(UserSession.family_id == sess.family_id, UserSession.revoked_at.is_(None))
                .values(revoked_at=now)
            )
    elif actor.session_id:
        sess = (
            await db.execute(select(UserSession).where(UserSession.id == actor.session_id))
        ).scalar_one_or_none()
        if sess and sess.user_id == actor.user_id:
            await db.execute(
                update(UserSession)
                .where(UserSession.family_id == sess.family_id, UserSession.revoked_at.is_(None))
                .values(revoked_at=now)
            )

    await write_audit_log(
        db,
        organization_id=actor.organization_id,
        branch_id=actor.branch_id,
        actor_user_id=actor.user_id,
        action="auth.logout",
        resource_type="user_session",
        resource_id=actor.session_id or None,
        ip_address=actor.ip_address,
    )
    await db.commit()


async def get_actor_profile(db: AsyncSession, actor: ActorContext) -> UserProfileResponse:
    row = (
        await db.execute(
            select(User, Role.name, Organization)
            .join(Role, User.role_id == Role.id)
            .join(Organization, User.organization_id == Organization.id)
            .where(User.id == actor.user_id)
        )
    ).first()
    if not row:
        raise UnauthorizedError("User not found")
    user, role_name, org = row
    return await _build_user_profile(db, user, role_name, org)


async def issue_ws_ticket(db: AsyncSession, actor: ActorContext) -> WsTicketResponse:
    from app.services.realtime_service import store_ws_ticket

    token_version = (
        await db.execute(select(User.token_version).where(User.id == actor.user_id))
    ).scalar_one_or_none()
    ticket = generate_opaque_token(24)
    payload = json.dumps({
        "user_id": actor.user_id,
        "session_id": actor.session_id,
        "organization_id": actor.organization_id,
        "token_version": token_version,
    })
    await store_ws_ticket(ticket, payload, ttl_seconds=30)
    return WsTicketResponse(ticket=ticket, expires_in=30)
