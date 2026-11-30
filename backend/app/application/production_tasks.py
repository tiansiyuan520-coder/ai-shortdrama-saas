from __future__ import annotations

from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.application.common import get_project_or_404, utcnow
from app.application.version_governance import VERSION_TARGETS, resolve_version_target
from app.core.errors import ApiError
from app.domain.production import (
    TASK_TYPES,
    AgentTaskRelation,
    DataOrigin,
    ProductionAttemptStatus,
    ProductionTaskStatus,
    TaskDependencyType,
    validate_task_transition,
)
from app.domain.task_references import is_supported_target_type
from app.domain.version_contract import canonical_json, content_digest
from app.infrastructure.database_models import (
    AgentRun,
    AgentRunTaskLink,
    Asset,
    Episode,
    ProductionTask,
    ProductionTaskAttempt,
    ProductionTaskBlocker,
    ProductionTaskCheckpoint,
    ProductionTaskDependency,
    ProductionTaskEvent,
    Project,
    Script,
    Workflow,
)
from app.infrastructure.production_governance_models import (
    ProductionArtifact,
    ProductionVersionLock,
    Prompt,
    ReviewDecision,
)
from app.schemas.production import ProductionTaskCreate

MAX_JSON_BYTES = 16_384


async def _resolve_target(
    session: AsyncSession,
    project: Project,
    target_type: str,
    target_id: UUID,
    target_version_id: UUID | None,
) -> str:
    if not is_supported_target_type(target_type):
        raise ApiError(400, "TARGET_TYPE_UNKNOWN", "未知的任务目标类型")
    if target_type in VERSION_TARGETS:
        if target_version_id is None:
            raise ApiError(400, "TARGET_VERSION_REQUIRED", "版本目标必须提供版本 ID")
        version, stable_id, content_digest_value, _ = await resolve_version_target(
            session, project.id, target_type, target_version_id
        )
        if stable_id != target_id:
            raise ApiError(404, "TARGET_PROJECT_SCOPE_DENIED", "任务目标不属于当前项目")
        return content_digest_value

    if target_type in {"PROMPT", "ARTIFACT"}:
        if target_version_id is not None:
            raise ApiError(
                400,
                "TARGET_VERSION_PARENT_MISMATCH",
                "稳定目标不应提供版本 ID，版本目标请使用对应版本类型",
            )
        model = Prompt if target_type == "PROMPT" else ProductionArtifact
        row = await session.scalar(
            select(model).where(
                model.id == target_id,
                model.organization_id == project.organization_id,
                model.project_id == project.id,
            )
        )
        if row is None:
            raise ApiError(404, "TARGET_PROJECT_SCOPE_DENIED", "任务目标不存在或无权访问")
        if row.current_version_id is not None:
            version_type = (
                "PROMPT_VERSION" if target_type == "PROMPT" else "PRODUCTION_ARTIFACT_VERSION"
            )
            _, _, content_digest_value, _ = await resolve_version_target(
                session, project.id, version_type, row.current_version_id
            )
            return content_digest_value
        return content_digest({"target_type": target_type, "target_id": str(target_id)})

    if target_type == "VERSION_LOCK":
        if target_version_id is not None:
            raise ApiError(
                400,
                "TARGET_VERSION_PARENT_MISMATCH",
                "VersionLock 目标不接受额外版本 ID",
            )
        lock = await session.scalar(
            select(ProductionVersionLock).where(
                ProductionVersionLock.id == target_id,
                ProductionVersionLock.organization_id == project.organization_id,
                ProductionVersionLock.project_id == project.id,
            )
        )
        if lock is None:
            raise ApiError(404, "TARGET_PROJECT_SCOPE_DENIED", "任务目标不存在或无权访问")
        return content_digest(
            {
                "target_type": lock.target_type,
                "target_id": str(lock.target_id),
                "target_version_id": str(lock.target_version_id),
                "target_content_digest": lock.target_content_digest,
                "target_basis_digest": lock.target_basis_digest,
                "review_decision_id": str(lock.review_decision_id),
            }
        )

    if target_version_id is not None:
        raise ApiError(
            400,
            "TARGET_VERSION_PARENT_MISMATCH",
            "稳定目标不属于已注册版本类型",
        )

    if target_type == "PROJECT":
        if target_id != project.id:
            raise ApiError(404, "TARGET_PROJECT_SCOPE_DENIED", "任务目标不属于当前项目")
        return content_digest({"target_type": "PROJECT", "target_id": str(target_id)})

    model = {
        "SCRIPT": Script,
        "EPISODE": Episode,
        "ASSET": Asset,
        "WORKFLOW": Workflow,
    }[target_type]
    record = await session.scalar(
        select(model).where(
            model.id == target_id,
            model.organization_id == project.organization_id,
            model.project_id == project.id,
            model.deleted_at.is_(None),
        )
    )
    if record is None:
        raise ApiError(404, "TARGET_PROJECT_SCOPE_DENIED", "任务目标不存在或无权访问")
    return content_digest({"target_type": target_type, "target_id": str(target_id)})


EXECUTOR_TARGET_TYPES: dict[str, frozenset[str]] = {
    "PROMPT_VALIDATE": frozenset({"PROMPT_VERSION"}),
    "STALE_PROPAGATE": frozenset(VERSION_TARGETS),
    "ARTIFACT_RECURRENCY_CHECK": frozenset({"ARTIFACT"}),
    "GOVERNANCE_VALIDATE": frozenset({"VERSION_LOCK"}),
    "MEDIA_IMAGE_GENERATE": frozenset(
        {"ASSET_VERSION", "SCENE_VERSION", "SHOT_VERSION", "STORYBOARD_VERSION"}
    ),
    "MEDIA_VIDEO_GENERATE": frozenset(
        {"ASSET_VERSION", "SCENE_VERSION", "SHOT_VERSION", "STORYBOARD_VERSION"}
    ),
}


async def _effective_approval_exists(
    session: AsyncSession,
    task: ProductionTask,
) -> bool:
    if task.target_version_id is None:
        return False
    successor = aliased(ReviewDecision)
    statement = select(ReviewDecision.id).where(
        ReviewDecision.organization_id == task.organization_id,
        ReviewDecision.project_id == task.project_id,
        ReviewDecision.target_type == task.target_type,
        ReviewDecision.target_id == task.target_id,
        ReviewDecision.target_version_id == task.target_version_id,
        ReviewDecision.decision == "APPROVED",
        ~exists(
            select(successor.id).where(
                successor.organization_id == task.organization_id,
                successor.project_id == task.project_id,
                successor.supersedes_review_id == ReviewDecision.id,
            )
        ),
    )
    return await session.scalar(statement.limit(1)) is not None


