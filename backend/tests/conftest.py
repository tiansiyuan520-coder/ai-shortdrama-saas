from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.main import create_app


class FakeDatabase:
    def __init__(self, healthy: bool = True) -> None:
        self.healthy = healthy

    async def check(self) -> float:
        if not self.healthy:
            raise RuntimeError("database unavailable")
        return 1.25 * 1000

    async def dispose(self) -> None:
        return None


class FakeCache:
    def __init__(self, healthy: bool = True) -> None:
        self.healthy = healthy

    async def check(self) -> float:
        if not self.healthy:
            raise RuntimeError("cache unavailable")
        return 0.5 * 1000

    async def aclose(self) -> None:
        return None


@pytest.fixture
def settings() -> Settings:
    return Settings(environment="test", log_level="WARNING")


@pytest.fixture
async def client(settings: Settings) -> AsyncIterator[AsyncClient]:
    app = create_app(settings=settings, database=FakeDatabase(), cache=FakeCache())  # type: ignore[arg-type]
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as test_client:
            yield test_client
