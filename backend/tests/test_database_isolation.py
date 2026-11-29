import os
from typing import Any, cast

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.application.agent_worker import AgentRunWorker
from app.core.config import Settings
from app.core.database_safety import is_test_database_url, validate_test_database_url


def test_test_database_guard_rejects_shared_business_database() -> None:
    business_url = "postgresql+asyncpg://user:pass@localhost:5432/ai_shortdrama"
    with pytest.raises(ValueError, match="不能与 DATABASE_URL"):
        validate_test_database_url(business_url, business_url)


def test_test_database_guard_requires_test_name_marker() -> None:
    with pytest.raises(ValueError, match="_test"):
        validate_test_database_url(
            "postgresql+asyncpg://user:pass@localhost:5432/ai_shortdrama_isolated",
            "postgresql+asyncpg://user:pass@localhost:5432/ai_shortdrama",
        )


def test_test_runtime_has_no_real_model_credentials() -> None:
    settings = Settings()
    assert settings.environment == "test"
    assert settings.agent_provider_configured is False
    assert os.environ.get("AGENT_API_KEY") == ""
    assert os.environ.get("DEEPSEEK_API_KEY") == ""


def test_test_environment_worker_rejects_business_database() -> None:
    settings = Settings(
        environment="test",
        database_url="postgresql+asyncpg://user:pass@localhost:5432/ai_shortdrama",
    )
    assert is_test_database_url(settings.normalized_database_url) is False
    with pytest.raises(RuntimeError, match="_test"):
        AgentRunWorker(
            settings=settings,
            database=cast(Any, None),
            runtime=cast(Any, None),
            tool_registry=cast(Any, None),
            skill_registry=cast(Any, None),
        )


def test_business_environment_worker_rejects_test_database() -> None:
    settings = Settings(
        environment="development",
        database_url="postgresql+asyncpg://user:pass@localhost:5432/ai_shortdrama_test",
    )
    assert is_test_database_url(settings.normalized_database_url) is True
    with pytest.raises(RuntimeError, match="不得连接测试数据库"):
        AgentRunWorker(
            settings=settings,
            database=cast(Any, None),
            runtime=cast(Any, None),
            tool_registry=cast(Any, None),
            skill_registry=cast(Any, None),
        )


@pytest.mark.integration
async def test_connected_database_is_isolated_test_database() -> None:
    settings = Settings()
    engine = create_async_engine(settings.normalized_database_url, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            current_database = await connection.scalar(text("SELECT current_database()"))
    finally:
        await engine.dispose()

    assert current_database != os.environ["PYTEST_BUSINESS_DATABASE_NAME"]
    assert "_test" in current_database
