import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
import pytest

from app.integrations.ai import (
    AIAuthenticationError,
    AIChatMessage,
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
    MockAIProvider,
    SarvamAIProvider,
    build_chat_messages,
    get_ai_provider,
)
from app.integrations.ai import factory as ai_factory
from app.integrations.ai import sarvam as sarvam_module


def _settings_stub(**overrides):
    defaults = {
        "APP_ENV": "test",
        "AI_PROVIDER": "mock",
        "AI_REQUEST_TIMEOUT": 15.0,
        "SARVAM_API_KEY": "",
        "SARVAM_BASE_URL": "https://api.sarvam.ai",
        "SARVAM_CHAT_MODEL": "sarvam-105b",
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def test_provider_interface_and_request_validation():
    assert issubclass(MockAIProvider, BaseAIProvider)
    assert issubclass(SarvamAIProvider, BaseAIProvider)

    with pytest.raises(TypeError):
        BaseAIProvider()  # type: ignore[abstract]

    req = AIChatRequest(
        system_instruction="Be concise and polite.",
        messages=[
            AIChatMessage(role="user", content="Hi"),
            AIChatMessage(role="assistant", content="Hello!"),
            AIChatMessage(role="user", content="Tell me about trials."),
        ],
        model="sarvam-105b",
        temperature=0.4,
        max_tokens=256,
    )
    assembled = build_chat_messages(req)
    assert assembled == [
        {"role": "system", "content": "Be concise and polite."},
        {"role": "user", "content": "Hi"},
        {"role": "assistant", "content": "Hello!"},
        {"role": "user", "content": "Tell me about trials."},
    ]

    with pytest.raises(AIConfigurationError):
        build_chat_messages(
            AIChatRequest(messages=[AIChatMessage(role="user", content="Hi")], temperature=2.5)
        )

    with pytest.raises(AIConfigurationError):
        build_chat_messages(
            AIChatRequest(messages=[AIChatMessage(role="user", content="Hi")], max_tokens=0)
        )

    with pytest.raises(AIProviderError):
        build_chat_messages(AIChatRequest(messages=[]))


@pytest.mark.asyncio
async def test_mock_provider_multiturn_and_failure_simulation():
    provider = MockAIProvider(default_model="sarvam-105b")
    r1 = await provider.generate_chat_completion(
        AIChatRequest(
            system_instruction="You are a fitness assistant.",
            messages=[AIChatMessage(role="user", content="Hello")],
        )
    )
    assert isinstance(r1, AIChatResponse)
    assert isinstance(r1.usage, AIUsage)
    assert r1.provider == "mock"
    assert r1.model == "sarvam-105b"
    assert r1.finish_reason == "stop"
    assert r1.usage.total_tokens > 0

    r2 = await provider.generate_chat_completion(
        AIChatRequest(
            messages=[
                AIChatMessage(role="user", content="Hello"),
                AIChatMessage(role="assistant", content=r1.content),
                AIChatMessage(role="user", content="Morning 7am works at Kilpauk"),
            ]
        )
    )
    assert r2.content != r1.content
    assert "turn 2" in r2.content.lower()

    for mode, exc_cls in (
        ("auth", AIAuthenticationError),
        ("rate_limit", AIRateLimitError),
        ("timeout", AITimeoutError),
        ("network", AINetworkError),
        ("server_error", AIUpstreamServerError),
    ):
        provider.configure_failure(mode)
        with pytest.raises(exc_cls):
            await provider.generate_chat_completion(
                AIChatRequest(messages=[AIChatMessage(role="user", content="Ping")])
            )


def test_provider_factory_selection_and_validation():
    with patch.object(ai_factory, "get_settings", return_value=_settings_stub(AI_PROVIDER="mock")):
        p_mock = get_ai_provider()
        assert isinstance(p_mock, MockAIProvider)

    with patch.object(
        ai_factory,
        "get_settings",
        return_value=_settings_stub(AI_PROVIDER="sarvam", SARVAM_API_KEY=""),
    ):
        with pytest.raises(AIConfigurationError, match="SARVAM_API_KEY"):
            get_ai_provider()

    with patch.object(
        ai_factory,
        "get_settings",
        return_value=_settings_stub(APP_ENV="production", AI_PROVIDER="mock"),
    ):
        with pytest.raises(AIConfigurationError, match="not allowed"):
            get_ai_provider()

    with patch.object(
        ai_factory,
        "get_settings",
        return_value=_settings_stub(AI_PROVIDER="unknown"),
    ):
        with pytest.raises(AIConfigurationError, match="Unsupported AI provider"):
            get_ai_provider()

    with patch.object(
        ai_factory,
        "get_settings",
        return_value=_settings_stub(
            APP_ENV="production", AI_PROVIDER="sarvam", SARVAM_API_KEY="sk-test-valid"
        ),
    ):
        p_sarvam = get_ai_provider()
        assert isinstance(p_sarvam, SarvamAIProvider)


@pytest.mark.asyncio
async def test_sarvam_success_and_multiturn_contract():
    captured_requests: list[tuple[str, dict[str, str], dict]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        captured_requests.append((str(request.url), dict(request.headers), body))
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-sarvam-1",
                "object": "chat.completion",
                "model": "sarvam-105b",
                "choices": [
                    {
                        "index": 0,
                        "message": {
                            "role": "assistant",
                            "content": "Great! We have a 7 AM trial slot at Kilpauk.",
                        },
                        "finish_reason": "stop",
                    }
                ],
                "usage": {
                    "prompt_tokens": 32,
                    "completion_tokens": 12,
                    "total_tokens": 44,
                },
            },
        )

    transport = httpx.MockTransport(_handler)
    async with httpx.AsyncClient(transport=transport) as client:
        provider = SarvamAIProvider(
            api_key="sk-sarvam-secret-12345",
            base_url="https://api.sarvam.ai",
            default_model="sarvam-105b",
            timeout_seconds=10.0,
            client=client,
        )
        res = await provider.generate_chat_completion(
            AIChatRequest(
                system_instruction="You qualify studio trial leads.",
                messages=[
                    AIChatMessage(role="user", content="Hi, I want weight loss training."),
                    AIChatMessage(role="assistant", content="Which area do you prefer?"),
                    AIChatMessage(role="user", content="Kilpauk around 7am."),
                ],
                temperature=0.2,
                max_tokens=150,
                request_id="req-abc-1",
            )
        )

    assert len(captured_requests) == 1
    url, headers, payload = captured_requests[0]
    assert url == "https://api.sarvam.ai/v2/chat/completions"
    assert headers["api-subscription-key"] == "sk-sarvam-secret-12345"
    assert payload["model"] == "sarvam-105b"
    assert payload["temperature"] == 0.2
    assert payload["max_tokens"] == 150
    assert payload["stream"] is False
    assert len(payload["messages"]) == 4
    assert payload["messages"][0]["role"] == "system"

    assert res.provider == "sarvam"
    assert res.model == "sarvam-105b"
    assert res.response_id == "chatcmpl-sarvam-1"
    assert res.finish_reason == "stop"
    assert res.content == "Great! We have a 7 AM trial slot at Kilpauk."
    assert res.usage == AIUsage(prompt_tokens=32, completion_tokens=12, total_tokens=44)


