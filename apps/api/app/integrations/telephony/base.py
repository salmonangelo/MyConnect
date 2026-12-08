from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class OutgoingCallRequest:
    call_id: str
    organization_id: str
    employee_phone_e164: str
    customer_phone_e164: str
    caller_id_e164: str
    recording_enabled: bool
    recording_channels: str
    status_callback_url: str
    custom_field: str


@dataclass(frozen=True)
class ProviderCallResult:
    provider_name: str
    provider_call_id: str
    initial_status: str
    raw_response: dict[str, Any]


@dataclass(frozen=True)
class IncomingRouteRequest:
    organization_id: str
    provider_call_id: str
    caller_e164: str
    incoming_virtual_number_e164: str
    candidate_agent_phones: list[str]


@dataclass(frozen=True)
class IncomingRouteResolution:
    routed_to_phones: list[str]
    plain_text_body: str
    http_status: int


@dataclass(frozen=True)
class NormalizedCallEvent:
    provider: str
    provider_call_id: str
    event_type: str
    normalized_status: str
    direction: str | None
    from_e164: str | None
    to_e164: str | None
    duration_seconds: int
    recording_source_url: str | None
    custom_field: str | None
    event_timestamp: str
    raw_payload: dict[str, Any]


@dataclass(frozen=True)
class ProviderHealth:
    provider: str
    healthy: bool
    message: str


@dataclass(frozen=True)
class RecordingFetchResult:
    audio_bytes: bytes
    mime_type: str
    extension: str


class TelephonyProvider(Protocol):
    provider_name: str

    async def initiate_outgoing_call(self, req: OutgoingCallRequest) -> ProviderCallResult: ...

    async def configure_or_resolve_incoming_route(
        self, req: IncomingRouteRequest
    ) -> IncomingRouteResolution: ...

    async def get_call_details(self, provider_call_id: str) -> dict[str, Any]: ...

    def process_status_callback(
        self, payload: Mapping[str, Any], headers: Mapping[str, str], query_params: Mapping[str, str]
    ) -> NormalizedCallEvent: ...

    async def get_recording_reference(
        self, provider_call_id: str, recording_url: str | None
    ) -> RecordingFetchResult: ...

    async def health_check(self) -> ProviderHealth: ...
