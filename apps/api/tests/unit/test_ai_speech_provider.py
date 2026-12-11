import base64
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.core.config import Settings
from app.integrations.ai import (
    AIAuthenticationError,
    AIConfigurationError,
    AIRateLimitError,
    AITimeoutError,
    AIUpstreamServerError,
    MockSTTProvider,
    MockTTSProvider,
    SarvamSTTProvider,
    SarvamTTSProvider,
    STTRequest,
    TTSRequest,
    get_stt_provider,
    get_tts_provider,
)
from app.integrations.ai.mock_speech import generate_mock_wav_bytes


@pytest.mark.asyncio
async def test_mock_speech_providers_and_failure_simulation() -> None:
    wav = generate_mock_wav_bytes(duration_ms=250)
    assert wav[:4] == b"RIFF"

    stt = MockSTTProvider(canned_transcripts=["Hello studio", "Morning 7am"])
    r1 = await stt.transcribe(STTRequest(audio_bytes=wav, language_code="en-IN"))
    r2 = await stt.transcribe(STTRequest(audio_bytes=wav, language_code="en-IN"))
    assert r1.transcript == "Hello studio"
    assert r2.transcript == "Morning 7am"
    assert r1.latency_ms > 0

    stt.configure_failure("rate_limit")
    with pytest.raises(AIRateLimitError):
        await stt.transcribe(STTRequest(audio_bytes=wav))

    tts = MockTTSProvider(default_model="bulbul:v3", default_speaker="shubh")
    t1 = await tts.synthesize(TTSRequest(text="Welcome to SLAM Fitness", language_code="en-IN"))
    assert t1.audio_bytes[:4] == b"RIFF"
    assert t1.mime_type == "audio/wav"
    assert t1.model == "bulbul:v3"
    assert t1.speaker == "shubh"

    tts.configure_failure("timeout")
    with pytest.raises(AITimeoutError):
        await tts.synthesize(TTSRequest(text="Timeout test"))


def test_speech_factory_selection_and_validation() -> None:
    dev_mock = Settings(APP_ENV="test", AI_PROVIDER="mock")
    with patch("app.integrations.ai.factory.get_settings", return_value=dev_mock):
        assert isinstance(get_stt_provider(), MockSTTProvider)
        assert isinstance(get_tts_provider(), MockTTSProvider)

    sarvam_cfg = Settings(
        _env_file=None, APP_ENV="test", AI_PROVIDER="sarvam", SARVAM_API_KEY="sk-test-123"
    )
    with patch("app.integrations.ai.factory.get_settings", return_value=sarvam_cfg):
        stt_p = get_stt_provider()
        tts_p = get_tts_provider()
        assert isinstance(stt_p, SarvamSTTProvider)
        assert isinstance(tts_p, SarvamTTSProvider)
        assert stt_p.default_model == "saaras:v3"
        assert tts_p.default_model == "bulbul:v3"
        assert tts_p.default_speaker == "shubh"

    prod_no_key = Settings(
        APP_ENV="production",
        APP_NAME="MY CONNECT",
        JWT_SECRET_KEY="x" * 40,
        TELEPHONY_ENCRYPTION_KEY="y" * 40,
        DATABASE_URL="mysql+asyncmy://u:p@localhost:3307/db",
        SYNC_DATABASE_URL="mysql+pymysql://u:p@localhost:3307/db",
        AI_PROVIDER="sarvam",
        SARVAM_API_KEY="",
    )
    with patch("app.integrations.ai.factory.get_settings", return_value=prod_no_key):
        with pytest.raises(AIConfigurationError, match="SARVAM_API_KEY"):
            get_stt_provider()
        with pytest.raises(AIConfigurationError, match="SARVAM_API_KEY"):
            get_tts_provider()


