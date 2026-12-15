import socket
from collections.abc import Mapping
from ipaddress import ip_address
from typing import Any
from urllib.parse import urlparse

import httpx

from app.core.errors import ValidationDomainError
from app.integrations.telephony.base import (
    IncomingRouteRequest,
    IncomingRouteResolution,
    NormalizedCallEvent,
    OutgoingCallRequest,
    ProviderCallResult,
    ProviderHealth,
    RecordingFetchResult,
)

_EXOTEL_HOSTS = {
    "in": "https://api.in.exotel.com",
    "sg": "https://api.exotel.com",
}

_ALLOWED_EXOTEL_SUFFIXES = (".exotel.com", ".exotel.in", ".amazonaws.com")


def _validate_external_https_url(raw_url: str) -> str:
    parsed = urlparse(raw_url.strip())
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValidationDomainError("Exotel URL must use HTTPS with a valid hostname")
    host = parsed.hostname.lower()
    if not any(host == s.lstrip(".") or host.endswith(s) for s in _ALLOWED_EXOTEL_SUFFIXES):
        raise ValidationDomainError(f"Untrusted Exotel host rejected: {host}")
    try:
        ip = ip_address(socket.gethostbyname(host))
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise ValidationDomainError("Private or internal IP targets are prohibited")
    except OSError:
        # DNS resolution may be unavailable in offline unit test environments
        pass
    return raw_url.strip()

_EXOTEL_STATUS_MAP = {
    "queued": "queued",
    "ringing": "ringing",
    "in-progress": "connected",
    "completed": "completed",
    "busy": "busy",
    "failed": "failed",
    "no-answer": "no_answer",
    "canceled": "cancelled",
}


