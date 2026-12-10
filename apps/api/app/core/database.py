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

    return create_async_engine(
        target_url,
        pool_pre_ping=True,
        pool_recycle=1800,
        pool_size=10,
        max_overflow=20,
        connect_args={"init_command": "SET time_zone = '+00:00'"},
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
        sync_engine = create_engine(
            target_url,
            pool_pre_ping=True,
            pool_recycle=1800,
        )
    return sessionmaker(bind=sync_engine, expire_on_commit=False, autoflush=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session
