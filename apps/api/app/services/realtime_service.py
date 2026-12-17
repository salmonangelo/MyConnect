import asyncio
import json
from dataclasses import dataclass, field
from typing import Any

from fastapi import WebSocket

from app.api.deps import ActorContext
from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.permissions import (
    ROLE_BRANCH_ADMIN,
    ROLE_SUPER_ADMIN,
    ROLE_TEAM_LEADER,
)
from app.core.redis import get_async_pubsub_redis, get_async_redis, get_sync_redis, is_redis_enabled
from app.models.base import new_uuid, utc_now

logger = get_logger(__name__)
_IN_MEMORY_WS_TICKETS: dict[str, tuple[str, float]] = {}


async def store_ws_ticket(ticket: str, payload: str, ttl_seconds: int = 30) -> None:
    if is_redis_enabled():
        try:
            redis = get_async_redis()
            await redis.setex(f"ws_ticket:{ticket}", ttl_seconds, payload)
            return
        except Exception:
            pass
    import time

    now = time.monotonic()
    for k, (_, exp) in list(_IN_MEMORY_WS_TICKETS.items()):
        if exp <= now:
            _IN_MEMORY_WS_TICKETS.pop(k, None)
    _IN_MEMORY_WS_TICKETS[ticket] = (payload, now + ttl_seconds)


async def consume_ws_ticket(ticket: str) -> str | None:
    if is_redis_enabled():
        try:
            redis = get_async_redis()
            raw = await redis.getdel(f"ws_ticket:{ticket}")
            if raw:
                return raw
        except Exception:
            pass
    import time

    item = _IN_MEMORY_WS_TICKETS.pop(ticket, None)
    if not item:
        return None
    payload, exp = item
    return payload if exp > time.monotonic() else None


def _channel_prefix() -> str:
    env = get_settings().APP_ENV
    return f"myconnect:{env}"


def org_channel(org_id: str) -> str:
    return f"{_channel_prefix()}:org:{org_id}"


def branch_channel(org_id: str, branch_id: str) -> str:
    return f"{_channel_prefix()}:org:{org_id}:branch:{branch_id}"


def team_channel(org_id: str, team_id: str) -> str:
    return f"{_channel_prefix()}:org:{org_id}:team:{team_id}"


def user_channel(org_id: str, user_id: str) -> str:
    return f"{_channel_prefix()}:org:{org_id}:user:{user_id}"


def compute_authorized_channels(actor: ActorContext) -> list[str]:
    channels: list[str] = [user_channel(actor.organization_id, actor.user_id)]
    if actor.role == ROLE_SUPER_ADMIN:
        channels.append(org_channel(actor.organization_id))
    elif actor.role == ROLE_BRANCH_ADMIN and actor.branch_id:
        channels.append(branch_channel(actor.organization_id, actor.branch_id))
    elif actor.role == ROLE_TEAM_LEADER:
        for tid in actor.team_ids:
            channels.append(team_channel(actor.organization_id, tid))
    # Employee only subscribes to their own user channel (never org/branch broadcast)
    return list(dict.fromkeys(channels))


def _target_channels(
    *,
    organization_id: str,
    branch_id: str | None,
    team_id: str | None,
    user_id: str | None,
) -> list[str]:
    channels = [org_channel(organization_id)]
    if branch_id:
        channels.append(branch_channel(organization_id, branch_id))
    if team_id:
        channels.append(team_channel(organization_id, team_id))
    if user_id:
        channels.append(user_channel(organization_id, user_id))
    return list(dict.fromkeys(channels))


async def publish_event(
    *,
    organization_id: str,
    branch_id: str | None = None,
    team_id: str | None = None,
    user_id: str | None = None,
    event_type: str,
    payload: dict[str, Any],
) -> None:
    envelope = json.dumps({
        "event_id": new_uuid(),
        "event_type": event_type,
        "timestamp": utc_now().isoformat(),
        "organization_id": organization_id,
        "branch_id": branch_id,
        "team_id": team_id,
        "user_id": user_id,
        "payload": payload,
    })
    channels = _target_channels(
        organization_id=organization_id,
        branch_id=branch_id,
        team_id=team_id,
        user_id=user_id,
    )
    if is_redis_enabled():
        try:
            redis = get_async_redis()
            for ch in channels:
                await redis.publish(ch, envelope)
        except Exception as exc:
            logger.warning("redis_publish_failed", event_type=event_type, error=str(exc))

    # Also deliver immediately to local in-process WS manager (useful in single-process & unit tests)
    await ws_manager.dispatch_local(channels, envelope)


