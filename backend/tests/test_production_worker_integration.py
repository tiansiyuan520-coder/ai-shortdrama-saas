import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.application import production_tasks
from app.application.production_executors import ExecutorError
from app.application.production_worker import ProductionWorker
from app.core.config import Settings
from app.domain.version_contract import content_digest
from app.infrastructure.database import Database
from app.infrastructure.database_models import (
    DEFAULT_ORGANIZATION_ID,
    ProductionTask,
    ProductionTaskAttempt,
    ProductionTaskCheckpoint,
    ProductionTaskEvent,
    Workflow,
    WorkflowNode,
)
from app.infrastructure.production_governance_models import ArtifactStaleEvent
from app.main import create_app

pytestmark = pytest.mark.integration


class NoopCache:
    async def check(self) -> float:
        return 1.0

    async def aclose(self) -> None:
        return None


@asynccontextmanager
async def production_client(settings: Settings) -> AsyncIterator[AsyncClient]:
    database = Database(settings)
    app = create_app(settings=settings, database=database, cache=NoopCache())  # type: ignore[arg-type]
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://production-worker",
            timeout=30,
        ) as client:
            yield client


def settings_for(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_url=os.environ["TEST_DATABASE_URL"],
        database_pool_size=6,
        media_root=str(tmp_path / "media"),
        production_worker_poll_seconds=0.1,
        production_worker_lease_seconds=30,
        production_worker_heartbeat_seconds=1,
        production_worker_backoff_seconds=0,
    )


