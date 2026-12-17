import asyncio
import json

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, WebSocketException, status

from app.api.deps import build_actor_context
from app.core.database import AsyncSessionLocal
from app.services.exotel_voice_service import handle_exotel_voicebot_websocket
from app.services.realtime_service import consume_ws_ticket, ws_manager
from app.services.tone_ws_service import handle_tone_media_websocket

router = APIRouter(tags=["websocket"])


@router.websocket("/ws/events")
async def websocket_events(
    websocket: WebSocket,
    ticket: str | None = Query(default=None),
):
    if not ticket:
        raise WebSocketException(code=status.WS_1008_POLICY_VIOLATION, reason="Missing ws ticket")

    raw = await consume_ws_ticket(ticket)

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


@router.websocket("/ws/tone/media")
async def tone_media_websocket(
    websocket: WebSocket,
    callId: str | None = Query(default=None),
):
    """Inbound Tone BYO Voice Media Streams WebSocket endpoint."""
    await handle_tone_media_websocket(websocket, query_call_id=callId)


@router.websocket("/ws/twilio/media")
async def twilio_media_websocket(websocket: WebSocket):
    """Inbound Twilio Media Streams WebSocket endpoint (8kHz mulaw bidirectional AI voice)."""
    await handle_tone_media_websocket(websocket)


@router.websocket("/ws/exotel/media")
async def exotel_media_websocket(websocket: WebSocket):
    """Inbound Exotel Voicebot bidirectional WebSocket endpoint."""
    await handle_exotel_voicebot_websocket(websocket)
