from unittest.mock import AsyncMock
from httpx import ASGITransport, AsyncClient
import pytest

from app.core.database import get_db
from app.core.redis import set_async_redis
from app.main import create_app


@pytest.mark.asyncio
async def test_health_endpoint_ok():
    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(return_value=1)

    mock_redis = AsyncMock()
    mock_redis.ping = AsyncMock(return_value=True)
    set_async_redis(mock_redis)

    app = create_app()

    async def override_db():
        yield mock_db

    app.dependency_overrides[get_db] = override_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/api/v1/health")

    set_async_redis(None)
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "ok", "redis": "ok"}