async def _dependency_blockers(
    session: AsyncSession,
    task: ProductionTask,
) -> list[dict[str, object]]:
    dependencies = list(
        (
            await session.scalars(
                select(ProductionTaskDependency).where(
                    ProductionTaskDependency.organization_id == task.organization_id,
                    ProductionTaskDependency.project_id == task.project_id,
                    ProductionTaskDependency.task_id == task.id,
                    ProductionTaskDependency.required.is_(True),
                )
            )
        ).all()
    )
    blockers: list[dict[str, object]] = []
    for dependency in dependencies:
        upstream = await session.scalar(
            select(ProductionTask).where(
                ProductionTask.organization_id == task.organization_id,
                ProductionTask.project_id == task.project_id,
                ProductionTask.id == dependency.depends_on_task_id,
            )
        )
        if upstream is None:
            blockers.append(
                {
                    "dependency": dependency,
                    "reason": "上游任务不存在",
                    "blocked_by_task_id": dependency.depends_on_task_id,
                }
            )
            continue
        reason = ""
        if upstream.status in {
            ProductionTaskStatus.FAILED.value,
            ProductionTaskStatus.CANCELLED.value,
        }:
            reason = f"上游任务 {upstream.id} 处于 {upstream.status}"
        elif upstream.status != ProductionTaskStatus.SUCCEEDED.value:
            reason = f"上游任务 {upstream.id} 尚未成功（{upstream.status}）"
        elif dependency.dependency_type == TaskDependencyType.INPUT_VERSION.value:
            if (
                task.input_digest is None
                or upstream.output_digest is None
                or task.input_digest != upstream.output_digest
            ):
                reason = "INPUT_VERSION 下游输入摘要与上游输出摘要不一致"
        elif dependency.dependency_type == TaskDependencyType.APPROVAL.value:
            if not await _effective_approval_exists(session, task):
                reason = "目标版本缺少有效 APPROVED 审核"
        if reason:
            blockers.append(
                {
                    "dependency": dependency,
                    "reason": reason[:500],
                    "blocked_by_task_id": upstream.id,
                }
            )
    return blockers


async def _sync_task_blockers(
    session: AsyncSession,
    task: ProductionTask,
    *,
    actor_ref: str = "production-worker",
) -> bool:
    unmet = await _dependency_blockers(session, task)
    existing_rows = list(
        (
            await session.scalars(
                select(ProductionTaskBlocker).where(
                    ProductionTaskBlocker.organization_id == task.organization_id,
                    ProductionTaskBlocker.project_id == task.project_id,
                    ProductionTaskBlocker.task_id == task.id,
                )
            )
        ).all()
    )
    rows_by_dependency = {row.dependency_id: row for row in existing_rows}
    unmet_dependency_ids = {
        item["dependency"].id  # type: ignore[union-attr]
        for item in unmet
    }
    now = utcnow()
    for item in unmet:
        dependency = item["dependency"]
        existing = rows_by_dependency.get(dependency.id)  # type: ignore[union-attr]
        if existing is None:
            blocker = ProductionTaskBlocker(
                organization_id=task.organization_id,
                project_id=task.project_id,
                task_id=task.id,
                dependency_id=dependency.id,  # type: ignore[union-attr]
                blocker_type=dependency.dependency_type,  # type: ignore[union-attr]
                blocked_by_task_id=item["blocked_by_task_id"],  # type: ignore[arg-type]
                source_type=task.target_type,
                source_id=task.target_id,
                source_version_id=task.target_version_id,
                reason=str(item["reason"]),
                status="ACTIVE",
                computed_at=now,
            )
            session.add(blocker)
            await append_task_event(
                session,
                task,
                "task.blocker_created",
                {
                    "dependency_id": str(dependency.id),  # type: ignore[union-attr]
                    "blocker_type": dependency.dependency_type,  # type: ignore[union-attr]
                    "blocked_by_task_id": str(item["blocked_by_task_id"]),
                    "reason": str(item["reason"]),
                },
                actor_ref=actor_ref,
            )
        else:
            was_released = existing.status == "RELEASED"
            existing.status = "ACTIVE"
            existing.released_at = None
            existing.reason = str(item["reason"])
            existing.blocked_by_task_id = item["blocked_by_task_id"]  # type: ignore[assignment]
            existing.source_type = task.target_type
            existing.source_id = task.target_id
            existing.source_version_id = task.target_version_id
            existing.computed_at = now
            if was_released:
                await append_task_event(
                    session,
                    task,
                    "task.blocker_reactivated",
                    {
                        "blocker_id": str(existing.id),
                        "dependency_id": str(existing.dependency_id),
                        "blocked_by_task_id": str(item["blocked_by_task_id"]),
                        "reason": str(item["reason"]),
                    },
                    actor_ref=actor_ref,
                )
    for blocker in existing_rows:
        if blocker.dependency_id in unmet_dependency_ids or blocker.status != "ACTIVE":
            continue
        blocker.status = "RELEASED"
        blocker.released_at = now
        await append_task_event(
            session,
            task,
            "task.blocker_released",
            {"blocker_id": str(blocker.id), "dependency_id": str(blocker.dependency_id)},
            actor_ref=actor_ref,
        )
    if unmet and task.status == ProductionTaskStatus.QUEUED.value:
        await transition_task(
            session,
            task,
            ProductionTaskStatus.BLOCKED,
            event_type="task.blocked_by_dependencies",
            payload={"reason": unmet[0]["reason"], "blocker_count": len(unmet)},
            actor_ref=actor_ref,
        )
    elif not unmet and task.status == ProductionTaskStatus.BLOCKED.value:
        await transition_task(
            session,
            task,
            ProductionTaskStatus.QUEUED,
            event_type="task.dependencies_satisfied",
            actor_ref=actor_ref,
        )
        task.available_at = utcnow()
    await session.flush()
    return not unmet


