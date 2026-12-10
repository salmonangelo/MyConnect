import pytest

from app.core.config import Settings
from app.core.database import _build_ssl_context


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
    s = Settings(DB_SSL=True)
    ctx = _build_ssl_context(s)
    assert ctx is not None