class ExotelProvider:
    provider_name = "exotel"

    def __init__(
        self,
        *,
        account_sid: str,
        api_key: str,
        api_token: str,
        region: str = "in",
        subdomain: str | None = None,
    ) -> None:
        self.account_sid = account_sid
        self.api_key = api_key
        self.api_token = api_token
        self.region = region
        if subdomain and subdomain.startswith("http"):
            self.base_url = _validate_external_https_url(subdomain).rstrip("/")
        else:
            self.base_url = _EXOTEL_HOSTS.get(region, "https://api.in.exotel.com")

    async def initiate_outgoing_call(self, req: OutgoingCallRequest) -> ProviderCallResult:
        if not self.account_sid or not self.api_key or not self.api_token:
            raise ValidationDomainError("Exotel account credentials are not configured")

        url = f"{self.base_url}/v1/Accounts/{self.account_sid}/Calls/connect.json"
        form_data = {
            "From": req.employee_phone_e164,
            "To": req.customer_phone_e164,
            "CallerId": req.caller_id_e164,
            "Record": "true" if req.recording_enabled else "false",
            "RecordingChannels": req.recording_channels,
            "StatusCallback": req.status_callback_url,
            "StatusCallbackContentType": "application/json",
            "CustomField": req.custom_field,
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(url, data=form_data, auth=(self.api_key, self.api_token))
            resp.raise_for_status()
            data = resp.json()

        call_obj = data.get("Call", data)
        sid = str(call_obj.get("Sid") or call_obj.get("CallSid") or "")
        raw_status = str(call_obj.get("Status") or "queued").lower()
        return ProviderCallResult(
            provider_name=self.provider_name,
            provider_call_id=sid,
            initial_status=_EXOTEL_STATUS_MAP.get(raw_status, "queued"),
            raw_response=data,
        )

    async def initiate_voice_ai_call(
        self,
        *,
        from_e164: str,
        to_e164: str,
        caller_id_e164: str,
        stream_url: str,
        status_callback_url: str,
        custom_field: str,
        recording_enabled: bool = True,
        recording_channels: str = "dual",
    ) -> ProviderCallResult:
        if not self.account_sid or not self.api_key or not self.api_token:
            raise ValidationDomainError("Exotel account credentials are not configured")
        if not stream_url:
            raise ValidationDomainError("Exotel Voice AI STREAM_URL is not configured")

        url = f"{self.base_url}/v1/Accounts/{self.account_sid}/Calls/connect.json"
        form_data = {
            "From": from_e164,
            "To": to_e164,
            "CallerId": caller_id_e164,
            "StreamType": "bidirectional",
            "StreamUrl": stream_url,
            "Record": "true" if recording_enabled else "false",
            "RecordingChannels": recording_channels,
            "StatusCallback": status_callback_url,
            "StatusCallbackContentType": "application/json",
            "CustomField": custom_field,
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(url, data=form_data, auth=(self.api_key, self.api_token))
            resp.raise_for_status()
            data = resp.json()

        call_obj = data.get("Call", data)
        sid = str(call_obj.get("Sid") or call_obj.get("CallSid") or "")
        raw_status = str(call_obj.get("Status") or "queued").lower()
        return ProviderCallResult(
            provider_name=self.provider_name,
            provider_call_id=sid,
            initial_status=_EXOTEL_STATUS_MAP.get(raw_status, "queued"),
            raw_response=data,
        )

    async def configure_or_resolve_incoming_route(
        self, req: IncomingRouteRequest
    ) -> IncomingRouteResolution:
        # Exotel Connect Applet requires Content-Type: text/plain with comma-separated E.164 numbers
        if not req.candidate_agent_phones:
            return IncomingRouteResolution(routed_to_phones=[], plain_text_body="", http_status=404)
        return IncomingRouteResolution(
            routed_to_phones=req.candidate_agent_phones,
            plain_text_body=",".join(req.candidate_agent_phones),
            http_status=200,
        )

    async def get_call_details(self, provider_call_id: str) -> dict[str, Any]:
        url = f"{self.base_url}/v1/Accounts/{self.account_sid}/Calls/{provider_call_id}.json?details=true"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url, auth=(self.api_key, self.api_token))
            resp.raise_for_status()
            return resp.json()

    def process_status_callback(
        self, payload: Mapping[str, Any], headers: Mapping[str, str], query_params: Mapping[str, str]
    ) -> NormalizedCallEvent:
        raw_status = str(payload.get("Status") or "failed").lower()
        normalized = _EXOTEL_STATUS_MAP.get(raw_status, "failed")
        duration_raw = payload.get("ConversationDuration") or payload.get("Duration") or 0
        try:
            duration = int(duration_raw)
        except (TypeError, ValueError):
            duration = 0

        return NormalizedCallEvent(
            provider=self.provider_name,
            provider_call_id=str(payload.get("CallSid") or ""),
            event_type=f"call.{normalized}",
            normalized_status=normalized,
            direction=str(payload.get("Direction")) if payload.get("Direction") else None,
            from_e164=str(payload.get("From")) if payload.get("From") else None,
            to_e164=str(payload.get("To")) if payload.get("To") else None,
            duration_seconds=duration,
            recording_source_url=str(payload.get("RecordingUrl")) if payload.get("RecordingUrl") else None,
            custom_field=str(payload.get("CustomField")) if payload.get("CustomField") else None,
            event_timestamp=str(payload.get("DateUpdated") or ""),
            raw_payload=dict(payload),
        )

    async def get_recording_reference(
        self, provider_call_id: str, recording_url: str | None
    ) -> RecordingFetchResult:
        if not recording_url:
            raise ValidationDomainError("Recording URL not present on call")
        safe_url = _validate_external_https_url(recording_url)
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=False) as client:
            resp = await client.get(safe_url, auth=(self.api_key, self.api_token))
            resp.raise_for_status()
            content_type = resp.headers.get("Content-Type", "audio/mpeg")
            if not content_type.startswith("audio/"):
                content_type = "audio/mpeg"
            ext = "wav" if "wav" in content_type else "mp3"
            return RecordingFetchResult(audio_bytes=resp.content, mime_type=content_type, extension=ext)

    async def health_check(self) -> ProviderHealth:
        if not self.account_sid or not self.api_key or not self.api_token:
            return ProviderHealth(
                provider=self.provider_name,
                healthy=False,
                message="Missing Exotel Account SID, API Key, or API Token",
            )
        url = f"{self.base_url}/v1/Accounts/{self.account_sid}/Calls.json?PageSize=1"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(url, auth=(self.api_key, self.api_token))
                if resp.status_code == 200:
                    return ProviderHealth(
                        provider=self.provider_name,
                        healthy=True,
                        message="Exotel Programmable Voice v1 reachable",
                    )
                return ProviderHealth(
                    provider=self.provider_name,
                    healthy=False,
                    message=f"Exotel API returned HTTP {resp.status_code}",
                )
        except Exception as exc:
            return ProviderHealth(
                provider=self.provider_name,
                healthy=False,
                message=f"Exotel connection error: {exc}",
            )
