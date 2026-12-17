import asyncio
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
    if settings.DATABASE_URL.startswith("sqlite") and settings.APP_ENV != "test":
        import app.models  # noqa: F401
        from app.core.database import AsyncSessionLocal, async_engine
        from app.db.seed import seed_demo_data
        from app.models.base import Base

        async with async_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

            def _sync_sqlite_missing_columns(sync_conn) -> None:
                from sqlalchemy import text

                for table in Base.metadata.sorted_tables:
                    existing = {
                        row[1]
                        for row in sync_conn.execute(text(f"PRAGMA table_info({table.name})")).fetchall()
                    }
                    for col in table.columns:
                        if col.name not in existing and not col.computed:
                            col_type = col.type.compile(sync_conn.dialect)
                            default_sql = ""
                            if not col.nullable:
                                if col.default is not None and isinstance(col.default.arg, (str, int, float, bool)):
                                    val = col.default.arg
                                    if isinstance(val, bool):
                                        default_sql = f" DEFAULT {1 if val else 0}"
                                    elif isinstance(val, str):
                                        default_sql = f" DEFAULT '{val}'"
                                    else:
                                        default_sql = f" DEFAULT {val}"
                                else:
                                    default_sql = " DEFAULT ''"
                            sync_conn.execute(
                                text(f"ALTER TABLE {table.name} ADD COLUMN {col.name} {col_type}{default_sql}")
                            )

            await conn.run_sync(_sync_sqlite_missing_columns)

        async with AsyncSessionLocal() as db:
            await seed_demo_data(db)
            from sqlalchemy import select
            from app.models.organization import Branch

            studio_coords = {
                "KLP": (13.0827, 80.2425, True),
                "ANR": (13.0850, 80.2101, False),
                "ADY": (13.0012, 80.2565, False),
            }
            for code, (lat, lng, is_def) in studio_coords.items():
                br = (await db.execute(select(Branch).where(Branch.code == code))).scalar_one_or_none()
                if br and br.latitude is None:
                    br.latitude = lat
                    br.longitude = lng
                    br.is_default_queue = is_def
            await db.commit()
        logger.info("sqlite_local_schema_and_seed_ready")
    scheduler_task: asyncio.Task | None = None
    if settings.APP_ENV != "test":
        await ws_manager.start_redis_fanout()

        async def _followup_scheduler_loop() -> None:
            from app.workers.tasks import scan_followup_reminders

            while True:
                try:
                    await asyncio.sleep(60)
                    await asyncio.to_thread(scan_followup_reminders)
                except asyncio.CancelledError:
                    break
                except Exception as exc:
                    logger.warning("in_process_followup_scan_failed", error=str(exc))

        scheduler_task = asyncio.create_task(_followup_scheduler_loop())
    yield
    if scheduler_task is not None:
        scheduler_task.cancel()
        try:
            await scheduler_task
        except asyncio.CancelledError:
            pass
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
        allow_origin_regex=r"^(https://slam-connect-pitch(?:-[a-z0-9-]+)?\.vercel\.app|http://(?:localhost|127\.0\.0\.1):(?:3000|3010))$",
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Requested-With",
            "X-Webhook-Token",
            "ngrok-skip-browser-warning",
        ],
    )
    register_exception_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()
