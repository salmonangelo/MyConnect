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