async def reconcile_dependencies(
    session: AsyncSession,
    project_id: UUID | None = None,
    *,
    actor_ref: str = "production-worker",
) -> int:
    statement = select(ProductionTask.id).where(
        ProductionTask.status.in_(
            [ProductionTaskStatus.QUEUED.value, ProductionTaskStatus.BLOCKED.value]
        )
    )
    if project_id is not None:
        await get_project_or_404(session, project_id)
        statement = statement.where(ProductionTask.project_id == project_id)
    task_ids = list((await session.scalars(statement)).all())
    changed = 0
    for task_id in task_ids:
        task = await session.scalar(
            select(ProductionTask)
            .where(ProductionTask.id == task_id)
            .with_for_update(skip_locked=True)
        )
        if task is None:
            continue
        before = task.status
        await _sync_task_blockers(session, task, actor_ref=actor_ref)
        if task.status != before:
            changed += 1
    await session.flush()
    return changed


def _request_payload(
    payload: ProductionTaskCreate,
    *,
    task_type: str,
    target_type: str,
    data_origin: DataOrigin,
) -> dict[str, object]:
    normalized = payload.model_dump(mode="json")
    normalized.update(
        {
            "task_type": task_type,
            "target_type": target_type,
            "data_origin": data_origin.value,
        }
    )
    return normalized


async def append_task_event(
    session: AsyncSession,
    task: ProductionTask,
    event_type: str,
    payload: dict[str, object] | None = None,
    *,
    actor_ref: str = "development-user",
) -> ProductionTaskEvent:
    if len(canonical_json(payload or {}).encode("utf-8")) > MAX_JSON_BYTES:
        raise ApiError(400, "TASK_EVENT_INVALID", "任务事件摘要无效")
    seq = (
        int(
            await session.scalar(
                select(func.coalesce(func.max(ProductionTaskEvent.seq), 0)).where(
                    ProductionTaskEvent.task_id == task.id
                )
            )
            or 0
        )
        + 1
    )
    event = ProductionTaskEvent(
        organization_id=task.organization_id,
        project_id=task.project_id,
        task_id=task.id,
        seq=seq,
        event_type=event_type,
        payload=payload or {},
        actor_ref=actor_ref[:120],
    )
    session.add(event)
    await session.flush()
    return event


