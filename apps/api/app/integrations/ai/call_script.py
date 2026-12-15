import json
import re
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.base import utc_now

logger = get_logger(__name__)

_WEEKDAY_MAP = {
    "monday": 0,
    "mon": 0,
    "tuesday": 1,
    "tue": 1,
    "wednesday": 2,
    "wed": 2,
    "thursday": 3,
    "thu": 3,
    "friday": 4,
    "fri": 4,
    "saturday": 5,
    "sat": 5,
    "sunday": 6,
    "sun": 6,
}


def build_ai_call_prompt(
    *,
    lead_name: str,
    phone: str,
    goal: str | None,
    branch_name: str | None = None,
) -> str:
    """Build conversational agent prompt for outbound fitness lead qualification."""
    studio = branch_name or "our studio"
    goal_label = goal or "general fitness"
    return (
        f"You are an AI fitness concierge calling {lead_name} ({phone}) on behalf of {studio}. "
        f"Confirm their fitness goal ({goal_label}), ask for their preferred callback time, "
        "ask for their interest or satisfaction level on a 1 to 5 scale, and capture any additional notes."
    )


def generate_simulated_transcript(*, lead_name: str, goal: str | None = None) -> str:
    """Deterministic simulator transcript matching the demo specification."""
    _ = goal
    safe_name = (lead_name or "there").strip()
    return (
        f"Agent: Hi {safe_name}, calling about your fitness goal. "
        "Customer: I want to start next week, interested in morning batch. "
        "Agent: Great, I'll schedule a follow-up for Monday 10am. Satisfaction: 4."
    )


def map_interest_to_crm(interest_level: int) -> tuple[str, str]:
    """Map 1-5 interest/satisfaction score to (CRM Lead status, CallDisposition value)."""
    if interest_level >= 4:
        return "Interested", "Interested"
    if interest_level == 3:
        return "Follow-up", "Follow-up Required"
    return "Not Interested", "Not Interested"


def _parse_time_parts(hour_str: str, min_str: str | None, ampm: str | None) -> tuple[int, int]:
    hour = int(hour_str)
    minute = int(min_str) if min_str else 0
    if ampm:
        marker = ampm.lower()
        if marker == "pm" and hour < 12:
            hour += 12
        elif marker == "am" and hour == 12:
            hour = 0
    return max(0, min(23, hour)), max(0, min(59, minute))


def parse_preferred_callback_time(
    transcript: str, *, reference_dt: datetime | None = None
) -> datetime | None:
    """Extract preferred callback timestamp from natural phrases or ISO strings."""
    ref = reference_dt or utc_now()
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=UTC)

    iso_match = re.search(
        r"\b(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:?\d{2})?)\b",
        transcript,
    )
    if iso_match:
        try:
            dt = datetime.fromisoformat(iso_match.group(1).replace("Z", "+00:00"))
            return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
        except ValueError:
            pass

    weekday_match = re.search(
        r"\b(monday|mon|tuesday|tue|wednesday|wed|thursday|thu|friday|fri|saturday|sat|sunday|sun)\b"
        r"(?:\s+(?:at|around))?\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)?",
        transcript,
        re.IGNORECASE,
    )
    if weekday_match:
        target_wd = _WEEKDAY_MAP[weekday_match.group(1).lower()]
        hour, minute = _parse_time_parts(
            weekday_match.group(2), weekday_match.group(3), weekday_match.group(4)
        )
        days_ahead = (target_wd - ref.weekday()) % 7
        if days_ahead == 0:
            candidate = ref.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if candidate <= ref:
                days_ahead = 7
        target_day = ref + timedelta(days=days_ahead)
        return target_day.replace(hour=hour, minute=minute, second=0, microsecond=0)

    tomorrow_match = re.search(
        r"\btomorrow\b(?:\s+(?:at|around))?\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)?",
        transcript,
        re.IGNORECASE,
    )
    if tomorrow_match:
        hour, minute = _parse_time_parts(
            tomorrow_match.group(1), tomorrow_match.group(2), tomorrow_match.group(3)
        )
        target_day = ref + timedelta(days=1)
        return target_day.replace(hour=hour, minute=minute, second=0, microsecond=0)

    return None


