import pytest
from cryptography.exceptions import InvalidTag

from app.core.crypto import decrypt_secret, encrypt_secret, mask_secret
from app.core.errors import ValidationDomainError
from app.core.phone import normalize_e164
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    needs_password_rehash,
    verify_password,
)


@pytest.mark.asyncio
async def test_argon2id_hashing_and_verification():
    hashed = await hash_password("StrongPass@2026")
    assert hashed.startswith("$argon2id$")
    assert await verify_password("StrongPass@2026", hashed) is True
    assert await verify_password("WrongPass", hashed) is False
    assert needs_password_rehash(hashed) is False


@pytest.mark.asyncio
async def test_legacy_argon2id_hash_verifies_and_flags_rehash():
    from argon2 import PasswordHasher

    legacy_hasher = PasswordHasher(
        time_cost=3, memory_cost=65536, parallelism=4, hash_len=32, salt_len=16
    )
    legacy_hash = legacy_hasher.hash("DemoPass@123!")
    assert await verify_password("DemoPass@123!", legacy_hash) is True
    assert needs_password_rehash(legacy_hash) is True


def test_aes_gcm_tenant_aad_binding():
    ct = encrypt_secret("exotel_secret_token", associated_data="myconnect:telephony:org:org-1")
    assert ct.startswith("v1:")
    assert decrypt_secret(ct, associated_data="myconnect:telephony:org:org-1") == "exotel_secret_token"
    with pytest.raises(InvalidTag):
        decrypt_secret(ct, associated_data="myconnect:telephony:org:org-2")
    assert mask_secret("exotel_secret_token") == "***************oken"


def test_e164_phone_normalization_and_formula_rejection():
    assert normalize_e164("9876543210") == "+919876543210"
    assert normalize_e164("+91 98765-43210") == "+919876543210"
    with pytest.raises(ValidationDomainError):
        normalize_e164("=9876543210")
    with pytest.raises(ValidationDomainError):
        normalize_e164("+SUM(1,2)")
    with pytest.raises(ValidationDomainError):
        normalize_e164("12345")


def test_access_token_roundtrip():
    token = create_access_token(
        user_id="u-1",
        organization_id="o-1",
        branch_id="b-1",
        role="employee",
        token_version=1,
        session_id="s-1",
    )
    claims = decode_access_token(token)
    assert claims["sub"] == "u-1"
    assert claims["org"] == "o-1"
    assert claims["branch"] == "b-1"
    assert claims["role"] == "employee"
