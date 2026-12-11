import base64
import time
from typing import Any

import httpx

from app.core.logging import get_logger
from app.integrations.ai.base import (
    AIAuthenticationError,
    AIConfigurationError,
    AINetworkError,
    AIProviderError,
    AIRateLimitError,
    AITimeoutError,
    AIUpstreamServerError,
)
from app.integrations.ai.sarvam import (
    _DEFAULT_SARVAM_BASE_URL,
    _extract_safe_error_info,
    _parse_retry_after,
    _validate_sarvam_base_url,
)
from app.integrations.ai.speech_base import (
    BaseSTTProvider,
    BaseTTSProvider,
    STTRequest,
    STTResponse,
    TTSRequest,
    TTSResponse,
)

logger = get_logger(__name__)

_DEFAULT_SARVAM_STT_MODEL = "saaras:v3"
_DEFAULT_SARVAM_TTS_MODEL = "bulbul:v3"
_DEFAULT_SARVAM_TTS_SPEAKER = "shubh"
_STT_PATH = "/speech-to-text"
_TTS_PATH = "/text-to-speech"
_MAX_TTS_CHARS = 2500


def _raise_speech_http_error(
    resp: httpx.Response, *, operation: str, model: str, latency_ms: int, request_id: str | None
) -> None:
    status = resp.status_code
    err_code, err_msg = _extract_safe_error_info(resp)
    logger.warning(
        f"sarvam_{operation}_http_error",
        status_code=status,
        error_code=err_code,
        error_message=err_msg,
        model=model,
        latency_ms=latency_ms,
        request_id=request_id,
    )
    if status in (401, 403):
        raise AIAuthenticationError("Sarvam AI authentication failed")
    if status == 429:
        raise AIRateLimitError(
            "Sarvam AI rate limit exceeded",
            retry_after_seconds=_parse_retry_after(resp.headers),
        )
    if status in (400, 404, 422):
        code_part = err_code or f"HTTP {status}"
        msg_part = f": {err_msg}" if err_msg else ""
        detail = f"Sarvam AI rejected {operation} request ({code_part}){msg_part}"
        raise AIProviderError(detail, code="ai_invalid_request", status_code=502)
    raise AIUpstreamServerError(f"Sarvam AI {operation} upstream error (HTTP {status})")


class SarvamSTTProvider(BaseSTTProvider):
    """Async Sarvam AI Speech-to-Text client using POST /speech-to-text."""

    provider_name = "sarvam"

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = _DEFAULT_SARVAM_BASE_URL,
        default_model: str = _DEFAULT_SARVAM_STT_MODEL,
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
        self.default_model = (default_model or _DEFAULT_SARVAM_STT_MODEL).strip()
        self.timeout_seconds = float(timeout_seconds)
        self._injected_client = client

    async def transcribe(self, request: STTRequest) -> STTResponse:
        if not request.audio_bytes:
            raise AIProviderError("Audio input is empty", code="ai_empty_audio", status_code=422)
        model = (request.model or self.default_model).strip()
        if not model:
            raise AIConfigurationError("Sarvam STT model must not be empty")

        url = f"{self.base_url}{_STT_PATH}"
        headers = {"api-subscription-key": self.api_key}
        files = {
            "file": (
                request.filename or "audio.webm",
                request.audio_bytes,
                request.content_type or "audio/webm",
            )
        }
        data = {
            "model": model,
            "language_code": (request.language_code or "en-IN").strip(),
        }

        started = time.monotonic()
        try:
            if self._injected_client is not None:
                resp = await self._injected_client.post(
                    url, data=data, files=files, headers=headers, timeout=self.timeout_seconds
                )
            else:
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    resp = await client.post(url, data=data, files=files, headers=headers)
        except httpx.TimeoutException as exc:
            latency_ms = int((time.monotonic() - started) * 1000)
            logger.warning(
                "sarvam_stt_timeout",
                model=model,
                latency_ms=latency_ms,
                request_id=request.request_id,
            )
            raise AITimeoutError("Sarvam AI STT request timed out") from exc
        except httpx.RequestError as exc:
            latency_ms = int((time.monotonic() - started) * 1000)
            logger.warning(
                "sarvam_stt_network_error",
                model=model,
                error_type=type(exc).__name__,
                latency_ms=latency_ms,
                request_id=request.request_id,
            )
            raise AINetworkError("Network error while communicating with Sarvam AI STT") from exc

        latency_ms = int((time.monotonic() - started) * 1000)
        if resp.status_code >= 400:
            _raise_speech_http_error(
                resp,
                operation="stt",
                model=model,
                latency_ms=latency_ms,
                request_id=request.request_id,
            )

        try:
            body: Any = resp.json()
        except ValueError as exc:
            raise AIUpstreamServerError("Sarvam AI STT returned non-JSON response") from exc
        if not isinstance(body, dict) or not isinstance(body.get("transcript"), str):
            raise AIUpstreamServerError("Sarvam AI STT response missing transcript field")

        logger.info(
            "sarvam_stt_completed",
            model=model,
            latency_ms=latency_ms,
            request_id=request.request_id,
        )
        return STTResponse(
            provider=self.provider_name,
            model=model,
            transcript=body["transcript"].strip(),
            language_code=str(body.get("language_code") or data["language_code"]),
            latency_ms=latency_ms,
            request_id=str(body["request_id"]) if body.get("request_id") else None,
        )


