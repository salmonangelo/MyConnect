from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from starlette.websockets import WebSocketDisconnect

from app.core.config import Settings
from app.core.database import get_db
from app.core.redis import set_async_redis
from app.main import create_app


def _collect_app_routes(app) -> list[tuple[str, str]]:
    def _walk(obj, prefix: str = "") -> list[tuple[str, str]]:
        if hasattr(obj, "original_router"):
            router = obj.original_router
            next_prefix = prefix + getattr(router, "prefix", "")
            items: list[tuple[str, str]] = []
            for sub in router.routes:
                items.extend(_walk(sub, next_prefix))
            return items
        return [(type(obj).__name__, prefix + getattr(obj, "path", ""))]

    resolved: list[tuple[str, str]] = []
    for route in app.routes:
        resolved.extend(_walk(route))
    return resolved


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
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            resp = await ac.get("/api/v1/health")
    finally:
        set_async_redis(None)

    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "ok", "redis": "ok"}


@pytest.mark.asyncio
async def test_health_endpoint_development_redis_fallback_vs_degraded():
    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(return_value=1)

    failing_redis = AsyncMock()
    failing_redis.ping = AsyncMock(side_effect=ConnectionError("redis down"))
    set_async_redis(failing_redis)

    app = create_app()

    async def override_db():
        yield mock_db

    app.dependency_overrides[get_db] = override_db
    try:
        with patch(
            "app.api.v1.health.get_settings",
            return_value=Settings(_env_file=None, APP_ENV="development"),
        ):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                dev_resp = await ac.get("/api/v1/health")
        assert dev_resp.status_code == 200
        assert dev_resp.json() == {
            "status": "ok",
            "database": "ok",
            "redis": "fallback_memory",
        }

        with patch(
            "app.api.v1.health.get_settings",
            return_value=Settings(_env_file=None, APP_ENV="test"),
        ):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                test_resp = await ac.get("/api/v1/health")
        assert test_resp.status_code == 503
        assert test_resp.json() == {
            "status": "degraded",
            "database": "ok",
            "redis": "error",
        }
    finally:
        set_async_redis(None)


def test_app_startup_versioned_routes_and_tone_ws_registration():
    app = create_app()
    routes = _collect_app_routes(app)

    assert ("Route", "/api/v1/openapi.json") in routes
    assert ("Route", "/api/v1/docs") in routes
    assert ("APIRoute", "/api/v1/health") in routes
    assert ("APIWebSocketRoute", "/api/v1/ws/tone/media") in routes

    with TestClient(app) as client:
        # Unprefixed root paths are intentionally not registered (404)
        assert client.get("/health").status_code == 404
        assert client.get("/openapi.json").status_code == 404
        assert client.get("/docs").status_code == 404

        # Versioned /api/v1 OpenAPI & docs endpoints are registered and served
        spec_resp = client.get("/api/v1/openapi.json")
        assert spec_resp.status_code == 200
        spec_paths = spec_resp.json()["paths"]
        assert "/api/v1/health" in spec_paths
        assert "/api/v1/ai/voice/tone/calls" in spec_paths

        docs_resp = client.get("/api/v1/docs")
        assert docs_resp.status_code == 200

        # Tone WS route accepts WS upgrade and enforces auth (1008), proving route is live
        with patch(
            "app.services.tone_ws_service.get_settings",
            return_value=Settings(_env_file=None, TONE_WS_AUTH_SECRET="route-test-secret"),
        ):
            with pytest.raises(WebSocketDisconnect) as exc_ws:
                with client.websocket_connect("/api/v1/ws/tone/media"):
                    pass
            assert exc_ws.value.code == 1008
