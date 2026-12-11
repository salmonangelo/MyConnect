import io
import math
import struct
import wave
from collections.abc import Sequence

from app.integrations.ai.base import (
    AIAuthenticationError,
    AIConfigurationError,
    AINetworkError,
    AIProviderError,
    AIRateLimitError,
    AITimeoutError,
    AIUpstreamServerError,
)
from app.integrations.ai.mock import MockFailureMode
from app.integrations.ai.speech_base import (
    BaseSTTProvider,
    BaseTTSProvider,
    STTRequest,
    STTResponse,
    TTSRequest,
    TTSResponse,
)


def _raise_mock_failure(mode: MockFailureMode | None, *, label: str) -> None:
    if mode is None:
        return
    if mode == "auth":
        raise AIAuthenticationError(f"Simulated {label} authentication failure")
    if mode == "rate_limit":
        raise AIRateLimitError(f"Simulated {label} rate limit exceeded", retry_after_seconds=2.0)
    if mode == "timeout":
        raise AITimeoutError(f"Simulated {label} request timeout")
    if mode == "network":
        raise AINetworkError(f"Simulated {label} network error")
    if mode == "server_error":
        raise AIUpstreamServerError(f"Simulated {label} upstream server error")
    raise AIConfigurationError(f"Unsupported mock failure mode: {mode}")


def generate_mock_wav_bytes(
    duration_ms: int = 350, *, sample_rate: int = 16000, freq_hz: float = 520.0
) -> bytes:
    """Generate a valid playable WAV clip for offline TTS testing with zero external binaries."""
    num_samples = max(1, int(sample_rate * (duration_ms / 1000.0)))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for idx in range(num_samples):
            val = int(4000 * math.sin(2.0 * math.pi * freq_hz * (idx / sample_rate)))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


class MockSTTProvider(BaseSTTProvider):
    """Deterministic offline STT provider for development and tests."""

    provider_name = "mock"

    def __init__(
        self,
        *,
        default_model: str = "saarika:v2",
        canned_transcripts: Sequence[str] | None = None,
        failure_mode: MockFailureMode | None = None,
    ) -> None:
        self.default_model = (default_model or "saarika:v2").strip()
        self._canned_transcripts = (
            list(canned_transcripts) if canned_transcripts is not None else []
        )
        self._turn_idx = 0
        self._failure_mode: MockFailureMode | None = failure_mode

    def configure_failure(self, mode: MockFailureMode | None) -> None:
        self._failure_mode = mode

    async def transcribe(self, request: STTRequest) -> STTResponse:
        if not request.audio_bytes:
            raise AIProviderError("Audio input is empty", code="ai_empty_audio", status_code=422)
        _raise_mock_failure(self._failure_mode, label="Sarvam STT")

        if self._canned_transcripts:
            idx = min(self._turn_idx, len(self._canned_transcripts) - 1)
            transcript = self._canned_transcripts[idx]
        else:
            transcript = "I want weight loss training in Kilpauk at 7am."
        self._turn_idx += 1

        return STTResponse(
            provider=self.provider_name,
            model=(request.model or self.default_model).strip(),
            transcript=transcript,
            language_code=request.language_code,
            latency_ms=12,
            request_id="mock-stt-1",
        )


class MockTTSProvider(BaseTTSProvider):
    """Deterministic offline TTS provider generating playable WAV audio."""

    provider_name = "mock"

    def __init__(
        self,
        *,
        default_model: str = "bulbul:v2",
        default_speaker: str = "anushka",
        failure_mode: MockFailureMode | None = None,
    ) -> None:
        self.default_model = (default_model or "bulbul:v2").strip()
        self.default_speaker = (default_speaker or "anushka").strip()
        self._failure_mode: MockFailureMode | None = failure_mode

    def configure_failure(self, mode: MockFailureMode | None) -> None:
        self._failure_mode = mode

    async def synthesize(self, request: TTSRequest) -> TTSResponse:
        text = (request.text or "").strip()
        if not text:
            raise AIProviderError(
                "TTS text input is empty", code="ai_empty_tts_text", status_code=422
            )
        _raise_mock_failure(self._failure_mode, label="Sarvam TTS")

        duration = min(1200, max(250, len(text) * 12))
        wav_bytes = generate_mock_wav_bytes(duration_ms=duration, sample_rate=request.sample_rate)
        return TTSResponse(
            provider=self.provider_name,
            model=(request.model or self.default_model).strip(),
            speaker=(request.speaker or self.default_speaker).strip(),
            audio_bytes=wav_bytes,
            mime_type="audio/wav",
            latency_ms=15,
            request_id="mock-tts-1",
        )
