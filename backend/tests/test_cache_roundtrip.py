import os

import pytest

from app.core.config import Settings
from app.infrastructure.cache import CacheClient

pytestmark = pytest.mark.integration


@pytest.mark.skipif(not os.getenv("TEST_REDIS_URL"), reason="TEST_REDIS_URL is not configured")
async def test_cache_read_write_roundtrip() -> None:
    settings = Settings(
        redis_url=os.environ["TEST_REDIS_URL"],
        redis_connect_timeout_seconds=3,
    )
    cache = CacheClient(settings)
    key = "engineering-foundation:roundtrip"

    try:
        await cache.set_text(key, "ready", ttl_seconds=10)
        assert await cache.get_text(key) == "ready"
        await cache.delete(key)
        assert await cache.get_text(key) is None
    finally:
        await cache.aclose()
