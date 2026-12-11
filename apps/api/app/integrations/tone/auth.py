import base64
import secrets
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import get_settings
from app.core.errors import UnauthorizedError
from app.core.redis import get_async_redis
from app.schemas.ai_conversation import AIChannel

_TONE_CALL_ISSUER = "myconnect-api"
_TONE_CALL_AUDIENCE = "myconnect-tone-ws"
_TONE_CALL_TOKEN_TYPE = "tone_call_auth"
_TONE_CALL_TOKEN_COMPACT_TYPE = "tca"
_MAX_IN_MEMORY_JTIS = 4096

_CHANNEL_TO_SHORT: dict[str, str] = {
    "tone_voice": "tv",
    "exotel_voice": "ev",
    "browser_voice": "bv",
}
_SHORT_TO_CHANNEL: dict[str, AIChannel] = {
    "tv": "tone_voice",
    "ev": "exotel_voice",
    "bv": "browser_voice",
    "tone_voice": "tone_voice",
    "exotel_voice": "exotel_voice",
    "browser_voice": "browser_voice",
}

_CONSUMED_TONE_JTIS: dict[str, float] = {}


def _pack_id(raw_id: str) -> str:
    """Compact canonical UUIDs to 22-char base64url so Tone <=500 char variable limit holds."""
    cleaned = raw_id.strip()
    try:
        parsed = uuid.UUID(cleaned)
        if str(parsed) == cleaned.lower():
            return base64.urlsafe_b64encode(parsed.bytes).decode("ascii").rstrip("=")
    except ValueError:
        pass
    return cleaned


def _unpack_id(val: object) -> str:
    if not isinstance(val, str):
        return ""
    cleaned = val.strip()
    if len(cleaned) == 22:
        try:
            raw_bytes = base64.urlsafe_b64decode(cleaned + "==")
            if len(raw_bytes) == 16:
                return str(uuid.UUID(bytes=raw_bytes))
        except (ValueError, TypeError):
            pass
    return cleaned


def clear_consumed_tone_jtis() -> None:
    """Test helper to clear in-memory consumed Tone call JTIs."""
    _CONSUMED_TONE_JTIS.clear()


@dataclass(frozen=True)
class ToneCallAuthClaims:
    organization_id: str
    actor_user_id: str
    branch_id: str | None
    lead_id: str
    session_id: str
    channel: AIChannel
    jti: str
    exp: int


def create_tone_call_auth_token(
    *,
    organization_id: str,
    actor_user_id: str,
    branch_id: str | None,
    lead_id: str,
    session_id: str,
    channel: AIChannel = "tone_voice",
    ttl_seconds: int | None = None,
) -> str:
    """Generate a compact short-lived signed JWT (<=500 chars) binding Tone call scope."""
    settings = get_settings()
    ttl = ttl_seconds if ttl_seconds is not None else settings.TONE_CALL_TOKEN_TTL_SECONDS
    if ttl <= 0:
        ttl = 180
    now = datetime.now(UTC)
    exp = now + timedelta(seconds=ttl)
    payload: dict[str, object] = {
        "t": _TONE_CALL_TOKEN_COMPACT_TYPE,
        "iss": _TONE_CALL_ISSUER,
        "aud": _TONE_CALL_AUDIENCE,
        "o": _pack_id(organization_id),
        "u": _pack_id(actor_user_id),
        "l": _pack_id(lead_id),
        "s": _pack_id(session_id),
        "c": _CHANNEL_TO_SHORT.get(channel, channel),
        "j": secrets.token_urlsafe(12),
        "exp": int(exp.timestamp()),
    }
    if branch_id:
        payload["b"] = _pack_id(branch_id)
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def verify_tone_call_auth_token(token: str) -> ToneCallAuthClaims:
    """Verify cryptographic signature, expiry, issuer/audience, and required Tone call claims."""
    if not token or not isinstance(token, str):
        raise UnauthorizedError("Missing Tone call authorization token")
    settings = get_settings()
    try:
        payload = jwt.decode(
            token.strip(),
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            issuer=_TONE_CALL_ISSUER,
            audience=_TONE_CALL_AUDIENCE,
        )
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("Invalid or expired Tone call authorization token") from exc

    tok_type = payload.get("t") or payload.get("type")
    if tok_type not in (_TONE_CALL_TOKEN_COMPACT_TYPE, _TONE_CALL_TOKEN_TYPE):
        raise UnauthorizedError("Invalid Tone call authorization token type")

    org = _unpack_id(payload.get("o") if "o" in payload else payload.get("org"))
    uid = _unpack_id(payload.get("u") if "u" in payload else payload.get("uid"))
    lead = _unpack_id(payload.get("l") if "l" in payload else payload.get("lead"))
    sess = _unpack_id(payload.get("s") if "s" in payload else payload.get("sess"))
    jti = str((payload.get("j") if "j" in payload else payload.get("jti")) or "").strip()
    raw_ch = payload.get("c") if "c" in payload else payload.get("ch")
    ch_raw = str(raw_ch or "tone_voice").strip()
    ch = _SHORT_TO_CHANNEL.get(ch_raw)
    br_raw = payload.get("b") if "b" in payload else payload.get("br")
    br_unpacked = _unpack_id(br_raw) if br_raw else ""
    br = br_unpacked if br_unpacked else None

    if not org or not uid or not lead or not sess or not jti:
        raise UnauthorizedError("Malformed Tone call authorization token claims")
    if ch is None:
        raise UnauthorizedError("Invalid Tone call channel claim")

    exp_raw = payload.get("exp")
    if not isinstance(exp_raw, int):
        raise UnauthorizedError("Invalid Tone call token expiration claim")

    return ToneCallAuthClaims(
        organization_id=org,
        actor_user_id=uid,
        branch_id=br,
        lead_id=lead,
        session_id=sess,
        channel=ch,
        jti=jti,
        exp=exp_raw,
    )


async def consume_tone_call_token_jti(jti: str, *, ttl_seconds: int = 300) -> bool:
    """Atomically record single-use token consumption; returns False on replay."""
    settings = get_settings()
    key = f"myconnect:{settings.APP_ENV}:tone:call_jti:{jti}"
    ttl = max(30, int(ttl_seconds))
    try:
        redis = get_async_redis()
        acquired = await redis.set(key, "1", ex=ttl, nx=True)
        return bool(acquired)
    except Exception as exc:
        if settings.APP_ENV not in ("development", "test"):
            raise UnauthorizedError(
                "Unable to verify Tone call token replay state in production"
            ) from exc

    now = time.monotonic()
    for existing_jti, expiry in list(_CONSUMED_TONE_JTIS.items()):
        if expiry <= now:
            _CONSUMED_TONE_JTIS.pop(existing_jti, None)
    if len(_CONSUMED_TONE_JTIS) >= _MAX_IN_MEMORY_JTIS:
        oldest = min(_CONSUMED_TONE_JTIS.items(), key=lambda item: item[1])[0]
        _CONSUMED_TONE_JTIS.pop(oldest, None)

    if jti in _CONSUMED_TONE_JTIS and _CONSUMED_TONE_JTIS[jti] > now:
        return False
    _CONSUMED_TONE_JTIS[jti] = now + ttl
    return True
