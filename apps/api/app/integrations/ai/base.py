from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

from app.core.errors import DomainError

ChatRole = Literal["system", "user", "assistant"]
ReasoningEffort = Literal["none", "low", "medium", "high", "max"]


class AIProviderError(DomainError):
    """Base error for AI provider failures."""

    def __init__(self, detail: str, *, code: str = "ai_provider_error", status_code: int = 502):
        super().__init__(detail, code=code)
        self.status_code = status_code


class AIConfigurationError(AIProviderError):
    """Raised when AI provider configuration or credentials are missing or invalid."""

    def __init__(self, detail: str):
        super().__init__(detail, code="ai_configuration_error", status_code=500)


class AIAuthenticationError(AIProviderError):
    """Raised when the upstream AI provider rejects credentials."""

    def __init__(self, detail: str = "AI provider authentication failed"):
        super().__init__(detail, code="ai_authentication_error", status_code=502)


class AIRateLimitError(AIProviderError):
    """Raised when the upstream AI provider rate-limits requests."""

    def __init__(
        self,
        detail: str = "AI provider rate limit exceeded",
        *,
        retry_after_seconds: float | None = None,
    ):
        super().__init__(detail, code="ai_rate_limit", status_code=429)
        self.retry_after_seconds = retry_after_seconds


class AIUpstreamServerError(AIProviderError):
    """Raised when the upstream AI provider returns a 5xx/quota/malformed error."""

    def __init__(self, detail: str = "AI provider upstream error"):
        super().__init__(detail, code="ai_upstream_error", status_code=502)


class AITimeoutError(AIProviderError):
    """Raised when an AI provider request times out."""

    def __init__(self, detail: str = "AI provider request timed out"):
        super().__init__(detail, code="ai_timeout", status_code=504)


class AINetworkError(AIProviderError):
    """Raised when a network transport error occurs communicating with the AI provider."""

    def __init__(self, detail: str = "AI provider network failure"):
        super().__init__(detail, code="ai_network_error", status_code=502)


@dataclass(frozen=True)
class AIChatMessage:
    role: ChatRole
    content: str


@dataclass(frozen=True)
class AIChatRequest:
    messages: Sequence[AIChatMessage]
    system_instruction: str | None = None
    model: str | None = None
    temperature: float = 0.3
    max_tokens: int = 512
    reasoning_effort: ReasoningEffort | None = None
    request_id: str | None = None


@dataclass(frozen=True)
class AIUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


@dataclass(frozen=True)
class AIChatResponse:
    provider: str
    model: str
    content: str
    finish_reason: str | None = None
    response_id: str | None = None
    usage: AIUsage = field(default_factory=AIUsage)
    latency_ms: int = 0


def build_chat_messages(request: AIChatRequest) -> list[dict[str, str]]:
    """Assemble and validate system instruction and conversation history."""
    if not (0.0 <= request.temperature <= 2.0):
        raise AIConfigurationError("AI temperature must be between 0.0 and 2.0")
    if request.max_tokens <= 0:
        raise AIConfigurationError("AI max_tokens must be positive")

    assembled: list[dict[str, str]] = []
    if request.system_instruction and request.system_instruction.strip():
        assembled.append({"role": "system", "content": request.system_instruction.strip()})

    has_conversation_turn = False
    for msg in request.messages:
        text = msg.content.strip() if isinstance(msg.content, str) else ""
        if not text:
            continue
        assembled.append({"role": msg.role, "content": text})
        if msg.role in ("user", "assistant"):
            has_conversation_turn = True

    if not assembled or not has_conversation_turn:
        raise AIProviderError(
            "AI chat request must contain at least one non-empty user or assistant message",
            code="ai_empty_messages",
            status_code=422,
        )
    return assembled


class BaseAIProvider(ABC):
    """Abstract interface for LLM chat-completion providers."""

    provider_name: str

    @abstractmethod
    async def generate_chat_completion(self, request: AIChatRequest) -> AIChatResponse:
        """Generate an assistant response for the given instruction and message history."""
