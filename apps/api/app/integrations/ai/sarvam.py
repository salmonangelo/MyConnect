import socket
import time
from ipaddress import ip_address
from typing import Any
from urllib.parse import urlparse

import httpx

from app.core.logging import get_logger
from app.integrations.ai.base import (
    AIAuthenticationError,
    AIChatRequest,
    AIChatResponse,
    AIConfigurationError,
    AINetworkError,
    AIProviderError,
    AIRateLimitError,
    AITimeoutError,
    AIUpstreamServerError,
    AIUsage,
    BaseAIProvider,
    build_chat_messages,
)

logger = get_logger(__name__)

_DEFAULT_SARVAM_BASE_URL = "https://api.sarvam.ai"
_DEFAULT_SARVAM_CHAT_MODEL = "sarvam-105b"
_CHAT_COMPLETIONS_PATH = "/v2/chat/completions"


def _validate_sarvam_base_url(raw_url: str) -> str:
    cleaned = (raw_url or "").strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme != "https" or not parsed.hostname:
        raise AIConfigurationError("Sarvam base URL must use HTTPS with a valid hostname")
    host = parsed.hostname.lower()
    try:
        ip = ip_address(socket.gethostbyname(host))
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise AIConfigurationError("Private or internal Sarvam base URL targets are prohibited")
    except OSError:
        # Offline/sandboxed unit test environments may not resolve DNS
        pass
    return cleaned


def _parse_retry_after(headers: httpx.Headers) -> float | None:
    raw = headers.get("retry-after")
    if not raw:
        return None
    try:
        val = float(raw.strip())
        return val if val >= 0 else None
    except ValueError:
        return None


def _extract_safe_error_info(resp: httpx.Response) -> tuple[str | None, str | None]:
    try:
        data = resp.json()
    except ValueError:
        return None, None
    err_code: str | None = None
    raw_msg = ""
    if isinstance(data, dict):
        err = data.get("error")
        if isinstance(err, dict):
            if err.get("code"):
                err_code = str(err["code"])[:64]
            if err.get("message"):
                raw_msg = str(err["message"])
        elif data.get("code"):
            err_code = str(data["code"])[:64]
        if not raw_msg and isinstance(data.get("detail"), str):
            raw_msg = data["detail"]
        elif not raw_msg and isinstance(data.get("message"), str):
            raw_msg = data["message"]

    cleaned_msg = raw_msg.replace("\r", " ").replace("\n", " ").strip()
    for secret_tok in ("sk_", "tone_test_", "tone_live_", "Bearer "):
        if secret_tok in cleaned_msg:
            cleaned_msg = ""
            break
    err_msg = cleaned_msg[:220] if cleaned_msg else None
    return err_code, err_msg


def _extract_safe_error_code(resp: httpx.Response) -> str | None:
    err_code, _ = _extract_safe_error_info(resp)
    return err_code


def _safe_int(value: Any) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


