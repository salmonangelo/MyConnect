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

    tts = MockTTSProvider(default_model="bulbul:v2", default_speaker="anushka")
    t1 = await tts.synthesize(TTSRequest(text="Welcome to SLAM Fitness", language_code="en-IN"))
    assert t1.audio_bytes[:4] == b"RIFF"
    assert t1.mime_type == "audio/wav"
    assert t1.speaker == "anushka"

    tts.configure_failure("timeout")
    with pytest.raises(AITimeoutError):
        await tts.synthesize(TTSRequest(text="Timeout test"))


def test_speech_factory_selection_and_validation() -> None:
    dev_mock = Settings(APP_ENV="test", AI_PROVIDER="mock")
    with patch("app.integrations.ai.factory.get_settings", return_value=dev_mock):
        assert isinstance(get_stt_provider(), MockSTTProvider)
        assert isinstance(get_tts_provider(), MockTTSProvider)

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
            api_key=secret_key, default_model="saarika:v2", client=client
        )
        stt_res = await stt.transcribe(
            STTRequest(
                audio_bytes=generate_mock_wav_bytes(150),
                filename="turn.wav",
                content_type="audio/wav",
            )
        )
        assert stt_res.transcript == "Yes, I want weight loss in Kilpauk."
        assert captured_stt_headers.get("api-subscription-key") == secret_key

        tts = SarvamTTSProvider(
            api_key=secret_key, default_model="bulbul:v2", default_speaker="anushka", client=client
        )
        tts_v2 = await tts.synthesize(TTSRequest(text="Welcome!", language_code="en-IN"))
        assert tts_v2.audio_bytes[:4] == b"RIFF"
        assert captured_tts_payloads[0]["inputs"] == ["Welcome!"]
        assert captured_tts_payloads[0]["target_language_code"] == "en-IN"
        assert captured_tts_payloads[0]["speaker"] == "anushka"

        await tts.synthesize(
            TTSRequest(text="Hello v3", model="bulbul:v3", speaker="shubh", language_code="en-IN")
        )
        assert captured_tts_payloads[1]["text"] == "Hello v3"
        assert captured_tts_payloads[1]["language_code"] == "en-IN"

    # Auth error handling without leaking API key in error string or logs
    def err_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"code": "invalid_api_key"}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(err_handler)) as err_client:
        stt_err = SarvamSTTProvider(api_key=secret_key, client=err_client)
        with patch("app.integrations.ai.sarvam_speech.logger", MagicMock()) as mock_logger:
            with pytest.raises(AIAuthenticationError) as exc_info:
                await stt_err.transcribe(STTRequest(audio_bytes=b"1234"))
            assert secret_key not in str(exc_info.value)
            assert secret_key not in repr(mock_logger.warning.call_args_list)

        # Ensure async mock compatibility when client closes
        _ = AsyncMock()