def extract_fields_from_transcript(
    transcript: str,
    *,
    default_goal: str | None = None,
    reference_dt: datetime | None = None,
) -> dict[str, Any]:
    """Deterministically extract structured CRM & disposition fields from a call transcript."""
    text = (transcript or "").strip()

    score_match = re.search(
        r"(?:satisfaction|interest(?:\s*level)?|rating|score)\s*[:\-]?\s*([1-5])\b",
        text,
        re.IGNORECASE,
    )
    if score_match:
        interest_level = int(score_match.group(1))
    elif re.search(r"\bnot interested\b|\bdecline\b|\bno thanks\b", text, re.IGNORECASE):
        interest_level = 2
    elif re.search(r"\bfollow[- ]?up\b|\bcall back\b|\bmaybe\b", text, re.IGNORECASE):
        interest_level = 3
    elif re.search(r"\binterested\b|\bstart\b|\bjoin\b|\bmorning batch\b", text, re.IGNORECASE):
        interest_level = 4
    else:
        interest_level = 3

    callback_dt = parse_preferred_callback_time(text, reference_dt=reference_dt)

    batch_match = re.search(
        r"\b(morning batch|evening batch|weight loss|weight gain|functional training|bootcamp|body transformation)\b",
        text,
        re.IGNORECASE,
    )
    if default_goal and batch_match and batch_match.group(1).lower() not in default_goal.lower():
        goal_confirmed = f"{default_goal} ({batch_match.group(1)})"
    elif default_goal:
        goal_confirmed = default_goal
    elif batch_match:
        goal_confirmed = batch_match.group(1).title()
    else:
        goal_confirmed = "General Fitness"

    customer_lines = re.findall(r"Customer:\s*([^\n.]+(?:\.[^\n.]*)?)", text, re.IGNORECASE)
    customer_note = " ".join(c.strip() for c in customer_lines).strip()
    callback_str = callback_dt.strftime("%a %d %b %H:%M UTC") if callback_dt else "Not specified"
    notes = (
        f"{customer_note} | Goal: {goal_confirmed} | Preferred callback: {callback_str}".strip(" |")
        if customer_note
        else f"AI call completed. Goal: {goal_confirmed}. Preferred callback: {callback_str}."
    )

    lead_status, suggested_disposition = map_interest_to_crm(interest_level)
    return {
        "interest_level": interest_level,
        "preferred_callback_time": callback_dt.isoformat() if callback_dt else None,
        "goal_confirmed": goal_confirmed,
        "notes": notes,
        "lead_status": lead_status,
        "suggested_disposition": suggested_disposition,
    }


async def extract_fields_with_sarvam(
    transcript: str,
    *,
    default_goal: str | None = None,
    reference_dt: datetime | None = None,
) -> dict[str, Any]:
    """Use Sarvam AI chat completion if configured, falling back to deterministic extraction."""
    base_extracted = extract_fields_from_transcript(
        transcript, default_goal=default_goal, reference_dt=reference_dt
    )
    settings = get_settings()
    if not settings.SARVAM_API_KEY:
        return base_extracted

    base_url = (
        getattr(settings, "SARVAM_BASE_URL", None)
        or getattr(settings, "SARVAM_API_BASE_URL", None)
        or "https://api.sarvam.ai"
    ).rstrip("/")
    model = getattr(settings, "SARVAM_CHAT_MODEL", None) or "sarvam-m"

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(
                f"{base_url}/v1/chat/completions",
                headers={"api-subscription-key": settings.SARVAM_API_KEY},
                json={
                    "model": model,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "Extract JSON keys interest_level (int 1-5), goal_confirmed (str), "
                                "and notes (str) from the call transcript."
                            ),
                        },
                        {"role": "user", "content": transcript},
                    ],
                    "temperature": 0.0,
                },
            )
            resp.raise_for_status()
            body = resp.json()
            raw_content = body.get("choices", [{}])[0].get("message", {}).get("content", "")
            parsed = json.loads(raw_content)
            if isinstance(parsed, dict):
                lvl = parsed.get("interest_level")
                if isinstance(lvl, int) and 1 <= lvl <= 5:
                    base_extracted["interest_level"] = lvl
                    lead_status, suggested_disp = map_interest_to_crm(lvl)
                    base_extracted["lead_status"] = lead_status
                    base_extracted["suggested_disposition"] = suggested_disp
                if isinstance(parsed.get("goal_confirmed"), str) and parsed["goal_confirmed"].strip():
                    base_extracted["goal_confirmed"] = parsed["goal_confirmed"].strip()
                if isinstance(parsed.get("notes"), str) and parsed["notes"].strip():
                    base_extracted["notes"] = parsed["notes"].strip()
    except Exception as exc:
        logger.warning("sarvam_extraction_fallback", error=str(exc))

    return base_extracted
