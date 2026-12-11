import httpx

from app.core.config import Settings, get_settings
from app.integrations.ai.base import AIConfigurationError, BaseAIProvider
from app.integrations.ai.mock import MockAIProvider
from app.integrations.ai.mock_speech import MockSTTProvider, MockTTSProvider
from app.integrations.ai.sarvam import SarvamAIProvider
from app.integrations.ai.sarvam_speech import SarvamSTTProvider, SarvamTTSProvider
from app.integrations.ai.speech_base import BaseSTTProvider, BaseTTSProvider

SUPPORTED_AI_PROVIDERS = frozenset({"mock", "sarvam"})


def _resolve_provider_mode(settings: Settings, provider_override: str | None) -> str:
    provider_name = (provider_override or settings.AI_PROVIDER or "").strip().lower()
    if provider_name not in SUPPORTED_AI_PROVIDERS:
        raise AIConfigurationError(
            f"Unsupported AI provider '{provider_name}'. Expected one of: mock, sarvam"
        )
    if provider_name == "mock" and settings.APP_ENV not in ("development", "test"):
        raise AIConfigurationError(
            "Mock AI provider is not allowed outside development and test environments"
        )
    return provider_name


def _resolve_sarvam_api_key(settings: Settings, api_key_override: str | None) -> str:
    raw_key = api_key_override if api_key_override is not None else settings.SARVAM_API_KEY
    api_key = raw_key.strip()
    if not api_key:
        raise AIConfigurationError("SARVAM_API_KEY is required when AI_PROVIDER is 'sarvam'")
    return api_key


def get_ai_provider(
    *,
    provider_override: str | None = None,
    api_key_override: str | None = None,
    model_override: str | None = None,
    timeout_override: float | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> BaseAIProvider:
    """Resolve and initialize the configured AI provider without unsafe production fallbacks."""
    settings = get_settings()
    provider_name = _resolve_provider_mode(settings, provider_override)
    if provider_name == "mock":
        return MockAIProvider(default_model=model_override or settings.SARVAM_CHAT_MODEL)

    api_key = _resolve_sarvam_api_key(settings, api_key_override)
    timeout = timeout_override if timeout_override is not None else settings.AI_REQUEST_TIMEOUT
    return SarvamAIProvider(
        api_key=api_key,
        base_url=settings.SARVAM_BASE_URL,
        default_model=model_override or settings.SARVAM_CHAT_MODEL,
        timeout_seconds=timeout,
        client=http_client,
    )


def get_stt_provider(
    *,
    provider_override: str | None = None,
    api_key_override: str | None = None,
    model_override: str | None = None,
    timeout_override: float | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> BaseSTTProvider:
    """Resolve and initialize the configured STT provider."""
    settings = get_settings()
    provider_name = _resolve_provider_mode(settings, provider_override)
    if provider_name == "mock":
        return MockSTTProvider(default_model=model_override or settings.SARVAM_STT_MODEL)

    api_key = _resolve_sarvam_api_key(settings, api_key_override)
    timeout = timeout_override if timeout_override is not None else settings.AI_REQUEST_TIMEOUT
    return SarvamSTTProvider(
        api_key=api_key,
        base_url=settings.SARVAM_BASE_URL,
        default_model=model_override or settings.SARVAM_STT_MODEL,
        timeout_seconds=timeout,
        client=http_client,
    )


def get_tts_provider(
    *,
    provider_override: str | None = None,
    api_key_override: str | None = None,
    model_override: str | None = None,
    speaker_override: str | None = None,
    timeout_override: float | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> BaseTTSProvider:
    """Resolve and initialize the configured TTS provider."""
    settings = get_settings()
    provider_name = _resolve_provider_mode(settings, provider_override)
    if provider_name == "mock":
        return MockTTSProvider(
            default_model=model_override or settings.SARVAM_TTS_MODEL,
            default_speaker=speaker_override or "anushka",
        )

    api_key = _resolve_sarvam_api_key(settings, api_key_override)
    timeout = timeout_override if timeout_override is not None else settings.AI_REQUEST_TIMEOUT
    return SarvamTTSProvider(
        api_key=api_key,
        base_url=settings.SARVAM_BASE_URL,
        default_model=model_override or settings.SARVAM_TTS_MODEL,
        default_speaker=speaker_override or "anushka",
        timeout_seconds=timeout,
        client=http_client,
    )