@pytest.mark.asyncio
async def test_sarvam_missing_key_and_error_handling_without_secret_leak():
    with pytest.raises(AIConfigurationError):
        SarvamAIProvider(api_key="   ")

    secret_key = "sk-live-do-not-leak-998877"
    sensitive_prompt = "Lead Priya phone +919876543210 card 4111-xxxx"
    mock_logger = MagicMock()

    async def _run_with_handler(handler):
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            provider = SarvamAIProvider(api_key=secret_key, client=client)
            return await provider.generate_chat_completion(
                AIChatRequest(
                    system_instruction="Sensitive system prompt",
                    messages=[AIChatMessage(role="user", content=sensitive_prompt)],
                    request_id="req-err-1",
                )
            )

    with patch.object(sarvam_module, "logger", mock_logger):
        # 1. Authentication failure (403)
        with pytest.raises(AIAuthenticationError) as exc_auth:
            await _run_with_handler(
                lambda _req: httpx.Response(
                    403,
                    json={
                        "error": {
                            "code": "invalid_api_key_error",
                            "message": f"Bad key {secret_key}",
                        }
                    },
                )
            )
        assert secret_key not in str(exc_auth.value)
        assert sensitive_prompt not in str(exc_auth.value)

        # 2. Rate limit (429 + Retry-After)
        with pytest.raises(AIRateLimitError) as exc_rl:
            await _run_with_handler(
                lambda _req: httpx.Response(
                    429,
                    headers={"Retry-After": "12"},
                    json={"error": {"code": "rate_limit_exceeded_error", "message": "Too fast"}},
                )
            )
        assert exc_rl.value.retry_after_seconds == 12.0
        assert secret_key not in str(exc_rl.value)

        # 3. Server error (503)
        with pytest.raises(AIUpstreamServerError) as exc_srv:
            await _run_with_handler(
                lambda _req: httpx.Response(
                    503,
                    json={"error": {"code": "model_overloaded", "message": "Overloaded"}},
                )
            )
        assert secret_key not in str(exc_srv.value)

        # 4. Timeout
        def _timeout_handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("timed out", request=request)

        with pytest.raises(AITimeoutError) as exc_to:
            await _run_with_handler(_timeout_handler)
        assert secret_key not in str(exc_to.value)

        # 5. Network failure
        def _net_handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError(f"failed with {secret_key}", request=request)

        with pytest.raises(AINetworkError) as exc_net:
            await _run_with_handler(_net_handler)
        assert secret_key not in str(exc_net.value)
        assert sensitive_prompt not in str(exc_net.value)

    # Verify logs never contain API key or sensitive prompt text
    serialized_logs = repr(mock_logger.info.call_args_list) + repr(
        mock_logger.warning.call_args_list
    )
    assert secret_key not in serialized_logs
    assert sensitive_prompt not in serialized_logs
    assert "+919876543210" not in serialized_logs