class SarvamAIProvider(BaseAIProvider):
    """Async Sarvam AI Chat Completions client using POST /v2/chat/completions."""

    provider_name = "sarvam"

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = _DEFAULT_SARVAM_BASE_URL,
        default_model: str = _DEFAULT_SARVAM_CHAT_MODEL,
        timeout_seconds: float = 15.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        cleaned_key = (api_key or "").strip()
        if not cleaned_key:
            raise AIConfigurationError("Sarvam API key is required")
        if timeout_seconds <= 0:
            raise AIConfigurationError("AI request timeout must be positive")

        self.api_key = cleaned_key
        self.base_url = _validate_sarvam_base_url(base_url)
        self.default_model = (default_model or _DEFAULT_SARVAM_CHAT_MODEL).strip()
        self.timeout_seconds = float(timeout_seconds)
        self._injected_client = client

    async def generate_chat_completion(self, request: AIChatRequest) -> AIChatResponse:
        messages = build_chat_messages(request)
        model = (request.model or self.default_model).strip()
        if not model:
            raise AIConfigurationError("Sarvam chat model must not be empty")

        url = f"{self.base_url}{_CHAT_COMPLETIONS_PATH}"
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "stream": False,
        }
        if request.reasoning_effort is not None:
            payload["reasoning_effort"] = request.reasoning_effort
        headers = {
            "api-subscription-key": self.api_key,
            "Content-Type": "application/json",
        }

        started = time.monotonic()
        try:
            if self._injected_client is not None:
                resp = await self._injected_client.post(
                    url, json=payload, headers=headers, timeout=self.timeout_seconds
                )
            else:
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    resp = await client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            latency_ms = int((time.monotonic() - started) * 1000)
            logger.warning(
                "sarvam_chat_timeout",
                model=model,
                latency_ms=latency_ms,
                request_id=request.request_id,
            )
            raise AITimeoutError("Sarvam AI chat request timed out") from exc
        except httpx.RequestError as exc:
            latency_ms = int((time.monotonic() - started) * 1000)
            logger.warning(
                "sarvam_chat_network_error",
                model=model,
                error_type=type(exc).__name__,
                latency_ms=latency_ms,
                request_id=request.request_id,
            )
            raise AINetworkError("Network error while communicating with Sarvam AI") from exc

        latency_ms = int((time.monotonic() - started) * 1000)
        if resp.status_code >= 400:
            self._raise_for_http_error(resp, model=model, latency_ms=latency_ms, req=request)

        try:
            body = resp.json()
        except ValueError as exc:
            logger.warning(
                "sarvam_chat_invalid_json",
                model=model,
                latency_ms=latency_ms,
                request_id=request.request_id,
            )
            raise AIUpstreamServerError("Sarvam AI returned non-JSON response") from exc

        choices = body.get("choices") if isinstance(body, dict) else None
        if not isinstance(choices, list) or not choices:
            raise AIUpstreamServerError("Sarvam AI response missing choices")

        first = choices[0] if isinstance(choices[0], dict) else {}
        finish_reason = str(first["finish_reason"]) if first.get("finish_reason") else None
        raw_msg = first.get("message")
        msg_obj = raw_msg if isinstance(raw_msg, dict) else {}
        content = msg_obj.get("content")
        if not isinstance(content, str) or not content.strip():
            logger.warning(
                "sarvam_chat_incomplete_response",
                model=model,
                finish_reason=finish_reason,
                has_reasoning=bool(msg_obj.get("reasoning_content")),
                latency_ms=latency_ms,
                request_id=request.request_id,
            )
            if finish_reason == "length":
                raise AIUpstreamServerError(
                    "Sarvam AI response truncated before assistant message content "
                    "(finish_reason=length)"
                )
            raise AIUpstreamServerError("Sarvam AI response missing assistant message content")

        usage_obj = body.get("usage") if isinstance(body.get("usage"), dict) else {}
        usage = AIUsage(
            prompt_tokens=_safe_int(usage_obj.get("prompt_tokens")),
            completion_tokens=_safe_int(usage_obj.get("completion_tokens")),
            total_tokens=_safe_int(usage_obj.get("total_tokens")),
        )
        resp_model = str(body.get("model") or model)
        response_id = str(body["id"]) if body.get("id") else None

        logger.info(
            "sarvam_chat_completed",
            model=resp_model,
            latency_ms=latency_ms,
            total_tokens=usage.total_tokens,
            finish_reason=finish_reason,
            request_id=request.request_id,
        )
        return AIChatResponse(
            provider=self.provider_name,
            model=resp_model,
            content=content,
            finish_reason=finish_reason,
            response_id=response_id,
            usage=usage,
            latency_ms=latency_ms,
        )

    def _raise_for_http_error(
        self,
        resp: httpx.Response,
        *,
        model: str,
        latency_ms: int,
        req: AIChatRequest,
    ) -> None:
        status = resp.status_code
        err_code = _extract_safe_error_code(resp)
        logger.warning(
            "sarvam_chat_http_error",
            status_code=status,
            error_code=err_code,
            model=model,
            latency_ms=latency_ms,
            request_id=req.request_id,
        )
        if status in (401, 403) or err_code == "invalid_api_key_error":
            raise AIAuthenticationError("Sarvam AI authentication failed")
        if status == 429 or err_code in (
            "rate_limit_exceeded_error",
            "model_rate_limit_exceeded_error",
        ):
            raise AIRateLimitError(
                "Sarvam AI rate limit exceeded",
                retry_after_seconds=_parse_retry_after(resp.headers),
            )
        if status == 402 or status >= 500:
            raise AIUpstreamServerError(f"Sarvam AI upstream error (HTTP {status})")
        suffix = f" ({err_code})" if err_code else ""
        raise AIProviderError(
            f"Sarvam AI rejected request with HTTP {status}{suffix}",
            code="ai_bad_request",
            status_code=502,
        )


# Compatibility re-exports for AI call script/extraction helpers used by ai_call_service
from app.integrations.ai.call_script import (  # noqa: E402, F401
    build_ai_call_prompt,
    extract_fields_from_transcript,
    extract_fields_with_sarvam,
    generate_simulated_transcript,
    map_interest_to_crm,
    parse_preferred_callback_time,
)
