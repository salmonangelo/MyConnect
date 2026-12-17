from redis import Redis as SyncRedis
from redis.asyncio import Redis as AsyncRedis

from app.core.config import get_settings

_async_redis: AsyncRedis | None = None


def is_redis_enabled() -> bool:
    url = (get_settings().REDIS_URL or "").strip()
    return bool(url) and url.lower() not in {"none", "disabled", "memory", "off"}


def get_async_redis() -> AsyncRedis:
    if not is_redis_enabled():
        raise RuntimeError("Redis is disabled")
    global _async_redis
    if _async_redis is None:
        settings = get_settings()
        _async_redis = AsyncRedis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=0.25,
            socket_timeout=0.5,
        )
    return _async_redis


def set_async_redis(client: AsyncRedis | None) -> None:
    global _async_redis
    _async_redis = client


def get_async_pubsub_redis() -> AsyncRedis:
    """Dedicated async Redis client with no read timeout for long-lived pubsub.listen()."""
    if not is_redis_enabled():
        raise RuntimeError("Redis is disabled")
    settings = get_settings()
    return AsyncRedis.from_url(
        settings.REDIS_URL,
        decode_responses=True,
        socket_connect_timeout=2.0,
        socket_timeout=None,
    )


def get_sync_redis() -> SyncRedis:
    if not is_redis_enabled():
        raise RuntimeError("Redis is disabled")
    settings = get_settings()
    return SyncRedis.from_url(settings.REDIS_URL, decode_responses=True)