@pytest.mark.asyncio
async def test_mock_structured_trial_interest_detection() -> None:
    from app.integrations.ai.base import AIChatMessage, AIChatRequest
    from app.integrations.ai.mock import STRUCTURED_JSON_MARKER, MockAIProvider

    provider = MockAIProvider()
    sys_prompt = f"{STRUCTURED_JSON_MARKER}\nQualify fitness lead without guessing."

    async def ask(messages: list[AIChatMessage]) -> dict:
        resp = await provider.generate_chat_completion(
            AIChatRequest(
                system_instruction=sys_prompt,
                messages=messages,
                temperature=0.0,
                max_tokens=300,
            )
        )
        return json.loads(resp.content)

    # 1. Generic "yes" after a non-trial assistant prompt must NOT confirm trial interest
    payload1 = await ask(
        [
            AIChatMessage(role="user", content="Hi, I want weight loss coaching in Kilpauk."),
            AIChatMessage(
                role="assistant",
                content="Great! What time of day would you prefer to visit or train?",
            ),
            AIChatMessage(role="user", content="Yes, evening works for me"),
        ]
    )
    assert payload1["extraction"]["trial_interest"] is None
    assert payload1["extraction"]["fitness_goal"] == "Weight Loss"
    assert payload1["extraction"]["location_preference"] == "Kilpauk"
    assert payload1["extraction"]["preferred_time"] == "Evening"

    # 2. Asking about trials must NOT count as confirmed trial_interest
    payload2 = await ask(
        [
            AIChatMessage(role="user", content="Do you offer a free trial?"),
        ]
    )
    assert payload2["extraction"]["trial_interest"] is None

    # 3. Explicit trial booking intent sets trial_interest=True
    payload3 = await ask(
        [
            AIChatMessage(role="user", content="Yes, I would like to book a trial"),
        ]
    )
    assert payload3["extraction"]["trial_interest"] is True

    # 4. Affirmative reply immediately following an explicit assistant trial invitation
    payload4 = await ask(
        [
            AIChatMessage(role="user", content="Looking for strength training in Adyar."),
            AIChatMessage(
                role="assistant",
                content="Would you like to book a complimentary trial session?",
            ),
            AIChatMessage(role="user", content="Yes, evening works for me"),
        ]
    )
    assert payload4["extraction"]["trial_interest"] is True
    assert payload4["extraction"]["fitness_goal"] == "Strength Training"
    assert payload4["extraction"]["location_preference"] == "Adyar"
    assert payload4["extraction"]["preferred_time"] == "Evening"


