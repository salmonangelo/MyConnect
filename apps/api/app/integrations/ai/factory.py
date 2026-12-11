import httpx

from app.core.config import get_settings
from app.integrations.ai.base import AIConfigurationError, BaseAIProvider
from app.integrations.ai.mock import MockAIProvider
from app.integrations.ai.sarvam import SarvamAIProvider

SUPPORTED_AI_PROVIDERS = frozenset({"mock", "sarvam"})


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
    provider_name = (provider_override or settings.AI_PROVIDER or "").strip().lower()
    if provider_name not in SUPPORTED_AI_PROVIDERS:
        raise AIConfigurationError(
            f"Unsupported AI provider '{provider_name}'. Expected one of: mock, sarvam"
        )

    if provider_name == "mock":
        if settings.APP_ENV not in ("development", "test"):
            raise AIConfigurationError(
                "Mock AI provider is not allowed outside development and test environments"
            )
        return MockAIProvider(default_model=model_override or settings.SARVAM_CHAT_MODEL)

    raw_key = api_key_override if api_key_override is not None else settings.SARVAM_API_KEY
    api_key = raw_key.strip()
    if not api_key:
        raise AIConfigurationError("SARVAM_API_KEY is required when AI_PROVIDER is 'sarvam'")

    timeout = timeout_override if timeout_override is not None else settings.AI_REQUEST_TIMEOUT
    return SarvamAIProvider(
        api_key=api_key,
        base_url=settings.SARVAM_BASE_URL,
        default_model=model_override or settings.SARVAM_CHAT_MODEL,
        timeout_seconds=timeout,
        client=http_client,
    )
