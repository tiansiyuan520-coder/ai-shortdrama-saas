from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import artifacts, prompts
from app.application.common import get_project_or_404
from app.application.version_governance import (
    propagate_stale,
    recalculate_current,
    resolve_version_target,
)
from app.domain.production import PRODUCTION_EXECUTOR_TASK_TYPES
from app.domain.version_contract import content_digest
from app.infrastructure.database_models import ProductionTask
from app.infrastructure.production_governance_models import (
    ProductionVersionLock,
    ReviewDecision,
)


class ExecutorError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class ExecutorDefinition:
    key: str
    version: int
    description: str


@dataclass(frozen=True)
class ExecutorResult:
    summary: dict[str, object]

    @property
    def output_digest(self) -> str:
        return content_digest(self.summary)


EXECUTORS = {
    "PROMPT_VALIDATE": ExecutorDefinition(
        key="PROMPT_VALIDATE",
        version=1,
        description="校验 PromptVersion 目标、引用和 content/basis digest",
    ),
    "STALE_PROPAGATE": ExecutorDefinition(
        key="STALE_PROPAGATE",
        version=1,
        description="沿真实依赖边执行幂等 stale 传播",
    ),
    "ARTIFACT_RECURRENCY_CHECK": ExecutorDefinition(
        key="ARTIFACT_RECURRENCY_CHECK",
        version=1,
        description="按当前 Inputs 和依赖边受控重算 Artifact currency",
    ),
    "GOVERNANCE_VALIDATE": ExecutorDefinition(
        key="GOVERNANCE_VALIDATE",
        version=1,
        description="校验 VersionLock、ReviewDecision 与真实目标版本摘要",
    ),
}


async def _validate_version_lock(
    session: AsyncSession,
    project_id: UUID,
    lock_id: UUID,
) -> ExecutorResult:
    lock = await session.scalar(
        select(ProductionVersionLock).where(
            ProductionVersionLock.id == lock_id,
            ProductionVersionLock.project_id == project_id,
        )
    )
    if lock is None:
        raise ExecutorError("VERSION_LOCK_NOT_FOUND", "VersionLock 不存在")
    review = await session.scalar(
        select(ReviewDecision).where(
            ReviewDecision.id == lock.review_decision_id,
            ReviewDecision.project_id == project_id,
        )
    )
    if review is None or review.decision != "APPROVED":
        raise ExecutorError("VERSION_LOCK_REVIEW_INVALID", "锁未绑定有效 APPROVED 审核")
    _, stable_id, content_digest_value, basis_digest_value = await resolve_version_target(
        session,
        project_id,
        lock.target_type,
        lock.target_version_id,
    )
    if (
        stable_id != lock.target_id
        or lock.target_id != review.target_id
        or lock.target_version_id != review.target_version_id
        or lock.target_type != review.target_type
        or content_digest_value != lock.target_content_digest
        or basis_digest_value != lock.target_basis_digest
        or review.target_content_digest != lock.target_content_digest
        or review.target_basis_digest != lock.target_basis_digest
    ):
        raise ExecutorError(
            "VERSION_LOCK_DIGEST_MISMATCH",
            "VersionLock 与目标版本或审核摘要不一致",
        )
    return ExecutorResult(
        {
            "lock_id": str(lock.id),
            "lock_status": lock.status,
            "review_id": str(review.id),
            "target_type": lock.target_type,
            "target_id": str(lock.target_id),
            "target_version_id": str(lock.target_version_id),
            "content_digest": content_digest_value,
            "basis_digest": basis_digest_value,
        }
    )


async def execute_task(
    session: AsyncSession,
    task: ProductionTask,
) -> ExecutorResult:
    definition = EXECUTORS.get(task.task_type)
    if definition is None:
        raise ExecutorError("UNKNOWN_EXECUTOR", "任务类型没有注册真实 Executor")
    await get_project_or_404(session, task.project_id)
    if task.task_type == "PROMPT_VALIDATE":
        if task.target_version_id is None:
            raise ExecutorError("TARGET_VERSION_REQUIRED", "Prompt 校验缺少目标版本")
        summary = await prompts.validate_prompt_version(
            session,
            task.project_id,
            task.target_id,
            task.target_version_id,
        )
        summary.update({"executor": definition.key, "executor_version": definition.version})
        return ExecutorResult(summary)
    if task.task_type == "STALE_PROPAGATE":
        if task.target_version_id is None:
            raise ExecutorError("TARGET_VERSION_REQUIRED", "Stale 传播缺少来源版本")
        _, stable_id, content_digest_value, basis_digest_value = await resolve_version_target(
            session,
            task.project_id,
            task.target_type,
            task.target_version_id,
        )
        if stable_id != task.target_id:
            raise ExecutorError("TARGET_PARENT_MISMATCH", "来源版本不属于任务目标")
        trigger_type = (
            "ARTIFACT_VERSION"
            if task.target_type == "PRODUCTION_ARTIFACT_VERSION"
            else "BUSINESS_VERSION"
        )
        artifacts_updated = await propagate_stale(
            session,
            task.project_id,
            trigger_type=trigger_type,
            source_type=task.target_type,
            source_id=stable_id,
            source_version_id=task.target_version_id,
            actor_ref=f"production-task:{task.id}",
        )
        return ExecutorResult(
            {
                "executor": definition.key,
                "executor_version": definition.version,
                "source_type": task.target_type,
                "source_id": str(stable_id),
                "source_version_id": str(task.target_version_id),
                "source_content_digest": content_digest_value,
                "source_basis_digest": basis_digest_value,
                "stale_artifacts": [
                    {"id": str(item.id), "currency_status": item.currency_status}
                    for item in artifacts_updated
                ],
            }
        )
    if task.task_type == "ARTIFACT_RECURRENCY_CHECK":
        artifact = await artifacts.get_artifact_or_404(session, task.target_id, task.project_id)
        updated = await recalculate_current(
            session,
            artifact.id,
            task.project_id,
            f"production-task:{task.id}",
        )
        return ExecutorResult(
            {
                "executor": definition.key,
                "executor_version": definition.version,
                "artifact_id": str(updated.id),
                "current_version_id": (
                    str(updated.current_version_id)
                    if updated.current_version_id is not None
                    else None
                ),
                "currency_status": updated.currency_status,
            }
        )
    return await _validate_version_lock(session, task.project_id, task.target_id)


def selected_executor(task_type: str) -> ExecutorDefinition | None:
    return EXECUTORS.get(task_type)


assert PRODUCTION_EXECUTOR_TASK_TYPES == frozenset(EXECUTORS)
