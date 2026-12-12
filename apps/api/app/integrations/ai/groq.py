import time

import httpx
import structlog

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

logger = structlog.get_logger(__name__)


class GroqAIProvider(BaseAIProvider):
    """OpenAI-compatible Groq Chat Completions provider (used directly or as Sarvam backup)."""

    provider_name = "groq"

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://api.groq.com/openai/v1",
        default_model: str = "openai/gpt-oss-20b",
        timeout_seconds: float = 15.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        cleaned_key = (api_key or "").strip()
        if not cleaned_key:
            raise AIConfigurationError("GROQ_API_KEY is required when using Groq AI provider")
        self._api_key = cleaned_key
        self._base_url = (base_url or "https://api.groq.com/openai/v1").rstrip("/")
        self.default_model = (default_model or "openai/gpt-oss-20b").strip()
        self._timeout_seconds = float(timeout_seconds)
        self._client = client

    async def generate_chat_completion(self, request: AIChatRequest) -> AIChatResponse:
        messages = build_chat_messages(request)
        model = (request.model or self.default_model).strip()
        payload = {
            "model": model,
            "messages": messages,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        started = time.perf_counter()
        try:
            if self._client is not None:
                resp = await self._client.post(
                    f"{self._base_url}/chat/completions",
                    json=payload,
                    headers=headers,
                    timeout=self._timeout_seconds,
                )
            else:
                async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                    resp = await client.post(
                        f"{self._base_url}/chat/completions",
                        json=payload,
                        headers=headers,
                    )
        except httpx.TimeoutException as exc:
            raise AITimeoutError("Groq AI request timed out") from exc
        except httpx.HTTPError as exc:
            raise AINetworkError("Failed to reach Groq AI API") from exc

        latency_ms = int((time.perf_counter() - started) * 1000)

        if resp.status_code in (401, 403):
            raise AIAuthenticationError("Groq AI rejected the configured API key")
        if resp.status_code == 429:
            retry_after = resp.headers.get("Retry-After")
            parsed_retry = float(retry_after) if retry_after and retry_after.isdigit() else None
            raise AIRateLimitError("Groq AI rate limit exceeded", retry_after_seconds=parsed_retry)
        if resp.status_code >= 400:
            raise AIUpstreamServerError(f"Groq AI error (HTTP {resp.status_code})")

        try:
            data = resp.json()
        except ValueError as exc:
            raise AIUpstreamServerError("Groq AI returned non-JSON response") from exc

        choices = data.get("choices") or []
        if not choices or not isinstance(choices[0], dict):
            raise AIUpstreamServerError("Groq AI returned no completion choices")
        choice = choices[0]
        msg = choice.get("message") or {}
        content = msg.get("content")
        if not isinstance(content, str) or not content.strip():
            raise AIUpstreamServerError("Groq AI returned empty assistant content")

        raw_usage = data.get("usage") or {}
        usage = AIUsage(
            prompt_tokens=int(raw_usage.get("prompt_tokens") or 0),
            completion_tokens=int(raw_usage.get("completion_tokens") or 0),
            total_tokens=int(raw_usage.get("total_tokens") or 0),
        )
        return AIChatResponse(
            provider=self.provider_name,
            model=str(data.get("model") or model),
            content=content.strip(),
            finish_reason=choice.get("finish_reason"),
            response_id=data.get("id"),
            usage=usage,
            latency_ms=latency_ms,
        )


class FallbackAIProvider(BaseAIProvider):
    """Calls primary provider and transparently falls back to backup on upstream/timeout errors."""

    def __init__(self, *, primary: BaseAIProvider, backup: BaseAIProvider) -> None:
        self.primary = primary
        self.backup = backup
        self.provider_name = primary.provider_name

    async def generate_chat_completion(self, request: AIChatRequest) -> AIChatResponse:
        try:
            return await self.primary.generate_chat_completion(request)
        except AIConfigurationError:
            raise
        except AIProviderError as exc:
            if exc.status_code == 422:
                raise
            logger.warning(
                "ai_primary_provider_failed_using_backup",
                primary=self.primary.provider_name,
                backup=self.backup.provider_name,
                error_code=exc.code,
                request_id=request.request_id,
            )
            backup_request = AIChatRequest(
                messages=request.messages,
                system_instruction=request.system_instruction,
                model=None,
                temperature=request.temperature,
                max_tokens=request.max_tokens,
                reasoning_effort=None,
                request_id=request.request_id,
            )
            return await self.backup.generate_chat_completion(backup_request)
