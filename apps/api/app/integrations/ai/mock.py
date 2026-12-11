from collections.abc import Sequence
from typing import Literal

from app.integrations.ai.base import (
    AIAuthenticationError,
    AIChatRequest,
    AIChatResponse,
    AIConfigurationError,
    AINetworkError,
    AIRateLimitError,
    AITimeoutError,
    AIUpstreamServerError,
    AIUsage,
    BaseAIProvider,
    build_chat_messages,
)

MockFailureMode = Literal["auth", "rate_limit", "timeout", "network", "server_error"]


class MockAIProvider(BaseAIProvider):
    """Deterministic offline AI provider for local development and tests."""

    provider_name = "mock"

    def __init__(
        self,
        *,
        default_model: str = "sarvam-105b",
        canned_responses: Sequence[str] | None = None,
        failure_mode: MockFailureMode | None = None,
    ) -> None:
        self.default_model = (default_model or "sarvam-105b").strip()
        self._canned_responses = list(canned_responses) if canned_responses else []
        self._failure_mode: MockFailureMode | None = failure_mode

    def configure_failure(self, mode: MockFailureMode | None) -> None:
        """Explicitly simulate a provider failure in tests."""
        self._failure_mode = mode

    def _raise_if_failing(self) -> None:
        if self._failure_mode is None:
            return
        if self._failure_mode == "auth":
            raise AIAuthenticationError("Simulated Sarvam authentication failure")
        if self._failure_mode == "rate_limit":
            raise AIRateLimitError("Simulated Sarvam rate limit exceeded", retry_after_seconds=2.0)
        if self._failure_mode == "timeout":
            raise AITimeoutError("Simulated Sarvam request timeout")
        if self._failure_mode == "network":
            raise AINetworkError("Simulated Sarvam network error")
        if self._failure_mode == "server_error":
            raise AIUpstreamServerError("Simulated Sarvam upstream server error")
        raise AIConfigurationError(f"Unsupported mock failure mode: {self._failure_mode}")

    async def generate_chat_completion(self, request: AIChatRequest) -> AIChatResponse:
        assembled = build_chat_messages(request)
        self._raise_if_failing()

        model = (request.model or self.default_model).strip()
        user_turns = [m["content"] for m in assembled if m["role"] == "user"]
        turn_index = max(0, len(user_turns) - 1)
        last_user = user_turns[-1] if user_turns else ""

        if self._canned_responses:
            idx = min(turn_index, len(self._canned_responses) - 1)
            reply = self._canned_responses[idx]
        else:
            lowered = last_user.lower()
            if "stop" in lowered or "do not call" in lowered:
                reply = (
                    "Understood. I will mark your preference and ensure no further calls are made."
                )
            elif "human" in lowered or "agent" in lowered or "manager" in lowered:
                reply = (
                    "Certainly, I am transferring your request to a human specialist right away."
                )
            elif turn_index == 0:
                reply = (
                    "Hello! Thank you for your interest. Could you share your preferred time "
                    "and location so I can help schedule your session?"
                )
            else:
                reply = (
                    f"Thanks for sharing that (turn {len(user_turns)}). "
                    "Would you like me to confirm a follow-up slot with our team?"
                )

        prompt_tokens = sum(max(1, len(m["content"].split())) for m in assembled)
        completion_tokens = max(1, len(reply.split()))
        return AIChatResponse(
            provider=self.provider_name,
            model=model,
            content=reply,
            finish_reason="stop",
            response_id=f"mock-chat-{len(assembled)}-{turn_index + 1}",
            usage=AIUsage(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=prompt_tokens + completion_tokens,
            ),
            latency_ms=1,
        )
