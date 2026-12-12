from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class STTRequest:
    audio_bytes: bytes
    filename: str = "audio.webm"
    content_type: str = "audio/webm"
    language_code: str = "en-IN"
    model: str | None = None
    request_id: str | None = None


@dataclass(frozen=True)
class STTResponse:
    provider: str
    model: str
    transcript: str
    language_code: str | None = None
    latency_ms: int = 0
    request_id: str | None = None


@dataclass(frozen=True)
class TTSRequest:
    text: str
    language_code: str = "en-IN"
    speaker: str | None = None
    model: str | None = None
    sample_rate: int = 22050
    request_id: str | None = None


@dataclass(frozen=True)
class TTSResponse:
    provider: str
    model: str
    speaker: str
    audio_bytes: bytes
    mime_type: str = "audio/wav"
    latency_ms: int = 0
    request_id: str | None = None


class BaseSTTProvider(ABC):
    """Abstract interface for speech-to-text providers."""

    provider_name: str

    @abstractmethod
    async def transcribe(self, request: STTRequest) -> STTResponse:
        """Transcribe customer audio bytes into text."""


class BaseTTSProvider(ABC):
    """Abstract interface for text-to-speech providers."""

    provider_name: str

    @abstractmethod
    async def synthesize(self, request: TTSRequest) -> TTSResponse:
        """Synthesize assistant text into playable audio bytes."""