async def create_project(client: AsyncClient, name: str) -> dict[str, object]:
    response = await client.post(
        "/api/v1/projects",
        json={
            "name": name,
            "content_mode": "drama",
            "planned_episode_count": 1,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def create_episode(client: AsyncClient, project_id: str) -> dict[str, object]:
    script = await client.post(
        f"/api/v1/projects/{project_id}/scripts",
        json={"title": "第七批任务剧本", "description": "", "content": "正文", "status": "draft"},
    )
    assert script.status_code == 201, script.text
    episode = await client.post(
        f"/api/v1/projects/{project_id}/episodes",
        json={
            "script_id": script.json()["id"],
            "title": "第七批任务分集",
            "summary": "",
            "content": "正文",
            "duration_seconds": 90,
            "status": "draft",
        },
    )
    assert episode.status_code == 201, episode.text
    return episode.json()


async def create_prompt_version(
    client: AsyncClient,
    project_id: str,
    episode_id: str,
) -> tuple[dict[str, object], dict[str, object]]:
    prompt = await client.post(
        f"/api/v1/projects/{project_id}/prompts",
        json={
            "name": "第七批真实 Prompt",
            "purpose": "SHOT_IMAGE",
            "target_type": "EPISODE",
            "target_id": episode_id,
        },
    )
    assert prompt.status_code == 201, prompt.text
    version = await client.post(
        f"/api/v1/prompts/{prompt.json()['id']}/versions",
        params={"project_id": project_id},
        json={
            "instruction": "雨夜档案室，冷色轮廓光",
            "negative_prompt": "不得出现未授权标识",
            "schema_version": 1,
            "make_current": True,
            "base_revision": 1,
            "expected_current_version_id": None,
            "references": [],
            "constraints": [],
        },
    )
    assert version.status_code == 201, version.text
    return prompt.json(), version.json()


async def create_task(
    client: AsyncClient,
    project_id: str,
    *,
    key: str,
    title: str,
    task_type: str,
    target_type: str,
    target_id: str,
    target_version_id: str | None = None,
    priority: int = 50,
    deadline_at: datetime | None = None,
) -> dict[str, object]:
    payload: dict[str, object] = {
        "task_type": task_type,
        "title": title,
        "target_type": target_type,
        "target_id": target_id,
        "priority": priority,
        "budget_limit_tokens": 0,
        "max_attempts": 3,
        "timeout_seconds": 30,
    }
    if target_version_id is not None:
        payload["target_version_id"] = target_version_id
    if deadline_at is not None:
        payload["deadline_at"] = deadline_at.isoformat()
    response = await client.post(
        f"/api/v1/projects/{project_id}/production-tasks",
        json=payload,
        headers={"Idempotency-Key": key},
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_four_real_executors_write_attempt_events_and_checkpoints(
    tmp_path: Path,
) -> None:
    settings = settings_for(tmp_path)
    async with production_client(settings) as client:
        project = await create_project(client, "第七批真实执行器")
        project_id = str(project["id"])
        episode = await create_episode(client, project_id)
        prompt, prompt_version = await create_prompt_version(client, project_id, str(episode["id"]))

        review = await client.post(
            f"/api/v1/projects/{project_id}/reviews",
            json={
                "target_type": "PROMPT_VERSION",
                "target_id": prompt["id"],
                "target_version_id": prompt_version["id"],
                "review_type": "PROMPT",
                "decision": "APPROVED",
                "reviewer_ref": "reviewer-batch7",
                "reviewer_role": "DIRECTOR",
            },
        )
        assert review.status_code == 201, review.text
        lock = await client.post(
            f"/api/v1/reviews/{review.json()['id']}/lock",
            params={"project_id": project_id},
            json={"locked_by": "director-batch7", "reason": "第七批 Executor 验证"},
        )
        assert lock.status_code == 201, lock.text

        artifact = await client.post(
            f"/api/v1/projects/{project_id}/artifacts",
            json={
                "name": "第七批受控产物",
                "artifact_type": "MANIFEST",
                "target_type": "EPISODE",
                "target_id": episode["id"],
            },
        )
        assert artifact.status_code == 201, artifact.text
        artifact_row = artifact.json()
        artifact_version = await client.post(
            f"/api/v1/artifacts/{artifact_row['id']}/versions",
            params={"project_id": project_id},
            json={
                "payload_type": "MANIFEST",
                "payload": {"label": "第七批"},
                "payload_schema_version": 1,
                "summary": "真实输入产物",
                "inputs": [
                    {
                        "source_type": "PROMPT_VERSION",
                        "source_id": prompt["id"],
                        "source_version_id": prompt_version["id"],
                        "role": "PROMPT",
                        "ordinal": 0,
                    }
                ],
                "media": [],
                "make_current": True,
                "base_revision": 1,
                "expected_current_version_id": None,
            },
        )
        assert artifact_version.status_code == 201, artifact_version.text
        edge = await client.post(
            f"/api/v1/projects/{project_id}/artifact-dependency-edges",
            json={
                "upstream_business_type": "PROMPT_VERSION",
                "upstream_business_id": prompt["id"],
                "upstream_business_version_id": prompt_version["id"],
                "downstream_artifact_version_id": artifact_version.json()["id"],
                "relation_type": "INPUT",
                "ordinal": 0,
            },
        )
        assert edge.status_code == 201, edge.text

        tasks = [
            await create_task(
                client,
                project_id,
                key="executor-governance",
                title="校验审核锁",
                task_type="GOVERNANCE_VALIDATE",
                target_type="VERSION_LOCK",
                target_id=lock.json()["id"],
                priority=90,
            ),
            await create_task(
                client,
                project_id,
                key="executor-prompt",
                title="校验 Prompt",
                task_type="PROMPT_VALIDATE",
                target_type="PROMPT_VERSION",
                target_id=prompt["id"],
                target_version_id=prompt_version["id"],
                priority=80,
            ),
            await create_task(
                client,
                project_id,
                key="executor-stale",
                title="传播 Prompt stale",
                task_type="STALE_PROPAGATE",
                target_type="PROMPT_VERSION",
                target_id=prompt["id"],
                target_version_id=prompt_version["id"],
                priority=70,
            ),
            await create_task(
                client,
                project_id,
                key="executor-recurrency",
                title="重算 Artifact",
                task_type="ARTIFACT_RECURRENCY_CHECK",
                target_type="ARTIFACT",
                target_id=artifact_row["id"],
                priority=60,
            ),
        ]

        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
        worker = ProductionWorker(settings=settings, database=database)
        for _ in range(4):
            assert await worker.run_once(project_id=UUID(project_id))

        async with database.session_factory() as session:
            rows = list(
                (
                    await session.scalars(
                        select(ProductionTask)
                        .where(ProductionTask.id.in_([UUID(str(task["id"])) for task in tasks]))
                        .order_by(ProductionTask.created_at)
                    )
                ).all()
            )
            assert all(row.status == "SUCCEEDED" for row in rows)
            assert all(row.output_digest for row in rows)
            attempts = list(
                (
                    await session.scalars(
                        select(ProductionTaskAttempt).where(
                            ProductionTaskAttempt.task_id.in_([row.id for row in rows])
                        )
                    )
                ).all()
            )
            assert all(row.status == "SUCCEEDED" for row in attempts)
            checkpoints = list(
                (
                    await session.scalars(
                        select(ProductionTaskCheckpoint).where(
                            ProductionTaskCheckpoint.task_id.in_([row.id for row in rows])
                        )
                    )
                ).all()
            )
            assert {row.phase for row in checkpoints} == {
                "executor_started",
                "executor_completed",
            }
            events = list(
                (
                    await session.scalars(
                        select(ProductionTaskEvent).where(
                            ProductionTaskEvent.task_id.in_([row.id for row in rows])
                        )
                    )
                ).all()
            )
            assert sum(row.event_type == "task.executor_completed" for row in events) == 4
            stale_events = list(
                (
                    await session.scalars(
                        select(ArtifactStaleEvent).where(
                            ArtifactStaleEvent.project_id == UUID(project_id)
                        )
                    )
                ).all()
            )
            assert sum(row.trigger_type == "BUSINESS_VERSION" for row in stale_events) == 1
            assert sum(row.trigger_type == "RECALCULATION" for row in stale_events) == 1

        artifact_after = await client.get(
            f"/api/v1/artifacts/{artifact_row['id']}",
            params={"project_id": project_id},
        )
        assert artifact_after.status_code == 200
        assert artifact_after.json()["currency_status"] == "CURRENT"
        assert await worker.run_once(project_id=UUID(project_id)) is False
        await client.delete(f"/api/v1/projects/{project_id}")


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_dependencies_blockers_cancel_timeout_and_worker_stop(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with production_client(settings) as client:
        project = await create_project(client, "第七批依赖与生命周期")
        project_id = str(project["id"])
        episode = await create_episode(client, project_id)
        prompt, prompt_version = await create_prompt_version(client, project_id, str(episode["id"]))
        upstream = await create_task(
            client,
            project_id,
            key="dep-upstream",
            title="上游 Prompt 校验",
            task_type="PROMPT_VALIDATE",
            target_type="PROMPT_VERSION",
            target_id=str(prompt["id"]),
            target_version_id=str(prompt_version["id"]),
            priority=20,
        )
        downstream = await create_task(
            client,
            project_id,
            key="dep-downstream",
            title="下游 Prompt 校验",
            task_type="PROMPT_VALIDATE",
            target_type="PROMPT_VERSION",
            target_id=str(prompt["id"]),
            target_version_id=str(prompt_version["id"]),
            priority=95,
        )
        dependency = await client.post(
            f"/api/v1/production-tasks/{downstream['id']}/dependencies",
            params={"project_id": project_id},
            json={
                "depends_on_task_id": upstream["id"],
                "dependency_type": "FINISH_TO_START",
                "required": True,
            },
        )
        assert dependency.status_code == 201, dependency.text

        blocked = await client.get(
            f"/api/v1/production-tasks/{downstream['id']}",
            params={"project_id": project_id},
        )
        assert blocked.json()["status"] == "BLOCKED"
        blockers = await client.get(
            f"/api/v1/production-tasks/{downstream['id']}/blockers",
            params={"project_id": project_id},
        )
        assert blockers.status_code == 200
        assert blockers.json()[0]["status"] == "ACTIVE"
        assert blockers.json()[0]["reason"]

        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
        worker = ProductionWorker(settings=settings, database=database)
        assert await worker.run_once(project_id=UUID(project_id))
        downstream_after = await client.get(
            f"/api/v1/production-tasks/{downstream['id']}",
            params={"project_id": project_id},
        )
        assert downstream_after.json()["status"] == "QUEUED"
        blockers_after = await client.get(
            f"/api/v1/production-tasks/{downstream['id']}/blockers",
            params={"project_id": project_id},
        )
        assert blockers_after.json()[0]["status"] == "RELEASED"
        assert await worker.run_once(project_id=UUID(project_id))
        downstream_final = await client.get(
            f"/api/v1/production-tasks/{downstream['id']}",
            params={"project_id": project_id},
        )
        assert downstream_final.json()["status"] == "SUCCEEDED"

        cancelled_upstream = await create_task(
            client,
            project_id,
            key="cancel-upstream",
            title="将被取消的上游",
            task_type="PROMPT_VALIDATE",
            target_type="PROMPT_VERSION",
            target_id=str(prompt["id"]),
            target_version_id=str(prompt_version["id"]),
        )
        dependent_on_cancel = await create_task(
            client,
            project_id,
            key="cancel-downstream",
            title="取消传播下游",
            task_type="PROMPT_VALIDATE",
            target_type="PROMPT_VERSION",
            target_id=str(prompt["id"]),
            target_version_id=str(prompt_version["id"]),
        )
        await client.post(
            f"/api/v1/production-tasks/{dependent_on_cancel['id']}/dependencies",
            params={"project_id": project_id},
            json={
                "depends_on_task_id": cancelled_upstream["id"],
                "dependency_type": "FINISH_TO_START",
                "required": True,
            },
        )
        cancelled = await client.post(
            f"/api/v1/production-tasks/{cancelled_upstream['id']}/cancel",
            params={"project_id": project_id},
        )
        assert cancelled.status_code == 200, cancelled.text
        dependent = await client.get(
            f"/api/v1/production-tasks/{dependent_on_cancel['id']}",
            params={"project_id": project_id},
        )
        assert dependent.json()["status"] == "BLOCKED"
        dependent_blockers = await client.get(
            f"/api/v1/production-tasks/{dependent_on_cancel['id']}/blockers",
            params={"project_id": project_id},
        )
        assert "CANCELLED" in dependent_blockers.json()[0]["reason"]

        timed_task = await create_task(
            client,
            project_id,
            key="deadline-task",
            title="已超过 deadline",
            task_type="PROMPT_VALIDATE",
            target_type="PROMPT_VERSION",
            target_id=str(prompt["id"]),
            target_version_id=str(prompt_version["id"]),
            deadline_at=datetime.now(UTC) - timedelta(seconds=1),
        )
        await worker.run_once(project_id=UUID(project_id))
        timed_after = await client.get(
            f"/api/v1/production-tasks/{timed_task['id']}",
            params={"project_id": project_id},
        )
        assert timed_after.json()["status"] == "FAILED"
        assert timed_after.json()["error_code"] == "TASK_TIMEOUT"

        stop_task = await create_task(
            client,
            project_id,
            key="worker-stop",
            title="Worker 停止释放",
            task_type="PROMPT_VALIDATE",
            target_type="PROMPT_VERSION",
            target_id=str(prompt["id"]),
            target_version_id=str(prompt_version["id"]),
        )
        claimed = await worker._claim(UUID(project_id))  # noqa: SLF001
        assert claimed is not None
        assert claimed.id == UUID(str(stop_task["id"]))
        attempt_id = claimed.current_attempt_id
        assert attempt_id is not None

        async def slow_execution(*_args: object, **_kwargs: object):
            await asyncio.sleep(0.25)
            return await original_execute(*_args, **_kwargs)

        original_execute = worker._execute_or_resume
        worker._execute_or_resume = slow_execution  # type: ignore[method-assign]
        processing = asyncio.create_task(worker.process_claimed(claimed.id))
        await asyncio.sleep(0.1)
        worker.request_stop()
        await processing

        async with database.session_factory() as session:
            task = await session.get(ProductionTask, claimed.id)
            attempt = await session.get(ProductionTaskAttempt, attempt_id)
            assert task is not None and task.status == "QUEUED"
            assert attempt is not None and attempt.status == "FAILED"
            assert attempt.error_code == "WORKER_STOPPED"
            active = await session.scalar(
                select(func.count())
                .select_from(ProductionTaskAttempt)
                .where(
                    ProductionTaskAttempt.task_id == claimed.id,
                    ProductionTaskAttempt.status.in_(["CREATED", "RUNNING"]),
                )
            )
            assert active == 0
            task.max_attempts = 1
            task.revision += 1
            await session.commit()

        assert await worker._claim(UUID(project_id)) is None  # noqa: SLF001
        exhausted = await client.get(
            f"/api/v1/production-tasks/{claimed.id}",
            params={"project_id": project_id},
        )
        assert exhausted.json()["status"] == "FAILED"
        assert exhausted.json()["error_code"] == "TASK_MAX_ATTEMPTS_EXCEEDED"

        await client.delete(f"/api/v1/projects/{project_id}")


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_checkpoint_resume_skips_completed_executor(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with production_client(settings) as client:
        project = await create_project(client, "第七批 checkpoint 恢复")
        project_id = str(project["id"])
        episode = await create_episode(client, project_id)
        prompt, prompt_version = await create_prompt_version(client, project_id, str(episode["id"]))
        task = await create_task(
            client,
            project_id,
            key="resume-task",
            title="恢复已完成步骤",
            task_type="PROMPT_VALIDATE",
            target_type="PROMPT_VERSION",
            target_id=str(prompt["id"]),
            target_version_id=str(prompt_version["id"]),
        )
        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
        summary = {
            "executor": "PROMPT_VALIDATE",
            "executor_version": 1,
            "prompt_id": prompt["id"],
            "prompt_version_id": prompt_version["id"],
        }
        async with database.session_factory() as session:
            task_row = await session.get(ProductionTask, UUID(str(task["id"])))
            assert task_row is not None and task_row.input_digest is not None
            prior_attempt = ProductionTaskAttempt(
                organization_id=DEFAULT_ORGANIZATION_ID,
                project_id=UUID(project_id),
                task_id=task_row.id,
                attempt_no=1,
                status="FAILED",
                executor_key="PROMPT_VALIDATE",
                executor_version=1,
                error_code="SYNTHETIC_RESTART",
                error_summary="模拟 Worker 在完成 checkpoint 后重启",
                finished_at=datetime.now(UTC),
            )
            session.add(prior_attempt)
            await session.flush()
            state = {
                "input_digest": task_row.input_digest,
                "summary": summary,
                "output_digest": content_digest(summary),
            }
            session.add(
                ProductionTaskCheckpoint(
                    organization_id=DEFAULT_ORGANIZATION_ID,
                    project_id=UUID(project_id),
                    task_id=task_row.id,
                    attempt_id=prior_attempt.id,
                    seq=1,
                    phase="executor_completed",
                    state=state,
                    checkpoint_schema_version=1,
                    state_digest=content_digest(state),
                )
            )
            await session.commit()

        worker = ProductionWorker(settings=settings, database=database)
        assert await worker.run_once(project_id=UUID(project_id))
        async with database.session_factory() as session:
            task_row = await session.get(ProductionTask, UUID(str(task["id"])))
            assert task_row is not None and task_row.status == "SUCCEEDED"
            attempts = list(
                (
                    await session.scalars(
                        select(ProductionTaskAttempt)
                        .where(ProductionTaskAttempt.task_id == task_row.id)
                        .order_by(ProductionTaskAttempt.attempt_no)
                    )
                ).all()
            )
            assert [row.attempt_no for row in attempts] == [1, 2]
            assert attempts[1].status == "SUCCEEDED"
            events = list(
                (
                    await session.scalars(
                        select(ProductionTaskEvent)
                        .where(ProductionTaskEvent.task_id == task_row.id)
                        .order_by(ProductionTaskEvent.seq)
                    )
                ).all()
            )
            event_types = [row.event_type for row in events]
            assert "task.checkpoint_resumed" in event_types
            assert "task.executor_completed" not in event_types

        await client.delete(f"/api/v1/projects/{project_id}")


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_sse_canvas_projection_and_unknown_executor(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with production_client(settings) as client:
        project = await create_project(client, "第七批 SSE 与投影")
        project_id = str(project["id"])
        episode = await create_episode(client, project_id)
        prompt, prompt_version = await create_prompt_version(client, project_id, str(episode["id"]))
        task = await create_task(
            client,
            project_id,
            key="sse-task",
            title="SSE 成功任务",
            task_type="PROMPT_VALIDATE",
            target_type="PROMPT_VERSION",
            target_id=str(prompt["id"]),
            target_version_id=str(prompt_version["id"]),
        )
        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
        worker = ProductionWorker(settings=settings, database=database)
        assert await worker.run_once(project_id=UUID(project_id))

        events = await client.get(
            f"/api/v1/production-tasks/{task['id']}/events",
            params={"project_id": project_id},
        )
        assert [row["seq"] for row in events.json()] == list(range(1, len(events.json()) + 1))
        resumed_events = await client.get(
            f"/api/v1/production-tasks/{task['id']}/events",
            params={"project_id": project_id, "after_seq": 2},
        )
        assert resumed_events.status_code == 200
        assert resumed_events.json()[0]["seq"] == 3

        stream = await client.get(
            f"/api/v1/production-tasks/{task['id']}/events/stream",
            params={"project_id": project_id},
            headers={"Last-Event-ID": "2"},
        )
        assert stream.status_code == 200
        assert "id: 3" in stream.text
        assert "event: task.succeeded" in stream.text

        async with database.session_factory() as session:
            workflow = Workflow(
                organization_id=DEFAULT_ORGANIZATION_ID,
                project_id=UUID(project_id),
                name="第七批任务画布",
                description="任务只读投影",
                schema_version=1,
                viewport={},
                revision=1,
            )
            session.add(workflow)
            await session.flush()
            node = WorkflowNode(
                organization_id=DEFAULT_ORGANIZATION_ID,
                project_id=UUID(project_id),
                workflow_id=workflow.id,
                node_type_id="business.task",
                node_type_version=1,
                name="任务状态",
                position_x=0,
                position_y=0,
                width=260,
                height=120,
                z_index=0,
                ref_type="task",
                ref_id=UUID(str(task["id"])) if isinstance(task["id"], str) else uuid4(),
                node_revision=1,
            )
            session.add(node)
            await session.commit()
            workflow_id = workflow.id

        projection = await client.get(
            f"/api/v1/workflows/{workflow_id}/production-task-projection",
            params={"project_id": project_id},
        )
        assert projection.status_code == 200, projection.text
        item = projection.json()["items"][0]
        assert item["task_id"] == task["id"]
        assert item["status"] == "SUCCEEDED"
        assert item["latest_event_type"] == "task.succeeded"
        assert item["route"].endswith(f"?taskId={task['id']}")
        assert "description" not in item

        async with database.session_factory() as session:
            generic = await production_tasks.get_task_or_404(session, UUID(str(task["id"])))
            generic.task_type = "GENERIC"
            await session.flush()
            with pytest.raises(ExecutorError) as unknown:
                from app.application.production_executors import execute_task

                await execute_task(session, generic)
            assert unknown.value.code == "UNKNOWN_EXECUTOR"
            await session.rollback()

        await client.delete(f"/api/v1/projects/{project_id}")
