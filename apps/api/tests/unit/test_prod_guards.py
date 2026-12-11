import pytest

from app.core.config import Settings
from app.core.database import _build_ssl_context, _clean_ssl_query_param


def test_production_refuses_default_secrets_and_sqlite():
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        Settings(
            _env_file=None,
            APP_ENV="production",
            DATABASE_URL="mysql+asyncmy://u:p@h:4000/db",
            SYNC_DATABASE_URL="mysql+pymysql://u:p@h:4000/db",
        )

    with pytest.raises(ValueError, match="SQLite"):
        Settings(
            _env_file=None,
            APP_ENV="production",
            JWT_SECRET_KEY="a-very-strong-production-jwt-secret-key-32chars",
            TELEPHONY_ENCRYPTION_KEY="MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZTI=",
            DATABASE_URL="sqlite+aiosqlite:///./bad.db",
            SYNC_DATABASE_URL="sqlite:///./bad.db",
        )


def test_db_ssl_builds_context():
    s = Settings(_env_file=None, DB_SSL=True)
    ctx = _build_ssl_context(s)
    assert ctx is not None

    s_tidb = Settings(_env_file=None, DB_SSL=False)
    ctx_tidb = _build_ssl_context(s_tidb, "mysql+asyncmy://u:p@gateway01.ap-southeast-1.prod.aws.tidbcloud.com:4000/db")
    assert ctx_tidb is not None

    assert _clean_ssl_query_param("mysql+asyncmy://u:p@h:4000/db?ssl=true") == "mysql+asyncmy://u:p@h:4000/db"


def test_tone_settings_validation_and_defaults():
    s_default = Settings(_env_file=None)
    assert s_default.TONE_API_KEY == ""
    assert s_default.TONE_ENVIRONMENT == "test"
    assert s_default.TONE_BASE_URL == "https://api.usetone.ai"

    s_ok = Settings(
        _env_file=None,
        TONE_API_KEY="  tone_test_exampletoken123  ",
        TONE_ENVIRONMENT="TEST",
    )
    assert s_ok.TONE_API_KEY == "tone_test_exampletoken123"
    assert s_ok.TONE_ENVIRONMENT == "test"

    with pytest.raises(ValueError, match="TONE_ENVIRONMENT"):
        Settings(_env_file=None, TONE_ENVIRONMENT="staging")

    with pytest.raises(ValueError, match="TONE_API_KEY prefix"):
        Settings(
            _env_file=None,
            TONE_API_KEY="tone_live_exampletoken123",
            TONE_ENVIRONMENT="test",
        )


def test_tone_production_fail_closed_validation():
    prod_base = dict(
        _env_file=None,
        APP_ENV="production",
        JWT_SECRET_KEY="a-very-strong-production-jwt-secret-key-32chars",
        TELEPHONY_ENCRYPTION_KEY="MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZTI=",
        DATABASE_URL="mysql+asyncmy://u:p@h:4000/db",
        SYNC_DATABASE_URL="mysql+pymysql://u:p@h:4000/db",
        SARVAM_API_KEY="sarvam-prod-key",
        AI_PROVIDER="sarvam",
        AI_STT_PROVIDER="sarvam",
        AI_TTS_PROVIDER="sarvam",
    )

    s_disabled = Settings(**prod_base, TONE_VOICE_ENABLED=False)
    assert s_disabled.TONE_VOICE_ENABLED is False

    with pytest.raises(ValueError, match="TONE_API_KEY"):
        Settings(
            **prod_base,
            TONE_VOICE_ENABLED=True,
            TONE_ENVIRONMENT="live",
            TONE_WS_AUTH_SECRET="ws-secret-value",
        )

    with pytest.raises(ValueError, match="TONE_WS_AUTH_SECRET"):
        Settings(
            **prod_base,
            TONE_VOICE_ENABLED=True,
            TONE_ENVIRONMENT="live",
            TONE_API_KEY="tone_live_prodtoken123",
            TONE_WS_AUTH_SECRET="",
        )

    with pytest.raises(ValueError, match="distinct from JWT_SECRET_KEY"):
        Settings(
            **prod_base,
            TONE_VOICE_ENABLED=True,
            TONE_ENVIRONMENT="live",
            TONE_API_KEY="tone_live_prodtoken123",
            TONE_WS_AUTH_SECRET=prod_base["JWT_SECRET_KEY"],
        )

    with pytest.raises(ValueError, match="TONE_BASE_URL"):
        Settings(
            **prod_base,
            TONE_VOICE_ENABLED=True,
            TONE_ENVIRONMENT="live",
            TONE_API_KEY="tone_live_prodtoken123",
            TONE_WS_AUTH_SECRET="ws-secret-value",
            TONE_BASE_URL="http://api.usetone.ai",
        )

    s_ok = Settings(
        **prod_base,
        TONE_VOICE_ENABLED=True,
        TONE_ENVIRONMENT="live",
        TONE_API_KEY="tone_live_prodtoken123",
        TONE_WS_AUTH_SECRET="ws-secret-value",
        TONE_BASE_URL="https://api.usetone.ai",
        TONE_CALL_TOKEN_TTL_SECONDS=120,
        TONE_REQUEST_TIMEOUT=10.0,
    )
    assert s_ok.TONE_CALL_TOKEN_TTL_SECONDS == 120
    assert s_ok.TONE_REQUEST_TIMEOUT == 10.0
