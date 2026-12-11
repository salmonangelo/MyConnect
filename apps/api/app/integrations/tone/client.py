import socket
from dataclasses import dataclass
from ipaddress import ip_address
from typing import Any
from urllib.parse import urlparse

import httpx

from app.core.config import get_settings
from app.core.errors import ConflictError, DomainError, ValidationDomainError
from app.core.logging import get_logger

logger = get_logger(__name__)

_DEFAULT_TONE_BASE_URL = "https://api.usetone.ai"
_CALLS_PATH = "/v1/calls"


class ToneClientError(DomainError):
    """Base domain error for Tone REST API failures."""

    def __init__(
        self, detail: str, *, code: str = "tone_api_error", status_code: int = 502
    ) -> None:
        super().__init__(detail, code=code)
        self.status_code = status_code


class ToneConfigurationError(ToneClientError):
    def __init__(self, detail: str) -> None:
        super().__init__(detail, code="tone_configuration_error", status_code=500)


class ToneAuthenticationError(ToneClientError):
    def __init__(self, detail: str = "Tone API authentication failed") -> None:
        super().__init__(detail, code="tone_authentication_error", status_code=502)


class ToneComplianceError(ToneClientError):
    def __init__(
        self, detail: str = "Tone compliance check refused call", *, code: str = "tone_compliance"
    ) -> None:
        super().__init__(detail, code=code, status_code=422)


class ToneRateLimitError(ToneClientError):
    def __init__(
        self,
        detail: str = "Tone API rate limit exceeded",
        *,
        retry_after_seconds: float | None = None,
    ) -> None:
        super().__init__(detail, code="tone_rate_limit", status_code=429)
        self.retry_after_seconds = retry_after_seconds


class ToneTimeoutError(ToneClientError):
    def __init__(self, detail: str = "Tone API request timed out") -> None:
        super().__init__(detail, code="tone_timeout", status_code=504)


class ToneNetworkError(ToneClientError):
    def __init__(self, detail: str = "Network error communicating with Tone API") -> None:
        super().__init__(detail, code="tone_network_error", status_code=502)


class ToneUpstreamError(ToneClientError):
    def __init__(self, detail: str = "Tone API upstream error") -> None:
        super().__init__(detail, code="tone_upstream_error", status_code=502)


@dataclass(frozen=True)
class ToneCallCreateResult:
    call_id: str
    status: str


def validate_tone_base_url(raw_url: str) -> str:
    cleaned = (raw_url or "").strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ToneConfigurationError("Tone base URL must use HTTPS with a valid hostname")
    host = parsed.hostname.lower()
    try:
        ip = ip_address(socket.gethostbyname(host))
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise ToneConfigurationError("Private or internal Tone base URL targets are prohibited")
    except OSError:
        pass
    return cleaned


def _extract_tone_error_info(resp: httpx.Response) -> tuple[str | None, str | None, str | None]:
    try:
        data: Any = resp.json()
    except ValueError:
        return None, None, None
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        err = data["error"]
        err_type = str(err.get("type"))[:48] if err.get("type") else None
        err_code = str(err.get("code"))[:64] if err.get("code") else None
        raw_msg = str(err.get("message") or "").replace("\r", " ").replace("\n", " ").strip()
        if "tone_test_" in raw_msg or "tone_live_" in raw_msg:
            raw_msg = ""
        err_msg = raw_msg[:220] if raw_msg else None
        return err_type, err_code, err_msg
    return None, None, None


def _parse_retry_after(headers: httpx.Headers) -> float | None:
    raw = headers.get("retry-after")
    if not raw:
        return None
    try:
        val = float(raw.strip())
        return val if val >= 0 else None
    except ValueError:
        return None


