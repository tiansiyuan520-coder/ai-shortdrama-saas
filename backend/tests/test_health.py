from httpx import AsyncClient

from app.core.config import Settings
from app.main import create_app
from tests.conftest import FakeCache, FakeDatabase


async def test_liveness(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health/live")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.headers["x-request-id"]


async def test_readiness_reports_dependencies(client: AsyncClient) -> None:
    response = await client.get(
        "/api/v1/health/ready",
        headers={"X-Request-ID": "test-request-1234"},
    )
    body = response.json()

    assert response.status_code == 200
    assert response.headers["x-request-id"] == "test-request-1234"
    assert body["status"] == "healthy"
    assert body["dependencies"]["database"]["status"] == "up"
    assert body["dependencies"]["cache"]["status"] == "up"
    assert "postgresql" not in response.text.lower()
    assert "redis" not in response.text.lower()


async def test_readiness_is_degraded_when_cache_is_down() -> None:
    app = create_app(
        settings=Settings(environment="test", log_level="CRITICAL"),
        database=FakeDatabase(),  # type: ignore[arg-type]
        cache=FakeCache(healthy=False),  # type: ignore[arg-type]
    )
    from httpx import ASGITransport, AsyncClient

    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json()["dependencies"]["cache"]["status"] == "down"
    assert response.json()["dependencies"]["database"]["status"] == "up"
