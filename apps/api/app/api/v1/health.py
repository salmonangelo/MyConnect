from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.redis import get_async_redis

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)):
    db_status = "ok"
    redis_status = "ok"
    http_status = status.HTTP_200_OK

    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"
        http_status = status.HTTP_503_SERVICE_UNAVAILABLE

    try:
        redis = get_async_redis()
        await redis.ping()
    except Exception:
        redis_status = "error"
        http_status = status.HTTP_503_SERVICE_UNAVAILABLE

    overall = "ok" if http_status == status.HTTP_200_OK else "degraded"
    return JSONResponse(
        status_code=http_status,
        content={"status": overall, "database": db_status, "redis": redis_status},
    )
