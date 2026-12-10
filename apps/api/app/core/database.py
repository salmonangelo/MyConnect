import re
import ssl
from collections.abc import AsyncGenerator

from sqlalchemy import create_engine, event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def _is_sqlite(url: str) -> bool:
    return url.startswith("sqlite")


def _clean_ssl_query_param(url: str) -> str:
    cleaned = re.sub(r"([?&])ssl=true(&|$)", lambda m: m.group(1) if m.group(2) else "", url, flags=re.IGNORECASE)
    return cleaned.rstrip("?&")


def _build_ssl_context(settings, url: str | None = None) -> ssl.SSLContext | None:
    target = (url or settings.DATABASE_URL or "").lower()
    if settings.DB_SSL or "ssl=true" in target or "tidbcloud.com" in target:
        return ssl.create_default_context()
    return None


def create_async_db_engine(url: str | None = None) -> AsyncEngine:
    settings = get_settings()
    target_url = url or settings.DATABASE_URL
    if _is_sqlite(target_url):
        engine = create_async_engine(
            target_url,
            connect_args={"check_same_thread": False},
        )

        @event.listens_for(engine.sync_engine, "connect")
        def _set_sqlite_pragma(dbapi_conn, _connection_record):
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return engine

    connect_args: dict = {"init_command": "SET time_zone = '+00:00'"}
    ssl_ctx = _build_ssl_context(settings, target_url)
    if ssl_ctx is not None:
        connect_args["ssl"] = ssl_ctx

    return create_async_engine(
        _clean_ssl_query_param(target_url),
        pool_pre_ping=True,
        pool_recycle=1800,
        pool_size=10,
        max_overflow=20,
        connect_args=connect_args,
    )


async_engine = create_async_db_engine()
AsyncSessionLocal = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


def create_sync_session_factory(url: str | None = None) -> sessionmaker[Session]:
    settings = get_settings()
    target_url = url or settings.SYNC_DATABASE_URL
    if _is_sqlite(target_url):
        sync_engine = create_engine(
            target_url,
            connect_args={"check_same_thread": False},
        )
    else:
        connect_args: dict = {}
        ssl_ctx = _build_ssl_context(settings, target_url)
        if ssl_ctx is not None:
            connect_args["ssl"] = ssl_ctx
        sync_engine = create_engine(
            _clean_ssl_query_param(target_url),
            pool_pre_ping=True,
            pool_recycle=1800,
            connect_args=connect_args,
        )
    return sessionmaker(bind=sync_engine, expire_on_commit=False, autoflush=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session
