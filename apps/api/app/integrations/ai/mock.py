import json
import re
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
STRUCTURED_JSON_MARKER = "MYCONNECT_STRUCTURED_JSON"

_ASSISTANT_TRIAL_INVITE_RE = re.compile(
    r"(?:would\s+you\s+like|do\s+you\s+want|interested\s+in|ready\s+to\s+book).*\btrial\b.*\?",
    re.IGNORECASE,
)
_AFFIRMATIVE_REPLY_RE = re.compile(
    r"^\s*(?:yes|yeah|yep|yup|sure|ok|okay|definitely|absolutely|of\s+course|please|sounds\s+good)\b",
    re.IGNORECASE,
)
_INQUIRY_PREFIX_RE = re.compile(
    r"^\s*(?:do\s+you|is\s+there|are\s+there|what\s+(?:is|are)|how\s+(?:much|do)|tell\s+me)\b",
    re.IGNORECASE,
)
_EXPLICIT_TRIAL_INTENT_RE = re.compile(
    r"\b(?:"
    r"(?:book|schedule|reserve|confirm|set\s+up|sign\s+up\s+for)\s+"
    r"(?:a\s+|an\s+|my\s+|the\s+)?(?:free\s+|complimentary\s+)?(?:trial(?:\s+(?:session|visit))?|visit)"
    r"|(?:would\s+like|want|love|interested\s+in)\s+(?:to\s+)?(?:book|schedule|try|take|have|a)\s+"
    r"(?:a\s+|an\s+|the\s+)?(?:free\s+|complimentary\s+)?trial"
    r"|yes[\s,]+(?:a\s+)?trial"
    r")\b",
    re.IGNORECASE,
)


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

    @staticmethod
    def _detect_trial_interest(assembled: list[dict[str, str]]) -> bool | None:
        prev_assistant = ""
        for msg in assembled:
            role = msg.get("role")
            content = msg.get("content", "")
            if role == "assistant":
                prev_assistant = content
                continue
            if role != "user":
                continue

            is_pure_inquiry = bool(_INQUIRY_PREFIX_RE.search(content)) and not bool(
                re.search(r"\b(?:would\s+like|i['’]?d\s+like|want\s+to\s+book)\b", content, re.I)
            )
            if not is_pure_inquiry and _EXPLICIT_TRIAL_INTENT_RE.search(content):
                return True
            if _ASSISTANT_TRIAL_INVITE_RE.search(prev_assistant) and _AFFIRMATIVE_REPLY_RE.search(
                content
            ):
                return True
        return None

    def _build_structured_reply(
        self,
        assembled: list[dict[str, str]],
        user_turns: list[str],
    ) -> str:
        combined = " ".join(user_turns)
        lowered = combined.lower()

        fitness_goal = None
        for goal_kw, label in (
            ("weight loss", "Weight Loss"),
            ("fat loss", "Weight Loss"),
            ("muscle", "Muscle Gain"),
            ("weight gain", "Weight Gain"),
            ("strength", "Strength Training"),
            ("bootcamp", "Fitness Bootcamp"),
            ("transformation", "Body Transformation"),
            ("functional", "Functional Training"),
        ):
            if goal_kw in lowered:
                fitness_goal = label
                break

        location = None
        for area in ("Kilpauk", "Anna Nagar", "Adyar", "Velachery", "T Nagar", "OMR"):
            if area.lower() in lowered:
                location = area
                break

        time_match = re.search(r"\b(\d{1,2}(?::\d{2})?\s?(?:am|pm))\b", lowered)
        preferred_time = (
            time_match.group(1).upper()
            if time_match
            else (
                "Morning"
                if "morning" in lowered
                else ("Evening" if "evening" in lowered else None)
            )
        )

        preferred_days = None
        if "weekday" in lowered:
            preferred_days = "Weekdays"
        elif "weekend" in lowered:
            preferred_days = "Weekends"

        budget_re = r"(?:rs\.?|inr|₹)\s*\d[\d,]*|\b\d{4,5}\s*(?:per month|/month|monthly)?"
        budget_match = re.search(budget_re, lowered)
        budget = budget_match.group(0).strip() if budget_match else None

        trial_interest = self._detect_trial_interest(assembled)

        missing: list[str] = []
        if not fitness_goal:
            missing.append("fitness_goal")
        if not location:
            missing.append("location_preference")
        if not preferred_time:
            missing.append("preferred_time")
        if trial_interest is None:
            missing.append("trial_interest")

        qualified = fitness_goal is not None and location is not None and preferred_time is not None
        if qualified and trial_interest:
            reply = (
                f"Great, I have noted your {fitness_goal} goal in {location} around "
                f"{preferred_time}. Would you like our trainer to confirm your trial session?"
            )
            action = "schedule_trial"
            qual_status = "qualified"
            intent = "trial_booking"
        elif len(missing) > 0:
            next_q = {
                "fitness_goal": "What is your main fitness goal?",
                "location_preference": "Which Chennai studio area works best for you?",
                "preferred_time": "What time of day would you prefer to visit?",
                "trial_interest": "Would you like to book a complimentary trial session?",
            }[missing[0]]
            reply = f"Thanks for sharing! {next_q}"
            action = "continue_qualification"
            qual_status = "in_progress"
            intent = "lead_qualification"
        else:
            reply = "Thank you for the details. Would you like to book a trial visit?"
            action = "continue_qualification"
            qual_status = "in_progress"
            intent = "lead_qualification"

        return json.dumps(
            {
                "reply": reply,
                "extraction": {
                    "customer_name": None,
                    "fitness_goal": fitness_goal,
                    "membership_interest": "Trial Membership" if trial_interest else None,
                    "preferred_time": preferred_time,
                    "preferred_days": preferred_days,
                    "budget": budget,
                    "location_preference": location,
                    "trial_interest": trial_interest,
                    "intent": intent,
                    "qualification_status": qual_status,
                    "missing_information": missing,
                    "next_recommended_action": action,
                    "requires_human": False,
                    "escalation_reason": None,
                },
            }
        )

    async def generate_chat_completion(self, request: AIChatRequest) -> AIChatResponse:
        assembled = build_chat_messages(request)
        self._raise_if_failing()

        model = (request.model or self.default_model).strip()
        user_turns = [m["content"] for m in assembled if m["role"] == "user"]
        turn_index = max(0, len(user_turns) - 1)
        last_user = user_turns[-1] if user_turns else ""
        sys_msg = assembled[0]["content"] if assembled and assembled[0]["role"] == "system" else ""

        if self._canned_responses:
            idx = min(turn_index, len(self._canned_responses) - 1)
            reply = self._canned_responses[idx]
        elif STRUCTURED_JSON_MARKER in sys_msg:
            reply = self._build_structured_reply(assembled, user_turns)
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
