import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.application import production_tasks
from app.core.config import Settings
from app.core.errors import ApiError
from app.domain.production import (
    AgentTaskRelation,
    DataOrigin,
    ProductionTaskStatus,
    TaskDependencyType,
)
from app.infrastructure.database import Database
from app.infrastructure.database_models import (
    ProductionTask,
    ProductionTaskAttempt,
    Project,
)
from app.main import create_app
from app.schemas.production import ProductionTaskCreate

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
            base_url="http://production",
            timeout=30,
        ) as client:
            yield client


def settings_for(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_url=os.environ["TEST_DATABASE_URL"],
        database_pool_size=4,
        media_root=str(tmp_path / "media"),
    )


async def create_project(
    client: AsyncClient, name: str, *, content_mode: str = "drama"
) -> dict[str, object]:
    response = await client.post(
        "/api/v1/projects",
        json={
            "name": name,
            "content_mode": content_mode,
            "planned_episode_count": 1,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def task_payload(project_id: str, title: str, **overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "task_type": "GENERIC",
        "title": title,
        "target_type": "PROJECT",
        "target_id": project_id,
        "priority": 50,
        "budget_limit_tokens": 1000,
    }
    payload.update(overrides)
    return payload


skip_without_test_db = pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)


@skip_without_test_db
async def test_profile_content_mode_revision_and_scope(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with production_client(settings) as client:
        project = await create_project(client, "内容模式兼容", content_mode="narration")
        project_id = str(project["id"])
        assert project["project_type"] == "narration"
        assert project["content_mode"] == "narration"

        profile_response = await client.get(f"/api/v1/projects/{project_id}/production-profile")
        assert profile_response.status_code == 200
        profile = profile_response.json()
        assert profile["production_type"] == "UNSPECIFIED"
        assert profile["generation_route"] == "UNSPECIFIED"
        assert profile["capability_status"] == "UNAVAILABLE"
        assert profile["revision"] == 1

        for field in (
            "production_type",
            "generation_route",
            "capability_status",
            "target_platform",
            "aspect_ratio",
            "default_language",
            "delivery_config",
            "production_spec_version",
            "status",
        ):
            null_response = await client.patch(
                f"/api/v1/projects/{project_id}/production-profile",
                json={"base_revision": 1, field: None},
            )
            assert null_response.status_code == 422, (field, null_response.text)
            assert null_response.json()["error"]["code"] == "VALIDATION_ERROR"
            assert null_response.json()["error"]["code"] != "INTERNAL_ERROR"

        unchanged = await client.get(f"/api/v1/projects/{project_id}/production-profile")
        assert unchanged.status_code == 200
        assert unchanged.json()["revision"] == 1
        assert unchanged.json()["production_type"] == "UNSPECIFIED"
        openapi = await client.get("/api/openapi.json")
        assert openapi.status_code == 200
        schemas = openapi.json()["components"]["schemas"]
        profile_patch_schema = schemas["ProductionProfileUpdate"]["properties"]
        for field in (
            "production_type",
            "generation_route",
            "capability_status",
            "target_platform",
            "aspect_ratio",
            "default_language",
            "delivery_config",
            "production_spec_version",
            "status",
        ):
            alternatives = profile_patch_schema[field].get("anyOf", [])
            assert all(alternative.get("type") != "null" for alternative in alternatives)

        updated = await client.patch(
            f"/api/v1/projects/{project_id}/production-profile",
            json={
                "base_revision": 1,
                "production_type": "ANIME_3D",
                "generation_route": "STORYBOARD",
                "capability_status": "SCHEMA_ONLY",
                "target_platform": "mobile",
                "delivery_config": {"schema_version": 1, "subtitle": "zh-CN"},
            },
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["revision"] == 2
        assert updated.json()["production_type"] == "ANIME_3D"

        conflict = await client.patch(
            f"/api/v1/projects/{project_id}/production-profile",
            json={"base_revision": 1, "target_platform": "web"},
        )
        assert conflict.status_code == 409
        assert conflict.json()["error"]["code"] == "REVISION_CONFLICT"

        invalid = await client.patch(
            f"/api/v1/projects/{project_id}/production-profile",
            json={
                "base_revision": 2,
                "production_type": "ANIME_3D",
                "capability_status": "READY",
            },
        )
        assert invalid.status_code == 422

        mismatch = await client.post(
            "/api/v1/projects",
            json={
                "name": "冲突内容模式",
                "content_mode": "drama",
                "project_type": "narration",
            },
        )
        assert mismatch.status_code == 422

        missing = await client.get(f"/api/v1/projects/{uuid4()}/production-profile")
        assert missing.status_code == 404
        assert (await client.delete(f"/api/v1/projects/{project_id}")).status_code == 204


@skip_without_test_db
async def test_task_idempotency_events_and_cancel(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with production_client(settings) as client:
        project = await create_project(client, "Task 幂等")
        other = await create_project(client, "其他项目")
        project_id = str(project["id"])
        other_id = str(other["id"])
        payload = task_payload(project_id, "基础任务")
        headers = {"Idempotency-Key": "task-idem-1"}

        created = await client.post(
            f"/api/v1/projects/{project_id}/production-tasks",
            json=payload,
            headers=headers,
        )
        assert created.status_code == 201, created.text
        task = created.json()
        assert task["status"] == "QUEUED"
        assert task["data_origin"] == "USER"
        task_id = task["id"]
        openapi = await client.get("/api/openapi.json")
        task_create_schema = openapi.json()["components"]["schemas"]["ProductionTaskCreate"]
        task_create_properties = task_create_schema["properties"]
        assert "data_origin" not in task_create_properties
        assert "initial_status" not in task_create_properties
        assert "created_by" not in task_create_properties

        for extra_field, extra_value in (
            ("data_origin", "AGENT"),
            ("data_origin", "IMPORT"),
            ("initial_status", "CREATED"),
            ("initial_status", "QUEUED"),
            ("created_by", "forged-user"),
        ):
            rejected_extra = await client.post(
                f"/api/v1/projects/{project_id}/production-tasks",
                json={**payload, extra_field: extra_value},
                headers={"Idempotency-Key": f"reject-{extra_field}-{extra_value}"},
            )
            assert rejected_extra.status_code == 422, (extra_field, rejected_extra.text)
            assert rejected_extra.json()["error"]["code"] == "VALIDATION_ERROR"

        created_statuses = await client.get(
            f"/api/v1/projects/{project_id}/production-tasks",
            params={"status": "CREATED"},
        )
        assert created_statuses.status_code == 200
        assert created_statuses.json()["total"] == 0

        duplicate = await client.post(
            f"/api/v1/projects/{project_id}/production-tasks",
            json=payload,
            headers=headers,
        )
        assert duplicate.status_code == 201
        assert duplicate.json()["id"] == task_id

        idempotent_case = task_payload(
            project_id,
            "大小写规范化",
            task_type="generic",
            target_type="project",
        )
        idempotent_headers = {"Idempotency-Key": "task-idem-case"}
        lower_case = await client.post(
            f"/api/v1/projects/{project_id}/production-tasks",
            json=idempotent_case,
            headers=idempotent_headers,
        )
        upper_case = await client.post(
            f"/api/v1/projects/{project_id}/production-tasks",
            json={**idempotent_case, "task_type": "GENERIC", "target_type": "PROJECT"},
            headers=idempotent_headers,
        )
        assert lower_case.status_code == 201, lower_case.text
        assert upper_case.status_code == 201, upper_case.text
        assert lower_case.json()["id"] == upper_case.json()["id"]
        changed_target = await client.post(
            f"/api/v1/projects/{project_id}/production-tasks",
            json={**idempotent_case, "target_id": other_id},
            headers=idempotent_headers,
        )
        assert changed_target.status_code == 409
        assert changed_target.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"

        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
        async with database.session_factory() as session:
            internal_task, internal_created = await production_tasks.create_task(
                session,
                UUID(project_id),
                ProductionTaskCreate.model_validate(task_payload(project_id, "内部 Agent 任务")),
                idempotency_key="internal-agent-task",
                actor_ref="agent:director",
                data_origin=DataOrigin.AGENT,
            )
            internal_task_id = internal_task.id
            await session.commit()
        assert internal_created is True
        internal_read = await client.get(
            f"/api/v1/production-tasks/{internal_task_id}",
            params={"project_id": project_id},
        )
        assert internal_read.status_code == 200
        assert internal_read.json()["data_origin"] == "AGENT"
        assert internal_read.json()["created_by"] == "agent:director"
        assert internal_read.json()["status"] == "QUEUED"

        concurrent_payload = task_payload(project_id, "并发幂等任务")
        concurrent_headers = {"Idempotency-Key": "task-idem-concurrent"}
        first_concurrent, second_concurrent = await asyncio.gather(
            client.post(
                f"/api/v1/projects/{project_id}/production-tasks",
                json=concurrent_payload,
                headers=concurrent_headers,
            ),
            client.post(
                f"/api/v1/projects/{project_id}/production-tasks",
                json=concurrent_payload,
                headers=concurrent_headers,
            ),
        )
        assert first_concurrent.status_code == 201
        assert second_concurrent.status_code == 201
        assert first_concurrent.json()["id"] == second_concurrent.json()["id"]

        reused = await client.post(
            f"/api/v1/projects/{project_id}/production-tasks",
            json={**payload, "title": "不同内容"},
            headers=headers,
        )
        assert reused.status_code == 409
        assert reused.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"

        unknown = await client.post(
            f"/api/v1/projects/{project_id}/production-tasks",
            json={**payload, "target_type": "UNKNOWN"},
            headers={"Idempotency-Key": "unknown-target"},
        )
        assert unknown.status_code == 400
        assert unknown.json()["error"]["code"] == "TARGET_TYPE_UNKNOWN"

        cross = await client.post(
            f"/api/v1/projects/{project_id}/production-tasks",
            json={**payload, "target_id": other_id},
            headers={"Idempotency-Key": "cross-target"},
        )
        assert cross.status_code == 404
        assert cross.json()["error"]["code"] == "TARGET_PROJECT_SCOPE_DENIED"

        listed = await client.get(
            f"/api/v1/projects/{project_id}/production-tasks",
            params={"status": "QUEUED"},
        )
        assert listed.status_code == 200
        queued_ids = {item["id"] for item in listed.json()["items"]}
        assert task_id in queued_ids
        assert first_concurrent.json()["id"] in queued_ids
        assert (await client.get(f"/api/v1/projects/{other_id}/production-tasks")).json()[
            "items"
        ] == []

        fetched = await client.get(
            f"/api/v1/production-tasks/{task_id}",
            params={"project_id": project_id},
        )
        assert fetched.status_code == 200
        assert fetched.json()["id"] == task_id
        missing_scope = await client.get(f"/api/v1/production-tasks/{task_id}")
        assert missing_scope.status_code == 422
        wrong_task_project = await client.get(
            f"/api/v1/production-tasks/{task_id}",
            params={"project_id": other_id},
        )
        assert wrong_task_project.status_code == 404

        events = await client.get(
            f"/api/v1/production-tasks/{task_id}/events",
            params={"project_id": project_id},
        )
        assert [item["seq"] for item in events.json()] == [1]
        assert events.json()[0]["payload"]["status"] == "QUEUED"
        assert events.json()[0]["payload"]["data_origin"] == "USER"

        cancelled = await client.post(
            f"/api/v1/production-tasks/{task_id}/cancel",
            params={"project_id": project_id},
        )
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "CANCELLED"
        events = await client.get(
            f"/api/v1/production-tasks/{task_id}/events",
            params={"project_id": project_id},
        )
        assert [item["seq"] for item in events.json()] == [1, 2]
        assert events.json()[-1]["payload"]["external_side_effect_cancelled"] is False

        wrong_project = await client.get(
            f"/api/v1/production-tasks/{task_id}/events",
            params={"project_id": other_id},
        )
        assert wrong_project.status_code == 404
        version_mismatch = await client.post(
            f"/api/v1/projects/{project_id}/production-tasks",
            json={**payload, "target_version_id": str(uuid4())},
            headers={"Idempotency-Key": "unsupported-version"},
        )
        assert version_mismatch.status_code == 400
        assert version_mismatch.json()["error"]["code"] == "TARGET_VERSION_PARENT_MISMATCH"
        await client.delete(f"/api/v1/projects/{project_id}")
        await client.delete(f"/api/v1/projects/{other_id}")
        assert (
            await client.get(f"/api/v1/projects/{project_id}/production-profile")
        ).status_code == 404
        assert (
            await client.get(f"/api/v1/projects/{project_id}/production-tasks")
        ).status_code == 404


@skip_without_test_db
async def test_task_claim_heartbeat_recovery_and_retry(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with production_client(settings) as client:
        project = await create_project(client, "Task 执行骨架")
        project_id = str(project["id"])
        created = await client.post(
            f"/api/v1/projects/{project_id}/production-tasks",
            json=task_payload(project_id, "可领取任务"),
            headers={"Idempotency-Key": "claim-task"},
        )
        task_id = UUID(created.json()["id"])
        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]

        async def claim(worker: str) -> UUID | None:
            async with database.session_factory() as session:
                task = await production_tasks.claim_next_task(
                    session,
                    project_id=UUID(project_id),
                    executor_key=worker,
                    lease_seconds=30,
                )
                claimed_task_id = task.id if task else None
                await session.commit()
                return claimed_task_id

        claimed = await asyncio.gather(claim("worker-a"), claim("worker-b"))
        assert claimed.count(task_id) == 1
        assert claimed.count(None) == 1

        async with database.session_factory() as session:
            task = await session.get(ProductionTask, task_id)
            assert task is not None
            assert task.status == "RUNNING"
            attempt = await session.get(ProductionTaskAttempt, task.current_attempt_id)
            assert attempt is not None
            attempt_id = attempt.id
            winner = attempt.lease_owner
            assert attempt.updated_at is not None

        async with database.session_factory() as session:
            with pytest.raises(ApiError) as wrong_lease:
                await production_tasks.heartbeat_attempt(
                    session,
                    task_id=task_id,
                    attempt_id=attempt_id,
                    project_id=UUID(project_id),
                    lease_owner="wrong-worker",
                )
            assert wrong_lease.value.code == "TASK_LEASE_LOST"
            await session.rollback()

        async with database.session_factory() as session:
            attempt = await production_tasks.heartbeat_attempt(
                session,
                task_id=task_id,
                attempt_id=attempt_id,
                project_id=UUID(project_id),
                lease_owner=winner,
            )
            await production_tasks.update_attempt_checkpoint(
                session,
                task_id=task_id,
                attempt_id=attempt_id,
                project_id=UUID(project_id),
                lease_owner=winner,
                checkpoint={"schema_version": 1, "cursor": 2},
            )
            await session.commit()

        async with database.session_factory() as verify_session:
            persisted_attempt = await verify_session.get(ProductionTaskAttempt, attempt_id)
            assert persisted_attempt is not None
            assert persisted_attempt.heartbeat_at is not None
            assert persisted_attempt.lease_expires_at is not None
            assert persisted_attempt.updated_at is not None
            assert persisted_attempt.checkpoint["cursor"] == 2

        async with database.session_factory() as session:
            attempt = await session.get(ProductionTaskAttempt, attempt_id)
            assert attempt is not None
            attempt.lease_expires_at = production_tasks.utcnow().replace(microsecond=0)
            await session.commit()

        recovered = await claim("worker-c")
        assert recovered == task_id
        async with database.session_factory() as session:
            attempts = list(
                (
                    await session.scalars(
                        select(ProductionTaskAttempt)
                        .where(ProductionTaskAttempt.task_id == task_id)
                        .order_by(ProductionTaskAttempt.attempt_no)
                    )
                ).all()
            )
            assert [item.attempt_no for item in attempts] == [1, 2]
            assert attempts[0].status == "FAILED"
            assert attempts[1].status == "RUNNING"
            assert attempts[1].updated_at is not None
            recovered_attempt_id = attempts[1].id

        cancelled = await client.post(
            f"/api/v1/production-tasks/{task_id}/cancel",
            params={"project_id": project_id},
        )
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "CANCELLED"
        assert cancelled.json()["current_attempt_id"] is None
        async with database.session_factory() as session:
            task = await session.get(ProductionTask, task_id)
            attempt = await session.get(ProductionTaskAttempt, recovered_attempt_id)
            assert task is not None
            assert attempt is not None
            assert task.current_attempt_id is None
            assert attempt.status == "CANCELLED"
            assert attempt.cancel_requested_at is not None
            assert attempt.finished_at is not None
            assert attempt.lease_expires_at is None
            assert attempt.updated_at is not None
            active_attempts = list(
                (
                    await session.scalars(
                        select(ProductionTaskAttempt).where(
                            ProductionTaskAttempt.task_id == task_id,
                            ProductionTaskAttempt.status.in_(["CREATED", "RUNNING"]),
                        )
                    )
                ).all()
            )
            assert active_attempts == []
        cancel_events = await client.get(
            f"/api/v1/production-tasks/{task_id}/events",
            params={"project_id": project_id},
        )
        assert cancel_events.status_code == 200
        assert cancel_events.json()[-1]["event_type"] == "task.cancel_requested"
        assert cancel_events.json()[-1]["payload"]["external_side_effect_cancelled"] is False
        repeated_cancel = await client.post(
            f"/api/v1/production-tasks/{task_id}/cancel",
            params={"project_id": project_id},
        )
        assert repeated_cancel.status_code == 409
        assert repeated_cancel.json()["error"]["code"] == "TASK_INVALID_TRANSITION"
        retry_cancelled = await client.post(
            f"/api/v1/production-tasks/{task_id}/retry",
            params={"project_id": project_id},
        )
        assert retry_cancelled.status_code == 409
        assert retry_cancelled.json()["error"]["code"] == "TASK_INVALID_TRANSITION"

        retryable = await client.post(
            f"/api/v1/projects/{project_id}/production-tasks",
            json=task_payload(project_id, "可重试任务"),
            headers={"Idempotency-Key": "retry-task"},
        )
        retryable_id = UUID(retryable.json()["id"])
        async with database.session_factory() as session:
            task = await production_tasks.get_task_or_404(
                session, retryable_id, project_id=UUID(project_id), lock=True
            )
            task.status = "FAILED"
            task.error_code = "SYNTHETIC_FAILURE"
            task.error_summary = "测试失败"
            task.revision += 1
            await production_tasks.append_task_event(
                session, task, "task.failed", {"error_code": "SYNTHETIC_FAILURE"}
            )
            await session.commit()
        retried = await client.post(
            f"/api/v1/production-tasks/{retryable_id}/retry",
            params={"project_id": project_id},
        )
        assert retried.status_code == 200
        assert retried.json()["status"] == "QUEUED"
        assert retried.json()["current_attempt_id"] is None

        async with database.session_factory() as session:
            task = await production_tasks.get_task_or_404(
                session, retryable_id, project_id=UUID(project_id), lock=True
            )
            with pytest.raises(ApiError) as invalid_transition:
                await production_tasks.transition_task(
                    session,
                    task,
                    ProductionTaskStatus.SUCCEEDED,
                    event_type="task.succeeded",
                )
            assert invalid_transition.value.code == "TASK_INVALID_TRANSITION"
            await session.rollback()
        await client.delete(f"/api/v1/projects/{project_id}")


@skip_without_test_db
async def test_dependencies_agent_links_and_scope_guards(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with production_client(settings) as client:
        project = await create_project(client, "依赖图")
        other = await create_project(client, "依赖越界")
        project_id = str(project["id"])
        other_id = str(other["id"])

        task_ids: list[UUID] = []
        for index in range(3):
            response = await client.post(
                f"/api/v1/projects/{project_id}/production-tasks",
                json=task_payload(project_id, f"任务 {index}"),
                headers={"Idempotency-Key": f"dep-{index}"},
            )
            task_ids.append(UUID(response.json()["id"]))
        other_task = await client.post(
            f"/api/v1/projects/{other_id}/production-tasks",
            json=task_payload(other_id, "外部任务"),
            headers={"Idempotency-Key": "dep-other"},
        )
        other_task_id = UUID(other_task.json()["id"])
        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]

        async with database.session_factory() as session:
            await production_tasks.add_task_dependency(
                session,
                project_id=UUID(project_id),
                task_id=task_ids[0],
                depends_on_task_id=task_ids[1],
                dependency_type=TaskDependencyType.FINISH_TO_START,
            )
            await production_tasks.add_task_dependency(
                session,
                project_id=UUID(project_id),
                task_id=task_ids[1],
                depends_on_task_id=task_ids[2],
                dependency_type=TaskDependencyType.INPUT_VERSION,
            )
            await session.commit()

        async with database.session_factory() as session:
            with pytest.raises(ApiError) as self_dependency:
                await production_tasks.add_task_dependency(
                    session,
                    project_id=UUID(project_id),
                    task_id=task_ids[0],
                    depends_on_task_id=task_ids[0],
                    dependency_type=TaskDependencyType.FINISH_TO_START,
                )
            assert self_dependency.value.code == "TASK_DEPENDENCY_CYCLE"
            await session.rollback()

        async with database.session_factory() as session:
            with pytest.raises(ApiError) as cycle:
                await production_tasks.add_task_dependency(
                    session,
                    project_id=UUID(project_id),
                    task_id=task_ids[2],
                    depends_on_task_id=task_ids[0],
                    dependency_type=TaskDependencyType.FINISH_TO_START,
                )
            assert cycle.value.code == "TASK_DEPENDENCY_CYCLE"
            await session.rollback()

        async with database.session_factory() as session:
            with pytest.raises(ApiError) as cross_project:
                await production_tasks.add_task_dependency(
                    session,
                    project_id=UUID(project_id),
                    task_id=task_ids[0],
                    depends_on_task_id=other_task_id,
                    dependency_type=TaskDependencyType.FINISH_TO_START,
                )
            assert cross_project.value.code == "PRODUCTION_TASK_NOT_FOUND"
            await session.rollback()

        session_response = await client.post(
            f"/api/v1/projects/{project_id}/agent-sessions",
            json={"profile_slug": "director", "title": "任务关联"},
        )
        session_id = session_response.json()["id"]
        message = await client.post(
            f"/api/v1/agent-sessions/{session_id}/messages",
            json={"content": "读取项目", "skill_ids": []},
        )
        run_id = UUID(message.json()["run"]["id"])
        async with database.session_factory() as session:
            link = await production_tasks.link_agent_run_task(
                session,
                project_id=UUID(project_id),
                agent_run_id=run_id,
                task_id=task_ids[0],
                relation_type=AgentTaskRelation.CREATED,
            )
            link_project_id = link.project_id
            await session.commit()
            assert link_project_id == UUID(project_id)

        async with database.session_factory() as session:
            with pytest.raises(ApiError) as mismatch:
                await production_tasks.link_agent_run_task(
                    session,
                    project_id=UUID(other_id),
                    agent_run_id=run_id,
                    task_id=other_task_id,
                    relation_type=AgentTaskRelation.CREATED,
                )
            assert mismatch.value.code == "AGENT_RUN_NOT_FOUND"
            await session.rollback()

        assert (await client.get("/api/v1/agent-approvals")).status_code == 400
        assert (
            await client.get(
                "/api/v1/agent-approvals",
                params={"project_id": str(uuid4())},
            )
        ).status_code == 404

        oracle = Project(
            organization_id=uuid4(),
            name="其他组织项目",
            description="scope probe",
            project_type="drama",
        )
        async with database.session_factory() as session:
            session.add(oracle)
            await session.flush()
            oracle_id = oracle.id
            await session.commit()
        projects = await client.get("/api/v1/projects", params={"limit": 200})
        assert str(oracle_id) not in {item["id"] for item in projects.json()["items"]}

        await client.post(f"/api/v1/agent-runs/{run_id}/cancel")
        await client.delete(f"/api/v1/projects/{project_id}")
        await client.delete(f"/api/v1/projects/{other_id}")


@skip_without_test_db
async def test_version_contract_database_constraints(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    database = Database(settings)
    try:
        async with database.engine.connect() as connection:
            await connection.execute(
                text(
                    """
                    CREATE TEMP TABLE stable_parents (
                        id uuid PRIMARY KEY,
                        current_version_id uuid NULL
                    )
                    """
                )
            )
            await connection.execute(
                text(
                    """
                    CREATE TEMP TABLE stable_versions (
                        stable_parent_id uuid NOT NULL,
                        id uuid PRIMARY KEY,
                        version_no integer NOT NULL,
                        UNIQUE (stable_parent_id, id),
                        UNIQUE (stable_parent_id, version_no)
                    )
                    """
                )
            )
            await connection.execute(
                text(
                    """
                    ALTER TABLE stable_parents
                    ADD CONSTRAINT fk_stable_parents_current
                    FOREIGN KEY (id, current_version_id)
                    REFERENCES stable_versions (stable_parent_id, id)
                    ON DELETE RESTRICT
                    DEFERRABLE INITIALLY DEFERRED
                    """
                )
            )
            await connection.commit()

            columns = list(
                (
                    await connection.execute(
                        text(
                            """
                            SELECT attname
                            FROM pg_attribute
                            WHERE attrelid = 'stable_versions'::regclass
                              AND attnum > 0
                              AND NOT attisdropped
                            """
                        )
                    )
                ).scalars()
            )
            assert "current" not in columns
            assert "is_current" not in columns
            deferrable = await connection.scalar(
                text(
                    """
                    SELECT condeferrable
                    FROM pg_constraint
                    WHERE conname = 'fk_stable_parents_current'
                    """
                )
            )
            assert deferrable is True

            parent_one = uuid4()
            version_one = uuid4()
            await connection.execute(
                text("INSERT INTO stable_parents (id, current_version_id) VALUES (:p, :v)"),
                {"p": parent_one, "v": version_one},
            )
            await connection.execute(
                text(
                    "INSERT INTO stable_versions (stable_parent_id, id, version_no) "
                    "VALUES (:p, :v, 1)"
                ),
                {"p": parent_one, "v": version_one},
            )
            await connection.commit()

            parent_two = uuid4()
            await connection.execute(
                text("INSERT INTO stable_parents (id, current_version_id) VALUES (:p, NULL)"),
                {"p": parent_two},
            )
            await connection.commit()

            with pytest.raises(IntegrityError):
                await connection.execute(
                    text("INSERT INTO stable_parents (id, current_version_id) VALUES (:p, :v)"),
                    {"p": uuid4(), "v": version_one},
                )
                await connection.commit()
            await connection.rollback()

            with pytest.raises(IntegrityError):
                await connection.execute(
                    text("INSERT INTO stable_parents (id, current_version_id) VALUES (:p, :v)"),
                    {"p": uuid4(), "v": uuid4()},
                )
                await connection.commit()
            await connection.rollback()

            with pytest.raises(IntegrityError):
                await connection.execute(
                    text(
                        "INSERT INTO stable_versions "
                        "(stable_parent_id, id, version_no) VALUES (:p, :v, 1)"
                    ),
                    {"p": parent_one, "v": uuid4()},
                )
                await connection.commit()
            await connection.rollback()

            with pytest.raises(IntegrityError):
                await connection.execute(
                    text("DELETE FROM stable_versions WHERE id = :v"),
                    {"v": version_one},
                )
                await connection.commit()
            await connection.rollback()
    finally:
        await database.dispose()
