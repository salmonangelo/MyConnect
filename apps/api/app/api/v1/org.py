from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorContext, require_permissions
from app.core.database import get_db
from app.schemas.organization import (
    BranchCreate,
    BranchLoadCapUpdate,
    BranchResponse,
    BranchUpdate,
    ExtensionUpdate,
    OrganizationResponse,
    TeamCreate,
    TeamMemberAdd,
    TeamResponse,
    TeamUpdate,
    UserCreate,
    UserLoadCapUpdate,
    UserSummaryResponse,
    UserUpdate,
)
from app.services import org_service

router = APIRouter(tags=["organization"])


@router.get("/organization", response_model=OrganizationResponse)
async def get_org(
    actor: ActorContext = Depends(require_permissions("org:read")),
    db: AsyncSession = Depends(get_db),
):
    return await org_service.get_organization(db, actor)


@router.get("/branches", response_model=list[BranchResponse])
async def list_branches(
    actor: ActorContext = Depends(require_permissions("branches:read")),
    db: AsyncSession = Depends(get_db),
):
    return await org_service.list_branches(db, actor)


@router.post("/branches", response_model=BranchResponse, status_code=201)
async def create_branch(
    payload: BranchCreate,
    actor: ActorContext = Depends(require_permissions("branches:create")),
    db: AsyncSession = Depends(get_db),
):
    return await org_service.create_branch(db, actor, payload)


@router.patch("/branches/{branch_id}", response_model=BranchResponse)
async def update_branch(
    branch_id: str,
    payload: BranchUpdate,
    actor: ActorContext = Depends(require_permissions("branches:update")),
    db: AsyncSession = Depends(get_db),
):
    return await org_service.update_branch(db, actor, branch_id, payload)


@router.patch("/branches/{branch_id}/load-cap", response_model=BranchResponse)
async def update_branch_load_cap(
    branch_id: str,
    payload: BranchLoadCapUpdate,
    actor: ActorContext = Depends(require_permissions("users:manage")),
    db: AsyncSession = Depends(get_db),
):
    return await org_service.update_branch_load_cap(db, actor, branch_id, payload)


@router.patch("/users/{user_id}/load-cap", response_model=UserSummaryResponse)
async def update_user_load_cap(
    user_id: str,
    payload: UserLoadCapUpdate,
    actor: ActorContext = Depends(require_permissions("users:manage")),
    db: AsyncSession = Depends(get_db),
):
    return await org_service.update_user_load_cap(db, actor, user_id, payload)


@router.get("/teams", response_model=list[TeamResponse])
async def list_teams(
    actor: ActorContext = Depends(require_permissions("teams:read")),
    db: AsyncSession = Depends(get_db),
):
    return await org_service.list_teams(db, actor)


@router.post("/teams", response_model=TeamResponse, status_code=201)
async def create_team(
    payload: TeamCreate,
    actor: ActorContext = Depends(require_permissions("teams:manage")),
    db: AsyncSession = Depends(get_db),
):
    return await org_service.create_team(db, actor, payload)


@router.patch("/teams/{team_id}", response_model=TeamResponse)
async def update_team(
    team_id: str,
    payload: TeamUpdate,
    actor: ActorContext = Depends(require_permissions("teams:manage")),
    db: AsyncSession = Depends(get_db),
):
    return await org_service.update_team(db, actor, team_id, payload)


@router.post("/teams/{team_id}/members", response_model=TeamResponse)
async def add_team_member(
    team_id: str,
    payload: TeamMemberAdd,
    actor: ActorContext = Depends(require_permissions("teams:manage")),
    db: AsyncSession = Depends(get_db),
):
    return await org_service.add_team_member(db, actor, team_id, payload.user_id)


@router.get("/users", response_model=list[UserSummaryResponse])
async def list_users(
    branch_id: str | None = Query(default=None),
    actor: ActorContext = Depends(require_permissions("users:read")),
    db: AsyncSession = Depends(get_db),
):
    return await org_service.list_users(db, actor, branch_id=branch_id)


@router.post("/users", response_model=UserSummaryResponse, status_code=201)
async def create_user(
    payload: UserCreate,
    actor: ActorContext = Depends(require_permissions("users:manage")),
    db: AsyncSession = Depends(get_db),
):
    return await org_service.create_user(db, actor, payload)


@router.patch("/users/{user_id}", response_model=UserSummaryResponse)
async def update_user(
    user_id: str,
    payload: UserUpdate,
    actor: ActorContext = Depends(require_permissions("users:manage")),
    db: AsyncSession = Depends(get_db),
):
    return await org_service.update_user(db, actor, user_id, payload)


@router.post("/users/{user_id}/deactivate", response_model=UserSummaryResponse)
async def deactivate_user(
    user_id: str,
    actor: ActorContext = Depends(require_permissions("users:manage")),
    db: AsyncSession = Depends(get_db),
):
    return await org_service.update_user(db, actor, user_id, UserUpdate(is_active=False))


@router.post("/users/{user_id}/activate", response_model=UserSummaryResponse)
async def activate_user(
    user_id: str,
    actor: ActorContext = Depends(require_permissions("users:manage")),
    db: AsyncSession = Depends(get_db),
):
    return await org_service.update_user(db, actor, user_id, UserUpdate(is_active=True))


@router.patch("/employees/{user_id}/extension", response_model=UserSummaryResponse)
async def update_extension(
    user_id: str,
    payload: ExtensionUpdate,
    actor: ActorContext = Depends(require_permissions("extensions:manage")),
    db: AsyncSession = Depends(get_db),
):
    return await org_service.update_employee_extension(db, actor, user_id, payload)