async def create_task(
    session: AsyncSession,
    project_id: UUID,
    payload: ProductionTaskCreate,
    *,
    idempotency_key: str,
    actor_ref: str = "development-user",
    data_origin: DataOrigin = DataOrigin.USER,
    default_max_attempts: int = 3,
    default_timeout_seconds: int = 60,
) -> tuple[ProductionTask, bool]:
    project = await get_project_or_404(session, project_id)
    normalized_task_type = payload.task_type.upper()
    normalized_target_type = payload.target_type.upper()
    if normalized_task_type not in TASK_TYPES:
        raise ApiError(400, "TASK_TYPE_UNKNOWN", "未知的任务类型")
    allowed_targets = EXECUTOR_TARGET_TYPES.get(normalized_task_type)
    if allowed_targets is not None and normalized_target_type not in allowed_targets:
        raise ApiError(
            400,
            "TASK_TARGET_TYPE_INVALID",
            "任务类型不支持该目标类型",
        )
    request_digest = content_digest(
        _request_payload(
            payload,
            task_type=normalized_task_type,
            target_type=normalized_target_type,
            data_origin=data_origin,
        )
    )
    existing = await session.scalar(
        select(ProductionTask).where(
            ProductionTask.organization_id == project.organization_id,
            ProductionTask.project_id == project.id,
            ProductionTask.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        if existing.request_digest != request_digest:
            raise ApiError(
                409,
                "IDEMPOTENCY_KEY_REUSED",
                "同一幂等键不能用于不同任务请求",
            )
        return existing, False
    input_digest = await _resolve_target(
        session,
        project,
        normalized_target_type,
        payload.target_id,
        payload.target_version_id,
    )

    now = utcnow()
    max_attempts = payload.max_attempts or default_max_attempts
    timeout_seconds = payload.timeout_seconds or default_timeout_seconds
    task = ProductionTask(
        organization_id=project.organization_id,
        project_id=project.id,
        task_type=normalized_task_type,
        title=payload.title,
        description=payload.description,
        target_type=normalized_target_type,
        target_id=payload.target_id,
        target_version_id=payload.target_version_id,
        status=ProductionTaskStatus.QUEUED.value,
        priority=payload.priority,
        idempotency_key=idempotency_key,
        request_digest=request_digest,
        budget_limit_tokens=payload.budget_limit_tokens,
        max_attempts=max_attempts,
        timeout_seconds=timeout_seconds,
        input_digest=input_digest,
        data_origin=data_origin.value,
        created_by=actor_ref[:120],
        available_at=payload.available_at or now,
        deadline_at=payload.deadline_at,
        revision=1,
    )
    try:
        async with session.begin_nested():
            session.add(task)
            await session.flush()
    except IntegrityError:
        raced = await session.scalar(
            select(ProductionTask).where(
                ProductionTask.organization_id == project.organization_id,
                ProductionTask.project_id == project.id,
                ProductionTask.idempotency_key == idempotency_key,
            )
        )
        if raced is not None and raced.request_digest == request_digest:
            return raced, False
        if raced is not None:
            raise ApiError(
                409,
                "IDEMPOTENCY_KEY_REUSED",
                "同一幂等键不能用于不同任务请求",
            ) from None
        raise
    await append_task_event(
        session,
        task,
        "task.created",
        {
            "status": task.status,
            "task_type": task.task_type,
            "target_type": task.target_type,
            "data_origin": task.data_origin,
        },
        actor_ref=actor_ref,
    )
    return task, True


async def get_task_or_404(
    session: AsyncSession,
    task_id: UUID,
    *,
    project_id: UUID | None = None,
    lock: bool = False,
) -> ProductionTask:
    statement = select(ProductionTask).where(ProductionTask.id == task_id)
    if project_id is not None:
        statement = statement.where(ProductionTask.project_id == project_id)
    if lock:
        statement = statement.with_for_update()
    task = await session.scalar(statement)
    if task is None:
        raise ApiError(404, "PRODUCTION_TASK_NOT_FOUND", "制作任务不存在或无权访问")
    await get_project_or_404(session, task.project_id)
    return task


async def list_tasks(
    session: AsyncSession,
    project_id: UUID,
    *,
    status: str | None = None,
    task_type: str | None = None,
    target_type: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[ProductionTask], int]:
    project = await get_project_or_404(session, project_id)
    query = select(ProductionTask).where(
        ProductionTask.organization_id == project.organization_id,
        ProductionTask.project_id == project.id,
    )
    if status is not None:
        query = query.where(ProductionTask.status == status)
    if task_type is not None:
        query = query.where(ProductionTask.task_type == task_type.upper())
    if target_type is not None:
        query = query.where(ProductionTask.target_type == target_type.upper())
    total = int(
        await session.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
    )
    tasks = list(
        (
            await session.scalars(
                query.order_by(ProductionTask.created_at.desc()).limit(limit).offset(offset)
            )
        ).all()
    )
    return tasks, total


async def list_task_events(
    session: AsyncSession,
    task_id: UUID,
    *,
    project_id: UUID,
    after_seq: int = 0,
    limit: int = 200,
) -> list[ProductionTaskEvent]:
    task = await get_task_or_404(session, task_id, project_id=project_id)
    return list(
        (
            await session.scalars(
                select(ProductionTaskEvent)
                .where(
                    ProductionTaskEvent.task_id == task.id,
                    ProductionTaskEvent.seq > after_seq,
                )
                .order_by(ProductionTaskEvent.seq.asc())
                .limit(limit)
            )
        ).all()
    )


async def transition_task(
    session: AsyncSession,
    task: ProductionTask,
    target_status: ProductionTaskStatus,
    *,
    event_type: str,
    payload: dict[str, object] | None = None,
    actor_ref: str = "development-user",
) -> None:
    if target_status == ProductionTaskStatus.BLOCKED and not (payload and payload.get("reason")):
        raise ApiError(400, "TASK_BLOCK_REASON_REQUIRED", "BLOCKED 状态必须提供原因")
    if target_status == ProductionTaskStatus.FAILED and not (
        payload and payload.get("error_code") and payload.get("error_summary")
    ):
        raise ApiError(400, "TASK_FAILURE_DETAIL_REQUIRED", "FAILED 状态必须提供错误码和摘要")
    try:
        validate_task_transition(task.status, target_status)
    except ValueError as exc:
        raise ApiError(409, "TASK_INVALID_TRANSITION", "任务状态转换非法") from exc
    previous = task.status
    task.status = target_status.value
    if target_status == ProductionTaskStatus.FAILED:
        task.error_code = str(payload["error_code"])[:120]
        task.error_summary = str(payload["error_summary"])[:500]
    if target_status == ProductionTaskStatus.BLOCKED:
        task.blocked_reason = str(payload["reason"])[:500]
    if target_status == ProductionTaskStatus.QUEUED:
        task.error_code = None
        task.error_summary = None
        task.blocked_reason = None
    task.revision += 1
    await append_task_event(
        session,
        task,
        event_type,
        {"previous_status": previous, "status": task.status, **(payload or {})},
        actor_ref=actor_ref,
    )
    await session.flush()


async def cancel_task(
    session: AsyncSession,
    task_id: UUID,
    *,
    project_id: UUID,
    actor_ref: str = "development-user",
) -> ProductionTask:
    task = await get_task_or_404(session, task_id, project_id=project_id, lock=True)
    if task.status in {ProductionTaskStatus.SUCCEEDED.value, ProductionTaskStatus.CANCELLED.value}:
        raise ApiError(409, "TASK_INVALID_TRANSITION", "任务已处于终态")
    now = utcnow()
    task.cancel_requested_at = now
    active_attempt = None
    if task.current_attempt_id is not None:
        active_attempt = await session.scalar(
            select(ProductionTaskAttempt)
            .where(
                ProductionTaskAttempt.id == task.current_attempt_id,
                ProductionTaskAttempt.task_id == task.id,
            )
            .with_for_update()
        )
        if active_attempt is not None and active_attempt.status in {
            ProductionAttemptStatus.CREATED.value,
            ProductionAttemptStatus.RUNNING.value,
        }:
            active_attempt.status = ProductionAttemptStatus.CANCELLED.value
            active_attempt.cancel_requested_at = now
            active_attempt.finished_at = now
            active_attempt.lease_expires_at = None
            active_attempt.updated_at = now
    await transition_task(
        session,
        task,
        ProductionTaskStatus.CANCELLED,
        event_type="task.cancel_requested",
        payload={
            "attempt_id": str(active_attempt.id) if active_attempt else None,
            "external_side_effect_cancelled": False,
        },
        actor_ref=actor_ref,
    )
    task.finished_at = now
    task.current_attempt_id = None
    await session.flush()
    await reconcile_downstream_tasks(session, task, actor_ref=actor_ref)
    return task


async def retry_task(
    session: AsyncSession,
    task_id: UUID,
    *,
    project_id: UUID,
    actor_ref: str = "development-user",
    deadline_at: datetime | None = None,
) -> ProductionTask:
    task = await get_task_or_404(session, task_id, project_id=project_id, lock=True)
    if task.status != ProductionTaskStatus.FAILED.value:
        raise ApiError(409, "TASK_INVALID_TRANSITION", "只有 FAILED 任务可以重试")
    attempt_count = int(
        await session.scalar(
            select(func.coalesce(func.max(ProductionTaskAttempt.attempt_no), 0)).where(
                ProductionTaskAttempt.task_id == task.id
            )
        )
        or 0
    )
    if attempt_count >= task.max_attempts:
        raise ApiError(409, "TASK_MAX_ATTEMPTS_EXCEEDED", "任务尝试次数已耗尽")
    task.current_attempt_id = None
    task.available_at = utcnow() + timedelta(seconds=1)
    task.finished_at = None
    if deadline_at is not None:
        task.deadline_at = deadline_at
    elif task.deadline_at is not None and task.deadline_at <= utcnow():
        task.deadline_at = utcnow() + timedelta(seconds=task.timeout_seconds)
    await transition_task(
        session,
        task,
        ProductionTaskStatus.QUEUED,
        event_type="task.retry_queued",
        actor_ref=actor_ref,
    )
    return task


async def claim_next_task(
    session: AsyncSession,
    *,
    project_id: UUID | None,
    executor_key: str,
    executor_version: int = 1,
    lease_seconds: int = 120,
    task_types: frozenset[str] | set[str] | None = None,
    lease_owner: str | None = None,
    backoff_seconds: float = 0,
) -> ProductionTask | None:
    if project_id is not None:
        await get_project_or_404(session, project_id)
    now = utcnow()
    owner = (lease_owner or executor_key)[:160]
    excluded_ids: set[UUID] = set()
    recovering = False
    task: ProductionTask | None = None
    for _ in range(100):
        candidate = (
            select(ProductionTask)
            .join(Project, Project.id == ProductionTask.project_id)
            .where(
                Project.deleted_at.is_(None),
                ProductionTask.status == ProductionTaskStatus.QUEUED.value,
                ProductionTask.available_at <= now,
            )
        )
        if project_id is not None:
            candidate = candidate.where(ProductionTask.project_id == project_id)
        if task_types:
            candidate = candidate.where(ProductionTask.task_type.in_(task_types))
        if excluded_ids:
            candidate = candidate.where(ProductionTask.id.notin_(excluded_ids))
        task = await session.scalar(
            candidate.order_by(
                ProductionTask.priority.desc(),
                ProductionTask.created_at.asc(),
            )
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if task is not None:
            if await _sync_task_blockers(session, task, actor_ref=owner):
                break
            excluded_ids.add(task.id)
            task = None
    if task is None:
        candidate = (
            select(ProductionTask)
            .join(Project, Project.id == ProductionTask.project_id)
            .where(
                Project.deleted_at.is_(None),
                ProductionTask.status == ProductionTaskStatus.RUNNING.value,
                ProductionTask.current_attempt_id.in_(
                    select(ProductionTaskAttempt.id).where(
                        ProductionTaskAttempt.status == ProductionAttemptStatus.RUNNING.value,
                        ProductionTaskAttempt.lease_expires_at < now,
                    )
                ),
            )
        )
        if project_id is not None:
            candidate = candidate.where(ProductionTask.project_id == project_id)
        if task_types:
            candidate = candidate.where(ProductionTask.task_type.in_(task_types))
        task = await session.scalar(
            candidate.order_by(
                ProductionTask.priority.desc(),
                ProductionTask.created_at.asc(),
            )
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        recovering = task is not None
    if task is None:
        return None
    if task.deadline_at is not None and task.deadline_at <= now:
        if task.current_attempt_id is not None:
            expired_attempt = await session.scalar(
                select(ProductionTaskAttempt)
                .where(
                    ProductionTaskAttempt.id == task.current_attempt_id,
                    ProductionTaskAttempt.task_id == task.id,
                )
                .with_for_update()
            )
            if expired_attempt is not None:
                expired_attempt.status = ProductionAttemptStatus.FAILED.value
                expired_attempt.error_code = "TASK_TIMEOUT"
                expired_attempt.error_summary = "任务 deadline 已超过"
                expired_attempt.finished_at = now
                expired_attempt.lease_expires_at = None
                expired_attempt.updated_at = now
        await transition_task(
            session,
            task,
            ProductionTaskStatus.FAILED,
            event_type="task.timeout",
            payload={
                "error_code": "TASK_TIMEOUT",
                "error_summary": "任务 deadline 已超过",
                "attempt_id": str(task.current_attempt_id) if task.current_attempt_id else None,
            },
            actor_ref=owner,
        )
        await reconcile_downstream_tasks(session, task, actor_ref=owner)
        return None
    if recovering and task.current_attempt_id is not None:
        expired_attempt = await session.scalar(
            select(ProductionTaskAttempt)
            .where(
                ProductionTaskAttempt.id == task.current_attempt_id,
                ProductionTaskAttempt.task_id == task.id,
            )
            .with_for_update()
        )
        if expired_attempt is not None:
            expired_attempt.status = ProductionAttemptStatus.FAILED.value
            expired_attempt.error_code = "TASK_LEASE_EXPIRED"
            expired_attempt.error_summary = "任务 lease 过期，由新的 Worker 接管"
            expired_attempt.finished_at = now
            expired_attempt.lease_expires_at = None
            expired_attempt.updated_at = now
            await session.flush()
    previous_attempts = int(
        await session.scalar(
            select(func.coalesce(func.max(ProductionTaskAttempt.attempt_no), 0)).where(
                ProductionTaskAttempt.task_id == task.id
            )
        )
        or 0
    )
    if previous_attempts >= task.max_attempts:
        if task.status in {
            ProductionTaskStatus.RUNNING.value,
            ProductionTaskStatus.QUEUED.value,
        }:
            await transition_task(
                session,
                task,
                ProductionTaskStatus.FAILED,
                event_type="task.max_attempts_exceeded",
                payload={
                    "error_code": "TASK_MAX_ATTEMPTS_EXCEEDED",
                    "error_summary": "任务尝试次数已耗尽",
                },
                actor_ref=owner,
            )
            task.finished_at = now
            task.current_attempt_id = None
            await reconcile_downstream_tasks(session, task, actor_ref=owner)
        return None
    if recovering and backoff_seconds > 0:
        try:
            validate_task_transition(task.status, ProductionTaskStatus.QUEUED)
        except ValueError as exc:
            raise ApiError(409, "TASK_INVALID_TRANSITION", "任务状态转换非法") from exc
        task.status = ProductionTaskStatus.QUEUED.value
        task.current_attempt_id = None
        task.revision += 1
        task.available_at = now + timedelta(seconds=backoff_seconds)
        await append_task_event(
            session,
            task,
            "task.lease_backoff",
            {
                "previous_status": ProductionTaskStatus.RUNNING.value,
                "status": ProductionTaskStatus.QUEUED.value,
                "available_at": task.available_at.isoformat(),
            },
            actor_ref=owner,
        )
        await session.flush()
        return None
    next_attempt_no = (
        int(
            await session.scalar(
                select(func.coalesce(func.max(ProductionTaskAttempt.attempt_no), 0)).where(
                    ProductionTaskAttempt.task_id == task.id
                )
            )
            or 0
        )
        + 1
    )
    attempt = ProductionTaskAttempt(
        organization_id=task.organization_id,
        project_id=task.project_id,
        task_id=task.id,
        attempt_no=next_attempt_no,
        status=ProductionAttemptStatus.RUNNING.value,
        executor_key=(
            task.task_type
            if task.task_type in TASK_TYPES and task.task_type != "GENERIC"
            else executor_key[:120]
        ),
        executor_version=executor_version,
        lease_owner=owner,
        lease_expires_at=now + timedelta(seconds=lease_seconds),
        heartbeat_at=now,
        started_at=now,
    )
    session.add(attempt)
    await session.flush()
    task.current_attempt_id = attempt.id
    task.started_at = task.started_at or now
    if recovering:
        task.revision += 1
        await append_task_event(
            session,
            task,
            "task.lease_recovered",
            {
                "attempt_id": str(attempt.id),
                "attempt_no": attempt.attempt_no,
                "executor_key": executor_key[:120],
            },
            actor_ref=owner,
        )
    else:
        await transition_task(
            session,
            task,
            ProductionTaskStatus.RUNNING,
            event_type="task.claimed",
            payload={
                "attempt_id": str(attempt.id),
                "attempt_no": attempt.attempt_no,
                "executor_key": executor_key[:120],
            },
            actor_ref=owner,
        )
    return task


async def heartbeat_attempt(
    session: AsyncSession,
    *,
    task_id: UUID,
    attempt_id: UUID,
    project_id: UUID,
    lease_owner: str,
    lease_seconds: int = 120,
) -> ProductionTaskAttempt:
    task = await get_task_or_404(session, task_id, project_id=project_id, lock=True)
    attempt = await session.scalar(
        select(ProductionTaskAttempt)
        .where(
            ProductionTaskAttempt.id == attempt_id,
            ProductionTaskAttempt.task_id == task.id,
            ProductionTaskAttempt.status == ProductionAttemptStatus.RUNNING.value,
        )
        .with_for_update()
    )
    now = utcnow()
    if (
        task.current_attempt_id != attempt_id
        or attempt is None
        or attempt.lease_owner != lease_owner
        or attempt.lease_expires_at is None
        or attempt.lease_expires_at < now
    ):
        raise ApiError(409, "TASK_LEASE_LOST", "任务 lease 已失效")
    attempt.heartbeat_at = now
    attempt.lease_expires_at = now + timedelta(seconds=lease_seconds)
    attempt.updated_at = now
    await session.flush()
    return attempt


async def update_attempt_checkpoint(
    session: AsyncSession,
    *,
    task_id: UUID,
    attempt_id: UUID,
    project_id: UUID,
    lease_owner: str,
    checkpoint: dict[str, object],
    checkpoint_schema_version: int = 1,
) -> ProductionTaskAttempt:
    attempt = await heartbeat_attempt(
        session,
        task_id=task_id,
        attempt_id=attempt_id,
        project_id=project_id,
        lease_owner=lease_owner,
    )
    if len(canonical_json(checkpoint).encode("utf-8")) > MAX_JSON_BYTES:
        raise ApiError(400, "TASK_CHECKPOINT_INVALID", "任务 checkpoint 无效")
    attempt.checkpoint = checkpoint
    attempt.checkpoint_schema_version = checkpoint_schema_version
    attempt.updated_at = utcnow()
    await session.flush()
    return attempt


async def record_attempt_checkpoint(
    session: AsyncSession,
    *,
    task_id: UUID,
    attempt_id: UUID,
    project_id: UUID,
    lease_owner: str,
    phase: str,
    state: dict[str, object],
    checkpoint_schema_version: int = 1,
) -> ProductionTaskCheckpoint:
    attempt = await heartbeat_attempt(
        session,
        task_id=task_id,
        attempt_id=attempt_id,
        project_id=project_id,
        lease_owner=lease_owner,
    )
    if len(canonical_json(state).encode("utf-8")) > MAX_JSON_BYTES:
        raise ApiError(400, "TASK_CHECKPOINT_INVALID", "任务 checkpoint 过大")
    seq = (
        int(
            await session.scalar(
                select(func.coalesce(func.max(ProductionTaskCheckpoint.seq), 0)).where(
                    ProductionTaskCheckpoint.attempt_id == attempt.id
                )
            )
            or 0
        )
        + 1
    )
    checkpoint = ProductionTaskCheckpoint(
        organization_id=attempt.organization_id,
        project_id=attempt.project_id,
        task_id=attempt.task_id,
        attempt_id=attempt.id,
        seq=seq,
        phase=phase[:80],
        state=state,
        checkpoint_schema_version=checkpoint_schema_version,
        state_digest=content_digest(state),
    )
    session.add(checkpoint)
    attempt.checkpoint = state
    attempt.checkpoint_schema_version = checkpoint_schema_version
    attempt.updated_at = utcnow()
    await session.flush()
    return checkpoint


async def latest_checkpoint(
    session: AsyncSession,
    attempt_id: UUID,
) -> ProductionTaskCheckpoint | None:
    return await session.scalar(
        select(ProductionTaskCheckpoint)
        .where(ProductionTaskCheckpoint.attempt_id == attempt_id)
        .order_by(ProductionTaskCheckpoint.seq.desc())
        .limit(1)
    )


async def complete_task_attempt(
    session: AsyncSession,
    *,
    task_id: UUID,
    attempt_id: UUID,
    project_id: UUID,
    lease_owner: str,
    output_digest: str,
    result: dict[str, object],
    input_tokens: int = 0,
    output_tokens: int = 0,
    actor_ref: str = "production-worker",
) -> ProductionTask:
    task = await get_task_or_404(session, task_id, project_id=project_id, lock=True)
    attempt = await session.scalar(
        select(ProductionTaskAttempt)
        .where(
            ProductionTaskAttempt.id == attempt_id,
            ProductionTaskAttempt.task_id == task.id,
            ProductionTaskAttempt.status == ProductionAttemptStatus.RUNNING.value,
        )
        .with_for_update()
    )
    now = utcnow()
    if (
        attempt is None
        or task.current_attempt_id != attempt.id
        or attempt.lease_owner != lease_owner
        or attempt.lease_expires_at is None
        or attempt.lease_expires_at < now
        or task.status != ProductionTaskStatus.RUNNING.value
    ):
        raise ApiError(409, "TASK_LEASE_LOST", "任务 lease 已失效")
    attempt.status = ProductionAttemptStatus.SUCCEEDED.value
    attempt.output_digest = output_digest
    attempt.input_tokens = input_tokens
    attempt.output_tokens = output_tokens
    attempt.finished_at = now
    attempt.lease_expires_at = None
    attempt.updated_at = now
    await transition_task(
        session,
        task,
        ProductionTaskStatus.SUCCEEDED,
        event_type="task.succeeded",
        payload={
            "attempt_id": str(attempt.id),
            "attempt_no": attempt.attempt_no,
            "output_digest": output_digest,
            "result": result,
        },
        actor_ref=actor_ref,
    )
    task.current_attempt_id = attempt.id
    task.output_digest = output_digest
    task.input_tokens = input_tokens
    task.output_tokens = output_tokens
    task.finished_at = now
    await session.flush()
    await reconcile_downstream_tasks(session, task, actor_ref=actor_ref)
    return task


async def fail_task_attempt(
    session: AsyncSession,
    *,
    task_id: UUID,
    attempt_id: UUID,
    project_id: UUID,
    lease_owner: str,
    error_code: str,
    error_summary: str,
    actor_ref: str = "production-worker",
) -> ProductionTask:
    task = await get_task_or_404(session, task_id, project_id=project_id, lock=True)
    attempt = await session.scalar(
        select(ProductionTaskAttempt)
        .where(
            ProductionTaskAttempt.id == attempt_id,
            ProductionTaskAttempt.task_id == task.id,
            ProductionTaskAttempt.status == ProductionAttemptStatus.RUNNING.value,
        )
        .with_for_update()
    )
    now = utcnow()
    if attempt is not None and attempt.lease_owner == lease_owner:
        attempt.status = ProductionAttemptStatus.FAILED.value
        attempt.error_code = error_code[:120]
        attempt.error_summary = error_summary[:500]
        attempt.finished_at = now
        attempt.lease_expires_at = None
        attempt.updated_at = now
    if task.status == ProductionTaskStatus.RUNNING.value:
        await transition_task(
            session,
            task,
            ProductionTaskStatus.FAILED,
            event_type="task.failed",
            payload={
                "error_code": error_code[:120],
                "error_summary": error_summary[:500],
                "attempt_id": str(attempt.id) if attempt else str(attempt_id),
            },
            actor_ref=actor_ref,
        )
        task.finished_at = now
        task.current_attempt_id = attempt.id if attempt else task.current_attempt_id
        await session.flush()
        await reconcile_downstream_tasks(session, task, actor_ref=actor_ref)
    return task


async def release_worker_attempt(
    session: AsyncSession,
    *,
    task_id: UUID,
    attempt_id: UUID,
    project_id: UUID,
    lease_owner: str,
    reason: str = "Worker 正常停止",
) -> ProductionTask:
    task = await get_task_or_404(session, task_id, project_id=project_id, lock=True)
    attempt = await session.scalar(
        select(ProductionTaskAttempt)
        .where(
            ProductionTaskAttempt.id == attempt_id,
            ProductionTaskAttempt.task_id == task.id,
            ProductionTaskAttempt.status == ProductionAttemptStatus.RUNNING.value,
        )
        .with_for_update()
    )
    now = utcnow()
    if attempt is None or attempt.lease_owner != lease_owner:
        raise ApiError(409, "TASK_LEASE_LOST", "任务 lease 已失效")
    attempt.status = ProductionAttemptStatus.FAILED.value
    attempt.error_code = "WORKER_STOPPED"
    attempt.error_summary = reason[:500]
    attempt.finished_at = now
    attempt.lease_expires_at = None
    attempt.updated_at = now
    if task.status == ProductionTaskStatus.RUNNING.value:
        await transition_task(
            session,
            task,
            ProductionTaskStatus.QUEUED,
            event_type="task.worker_released",
            payload={"attempt_id": str(attempt.id), "reason": reason[:500]},
            actor_ref=lease_owner,
        )
        task.current_attempt_id = None
        task.available_at = now
    await session.flush()
    return task


async def expire_task_deadlines(
    session: AsyncSession,
    *,
    project_id: UUID | None = None,
) -> int:
    now = utcnow()
    statement = select(ProductionTask).where(
        ProductionTask.status.in_(
            [
                ProductionTaskStatus.QUEUED.value,
                ProductionTaskStatus.RUNNING.value,
                ProductionTaskStatus.BLOCKED.value,
            ]
        ),
        ProductionTask.deadline_at.is_not(None),
        ProductionTask.deadline_at <= now,
    )
    if project_id is not None:
        statement = statement.where(ProductionTask.project_id == project_id)
    tasks = list((await session.scalars(statement.with_for_update(skip_locked=True))).all())
    for task in tasks:
        if task.current_attempt_id is not None:
            attempt = await session.scalar(
                select(ProductionTaskAttempt)
                .where(
                    ProductionTaskAttempt.id == task.current_attempt_id,
                    ProductionTaskAttempt.task_id == task.id,
                    ProductionTaskAttempt.status == ProductionAttemptStatus.RUNNING.value,
                )
                .with_for_update()
            )
            if attempt is not None:
                attempt.status = ProductionAttemptStatus.FAILED.value
                attempt.error_code = "TASK_TIMEOUT"
                attempt.error_summary = "任务 deadline 已超过"
                attempt.finished_at = now
                attempt.lease_expires_at = None
                attempt.updated_at = now
        await transition_task(
            session,
            task,
            ProductionTaskStatus.FAILED,
            event_type="task.timeout",
            payload={"error_code": "TASK_TIMEOUT", "error_summary": "任务 deadline 已超过"},
            actor_ref="production-timeout",
        )
        task.finished_at = now
        task.current_attempt_id = None
        await reconcile_downstream_tasks(session, task, actor_ref="production-timeout")
    await session.flush()
    return len(tasks)


async def requeue_blocked_task(
    session: AsyncSession,
    *,
    task_id: UUID,
    project_id: UUID,
    actor_ref: str,
    reason: str,
) -> ProductionTask:
    task = await get_task_or_404(session, task_id, project_id=project_id, lock=True)
    if task.status != ProductionTaskStatus.BLOCKED.value:
        raise ApiError(409, "TASK_INVALID_TRANSITION", "只有 BLOCKED 任务可以手动 requeue")
    if not await _sync_task_blockers(session, task, actor_ref=actor_ref):
        raise ApiError(409, "TASK_BLOCKER_UNMET", "依赖或审批仍未满足，不能 requeue")
    await append_task_event(
        session,
        task,
        "task.manual_requeue",
        {"reason": reason[:500]},
        actor_ref=actor_ref,
    )
    return task


async def release_task_blocker(
    session: AsyncSession,
    *,
    blocker_id: UUID,
    project_id: UUID,
    actor_ref: str,
    reason: str,
) -> ProductionTaskBlocker:
    project = await get_project_or_404(session, project_id)
    blocker = await session.scalar(
        select(ProductionTaskBlocker)
        .where(
            ProductionTaskBlocker.id == blocker_id,
            ProductionTaskBlocker.organization_id == project.organization_id,
            ProductionTaskBlocker.project_id == project_id,
        )
        .with_for_update()
    )
    if blocker is None:
        raise ApiError(404, "TASK_BLOCKER_NOT_FOUND", "任务 blocker 不存在")
    if blocker.status == "RELEASED":
        return blocker
    task = await get_task_or_404(session, blocker.task_id, project_id=project_id, lock=True)
    await _sync_task_blockers(session, task, actor_ref=actor_ref)
    if blocker.status == "ACTIVE":
        raise ApiError(409, "TASK_BLOCKER_UNMET", "依赖仍未满足，不能释放 blocker")
    await append_task_event(
        session,
        task,
        "task.blocker_released_manually",
        {"blocker_id": str(blocker.id), "reason": reason[:500]},
        actor_ref=actor_ref,
    )
    return blocker


async def list_task_attempts(
    session: AsyncSession,
    task_id: UUID,
    project_id: UUID,
) -> list[ProductionTaskAttempt]:
    task = await get_task_or_404(session, task_id, project_id=project_id)
    return list(
        (
            await session.scalars(
                select(ProductionTaskAttempt)
                .where(ProductionTaskAttempt.task_id == task.id)
                .order_by(ProductionTaskAttempt.attempt_no)
            )
        ).all()
    )


async def list_task_dependencies(
    session: AsyncSession,
    task_id: UUID,
    project_id: UUID,
) -> list[ProductionTaskDependency]:
    task = await get_task_or_404(session, task_id, project_id=project_id)
    return list(
        (
            await session.scalars(
                select(ProductionTaskDependency)
                .where(ProductionTaskDependency.task_id == task.id)
                .order_by(ProductionTaskDependency.created_at)
            )
        ).all()
    )


async def list_task_blockers(
    session: AsyncSession,
    task_id: UUID,
    project_id: UUID,
) -> list[ProductionTaskBlocker]:
    task = await get_task_or_404(session, task_id, project_id=project_id)
    return list(
        (
            await session.scalars(
                select(ProductionTaskBlocker)
                .where(ProductionTaskBlocker.task_id == task.id)
                .order_by(ProductionTaskBlocker.computed_at.desc())
            )
        ).all()
    )


async def list_task_checkpoints(
    session: AsyncSession,
    task_id: UUID,
    project_id: UUID,
) -> list[ProductionTaskCheckpoint]:
    task = await get_task_or_404(session, task_id, project_id=project_id)
    return list(
        (
            await session.scalars(
                select(ProductionTaskCheckpoint)
                .where(ProductionTaskCheckpoint.task_id == task.id)
                .order_by(ProductionTaskCheckpoint.created_at, ProductionTaskCheckpoint.seq)
            )
        ).all()
    )


async def add_task_dependency(
    session: AsyncSession,
    *,
    project_id: UUID,
    task_id: UUID,
    depends_on_task_id: UUID,
    dependency_type: TaskDependencyType,
    required: bool = True,
) -> ProductionTaskDependency:
    task = await get_task_or_404(session, task_id, project_id=project_id, lock=True)
    dependency = await get_task_or_404(
        session, depends_on_task_id, project_id=project_id, lock=True
    )
    if task.id == dependency.id:
        raise ApiError(409, "TASK_DEPENDENCY_CYCLE", "任务不能依赖自身")
    edges = list(
        (
            await session.scalars(
                select(ProductionTaskDependency).where(
                    ProductionTaskDependency.organization_id == task.organization_id,
                    ProductionTaskDependency.project_id == project_id,
                )
            )
        ).all()
    )
    graph: dict[UUID, set[UUID]] = {}
    for edge in edges:
        graph.setdefault(edge.depends_on_task_id, set()).add(edge.task_id)
    stack = [task.id]
    visited: set[UUID] = set()
    while stack:
        current = stack.pop()
        if current == dependency.id:
            raise ApiError(409, "TASK_DEPENDENCY_CYCLE", "任务依赖会形成环")
        if current in visited:
            continue
        visited.add(current)
        stack.extend(graph.get(current, set()))
    row = ProductionTaskDependency(
        organization_id=task.organization_id,
        project_id=task.project_id,
        task_id=task.id,
        depends_on_task_id=dependency.id,
        dependency_type=dependency_type.value,
        required=required,
    )
    session.add(row)
    await append_task_event(
        session,
        task,
        "task.dependency_added",
        {
            "depends_on_task_id": str(dependency.id),
            "dependency_type": dependency_type.value,
        },
    )
    await session.flush()
    await _sync_task_blockers(session, task)
    return row


async def reconcile_downstream_tasks(
    session: AsyncSession,
    upstream: ProductionTask,
    *,
    actor_ref: str,
) -> int:
    downstream_ids = list(
        (
            await session.scalars(
                select(ProductionTaskDependency.task_id).where(
                    ProductionTaskDependency.organization_id == upstream.organization_id,
                    ProductionTaskDependency.project_id == upstream.project_id,
                    ProductionTaskDependency.depends_on_task_id == upstream.id,
                )
            )
        ).all()
    )
    changed = 0
    for downstream_id in downstream_ids:
        downstream = await session.scalar(
            select(ProductionTask)
            .where(ProductionTask.id == downstream_id)
            .with_for_update(skip_locked=True)
        )
        if downstream is None or downstream.status not in {
            ProductionTaskStatus.QUEUED.value,
            ProductionTaskStatus.BLOCKED.value,
        }:
            continue
        before = downstream.status
        await _sync_task_blockers(session, downstream, actor_ref=actor_ref)
        if downstream.status != before:
            changed += 1
    return changed


async def link_agent_run_task(
    session: AsyncSession,
    *,
    project_id: UUID,
    agent_run_id: UUID,
    task_id: UUID,
    relation_type: AgentTaskRelation,
) -> AgentRunTaskLink:
    task = await get_task_or_404(session, task_id, project_id=project_id)
    run = await session.scalar(
        select(AgentRun).where(
            AgentRun.id == agent_run_id,
            AgentRun.organization_id == task.organization_id,
            AgentRun.project_id == task.project_id,
        )
    )
    if run is None:
        raise ApiError(404, "AGENT_RUN_NOT_FOUND", "Agent Run 不存在或无权访问")
    existing = await session.scalar(
        select(AgentRunTaskLink).where(
            AgentRunTaskLink.agent_run_id == run.id,
            AgentRunTaskLink.production_task_id == task.id,
            AgentRunTaskLink.relation_type == relation_type.value,
        )
    )
    if existing is not None:
        return existing
    link = AgentRunTaskLink(
        organization_id=task.organization_id,
        project_id=task.project_id,
        agent_run_id=run.id,
        production_task_id=task.id,
        relation_type=relation_type.value,
    )
    session.add(link)
    await session.flush()
    return link
