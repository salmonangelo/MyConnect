from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import extract_client_ip
from app.core.database import get_db
from app.schemas.crm import PublicEnquiryRequest, PublicEnquiryResponse
from app.services import routing_service

router = APIRouter(prefix="/public", tags=["public"])


@router.post("/enquiries", response_model=PublicEnquiryResponse, status_code=201)
async def submit_public_enquiry(
    payload: PublicEnquiryRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    return await routing_service.intake_public_enquiry(
        db,
        payload,
        client_ip=extract_client_ip(request),
    )