@pytest.mark.asyncio
async def test_sarvam_finish_reason_length_with_null_content_raises_without_leaking_reasoning():
    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            request=request,
            json={
                "id": "chat-len-1",
                "model": "sarvam-105b",
                "choices": [
                    {
                        "finish_reason": "length",
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "reasoning_content": "PRIVATE_REASONING_TRACE_DO_NOT_LOG",
                        },
                    }
                ],
                "usage": {"prompt_tokens": 90, "completion_tokens": 512, "total_tokens": 602},
            },
        )

    transport = httpx.MockTransport(_handler)
    async with httpx.AsyncClient(transport=transport) as client:
        provider = SarvamAIProvider(
            api_key="test-key",
            base_url="https://api.sarvam.ai",
            default_model="sarvam-105b",
            timeout_seconds=10.0,
            client=client,
        )
        with (
            patch.object(sarvam_module.logger, "warning") as mock_warn,
            pytest.raises(AIUpstreamServerError, match="finish_reason=length"),
        ):
            await provider.generate_chat_completion(
                AIChatRequest(
                    system_instruction="Be brief.",
                    messages=[AIChatMessage(role="user", content="Hello")],
                    max_tokens=512,
                    request_id="req-len-1",
                )
            )

    assert mock_warn.called
    warn_str = str(mock_warn.call_args)
    assert "sarvam_chat_incomplete_response" in warn_str
    assert "PRIVATE_REASONING_TRACE_DO_NOT_LOG" not in warn_str
    assert "test-key" not in warn_str


@pytest.mark.asyncio
async def test_sarvam_reasoning_followed_by_content_succeeds_and_forwards_reasoning_effort():
    captured_payload: dict = {}

    def _handler(request: httpx.Request) -> httpx.Response:
        captured_payload.update(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            request=request,
            json={
                "id": "chat-ok-1",
                "model": "sarvam-105b",
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": "Sure! Which SlamFit branch suits you best?",
                            "reasoning_content": "Short internal check",
                        },
                    }
                ],
                "usage": {"prompt_tokens": 80, "completion_tokens": 25, "total_tokens": 105},
            },
        )

    transport = httpx.MockTransport(_handler)
    async with httpx.AsyncClient(transport=transport) as client:
        provider = SarvamAIProvider(
            api_key="test-key",
            base_url="https://api.sarvam.ai",
            default_model="sarvam-105b",
            timeout_seconds=10.0,
            client=client,
        )
        result = await provider.generate_chat_completion(
            AIChatRequest(
                system_instruction="Be concise.",
                messages=[AIChatMessage(role="user", content="Hi, I want a gym trial")],
                max_tokens=2048,
                reasoning_effort="none",
                request_id="req-ok-1",
            )
        )

    assert captured_payload["max_tokens"] == 2048
    assert captured_payload["reasoning_effort"] == "none"
    assert result.content == "Sure! Which SlamFit branch suits you best?"
    assert result.finish_reason == "stop"
    assert result.usage.total_tokens == 105


@pytest.mark.asyncio
async def test_groq_backup_fallback_when_sarvam_fails():
    from app.integrations.ai.groq import FallbackAIProvider, GroqAIProvider

    def _sarvam_fail(request: httpx.Request) -> httpx.Response:
        return httpx.Response(502, request=request, json={"error": {"message": "upstream failure"}})

    def _groq_ok(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            request=request,
            json={
                "id": "groq-1",
                "model": "llama-3.3-70b-versatile",
                "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "Hello from Groq backup!"}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            },
        )

    async with (
        httpx.AsyncClient(transport=httpx.MockTransport(_sarvam_fail)) as s_client,
        httpx.AsyncClient(transport=httpx.MockTransport(_groq_ok)) as g_client,
    ):
        primary = SarvamAIProvider(api_key="sarvam-key", client=s_client)
        backup = GroqAIProvider(api_key="groq-key", client=g_client)
        fallback = FallbackAIProvider(primary=primary, backup=backup)
        res = await fallback.generate_chat_completion(
            AIChatRequest(messages=[AIChatMessage(role="user", content="Hi")])
        )

    assert res.provider == "groq"
    assert res.content == "Hello from Groq backup!"


