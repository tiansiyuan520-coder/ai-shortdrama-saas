import os
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.application.common import utcnow
from app.core.config import Settings
from app.infrastructure.database import Database
from app.infrastructure.database_models import (
    DEFAULT_ORGANIZATION_ID,
    AgentDefinition,
    AgentDefinitionVersion,
    AgentRun,
    AgentRunTaskLink,
    AgentSession,
    ProductionTask,
    ProductionTaskAttempt,
    ProductionTaskDependency,
    ProductionTaskEvent,
    Project,
    ProjectProductionProfile,
)

pytestmark = pytest.mark.integration

skip_without_test_db = pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)


def settings_for(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_url=os.environ["TEST_DATABASE_URL"],
        database_pool_size=4,
        media_root=str(tmp_path / "media"),
    )


def task_row(project: Project, key: str) -> ProductionTask:
    return ProductionTask(
        organization_id=project.organization_id,
        project_id=project.id,
        task_type="GENERIC",
        title=key,
        target_type="PROJECT",
        target_id=project.id,
        status="QUEUED",
        idempotency_key=key,
        request_digest="0" * 64,
        data_origin="USER",
        available_at=utcnow(),
    )


async def expect_integrity_error(
    session_factory: async_sessionmaker[AsyncSession],
    row: object,
) -> None:
    async with session_factory() as session:
        session.add(row)
        with pytest.raises(IntegrityError):
            await session.commit()


@skip_without_test_db
async def test_composite_scope_constraints_reject_direct_database_mismatches(
    tmp_path: Path,
) -> None:
    database = Database(settings_for(tmp_path))
    try:
        async with database.session_factory() as session:
            project_one = Project(
                organization_id=DEFAULT_ORGANIZATION_ID,
                name="完整性项目一",
            )
            project_two = Project(
                organization_id=DEFAULT_ORGANIZATION_ID,
                name="完整性项目二",
            )
            session.add_all([project_one, project_two])
            await session.flush()

            task_one = task_row(project_one, "integrity-task-one")
            task_two = task_row(project_two, "integrity-task-two")
            session.add_all([task_one, task_two])
            await session.flush()

            definition = AgentDefinition(
                organization_id=project_two.organization_id,
                project_id=project_two.id,
                slug="integrity-agent",
                name="完整性 Agent",
            )
            session.add(definition)
            await session.flush()
            definition_version = AgentDefinitionVersion(
                organization_id=project_two.organization_id,
                project_id=project_two.id,
                definition_id=definition.id,
                version=1,
                system_prompt="",
            )
            session.add(definition_version)
            await session.flush()
            agent_session = AgentSession(
                organization_id=project_two.organization_id,
                project_id=project_two.id,
                definition_version_id=definition_version.id,
                profile_slug="director",
                title="完整性 Agent Session",
            )
            session.add(agent_session)
            await session.flush()
            agent_run = AgentRun(
                organization_id=project_two.organization_id,
                project_id=project_two.id,
                session_id=agent_session.id,
                definition_version_id=definition_version.id,
                profile_slug="director",
                goal="完整性测试",
                status="queued",
            )
            session.add(agent_run)
            await session.commit()

            project_one_id = project_one.id
            task_one_id = task_one.id
            task_two_id = task_two.id
            agent_run_id = agent_run.id

        wrong_organization_task = task_row(project_one, "integrity-task-wrong-organization")
        wrong_organization_task.organization_id = uuid4()
        await expect_integrity_error(
            database.session_factory,
            wrong_organization_task,
        )
        await expect_integrity_error(
            database.session_factory,
            ProjectProductionProfile(
                organization_id=uuid4(),
                project_id=project_one_id,
            ),
        )
        await expect_integrity_error(
            database.session_factory,
            ProductionTaskAttempt(
                organization_id=DEFAULT_ORGANIZATION_ID,
                project_id=project_one_id,
                task_id=task_two_id,
                attempt_no=1,
                status="CREATED",
                executor_key="integrity-worker",
            ),
        )
        await expect_integrity_error(
            database.session_factory,
            ProductionTaskEvent(
                organization_id=DEFAULT_ORGANIZATION_ID,
                project_id=project_one_id,
                task_id=task_two_id,
                seq=1,
                event_type="integrity.invalid",
                payload={},
            ),
        )
        await expect_integrity_error(
            database.session_factory,
            ProductionTaskDependency(
                organization_id=DEFAULT_ORGANIZATION_ID,
                project_id=project_one_id,
                task_id=task_one_id,
                depends_on_task_id=task_two_id,
                dependency_type="FINISH_TO_START",
            ),
        )
        await expect_integrity_error(
            database.session_factory,
            AgentRunTaskLink(
                organization_id=DEFAULT_ORGANIZATION_ID,
                project_id=project_one_id,
                agent_run_id=agent_run_id,
                production_task_id=task_one_id,
                relation_type="CREATED",
            ),
        )
    finally:
        await database.dispose()
