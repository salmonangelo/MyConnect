import re

import phonenumbers
from phonenumbers import NumberParseException

from app.core.errors import ValidationDomainError

_E164_RE = re.compile(r"^\+[1-9]\d{6,14}$")
_FORMULA_PREFIXES = ("=", "@", "\t", "\r", "\n")


def normalize_e164(raw: str, default_region: str = "IN") -> str:
    if not raw or not isinstance(raw, str):
        raise ValidationDomainError("Phone number is required")

    cleaned = raw.strip()
    if cleaned[0] in _FORMULA_PREFIXES:
        raise ValidationDomainError("Phone number contains invalid prefix characters")

    # Guard against spreadsheet formulas like +SUM(1,2)
    if cleaned.startswith("+") and not re.match(r"^\+[\d\s\-().]+$", cleaned):
        raise ValidationDomainError(f"Invalid phone number format: {raw}")

    try:
        parsed = phonenumbers.parse(cleaned, default_region)
    except NumberParseException as exc:
        raise ValidationDomainError(f"Invalid phone number: {raw}") from exc

    if not phonenumbers.is_possible_number(parsed) or not phonenumbers.is_valid_number(parsed):
        raise ValidationDomainError(f"Phone number is not valid: {raw}")

    e164 = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
    if not _E164_RE.match(e164):
        raise ValidationDomainError(f"Phone number could not normalize to E.164: {raw}")
    return e164
