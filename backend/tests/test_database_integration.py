import os

import pytest

from app.core.config import Settings
from app.infrastructure.database import Database

pytestmark = pytest.mark.integration


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL is not configured"
)
async def test_database_connectivity() -> None:
    settings = Settings(
        database_url=os.environ["TEST_DATABASE_URL"],
        database_pool_size=1,
        database_pool_timeout_seconds=3,
    )
    database = Database(settings)

    try:
        latency_ms = await database.check()
        assert latency_ms >= 0
    finally:
        await database.dispose()
