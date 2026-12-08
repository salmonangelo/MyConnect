import os
import time
import uuid
from datetime import UTC, datetime

from sqlalchemy import CHAR, DateTime, String, func
from sqlalchemy.dialects.mysql import DATETIME as MYSQL_DATETIME
from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utc_now() -> datetime:
    return datetime.now(UTC)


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
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
    )