class ToneAPIClient:
    """Async REST client for Tone BYO voice call initiation (`POST /v1/calls`)."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = _DEFAULT_TONE_BASE_URL,
        timeout_seconds: float = 15.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        cleaned_key = (api_key or "").strip()
        if not cleaned_key:
            raise ToneConfigurationError("TONE_API_KEY is required")
        if timeout_seconds <= 0:
            raise ToneConfigurationError("TONE_REQUEST_TIMEOUT must be positive")
        self.api_key = cleaned_key
        self.base_url = validate_tone_base_url(base_url)
        self.timeout_seconds = float(timeout_seconds)
        self._injected_client = client

    async def create_byo_call(
        self,
        *,
        number_id: str,
        to_e164: str,
        variables: dict[str, str],
        idempotency_key: str,
    ) -> ToneCallCreateResult:
        """Initiate an outbound BYO call without sending agentId."""
        clean_number_id = number_id.strip()
        clean_to = to_e164.strip()
        clean_idem = idempotency_key.strip()
        if not clean_number_id:
            raise ValidationDomainError("Tone numberId is required for BYO outbound calls")
        if not clean_to:
            raise ValidationDomainError("Destination toE164 is required")
        if not clean_idem:
            raise ValidationDomainError("Idempotency-Key is required for Tone call requests")

        # Explicitly omit agentId for BYO WebSocket numbers per Tone API contract.
        payload: dict[str, Any] = {
            "numberId": clean_number_id,
            "toE164": clean_to,
            "variables": {str(k): str(v) for k, v in variables.items()},
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Idempotency-Key": clean_idem,
            "Content-Type": "application/json",
        }
        url = f"{self.base_url}{_CALLS_PATH}"

        try:
            if self._injected_client is not None:
                resp = await self._injected_client.post(
                    url, json=payload, headers=headers, timeout=self.timeout_seconds
                )
            else:
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    resp = await client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            logger.warning("tone_api_call_timeout", number_id=clean_number_id)
            raise ToneTimeoutError() from exc
        except httpx.RequestError as exc:
            logger.warning(
                "tone_api_call_network_error",
                number_id=clean_number_id,
                error_type=type(exc).__name__,
            )
            raise ToneNetworkError() from exc

        if resp.status_code >= 400:
            err_type, err_code, err_msg = _extract_tone_error_info(resp)
            logger.warning(
                "tone_api_call_rejected",
                status_code=resp.status_code,
                error_type=err_type,
                error_code=err_code,
                error_message=err_msg,
                number_id=clean_number_id,
            )
            if resp.status_code in (401, 403):
                raise ToneAuthenticationError("Tone API authentication failed")
            if resp.status_code == 409:
                raise ConflictError(
                    "Tone API rejected duplicate or conflicting call request",
                    code="tone_duplicate_request",
                )
            if resp.status_code == 429:
                raise ToneRateLimitError(
                    "Tone API rate limit exceeded",
                    retry_after_seconds=_parse_retry_after(resp.headers),
                )
            if resp.status_code in (400, 422):
                if err_type == "compliance" or (
                    err_code
                    and any(tok in err_code.lower() for tok in ("dnc", "compliance", "ndnc"))
                ):
                    raise ToneComplianceError(
                        f"Tone compliance gate refused call ({err_code or 'compliance'})",
                        code="tone_compliance_refused",
                    )
                detail_suffix = f": {err_msg}" if err_msg else ""
                err_label = err_code or f"HTTP {resp.status_code}"
                raise ValidationDomainError(
                    f"Tone API rejected call parameters ({err_label}){detail_suffix}",
                    code="tone_invalid_request",
                )
            raise ToneUpstreamError(f"Tone API upstream failure (HTTP {resp.status_code})")

        try:
            body: Any = resp.json()
        except ValueError as exc:
            raise ToneUpstreamError("Tone API returned non-JSON response") from exc

        data = body.get("data") if isinstance(body, dict) else None
        if (
            not isinstance(data, dict)
            or not isinstance(data.get("id"), str)
            or not data["id"].strip()
        ):
            raise ToneUpstreamError("Tone API response missing call id")

        call_id = data["id"].strip()
        call_status = str(data.get("status") or "queued").strip()
        logger.info(
            "tone_api_call_queued",
            tone_call_id=call_id,
            tone_status=call_status,
            number_id=clean_number_id,
        )
        return ToneCallCreateResult(call_id=call_id, status=call_status)


def get_tone_api_client(
    *,
    api_key_override: str | None = None,
    base_url_override: str | None = None,
    timeout_override: float | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> ToneAPIClient:
    """Resolve and initialize the server-side Tone REST client from Settings."""
    settings = get_settings()
    if not settings.TONE_VOICE_ENABLED:
        raise ToneConfigurationError(
            "Tone voice integration is disabled (TONE_VOICE_ENABLED=false)"
        )
    api_key = (api_key_override if api_key_override is not None else settings.TONE_API_KEY).strip()
    if not api_key:
        raise ToneConfigurationError("TONE_API_KEY is required for Tone outbound calls")
    expected_prefix = "tone_test_" if settings.TONE_ENVIRONMENT == "test" else "tone_live_"
    if not api_key.startswith(expected_prefix):
        raise ToneConfigurationError(
            "TONE_API_KEY prefix does not match configured TONE_ENVIRONMENT"
        )
    resolved_timeout = (
        timeout_override if timeout_override is not None else settings.TONE_REQUEST_TIMEOUT
    )
    return ToneAPIClient(
        api_key=api_key,
        base_url=base_url_override or settings.TONE_BASE_URL,
        timeout_seconds=resolved_timeout,
        client=http_client,
    )
