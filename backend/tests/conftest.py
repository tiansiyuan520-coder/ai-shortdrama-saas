import asyncio
import os
import subprocess
import sys
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import Settings
from app.core.database_safety import (
    IsolatedDatabaseTarget,
    validate_test_database_url,
)
from app.infrastructure.database_models import (
    AgentApproval,
    AgentRun,
    AgentSession,
    AgentStep,
    AgentToolInvocation,
    ProductionTask,
    ProductionTaskAttempt,
    Project,
)
from app.main import create_app

_ISOLATION_TARGET: IsolatedDatabaseTarget | None = None
_TEST_DATABASE_URL: str | None = None


async def _current_database_name(database_url: str) -> str:
    engine = create_async_engine(database_url, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            name = await connection.scalar(text("SELECT current_database()"))
        if not isinstance(name, str):
            raise RuntimeError("无法读取当前测试数据库名")
        return name
    finally:
        await engine.dispose()


async def _cleanup_test_database(database_url: str) -> None:
    now = datetime.now(UTC)
    engine = create_async_engine(database_url, poolclass=NullPool)
    try:
        async with engine.begin() as connection:
            await connection.execute(
                update(AgentApproval)
                .where(AgentApproval.status == "pending")
                .values(status="cancelled", decided_at=now, reason="pytest session cleanup")
            )
            await connection.execute(
                update(AgentToolInvocation)
                .where(AgentToolInvocation.status.in_(["pending_approval", "approved", "running"]))
                .values(
                    status="cancelled",
                    finished_at=now,
                    error_code="PYTEST_CLEANUP",
                )
            )
            await connection.execute(
                update(AgentStep)
                .where(AgentStep.status.in_(["pending", "running"]))
                .values(status="cancelled", finished_at=now, error_code="PYTEST_CLEANUP")
            )
            await connection.execute(
                update(AgentRun)
                .where(
                    AgentRun.status.in_(
                        ["queued", "planning", "running", "waiting_approval", "waiting_user"]
                    )
                )
                .values(
                    status="cancelled",
                    cancel_requested_at=now,
                    finished_at=now,
                    result_summary="pytest session cleanup",
                    lease_owner=None,
                    lease_expires_at=None,
                )
            )
            await connection.execute(
                update(AgentRun)
                .where(AgentRun.lease_owner.is_not(None))
                .values(lease_owner=None, lease_expires_at=None)
            )
            await connection.execute(
                update(AgentSession)
                .where(AgentSession.status.notin_(["closed", "archived"]))
                .values(status="closed")
            )
            await connection.execute(
                update(ProductionTaskAttempt)
                .where(ProductionTaskAttempt.status.in_(["CREATED", "RUNNING"]))
                .values(
                    status="CANCELLED",
                    cancel_requested_at=now,
                    finished_at=now,
                    lease_expires_at=None,
                    updated_at=now,
                )
            )
            await connection.execute(
                update(ProductionTask)
                .where(
                    ProductionTask.status.in_(
                        [
                            "CREATED",
                            "QUEUED",
                            "RUNNING",
                            "WAITING_INPUT",
                            "WAITING_APPROVAL",
                            "FAILED",
                            "BLOCKED",
                        ]
                    )
                )
                .values(
                    status="CANCELLED",
                    cancel_requested_at=now,
                    finished_at=now,
                    revision=ProductionTask.revision + 1,
                )
            )
            await connection.execute(
                update(ProductionTask)
                .where(ProductionTask.current_attempt_id.is_not(None))
                .values(current_attempt_id=None)
            )
            await connection.execute(
                update(Project)
                .where(Project.deleted_at.is_(None))
                .values(status="archived", deleted_at=now)
            )
            active_runs = await connection.scalar(
                select(func.count())
                .select_from(AgentRun)
                .where(
                    AgentRun.status.in_(
                        ["queued", "planning", "running", "waiting_approval", "waiting_user"]
                    )
                )
            )
            if active_runs:
                raise RuntimeError("测试数据库清理后仍存在可被 Worker 领取的 Run")
            queued_tasks = await connection.scalar(
                select(func.count())
                .select_from(ProductionTask)
                .where(ProductionTask.status == "QUEUED")
            )
            running_tasks = await connection.scalar(
                select(func.count())
                .select_from(ProductionTask)
                .where(ProductionTask.status == "RUNNING")
            )
            active_attempts = await connection.scalar(
                select(func.count())
                .select_from(ProductionTaskAttempt)
                .where(ProductionTaskAttempt.status.in_(["CREATED", "RUNNING"]))
            )
            if queued_tasks or running_tasks or active_attempts:
                raise RuntimeError("测试数据库清理后仍存在活动 Production Task 或 Attempt")
    finally:
        await engine.dispose()


def _run_test_migrations(database_url: str) -> None:
    backend_root = Path(__file__).resolve().parents[1]
    migration_env = os.environ.copy()
    migration_env.update(
        {
            "APP_ENV": "test",
            "DATABASE_URL": database_url,
            "AGENT_MODEL": "",
            "AGENT_BASE_URL": "",
            "AGENT_API_KEY": "",
            "OPENAI_API_KEY": "",
            "DEEPSEEK_API_KEY": "",
            "MEDIA_PROVIDER": "",
            "ARK_API_KEY": "",
            "ARK_IMAGE_MODEL": "",
            "ARK_API_BASE_URL": "",
            "DASHSCOPE_API_KEY": "",
            "DASHSCOPE_API_BASE_URL": "",
            "BFL_API_KEY": "",
            "TENCENTCLOUD_SECRET_ID": "",
            "TENCENTCLOUD_SECRET_KEY": "",
        }
    )
    completed = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=backend_root,
        env=migration_env,
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        raise pytest.UsageError("独立测试数据库 Alembic upgrade 失败")


def pytest_sessionstart(session: pytest.Session) -> None:
    del session
    global _ISOLATION_TARGET, _TEST_DATABASE_URL
    settings = Settings()
    test_database_url = os.getenv("TEST_DATABASE_URL") or settings.test_database_url
    business_database_url = os.getenv("DATABASE_URL") or settings.database_url
    try:
        _ISOLATION_TARGET = validate_test_database_url(test_database_url, business_database_url)
    except ValueError as exc:
        raise pytest.UsageError(str(exc)) from exc
    if not (os.getenv("TEST_REDIS_URL") or settings.test_redis_url):
        raise pytest.UsageError("TEST_REDIS_URL 必须显式配置")

    _run_test_migrations(test_database_url)
    current_database = asyncio.run(_current_database_name(test_database_url))
    if current_database != _ISOLATION_TARGET.test_database_name:
        raise pytest.UsageError("连接后的 current_database() 与 TEST_DATABASE_URL 不一致")
    asyncio.run(_cleanup_test_database(test_database_url))
    _TEST_DATABASE_URL = test_database_url
    test_redis_url = os.getenv("TEST_REDIS_URL") or settings.test_redis_url

    # Force every test-time Settings instance onto the isolated database and remove
    # provider credentials before collection starts. This prevents accidental real Runs.
    os.environ.update(
        {
            "APP_ENV": "test",
            "DATABASE_URL": test_database_url,
            "TEST_DATABASE_URL": test_database_url,
            "REDIS_URL": test_redis_url,
            "TEST_REDIS_URL": test_redis_url,
            "AGENT_PROVIDER": "openai",
            "AGENT_MODEL": "",
            "AGENT_BASE_URL": "",
            "AGENT_API_KEY": "",
            "AGENT_THINKING_ENABLED": "false",
            "OPENAI_API_KEY": "",
            "DEEPSEEK_API_KEY": "",
            "MEDIA_PROVIDER": "",
            "ARK_API_KEY": "",
            "ARK_IMAGE_MODEL": "",
            "ARK_API_BASE_URL": "",
            "ARK_IMAGE_WATERMARK": "false",
            "DASHSCOPE_API_KEY": "",
            "DASHSCOPE_API_BASE_URL": "",
            "BFL_API_KEY": "",
            "TENCENTCLOUD_SECRET_ID": "",
            "TENCENTCLOUD_SECRET_KEY": "",
            "PYTEST_BUSINESS_DATABASE_NAME": _ISOLATION_TARGET.business_database_name,
            "PYTEST_TEST_DATABASE_NAME": _ISOLATION_TARGET.test_database_name,
        }
    )
    print(
        f"\npytest isolation: test_db={_ISOLATION_TARGET.test_database_name}, "
        f"business_db={_ISOLATION_TARGET.business_database_name}, model_credentials=disabled"
    )


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    del exitstatus
    if _TEST_DATABASE_URL is None:
        return
    try:
        asyncio.run(_cleanup_test_database(_TEST_DATABASE_URL))
    except Exception:
        session.exitstatus = 1
        raise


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
