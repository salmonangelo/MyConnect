import os
import time
import uuid
from datetime import UTC, datetime

from sqlalchemy import CHAR, DateTime, String
from sqlalchemy.dialects.mysql import DATETIME as MYSQL_DATETIME
from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.sql import expression


def utc_now() -> datetime:
    return datetime.now(UTC)


class utc_timestamp_default(expression.FunctionElement):
    """Dialect-aware CURRENT_TIMESTAMP default matching DATETIME(6) on MySQL/TiDB."""

    inherit_cache = True


@compiles(utc_timestamp_default)
def _compile_utc_timestamp_default(element, compiler, **kw) -> str:
    return "CURRENT_TIMESTAMP"


@compiles(utc_timestamp_default, "mysql")
def _compile_mysql_utc_timestamp_default(element, compiler, **kw) -> str:
    return "CURRENT_TIMESTAMP(6)"


def new_uuid() -> str:
    """Time-ordered UUIDv7-style string for InnoDB B-tree locality."""
    ts_ms = int(time.time() * 1000) & ((1 << 48) - 1)
    rand_bytes = os.urandom(10)
    val = bytearray(16)
    val[0:6] = ts_ms.to_bytes(6, "big")
    val[6:16] = rand_bytes
    val[6] = (val[6] & 0x0F) | 0x70
    val[8] = (val[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(val)))


UTCDateTime = DateTime(timezone=True).with_variant(MYSQL_DATETIME(fsp=6), "mysql")


class Base(AsyncAttrs, DeclarativeBase):
    type_annotation_map = {
        str: String(255),
        datetime: UTCDateTime,
    }


class UUIDPrimaryKeyMixin:
    id: Mapped[str] = mapped_column(CHAR(36), primary_key=True, default=new_uuid)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        nullable=False,
        default=utc_now,
        server_default=utc_timestamp_default(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=utc_timestamp_default(),
    )
