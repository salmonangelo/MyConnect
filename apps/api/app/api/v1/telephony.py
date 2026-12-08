from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorContext, extract_client_ip, get_current_actor, require_permissions
from app.core.database import get_db
from app.schemas.telephony import (
    CallDetailResponse,
    CallInitiateRequest,
    CallResponse,
    CallSimulateEventRequest,
    DispositionCreateRequest,
    PaginatedCallsResponse,
    RecordingAccessUrlResponse,
    SimulatedIncomingCallRequest,
    TelephonyConfigResponse,
    TelephonyConfigUpdate,
    TelephonyHealthResponse,
    TelephonyNumbersUpdate,
)
from app.services import telephony_service

router = APIRouter(tags=["telephony"])


@router.get("/telephony/config", response_model=TelephonyConfigResponse)
async def get_config(
    actor: ActorContext = Depends(require_permissions("telephony:config_read")),
    db: AsyncSession = Depends(get_db),
):
    return await telephony_service.get_telephony_config(db, actor)


@router.put("/telephony/config", response_model=TelephonyConfigResponse)
async def update_config(
    payload: TelephonyConfigUpdate,
    actor: ActorContext = Depends(require_permissions("telephony:config_write")),
    db: AsyncSession = Depends(get_db),
):
    return await telephony_service.update_telephony_config(db, actor, payload)


@router.put("/telephony/numbers", response_model=TelephonyConfigResponse)
async def set_numbers(
    payload: TelephonyNumbersUpdate,
    actor: ActorContext = Depends(require_permissions("telephony:config_write")),
    db: AsyncSession = Depends(get_db),
):
    return await telephony_service.set_two_virtual_numbers(db, actor, payload)


@router.post("/telephony/health-check", response_model=TelephonyHealthResponse)
async def test_health(
    actor: ActorContext = Depends(require_permissions("telephony:config_write")),
    db: AsyncSession = Depends(get_db),
):
    return await telephony_service.run_health_check(db, actor)


@router.post("/calls/initiate", response_model=CallResponse, status_code=201)
async def initiate_call(
    payload: CallInitiateRequest,
    actor: ActorContext = Depends(require_permissions("calls:initiate")),
    db: AsyncSession = Depends(get_db),
):
    return await telephony_service.initiate_outgoing_call(db, actor, payload)


@router.get("/calls", response_model=PaginatedCallsResponse)
async def list_calls(
    direction: str | None = Query(default=None),
    status: str | None = Query(default=None),
    branch_id: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    actor: ActorContext = Depends(require_permissions("calls:read")),
    db: AsyncSession = Depends(get_db),
):
    return await telephony_service.list_calls(
        db, actor, direction=direction, status=status, branch_id=branch_id, page=page, page_size=page_size
    )


@router.get("/calls/{call_id}", response_model=CallDetailResponse)
async def get_call(
    call_id: str,
    actor: ActorContext = Depends(require_permissions("calls:read")),
    db: AsyncSession = Depends(get_db),
):
    return await telephony_service.get_call_detail(db, actor, call_id)


@router.post("/calls/{call_id}/disposition", response_model=CallResponse)
async def submit_disposition(
    call_id: str,
    payload: DispositionCreateRequest,
    actor: ActorContext = Depends(require_permissions("dispositions:write")),
    db: AsyncSession = Depends(get_db),
):
    return await telephony_service.submit_disposition(db, actor, call_id, payload)


@router.post("/calls/{call_id}/simulate-event", response_model=CallResponse)
async def simulate_event(
    call_id: str,
    payload: CallSimulateEventRequest,
    actor: ActorContext = Depends(require_permissions("calls:read")),
    db: AsyncSession = Depends(get_db),
):
    return await telephony_service.simulate_call_event(db, actor, call_id, payload)


@router.post("/telephony/webhooks/simulator/incoming", response_model=CallResponse)
async def simulate_incoming(
    payload: SimulatedIncomingCallRequest,
    actor: ActorContext = Depends(require_permissions("calls:read")),
    db: AsyncSession = Depends(get_db),
):
    return await telephony_service.simulate_incoming_call(db, actor, payload.caller_phone)


@router.post("/telephony/webhooks/exotel/status")
async def exotel_status_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        payload = await request.json()
    else:
        form = await request.form()
        payload = dict(form)
    headers = {k.lower(): v for k, v in request.headers.items()}
    query_params = dict(request.query_params)
    return await telephony_service.handle_exotel_status_webhook(
        db,
        payload=payload,
        headers=headers,
        query_params=query_params,
        client_ip=extract_client_ip(request),
    )


@router.get("/telephony/webhooks/exotel/incoming-route")
async def exotel_incoming_route(
    request: Request,
    CallSid: str = Query(...),
    From: str | None = Query(default=None),
    CallFrom: str | None = Query(default=None),
    To: str | None = Query(default=None),
    CallTo: str | None = Query(default=None),
    token: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    caller = From or CallFrom or ""
    virtual_num = To or CallTo or ""
    status_code, plain_body, _ = await telephony_service.resolve_incoming_call_route(
        db,
        to_number=virtual_num,
        caller_number=caller,
        provider_call_id=CallSid,
        token=token,
        require_token=True,
        client_ip=extract_client_ip(request),
    )
    return Response(content=plain_body, status_code=status_code, media_type="text/plain")


@router.get("/telephony/webhooks/exotel/passthru")
async def exotel_passthru(
    CallSid: str = Query(...),
    DialCallStatus: str | None = Query(default=None),
    token: str | None = Query(default=None),
    request: Request = None,  # type: ignore[assignment]
    db: AsyncSession = Depends(get_db),
):
    if DialCallStatus:
        await telephony_service.handle_exotel_status_webhook(
            db,
            payload={"CallSid": CallSid, "Status": DialCallStatus},
            headers={k.lower(): v for k, v in request.headers.items()} if request else {},
            query_params=dict(request.query_params) if request else {"token": token or ""},
            client_ip=extract_client_ip(request) if request else None,
        )
    return Response(content="OK", status_code=200, media_type="text/plain")


@router.post("/recordings/{call_id}/access-url", response_model=RecordingAccessUrlResponse)
async def create_recording_access_url(
    call_id: str,
    actor: ActorContext = Depends(get_current_actor),
    db: AsyncSession = Depends(get_db),
):
    return await telephony_service.issue_recording_access_url(db, actor, call_id)


@router.get("/recordings/stream/{token}")
async def stream_recording(token: str, db: AsyncSession = Depends(get_db)):
    data, mime_type = await telephony_service.stream_recording_bytes(db, token)
    return Response(
        content=data,
        media_type=mime_type,
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate",
            "X-Content-Type-Options": "nosniff",
        },
    )
