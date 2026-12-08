import base64
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings


def _get_aes_key() -> bytes:
    raw_b64 = get_settings().TELEPHONY_ENCRYPTION_KEY.strip()
    key = base64.urlsafe_b64decode(raw_b64.encode("ascii"))
    if len(key) != 32:
        raise ValueError("TELEPHONY_ENCRYPTION_KEY must decode to exactly 32 bytes")
    return key


def encrypt_secret(plaintext: str, *, associated_data: str) -> str:
    """AES-256-GCM encryption bound to tenant-specific AAD."""
    if not plaintext:
        return ""
    key = _get_aes_key()
    nonce = os.urandom(12)
    aesgcm = AESGCM(key)
    ct = aesgcm.encrypt(nonce, plaintext.encode("utf-8"), associated_data.encode("utf-8"))
    return "v1:" + base64.urlsafe_b64encode(nonce + ct).decode("ascii")


def decrypt_secret(ciphertext: str | None, *, associated_data: str) -> str:
    if not ciphertext:
        return ""
    if not ciphertext.startswith("v1:"):
        raise ValueError("Unsupported ciphertext format")
    raw = base64.urlsafe_b64decode(ciphertext[3:].encode("ascii"))
    nonce, ct = raw[:12], raw[12:]
    aesgcm = AESGCM(_get_aes_key())
    pt = aesgcm.decrypt(nonce, ct, associated_data.encode("utf-8"))
    return pt.decode("utf-8")


def mask_secret(value: str | None) -> str | None:
    if not value:
        return None
    if len(value) <= 4:
        return "****"
    return f"{'*' * (len(value) - 4)}{value[-4:]}"