def publish_event_sync(
    *,
    organization_id: str,
    branch_id: str | None = None,
    team_id: str | None = None,
    user_id: str | None = None,
    event_type: str,
    payload: dict[str, Any],
) -> None:
    envelope = json.dumps({
        "event_id": new_uuid(),
        "event_type": event_type,
        "timestamp": utc_now().isoformat(),
        "organization_id": organization_id,
        "branch_id": branch_id,
        "team_id": team_id,
        "user_id": user_id,
        "payload": payload,
    })
    channels = _target_channels(
        organization_id=organization_id,
        branch_id=branch_id,
        team_id=team_id,
        user_id=user_id,
    )
    if is_redis_enabled():
        try:
            redis = get_sync_redis()
            for ch in channels:
                redis.publish(ch, envelope)
            redis.close()
        except Exception as exc:
            logger.warning("redis_sync_publish_failed", event_type=event_type, error=str(exc))


@dataclass(eq=False)
class ClientConnection:
    websocket: WebSocket
    actor: ActorContext
    channels: list[str]
    queue: asyncio.Queue[str] = field(default_factory=lambda: asyncio.Queue(maxsize=100))
    seen_event_ids: list[str] = field(default_factory=list)


class ScopedWebSocketManager:
    def __init__(self) -> None:
        self._channel_clients: dict[str, set[ClientConnection]] = {}
        self._lock = asyncio.Lock()
        self._pubsub_task: asyncio.Task | None = None

    async def connect(self, websocket: WebSocket, actor: ActorContext) -> ClientConnection:
        await websocket.accept()
        channels = compute_authorized_channels(actor)
        conn = ClientConnection(websocket=websocket, actor=actor, channels=channels)
        async with self._lock:
            for ch in channels:
                self._channel_clients.setdefault(ch, set()).add(conn)
        return conn

    async def disconnect(self, conn: ClientConnection) -> None:
        async with self._lock:
            for ch in conn.channels:
                subs = self._channel_clients.get(ch)
                if subs:
                    subs.discard(conn)
                    if not subs:
                        self._channel_clients.pop(ch, None)

    async def dispatch_local(self, channels: list[str], envelope: str) -> None:
        try:
            event_id = json.loads(envelope).get("event_id", "")
        except Exception:
            event_id = ""

        async with self._lock:
            targets: set[ClientConnection] = set()
            for ch in channels:
                targets |= self._channel_clients.get(ch, set())

        for conn in targets:
            if event_id and event_id in conn.seen_event_ids:
                continue
            if event_id:
                conn.seen_event_ids.append(event_id)
                if len(conn.seen_event_ids) > 200:
                    conn.seen_event_ids.pop(0)
            if not conn.queue.full():
                await conn.queue.put(envelope)

    async def start_redis_fanout(self) -> None:
        if not is_redis_enabled():
            logger.info("ws_pubsub_using_in_memory_only")
            return
        if self._pubsub_task is not None and not self._pubsub_task.done():
            return
        self._pubsub_task = asyncio.create_task(self._run_pubsub_loop())

    async def stop_redis_fanout(self) -> None:
        if self._pubsub_task and not self._pubsub_task.done():
            self._pubsub_task.cancel()
            try:
                await self._pubsub_task
            except asyncio.CancelledError:
                pass

    async def _run_pubsub_loop(self) -> None:
        while True:
            try:
                redis = get_async_pubsub_redis()
                pubsub = redis.pubsub()
                await pubsub.psubscribe(f"{_channel_prefix()}:*")
                async for message in pubsub.listen():
                    if message.get("type") not in ("message", "pmessage"):
                        continue
                    channel = str(message.get("channel", ""))
                    data = str(message.get("data", ""))
                    await self.dispatch_local([channel], data)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                if get_settings().APP_ENV == "development":
                    logger.info("ws_pubsub_using_in_memory_fallback", reason=str(exc))
                    break
                logger.warning("ws_pubsub_reconnecting", error=str(exc))
                await asyncio.sleep(5.0)


ws_manager = ScopedWebSocketManager()
