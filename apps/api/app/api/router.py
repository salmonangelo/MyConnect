from fastapi import APIRouter

from app.api.v1 import ai, analytics, auth, crm, health, operations, org, public, telephony, ws

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(public.router)
api_router.include_router(auth.router)
api_router.include_router(org.router)
api_router.include_router(crm.router)
api_router.include_router(telephony.router)
api_router.include_router(operations.router)
api_router.include_router(analytics.router)
api_router.include_router(ws.router)
api_router.include_router(ai.router)