class SarvamTTSProvider(BaseTTSProvider):
    """Async Sarvam AI Text-to-Speech client using POST /text-to-speech."""

    provider_name = "sarvam"

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = _DEFAULT_SARVAM_BASE_URL,
        default_model: str = _DEFAULT_SARVAM_TTS_MODEL,
        default_speaker: str = _DEFAULT_SARVAM_TTS_SPEAKER,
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
        self.default_model = (default_model or _DEFAULT_SARVAM_TTS_MODEL).strip()
        self.default_speaker = (default_speaker or _DEFAULT_SARVAM_TTS_SPEAKER).strip()
        self.timeout_seconds = float(timeout_seconds)
        self._injected_client = client

    async def synthesize(self, request: TTSRequest) -> TTSResponse:
        text = (request.text or "").strip()
        if not text:
            raise AIProviderError(
                "TTS text input is empty", code="ai_empty_tts_text", status_code=422
            )
        text = text[:_MAX_TTS_CHARS]

        model = (request.model or self.default_model).strip()
        speaker = (request.speaker or self.default_speaker).strip()
        language_code = (request.language_code or "en-IN").strip()
        if not model or not speaker:
            raise AIConfigurationError("Sarvam TTS model and speaker must not be empty")

        # bulbul:v2 uses inputs + target_language_code; bulbul:v3/v4 use text + language_code
        if model.startswith("bulbul:v2"):
            payload: dict[str, Any] = {
                "inputs": [text],
                "target_language_code": language_code,
                "speaker": speaker,
                "model": model,
                "speech_sample_rate": request.sample_rate,
                "enable_preprocessing": True,
            }
        else:
            payload = {
                "text": text,
                "language_code": language_code,
                "speaker": speaker,
                "model": model,
                "speech_sample_rate": request.sample_rate,
                "output_audio_codec": "wav",
            }

        url = f"{self.base_url}{_TTS_PATH}"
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
                "sarvam_tts_timeout",
                model=model,
                latency_ms=latency_ms,
                request_id=request.request_id,
            )
            raise AITimeoutError("Sarvam AI TTS request timed out") from exc
        except httpx.RequestError as exc:
            latency_ms = int((time.monotonic() - started) * 1000)
            logger.warning(
                "sarvam_tts_network_error",
                model=model,
                error_type=type(exc).__name__,
                latency_ms=latency_ms,
                request_id=request.request_id,
            )
            raise AINetworkError("Network error while communicating with Sarvam AI TTS") from exc

        latency_ms = int((time.monotonic() - started) * 1000)
        if resp.status_code >= 400:
            _raise_speech_http_error(
                resp,
                operation="tts",
                model=model,
                latency_ms=latency_ms,
                request_id=request.request_id,
            )

        try:
            body: Any = resp.json()
        except ValueError as exc:
            raise AIUpstreamServerError("Sarvam AI TTS returned non-JSON response") from exc

        audios = body.get("audios") if isinstance(body, dict) else None
        if not isinstance(audios, list) or not audios or not isinstance(audios[0], str):
            raise AIUpstreamServerError("Sarvam AI TTS response missing audio payload")

        try:
            audio_bytes = base64.b64decode(audios[0], validate=True)
        except ValueError as exc:
            raise AIUpstreamServerError("Sarvam AI TTS returned invalid base64 audio") from exc
        if not audio_bytes:
            raise AIUpstreamServerError("Sarvam AI TTS returned empty audio")

        logger.info(
            "sarvam_tts_completed",
            model=model,
            speaker=speaker,
            latency_ms=latency_ms,
            audio_bytes=len(audio_bytes),
            request_id=request.request_id,
        )
        return TTSResponse(
            provider=self.provider_name,
            model=model,
            speaker=speaker,
            audio_bytes=audio_bytes,
            mime_type="audio/wav",
            latency_ms=latency_ms,
            request_id=str(body["request_id"]) if body.get("request_id") else None,
        )
