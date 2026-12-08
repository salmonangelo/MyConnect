from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorContext, extract_client_ip, get_current_actor
from app.core.database import get_db
from app.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    TokenResponse,
    UserProfileResponse,
    WsTicketResponse,
)
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    return await auth_service.login_user(
        db,
        email=payload.email,
        password=payload.password,
        organization_slug=payload.organization_slug,
        ip_address=extract_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    payload: RefreshRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    return await auth_service.refresh_session(
        db,
        raw_refresh_token=payload.refresh_token,
        ip_address=extract_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )


@router.post("/logout")
async def logout(
    payload: LogoutRequest,
    actor: ActorContext = Depends(get_current_actor),
    db: AsyncSession = Depends(get_db),
):
    await auth_service.logout_session(db, actor=actor, raw_refresh_token=payload.refresh_token)
    return {"status": "logged_out"}


@router.get("/me", response_model=UserProfileResponse)
async def me(
    actor: ActorContext = Depends(get_current_actor),
    db: AsyncSession = Depends(get_db),
):
    return await auth_service.get_actor_profile(db, actor)


@router.post("/ws-ticket", response_model=WsTicketResponse)
async def ws_ticket(
    actor: ActorContext = Depends(get_current_actor),
    db: AsyncSession = Depends(get_db),
):
    return await auth_service.issue_ws_ticket(db, actor)
