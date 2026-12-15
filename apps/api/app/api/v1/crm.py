from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorContext, require_permissions
from app.core.database import get_db
from app.schemas.crm import (
    CustomerDetailResponse,
    CustomerResponse,
    ImportConfirmRequest,
    ImportJobResponse,
    ImportPreviewResponse,
    LeadAssignRequest,
    LeadCreate,
    LeadResponse,
    LeadUpdate,
    PaginatedLeadsResponse,
)
from app.schemas.telephony import AICallInitiateResponse
from app.services import ai_call_service, crm_service, import_service

router = APIRouter(tags=["crm"])


@router.get("/customers", response_model=list[CustomerResponse])
async def list_customers(
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    actor: ActorContext = Depends(require_permissions("leads:read")),
    db: AsyncSession = Depends(get_db),
):
    return await crm_service.list_customers(db, actor, search=search, page=page, page_size=page_size)


@router.get("/customers/{customer_id}", response_model=CustomerDetailResponse)
async def get_customer(
    customer_id: str,
    actor: ActorContext = Depends(require_permissions("leads:read")),
    db: AsyncSession = Depends(get_db),
):
    return await crm_service.get_customer_detail(db, actor, customer_id)


@router.get("/customers/{customer_id}/timeline", response_model=CustomerDetailResponse)
async def get_customer_timeline(
    customer_id: str,
    actor: ActorContext = Depends(require_permissions("leads:read")),
    db: AsyncSession = Depends(get_db),
):
    return await crm_service.get_customer_detail(db, actor, customer_id)


@router.get("/leads", response_model=PaginatedLeadsResponse)
async def list_leads(
    status: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    branch_id: str | None = Query(default=None),
    assigned_to_user_id: str | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    actor: ActorContext = Depends(require_permissions("leads:read")),
    db: AsyncSession = Depends(get_db),
):
    return await crm_service.list_leads(
        db,
        actor,
        status=status,
        priority=priority,
        branch_id=branch_id,
        assigned_to_user_id=assigned_to_user_id,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.post("/leads", response_model=LeadResponse, status_code=201)
async def create_lead(
    payload: LeadCreate,
    actor: ActorContext = Depends(require_permissions("leads:create")),
    db: AsyncSession = Depends(get_db),
):
    return await crm_service.create_lead(db, actor, payload)


@router.post("/leads/assign", response_model=list[LeadResponse])
async def assign_leads(
    payload: LeadAssignRequest,
    actor: ActorContext = Depends(require_permissions("leads:assign")),
    db: AsyncSession = Depends(get_db),
):
    return await crm_service.assign_leads(db, actor, payload)


@router.post("/leads/imports/preview", response_model=ImportPreviewResponse)
async def preview_leads_import(
    file: UploadFile = File(...),
    actor: ActorContext = Depends(require_permissions("leads:import")),
    db: AsyncSession = Depends(get_db),
):
    content = await file.read()
    return await import_service.preview_import(
        db,
        actor,
        filename=file.filename or "upload.csv",
        content=content,
    )


@router.post("/leads/imports/confirm", response_model=ImportJobResponse)
async def confirm_leads_import(
    payload: ImportConfirmRequest,
    actor: ActorContext = Depends(require_permissions("leads:import")),
    db: AsyncSession = Depends(get_db),
):
    return await import_service.confirm_import(db, actor, payload)


@router.get("/leads/imports", response_model=list[ImportJobResponse])
async def list_leads_imports(
    actor: ActorContext = Depends(require_permissions("leads:import")),
    db: AsyncSession = Depends(get_db),
):
    return await import_service.list_import_jobs(db, actor)


@router.get("/leads/imports/{import_id}", response_model=ImportJobResponse)
async def get_leads_import(
    import_id: str,
    actor: ActorContext = Depends(require_permissions("leads:import")),
    db: AsyncSession = Depends(get_db),
):
    return await import_service.get_import_job(db, actor, import_id)


@router.get("/leads/{lead_id}", response_model=LeadResponse)
async def get_lead(
    lead_id: str,
    actor: ActorContext = Depends(require_permissions("leads:read")),
    db: AsyncSession = Depends(get_db),
):
    return await crm_service.get_lead(db, actor, lead_id)


@router.patch("/leads/{lead_id}", response_model=LeadResponse)
async def update_lead(
    lead_id: str,
    payload: LeadUpdate,
    actor: ActorContext = Depends(require_permissions("leads:update")),
    db: AsyncSession = Depends(get_db),
):
    return await crm_service.update_lead(db, actor, lead_id, payload)


@router.post("/leads/{lead_id}/ai-call", response_model=AICallInitiateResponse)
async def trigger_ai_call(
    lead_id: str,
    actor: ActorContext = Depends(require_permissions("calls:initiate")),
    db: AsyncSession = Depends(get_db),
):
    lead, _ = await crm_service.get_lead_in_scope(db, actor, lead_id)
    return await ai_call_service.initiate_ai_call(
        db,
        lead.id,
        actor.organization_id,
        lead.branch_id,
        actor=actor,
        initiated_by_user_id=actor.user_id,
    )
