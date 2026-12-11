import io
import math
import struct
import wave
from collections import deque
from dataclasses import dataclass

from app.integrations.tone.protocol import (
    ToneProtocolError,
    decode_mulaw_to_pcm16,
    encode_pcm16_to_mulaw,
    normalize_tone_encoding,
    pcm16_to_wav_bytes,
)


def pcm16_rms(pcm16_bytes: bytes) -> float:
    """Compute root-mean-square amplitude of signed 16-bit LE PCM samples."""
    if len(pcm16_bytes) < 2:
        return 0.0
    sample_count = len(pcm16_bytes) // 2
    usable = pcm16_bytes[: sample_count * 2]
    total_sq = 0
    for (sample,) in struct.iter_unpack("<h", usable):
        total_sq += sample * sample
    return math.sqrt(total_sq / sample_count)


def _stereo_to_mono_pcm16(pcm16_bytes: bytes) -> bytes:
    usable_len = (len(pcm16_bytes) // 4) * 4
    out = bytearray(usable_len // 2)
    idx = 0
    for left, right in struct.iter_unpack("<hh", pcm16_bytes[:usable_len]):
        mono = (left + right) // 2
        struct.pack_into("<h", out, idx, mono)
        idx += 2
    return bytes(out)


def resample_pcm16(pcm16_bytes: bytes, *, src_rate: int, dst_rate: int) -> bytes:
    """Resample mono signed 16-bit LE PCM using linear interpolation."""
    if src_rate <= 0 or dst_rate <= 0:
        raise ToneProtocolError("Sample rates must be positive integers")
    if src_rate == dst_rate or len(pcm16_bytes) < 2:
        return pcm16_bytes

    src_count = len(pcm16_bytes) // 2
    src_samples = struct.unpack(f"<{src_count}h", pcm16_bytes[: src_count * 2])
    if src_count == 1:
        return pcm16_bytes

    dst_count = max(1, int(round(src_count * (dst_rate / src_rate))))
    ratio = (src_count - 1) / max(1, dst_count - 1) if dst_count > 1 else 0.0
    out_samples: list[int] = []
    for i in range(dst_count):
        pos = i * ratio
        idx = min(int(pos), src_count - 1)
        frac = pos - idx
        nxt = min(idx + 1, src_count - 1)
        interp = src_samples[idx] * (1.0 - frac) + src_samples[nxt] * frac
        out_samples.append(max(-32768, min(32767, int(round(interp)))))
    return struct.pack(f"<{len(out_samples)}h", *out_samples)


def tone_audio_to_pcm16(raw_bytes: bytes, *, encoding: str) -> bytes:
    """Convert raw Tone telephony bytes (`audio/x-mulaw`, `mulaw`, or `linear16`) to PCM16."""
    norm = normalize_tone_encoding(encoding)
    if norm == "audio/x-mulaw":
        return decode_mulaw_to_pcm16(raw_bytes)
    if norm in ("linear16", "audio/l16"):
        usable = len(raw_bytes) - (len(raw_bytes) % 2)
        return raw_bytes[:usable]
    raise ToneProtocolError(f"Unsupported Tone inbound encoding '{encoding}'")


def tone_audio_to_wav_bytes(
    raw_bytes: bytes, *, encoding: str, sample_rate: int
) -> bytes:
    """Wrap raw buffered Tone audio bytes into a RIFF WAV payload for Sarvam STT."""
    pcm16 = tone_audio_to_pcm16(raw_bytes, encoding=encoding)
    if not pcm16:
        raise ToneProtocolError("Buffered Tone utterance audio is empty")
    return pcm16_to_wav_bytes(pcm16, sample_rate=sample_rate, channels=1)


def chunk_size_bytes_for_ms(*, encoding: str, sample_rate: int, frame_ms: int = 20) -> int:
    """Compute exact byte count for one headerless telephony frame (default 20 ms)."""
    norm = normalize_tone_encoding(encoding)
    samples = max(1, (sample_rate * frame_ms) // 1000)
    if norm == "audio/x-mulaw":
        return samples
    if norm in ("linear16", "audio/l16"):
        return samples * 2
    raise ToneProtocolError(f"Unsupported Tone outbound encoding '{encoding}'")


def wav_bytes_to_tone_frames(
    wav_bytes: bytes,
    *,
    target_encoding: str,
    target_sample_rate: int,
    frame_ms: int = 20,
) -> list[bytes]:
    """Decode WAV TTS audio, adapt rate/encoding for Tone, and slice into 20ms frames."""
    if not wav_bytes:
        return []
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            src_rate = wf.getframerate()
            pcm_raw = wf.readframes(wf.getnframes())
    except (wave.Error, EOFError, struct.error) as exc:
        raise ToneProtocolError("Invalid WAV audio produced by TTS provider") from exc

    if sampwidth != 2:
        raise ToneProtocolError(f"Unsupported TTS WAV sample width: {sampwidth * 8}-bit")
    if channels == 2:
        pcm_raw = _stereo_to_mono_pcm16(pcm_raw)
    elif channels != 1:
        raise ToneProtocolError(f"Unsupported TTS WAV channel count: {channels}")

    if src_rate != target_sample_rate:
        pcm_raw = resample_pcm16(pcm_raw, src_rate=src_rate, dst_rate=target_sample_rate)

    norm = normalize_tone_encoding(target_encoding)
    if norm == "audio/x-mulaw":
        encoded = encode_pcm16_to_mulaw(pcm_raw)
    elif norm in ("linear16", "audio/l16"):
        encoded = pcm_raw
    else:
        raise ToneProtocolError(f"Unsupported Tone target encoding '{target_encoding}'")

    if not encoded:
        return []

    chunk_len = chunk_size_bytes_for_ms(
        encoding=norm, sample_rate=target_sample_rate, frame_ms=frame_ms
    )
    return [encoded[i : i + chunk_len] for i in range(0, len(encoded), chunk_len)]


@dataclass(frozen=True)
class VADFeedResult:
    barge_in_detected: bool
    utterance_bytes: bytes | None
    rms: float


class ToneAudioUtteranceDetector:
    """Energy-based per-call audio buffer, end-of-utterance detector, and barge-in trigger."""

    def __init__(
        self,
        *,
        encoding: str,
        sample_rate: int,
        speech_rms_threshold: float = 350.0,
        min_speech_ms: int = 200,
        silence_end_ms: int = 600,
        barge_in_min_ms: int = 60,
        pre_roll_ms: int = 160,
        max_utterance_ms: int = 20_000,
    ) -> None:
        self.encoding = encoding
        self.sample_rate = sample_rate
        self.speech_rms_threshold = speech_rms_threshold
        self.min_speech_ms = min_speech_ms
        self.silence_end_ms = silence_end_ms
        self.barge_in_min_ms = barge_in_min_ms
        self.pre_roll_ms = pre_roll_ms
        self.max_utterance_ms = max_utterance_ms

        self._pre_roll: deque[tuple[bytes, float]] = deque()
        self._pre_roll_total_ms: float = 0.0
        self._buffer = bytearray()
        self._in_speech = False
        self._speech_ms: float = 0.0
        self._trailing_silence_ms: float = 0.0
        self._total_ms: float = 0.0
        self._consecutive_barge_ms: float = 0.0
        self._barge_triggered_for_burst = False

    def reset_utterance(self) -> None:
        self._pre_roll.clear()
        self._pre_roll_total_ms = 0.0
        self._buffer.clear()
        self._in_speech = False
        self._speech_ms = 0.0
        self._trailing_silence_ms = 0.0
        self._total_ms = 0.0

    def reset_barge_in_state(self) -> None:
        self._consecutive_barge_ms = 0.0
        self._barge_triggered_for_burst = False

    def feed_chunk(self, raw_chunk: bytes) -> VADFeedResult:
        if not raw_chunk:
            return VADFeedResult(barge_in_detected=False, utterance_bytes=None, rms=0.0)

        pcm16 = tone_audio_to_pcm16(raw_chunk, encoding=self.encoding)
        sample_count = len(pcm16) // 2
        if sample_count == 0:
            return VADFeedResult(barge_in_detected=False, utterance_bytes=None, rms=0.0)

        chunk_ms = (sample_count * 1000.0) / float(self.sample_rate)
        rms = pcm16_rms(pcm16)
        is_speech = rms >= self.speech_rms_threshold

        barge_in_detected = False
        if is_speech:
            self._consecutive_barge_ms += chunk_ms
            if (
                not self._barge_triggered_for_burst
                and self._consecutive_barge_ms >= self.barge_in_min_ms
            ):
                barge_in_detected = True
                self._barge_triggered_for_burst = True
        else:
            self._consecutive_barge_ms = 0.0
            self._barge_triggered_for_burst = False

        if not self._in_speech:
            if is_speech:
                for pre_bytes, pre_ms in self._pre_roll:
                    self._buffer.extend(pre_bytes)
                    self._total_ms += pre_ms
                self._pre_roll.clear()
                self._pre_roll_total_ms = 0.0

                self._buffer.extend(raw_chunk)
                self._in_speech = True
                self._speech_ms = chunk_ms
                self._trailing_silence_ms = 0.0
                self._total_ms += chunk_ms
            else:
                self._pre_roll.append((raw_chunk, chunk_ms))
                self._pre_roll_total_ms += chunk_ms
                while self._pre_roll_total_ms > self.pre_roll_ms and self._pre_roll:
                    _, dropped_ms = self._pre_roll.popleft()
                    self._pre_roll_total_ms -= dropped_ms
            return VADFeedResult(
                barge_in_detected=barge_in_detected,
                utterance_bytes=None,
                rms=rms,
            )

        self._buffer.extend(raw_chunk)
        self._total_ms += chunk_ms
        if is_speech:
            self._speech_ms += chunk_ms
            self._trailing_silence_ms = 0.0
        else:
            self._trailing_silence_ms += chunk_ms

        utterance_ready = (
            self._trailing_silence_ms >= self.silence_end_ms
            and self._speech_ms >= self.min_speech_ms
        ) or (self._total_ms >= self.max_utterance_ms and self._speech_ms >= self.min_speech_ms)

        if utterance_ready:
            completed = bytes(self._buffer)
            self.reset_utterance()
            return VADFeedResult(
                barge_in_detected=barge_in_detected,
                utterance_bytes=completed,
                rms=rms,
            )

        if (
            self._trailing_silence_ms >= self.silence_end_ms
            and self._speech_ms < self.min_speech_ms
        ):
            # Too short to be valid speech (transient click/pop); discard cleanly.
            self.reset_utterance()

        return VADFeedResult(
            barge_in_detected=barge_in_detected,
            utterance_bytes=None,
            rms=rms,
        )
