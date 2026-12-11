import base64
import binascii
import io
import json
import struct
import wave
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

_MAX_AUDIO_CHUNK_BYTES = 64 * 1024  # 64 KB decoded frame cap
_SUPPORTED_ENCODINGS = frozenset({"audio/x-mulaw", "mulaw", "audio/mulaw", "linear16", "audio/l16"})
_SUPPORTED_SAMPLE_RATES = frozenset({8000, 16000})

# ITU-T G.711 mu-law decoding lookup (256 -> signed 16-bit PCM)
def _init_mulaw_decode_table() -> tuple[int, ...]:
    table: list[int] = []
    for byte_val in range(256):
        mu = ~byte_val & 0xFF
        sign = mu & 0x80
        exponent = (mu >> 4) & 0x07
        mantissa = mu & 0x0F
        magnitude = ((mantissa << 3) + 0x84) << exponent
        magnitude -= 0x84
        sample = -magnitude if sign else magnitude
        table.append(max(-32768, min(32767, sample)))
    return tuple(table)


_MULAW_DECODE_TABLE: tuple[int, ...] = _init_mulaw_decode_table()


class ToneProtocolError(ValueError):
    """Raised when an incoming Tone WebSocket frame or audio payload is invalid."""


class ToneMediaFormat(BaseModel):
    model_config = ConfigDict(extra="allow")

    encoding: str = "audio/x-mulaw"
    sampleRate: int = 8000
    channels: int = 1


class ToneStartMetadata(BaseModel):
    model_config = ConfigDict(extra="allow")

    streamSid: str = Field(min_length=1, max_length=128)
    accountSid: str | None = Field(default=None, max_length=128)
    callSid: str | None = Field(default=None, max_length=128)
    tracks: list[str] = Field(default_factory=lambda: ["inbound"])
    mediaFormat: ToneMediaFormat = Field(default_factory=ToneMediaFormat)
    customParameters: dict[str, Any] = Field(default_factory=dict)


class ToneMediaPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    track: str | None = Field(default=None, max_length=32)
    chunk: str | None = Field(default=None, max_length=32)
    timestamp: str | None = Field(default=None, max_length=32)
    payload: str = Field(min_length=1)

    def decode_audio_bytes(self) -> bytes:
        try:
            raw = base64.b64decode(self.payload, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ToneProtocolError("Invalid base64 audio payload in media event") from exc
        if len(raw) > _MAX_AUDIO_CHUNK_BYTES:
            raise ToneProtocolError("Tone media chunk exceeds 64 KB frame limit")
        return raw


class ToneDtmfPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    digit: str = Field(min_length=1, max_length=4)
    track: str | None = Field(default=None, max_length=32)


class ToneMarkPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str = Field(min_length=1, max_length=128)


class ToneStopMetadata(BaseModel):
    model_config = ConfigDict(extra="allow")

    accountSid: str | None = Field(default=None, max_length=128)
    callSid: str | None = Field(default=None, max_length=128)


class ToneConnectedEvent(BaseModel):
    model_config = ConfigDict(extra="allow")

    event: Literal["connected"]
    protocol: str = "Call"
    version: str = "1.0.0"


class ToneStartEvent(BaseModel):
    model_config = ConfigDict(extra="allow")

    event: Literal["start"]
    sequenceNumber: str | None = None
    streamSid: str | None = None
    start: ToneStartMetadata


class ToneMediaEvent(BaseModel):
    model_config = ConfigDict(extra="allow")

    event: Literal["media"]
    sequenceNumber: str | None = None
    streamSid: str | None = None
    media: ToneMediaPayload


class ToneDtmfEvent(BaseModel):
    model_config = ConfigDict(extra="allow")

    event: Literal["dtmf"]
    sequenceNumber: str | None = None
    streamSid: str | None = None
    dtmf: ToneDtmfPayload


class ToneMarkEvent(BaseModel):
    model_config = ConfigDict(extra="allow")

    event: Literal["mark"]
    sequenceNumber: str | None = None
    streamSid: str | None = None
    mark: ToneMarkPayload


class ToneStopEvent(BaseModel):
    model_config = ConfigDict(extra="allow")

    event: Literal["stop"]
    sequenceNumber: str | None = None
    streamSid: str | None = None
    stop: ToneStopMetadata | None = None


class ToneTransferEvent(BaseModel):
    model_config = ConfigDict(extra="allow")

    event: Literal["transfer"]
    sequenceNumber: str | None = None
    streamSid: str | None = None
    transfer: dict[str, Any] = Field(default_factory=dict)


ToneInboundEvent = (
    ToneConnectedEvent
    | ToneStartEvent
    | ToneMediaEvent
    | ToneDtmfEvent
    | ToneMarkEvent
    | ToneStopEvent
    | ToneTransferEvent
)

_EVENT_MODEL_MAP: dict[str, type[BaseModel]] = {
    "connected": ToneConnectedEvent,
    "start": ToneStartEvent,
    "media": ToneMediaEvent,
    "dtmf": ToneDtmfEvent,
    "mark": ToneMarkEvent,
    "stop": ToneStopEvent,
    "transfer": ToneTransferEvent,
}


def parse_tone_ws_event(raw_text: str) -> ToneInboundEvent:
    """Parse and validate a raw Tone Media Streams JSON text frame."""
    try:
        data = json.loads(raw_text)
    except ValueError as exc:
        raise ToneProtocolError("Tone WebSocket message is not valid JSON") from exc

    if not isinstance(data, dict):
        raise ToneProtocolError("Tone WebSocket message must be a JSON object")

    event_name = data.get("event")
    if not isinstance(event_name, str) or not event_name.strip():
        raise ToneProtocolError("Tone WebSocket message missing 'event' field")

    model_cls = _EVENT_MODEL_MAP.get(event_name.strip().lower())
    if model_cls is None:
        raise ToneProtocolError(f"Unsupported Tone WebSocket event '{event_name}'")

    try:
        return model_cls.model_validate(data)  # type: ignore[return-value]
    except ValidationError as exc:
        raise ToneProtocolError(f"Invalid Tone '{event_name}' event payload") from exc


def normalize_tone_encoding(encoding: str) -> str:
    """Normalize Tone codec aliases to canonical encoding identifiers."""
    norm = encoding.strip().lower()
    if norm in ("mulaw", "audio/mulaw", "audio/x-mulaw"):
        return "audio/x-mulaw"
    return norm


def validate_tone_media_format(media_format: ToneMediaFormat) -> ToneMediaFormat:
    """Validate audio codec and telephony sample rate parameters against Tone spec."""
    encoding = media_format.encoding.strip().lower()
    if encoding not in _SUPPORTED_ENCODINGS:
        raise ToneProtocolError(f"Unsupported Tone media encoding '{media_format.encoding}'")
    if media_format.sampleRate not in _SUPPORTED_SAMPLE_RATES:
        raise ToneProtocolError(
            f"Unsupported Tone sample rate {media_format.sampleRate} (expected 8000 or 16000)"
        )
    if media_format.channels != 1:
        raise ToneProtocolError(f"Unsupported Tone channel count {media_format.channels}")
    return media_format


def build_tone_media_frame(stream_sid: str, audio_bytes: bytes) -> dict[str, Any]:
    """Build an outbound Tone `media` JSON frame containing base64-encoded audio."""
    if not stream_sid.strip():
        raise ToneProtocolError("streamSid is required for outbound media frames")
    return {
        "event": "media",
        "streamSid": stream_sid,
        "media": {
            "payload": base64.b64encode(audio_bytes).decode("ascii"),
        },
    }


def build_tone_mark_frame(stream_sid: str, name: str) -> dict[str, Any]:
    """Build an outbound Tone `mark` synchronization JSON frame."""
    if not stream_sid.strip() or not name.strip():
        raise ToneProtocolError("streamSid and mark name are required")
    return {
        "event": "mark",
        "streamSid": stream_sid,
        "mark": {"name": name},
    }


def build_tone_clear_frame(stream_sid: str) -> dict[str, Any]:
    """Build an outbound Tone `clear` frame to flush queued bot playback audio."""
    if not stream_sid.strip():
        raise ToneProtocolError("streamSid is required for clear frames")
    return {
        "event": "clear",
        "streamSid": stream_sid,
    }


def build_tone_transfer_frame(
    action: str = "handover",
    *,
    stream_sid: str | None = None,
    **params: Any,
) -> dict[str, Any]:
    """Build an outbound Tone `transfer` control frame."""
    if not action.strip():
        raise ToneProtocolError("transfer action must not be empty")
    frame: dict[str, Any] = {
        "event": "transfer",
        "transfer": {"action": action, **params},
    }
    if stream_sid:
        frame["streamSid"] = stream_sid
    return frame


def decode_mulaw_to_pcm16(mulaw_bytes: bytes) -> bytes:
    """Decode G.711 mu-law bytes into signed 16-bit little-endian PCM."""
    if not mulaw_bytes:
        return b""
    samples = [_MULAW_DECODE_TABLE[b] for b in mulaw_bytes]
    return struct.pack(f"<{len(samples)}h", *samples)


def encode_pcm16_to_mulaw(pcm16_bytes: bytes) -> bytes:
    """Encode signed 16-bit little-endian PCM bytes into G.711 mu-law."""
    if not pcm16_bytes:
        return b""
    if len(pcm16_bytes) % 2 != 0:
        raise ToneProtocolError("PCM16 byte length must be even")

    bias = 0x84
    clip = 32635
    out = bytearray(len(pcm16_bytes) // 2)
    for idx, (sample,) in enumerate(struct.iter_unpack("<h", pcm16_bytes)):
        sign = 0x80 if sample < 0 else 0x00
        magnitude = -sample if sample < 0 else sample
        if magnitude > clip:
            magnitude = clip
        magnitude += bias
        exponent = 7
        mask = 0x4000
        while exponent > 0 and not (magnitude & mask):
            exponent -= 1
            mask >>= 1
        mantissa = (magnitude >> (exponent + 3)) & 0x0F
        out[idx] = ~(sign | (exponent << 4) | mantissa) & 0xFF
    return bytes(out)


def pcm16_to_wav_bytes(pcm16_bytes: bytes, *, sample_rate: int = 8000, channels: int = 1) -> bytes:
    """Wrap raw PCM16 samples into a standard RIFF WAV container."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm16_bytes)
    return buf.getvalue()
