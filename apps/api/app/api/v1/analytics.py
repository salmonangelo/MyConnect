from datetime import datetime

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorContext, require_permissions
from app.core.database import get_db
from app.schemas.analytics import AnalyticsSummaryResponse
from app.services import analytics_service

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/summary", response_model=AnalyticsSummaryResponse)
async def analytics_summary(
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    branch_id: str | None = Query(default=None),
    actor: ActorContext = Depends(require_permissions("analytics:read")),
    db: AsyncSession = Depends(get_db),
):
    return await analytics_service.get_analytics_summary(
        db, actor, date_from=date_from, date_to=date_to, branch_id=branch_id
    )


@router.get("/export")
async def analytics_export(
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    branch_id: str | None = Query(default=None),
    actor: ActorContext = Depends(require_permissions("analytics:export")),
    db: AsyncSession = Depends(get_db),
):
    csv_bytes = await analytics_service.export_analytics_csv(
        db, actor, date_from=date_from, date_to=date_to, branch_id=branch_id
    )
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="myconnect-analytics.csv"',
            "X-Content-Type-Options": "nosniff",
        },
    )
