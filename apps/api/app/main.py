from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.services.realtime_service import ws_manager


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    configure_logging()
    logger = get_logger("app.lifespan")
    logger.info("myconnect_api_starting", env=settings.APP_ENV, provider=settings.TELEPHONY_PROVIDER)
    if settings.APP_ENV != "test":
        await ws_manager.start_redis_fanout()
    yield
    if settings.APP_ENV != "test":
        await ws_manager.stop_redis_fanout()
    logger.info("myconnect_api_stopping")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version="0.1.0",
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/v1/docs",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Requested-With", "X-Webhook-Token"],
    )
    register_exception_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()