@pytest.mark.asyncio
async def test_sarvam_stt_and_tts_http_contracts_and_secret_redaction() -> None:
    secret_key = "sk-sarvam-voice-secret-999"
    captured_stt_headers: dict[str, str] = {}
    captured_tts_payloads: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/speech-to-text":
            captured_stt_headers.update(dict(request.headers))
            return httpx.Response(
                200,
                json={
                    "request_id": "stt-req-1",
                    "transcript": "Yes, I want weight loss in Kilpauk.",
                    "language_code": "en-IN",
                },
            )
        if request.url.path == "/text-to-speech":
            import json

            body = json.loads(request.content.decode("utf-8"))
            captured_tts_payloads.append(body)
            sample_b64 = base64.b64encode(generate_mock_wav_bytes(100)).decode("ascii")
            return httpx.Response(200, json={"request_id": "tts-req-1", "audios": [sample_b64]})
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        stt = SarvamSTTProvider(
            api_key=secret_key, default_model="saaras:v3", client=client
        )
        stt_res = await stt.transcribe(
            STTRequest(
                audio_bytes=generate_mock_wav_bytes(150),
                filename="turn.wav",
                content_type="audio/wav",
            )
        )
        assert stt_res.transcript == "Yes, I want weight loss in Kilpauk."
        assert stt_res.model == "saaras:v3"
        assert captured_stt_headers.get("api-subscription-key") == secret_key

        tts = SarvamTTSProvider(
            api_key=secret_key, default_model="bulbul:v3", default_speaker="shubh", client=client
        )
        tts_v3 = await tts.synthesize(
            TTSRequest(text="Welcome!", language_code="en-IN", sample_rate=8000)
        )
        assert tts_v3.audio_bytes[:4] == b"RIFF"
        assert tts_v3.model == "bulbul:v3"
        assert tts_v3.speaker == "shubh"
        assert captured_tts_payloads[0]["text"] == "Welcome!"
        assert captured_tts_payloads[0]["language_code"] == "en-IN"
        assert captured_tts_payloads[0]["speaker"] == "shubh"
        assert captured_tts_payloads[0]["model"] == "bulbul:v3"
        assert captured_tts_payloads[0]["speech_sample_rate"] == 8000
        assert captured_tts_payloads[0]["output_audio_codec"] == "wav"

        await tts.synthesize(
            TTSRequest(
                text="Hello priya", model="bulbul:v3", speaker="priya", language_code="en-IN"
            )
        )
        assert captured_tts_payloads[1]["speaker"] == "priya"
        assert captured_tts_payloads[1]["language_code"] == "en-IN"

    # Auth, 400 deprecated/invalid, 429 rate-limit, 5xx, and invalid/empty audio handling
    from app.integrations.ai import AIProviderError

    def _status_handler(request: httpx.Request) -> httpx.Response:
        if "stt_400" in request.content.decode("utf-8", errors="ignore"):
            return httpx.Response(400, json={"detail": "Model deprecated"})
        if request.url.path == "/text-to-speech":
            import json as _json

            txt = _json.loads(request.content.decode("utf-8")).get("text", "")
            if txt == "err_400":
                return httpx.Response(
                    400,
                    json={"error": {"code": "invalid_request_error", "message": "Speaker invalid"}},
                )
            if txt == "err_401":
                return httpx.Response(401, json={"error": {"code": "invalid_api_key"}})
            if txt == "err_429":
                return httpx.Response(429, headers={"Retry-After": "7"}, json={})
            if txt == "err_503":
                return httpx.Response(503, json={"error": {"code": "upstream_down"}})
            if txt == "bad_b64":
                return httpx.Response(200, json={"audios": ["not!valid!base64"]})
            if txt == "empty_audio":
                return httpx.Response(200, json={"audios": []})
        return httpx.Response(401, json={"error": {"code": "invalid_api_key"}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(_status_handler)) as err_client:
        stt_err = SarvamSTTProvider(api_key=secret_key, client=err_client)
        with patch("app.integrations.ai.sarvam_speech.logger", MagicMock()) as mock_logger:
            with pytest.raises(AIAuthenticationError) as exc_info:
                await stt_err.transcribe(STTRequest(audio_bytes=b"1234"))
            assert secret_key not in str(exc_info.value)
            assert secret_key not in repr(mock_logger.warning.call_args_list)

        with pytest.raises(AIProviderError, match="Model deprecated"):
            await stt_err.transcribe(STTRequest(audio_bytes=b"stt_400_bytes"))

        tts_err = SarvamTTSProvider(api_key=secret_key, client=err_client)
        with pytest.raises(AIProviderError, match="Speaker invalid"):
            await tts_err.synthesize(TTSRequest(text="err_400"))
        with pytest.raises(AIAuthenticationError):
            await tts_err.synthesize(TTSRequest(text="err_401"))
        with pytest.raises(AIRateLimitError) as r_exc:
            await tts_err.synthesize(TTSRequest(text="err_429"))
        assert r_exc.value.retry_after_seconds == 7.0
        with pytest.raises(AIUpstreamServerError):
            await tts_err.synthesize(TTSRequest(text="err_503"))
        with pytest.raises(AIUpstreamServerError, match="invalid base64"):
            await tts_err.synthesize(TTSRequest(text="bad_b64"))
        with pytest.raises(AIUpstreamServerError, match="missing audio"):
            await tts_err.synthesize(TTSRequest(text="empty_audio"))

        _ = AsyncMock()
