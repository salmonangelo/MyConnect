import io
import math
import struct
import wave
from collections.abc import Mapping
from typing import Any

from app.integrations.telephony.base import (
    IncomingRouteRequest,
    IncomingRouteResolution,
    NormalizedCallEvent,
    OutgoingCallRequest,
    ProviderCallResult,
    ProviderHealth,
    RecordingFetchResult,
)
from app.models.base import new_uuid

_STATUS_MAP = {
    "queued": "queued",
    "ringing": "ringing",
    "in-progress": "connected",
    "connected": "connected",
    "answered": "connected",
    "completed": "completed",
    "missed": "missed",
    "busy": "busy",
    "failed": "failed",
    "no-answer": "no_answer",
    "no_answer": "no_answer",
    "canceled": "cancelled",
    "cancelled": "cancelled",
}


def generate_synthetic_wav(duration_seconds: int = 2, sample_rate: int = 8000) -> bytes:
    """Create a deterministic dual-tone WAV recording artifact with zero external binaries."""
    num_samples = max(1, duration_seconds) * sample_rate
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(num_samples):
            t = i / sample_rate
            sample = int(6000 * math.sin(2 * math.pi * 440.0 * t))
            frames.extend(struct.pack("<h", sample))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


class SimulatedTelephonyProvider:
    provider_name = "simulator"

    async def initiate_outgoing_call(self, req: OutgoingCallRequest) -> ProviderCallResult:
        provider_call_id = f"sim_{new_uuid()}"
        return ProviderCallResult(
            provider_name=self.provider_name,
            provider_call_id=provider_call_id,
            initial_status="ringing",
            raw_response={
                "CallSid": provider_call_id,
                "Status": "ringing",
                "From": req.employee_phone_e164,
                "To": req.customer_phone_e164,
                "CallerId": req.caller_id_e164,
                "CustomField": req.custom_field,
            },
        )

    async def configure_or_resolve_incoming_route(
        self, req: IncomingRouteRequest
    ) -> IncomingRouteResolution:
        if not req.candidate_agent_phones:
            return IncomingRouteResolution(routed_to_phones=[], plain_text_body="", http_status=404)
        body = ",".join(req.candidate_agent_phones)
        return IncomingRouteResolution(
            routed_to_phones=req.candidate_agent_phones,
            plain_text_body=body,
            http_status=200,
        )

    async def get_call_details(self, provider_call_id: str) -> dict[str, Any]:
        return {"CallSid": provider_call_id, "Provider": "simulator", "Status": "ok"}

    def process_status_callback(
        self, payload: Mapping[str, Any], headers: Mapping[str, str], query_params: Mapping[str, str]
    ) -> NormalizedCallEvent:
        raw_status = str(payload.get("Status") or payload.get("status") or "completed").lower()
        normalized = _STATUS_MAP.get(raw_status, "failed")
        duration = int(payload.get("ConversationDuration") or payload.get("duration_seconds") or 0)
        return NormalizedCallEvent(
            provider=self.provider_name,
            provider_call_id=str(payload.get("CallSid") or payload.get("provider_call_id") or ""),
            event_type=f"call.{normalized}",
            normalized_status=normalized,
            direction=str(payload.get("Direction")) if payload.get("Direction") else None,
            from_e164=str(payload.get("From")) if payload.get("From") else None,
            to_e164=str(payload.get("To")) if payload.get("To") else None,
            duration_seconds=duration,
            recording_source_url=payload.get("RecordingUrl") or (
                f"sim://recording/{payload.get('CallSid')}" if normalized == "completed" else None
            ),
            custom_field=str(payload.get("CustomField")) if payload.get("CustomField") else None,
            event_timestamp=str(payload.get("DateUpdated") or ""),
            raw_payload=dict(payload),
        )

    async def get_recording_reference(
        self, provider_call_id: str, recording_url: str | None
    ) -> RecordingFetchResult:
        wav_bytes = generate_synthetic_wav(duration_seconds=2)
        return RecordingFetchResult(audio_bytes=wav_bytes, mime_type="audio/wav", extension="wav")

    async def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            provider=self.provider_name,
            healthy=True,
            message="SimulatedTelephonyProvider active and deterministic",
        )
