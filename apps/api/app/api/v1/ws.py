import asyncio
import json

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, WebSocketException, status

from app.api.deps import build_actor_context
from app.core.database import AsyncSessionLocal
from app.core.redis import get_async_redis
from app.services.realtime_service import ws_manager

router = APIRouter(tags=["websocket"])


@router.websocket("/ws/events")
async def websocket_events(
    websocket: WebSocket,
    ticket: str | None = Query(default=None),
):
    if not ticket:
        raise WebSocketException(code=status.WS_1008_POLICY_VIOLATION, reason="Missing ws ticket")

    try:
        redis = get_async_redis()
        raw = await redis.getdel(f"ws_ticket:{ticket}")
    except Exception:
        raw = None

    if not raw:
        raise WebSocketException(
            code=status.WS_1008_POLICY_VIOLATION, reason="Invalid or expired ticket"
        )

    ticket_data = json.loads(raw)
    try:
        # Use a short-lived DB session and close it BEFORE accepting/holding the WebSocket open
        async with AsyncSessionLocal() as db:
            actor = await build_actor_context(
                db,
                user_id=ticket_data["user_id"],
                session_id=ticket_data.get("session_id", ""),
                token_version=ticket_data.get("token_version"),
            )
    except Exception as exc:
        raise WebSocketException(
            code=status.WS_1008_POLICY_VIOLATION, reason="Unauthorized"
        ) from exc

    conn = await ws_manager.connect(websocket, actor)

    async def _writer() -> None:
        while True:
            msg = await conn.queue.get()
            await websocket.send_text(msg)

    async def _heartbeat() -> None:
        while True:
            await asyncio.sleep(25)
            await websocket.send_text(json.dumps({"event_type": "system.ping"}))

    writer_task = asyncio.create_task(_writer())
    hb_task = asyncio.create_task(_heartbeat())

    try:
        await websocket.send_text(
            json.dumps({
                "event_type": "system.connected",
                "channels": conn.channels,
                "role": actor.role,
            })
        )
        while True:
            _ = await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        writer_task.cancel()
        hb_task.cancel()
        await asyncio.gather(writer_task, hb_task, return_exceptions=True)
        await ws_manager.disconnect(conn)
