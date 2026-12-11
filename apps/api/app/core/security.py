import asyncio
import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import anyio
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings
from app.core.errors import UnauthorizedError

# OWASP Argon2id minimum (19 MiB, t=2, p=1) for low-CPU/free-tier responsiveness
_password_hasher = PasswordHasher(
    time_cost=2,
    memory_cost=19456,
    parallelism=1,
    hash_len=32,
    salt_len=16,
)
_argon2_semaphore = asyncio.Semaphore(8)


async def hash_password(plain_password: str) -> str:
    async with _argon2_semaphore:
        return await anyio.to_thread.run_sync(_password_hasher.hash, plain_password)


def hash_password_sync(plain_password: str) -> str:
    return _password_hasher.hash(plain_password)


async def verify_password(plain_password: str, password_hash: str) -> bool:
    def _verify() -> bool:
        try:
            return _password_hasher.verify(password_hash, plain_password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False

    async with _argon2_semaphore:
        return await anyio.to_thread.run_sync(_verify)


def needs_password_rehash(password_hash: str) -> bool:
    try:
        return _password_hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return False


def hash_refresh_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_opaque_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def create_access_token(
    *,
    user_id: str,
    organization_id: str,
    branch_id: str | None,
    role: str,
    token_version: int,
    session_id: str,
    expires_minutes: int | None = None,
) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    exp = now + timedelta(minutes=expires_minutes or settings.JWT_ACCESS_EXPIRE_MINUTES)
    payload: dict[str, Any] = {
        "sub": user_id,
        "org": organization_id,
        "branch": branch_id,
        "role": role,
        "tv": token_version,
        "sid": session_id,
        "jti": secrets.token_hex(16),
        "type": "access",
        "iss": "myconnect-api",
        "aud": "myconnect-web",
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            issuer="myconnect-api",
            audience="myconnect-web",
        )
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("Invalid or expired access token") from exc

    if payload.get("type") != "access" or not payload.get("sub") or not payload.get("org"):
        raise UnauthorizedError("Malformed access token claims")
    return payload


def create_signed_recording_token(
    *,
    call_id: str,
    organization_id: str,
    actor_user_id: str,
    ttl_seconds: int = 60,
) -> str:
    settings = get_settings()
    exp = int((datetime.now(UTC) + timedelta(seconds=ttl_seconds)).timestamp())
    payload = {
        "type": "recording_stream",
        "call_id": call_id,
        "org": organization_id,
        "uid": actor_user_id,
        "exp": exp,
        "nonce": secrets.token_hex(8),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def verify_signed_recording_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("Recording access link expired or invalid") from exc

    if payload.get("type") != "recording_stream" or not payload.get("call_id"):
        raise UnauthorizedError("Invalid recording token")
    return payload


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))
