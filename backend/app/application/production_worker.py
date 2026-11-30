from __future__ import annotations

import asyncio
import logging
import os
import socket
from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import select

from app.application import media_generation, video_generation
from app.application.common import utcnow
from app.application.production_executors import ExecutorError, ExecutorResult, execute_task
from app.application.production_tasks import (
    append_task_event,
    claim_next_task,
    complete_task_attempt,
    expire_task_deadlines,
    fail_task_attempt,
    reconcile_dependencies,
    record_attempt_checkpoint,
    release_worker_attempt,
)
from app.core.config import Settings
from app.core.errors import ApiError
from app.domain.production import (
    PRODUCTION_EXECUTOR_TASK_TYPES,
    ProductionAttemptStatus,
    ProductionTaskStatus,
)
from app.infrastructure.database import Database
from app.infrastructure.database_models import (
    ProductionTask,
    ProductionTaskAttempt,
    ProductionTaskCheckpoint,
)
from app.infrastructure.media_generation_models import MediaGenerationAttempt, MediaGenerationJob
from app.infrastructure.media_providers import SecureImageDownloader
from app.infrastructure.storage import LocalMediaStorage

logger = logging.getLogger(__name__)


class ProductionCancellationSignal:
    def __init__(self) -> None:
        self._event = asyncio.Event()

    def cancel(self) -> None:
        self._event.set()

    def is_cancelled(self) -> bool:
        return self._event.is_set()


class ProductionWorker:
    def __init__(
        self,
        *,
        settings: Settings,
        database: Database,
        image_provider: object | None = None,
        image_downloader: object | None = None,
    ) -> None:
        self.settings = settings
        self.database = database
        self.storage = LocalMediaStorage(settings)
        self.image_provider = image_provider
        self.image_downloader = image_downloader
        self.worker_id = f"{socket.gethostname()}:{os.getpid()}:{uuid4().hex[:8]}"
        self._stop_requested = asyncio.Event()
        self._current_signal: ProductionCancellationSignal | None = None
        self.current_task_id: UUID | None = None
        self.current_attempt_id: UUID | None = None

    def request_stop(self) -> None:
        self._stop_requested.set()
        if self._current_signal is not None:
            self._current_signal.cancel()

    async def run_forever(self) -> None:
        while not self._stop_requested.is_set():
            processed = await self.run_once()
            if not processed:
                try:
                    await asyncio.wait_for(
                        self._stop_requested.wait(),
                        timeout=self.settings.production_worker_poll_seconds,
                    )
                except TimeoutError:
                    pass

    async def run_once(self, *, project_id: UUID | None = None) -> bool:
        await self._expire_deadlines(project_id)
        await self._reconcile_dependencies(project_id)
        task = await self._claim(project_id)
        if task is None:
            return False
        await self.process_claimed(task.id)
        return True

    async def _expire_deadlines(self, project_id: UUID | None) -> None:
        async with self.database.session_factory() as session:
            await expire_task_deadlines(session, project_id=project_id)
            await session.commit()

    async def _reconcile_dependencies(self, project_id: UUID | None) -> None:
        async with self.database.session_factory() as session:
            await reconcile_dependencies(
                session,
                project_id,
                actor_ref=self.worker_id,
            )
            await session.commit()

    async def _claim(self, project_id: UUID | None) -> ProductionTask | None:
        async with self.database.session_factory() as session:
            task = await claim_next_task(
                session,
                project_id=project_id,
                executor_key=self.worker_id,
                lease_owner=self.worker_id,
                executor_version=1,
                lease_seconds=self.settings.production_worker_lease_seconds,
                task_types=PRODUCTION_EXECUTOR_TASK_TYPES,
                backoff_seconds=self.settings.production_worker_backoff_seconds,
            )
            await session.commit()
            if task is not None:
                await session.refresh(task)
            return task

    async def process_claimed(self, task_id: UUID) -> None:
        signal = ProductionCancellationSignal()
        self._current_signal = signal
        async with self.database.session_factory() as session:
            task = await session.scalar(
                select(ProductionTask).where(ProductionTask.id == task_id).with_for_update()
            )
            if task is None or task.current_attempt_id is None:
                return
            attempt_id = task.current_attempt_id
            project_id = task.project_id
            timeout_seconds = task.timeout_seconds
            if task.deadline_at is not None:
                timeout_seconds = max(
                    1,
                    min(
                        timeout_seconds,
                        int((task.deadline_at - utcnow()).total_seconds()),
                    ),
                )
        self.current_task_id = task_id
        self.current_attempt_id = attempt_id
        heartbeat_task = asyncio.create_task(
            self._heartbeat(task_id, attempt_id, project_id, signal)
        )
        try:
            async with asyncio.timeout(timeout_seconds):
                result = await self._execute_or_resume(task_id, attempt_id, project_id)
            if result.already_completed:
                return
            if signal.is_cancelled() or self._stop_requested.is_set():
                await self._release_after_stop(task_id, attempt_id, project_id)
                return
            async with self.database.session_factory() as session:
                await complete_task_attempt(
                    session,
                    task_id=task_id,
                    attempt_id=attempt_id,
                    project_id=project_id,
                    lease_owner=self.worker_id,
                    output_digest=result.output_digest,
                    result=result.summary,
                    actor_ref=self.worker_id,
                )
                await session.commit()
        except TimeoutError:
            await self._fail(task_id, attempt_id, project_id, "TASK_TIMEOUT", "任务执行超时")
        except (ApiError, ExecutorError, ValueError) as exc:
            code = getattr(exc, "code", "TASK_EXECUTOR_FAILED")
            message = getattr(exc, "message", str(exc))
            await self._fail(task_id, attempt_id, project_id, code, message)
        except asyncio.CancelledError:
            await self._release_after_stop(task_id, attempt_id, project_id)
            raise
        except Exception as exc:
            logger.exception(
                "production worker execution failed",
                extra={
                    "task_id": str(task_id),
                    "attempt_id": str(attempt_id),
                    "error_type": type(exc).__name__,
                },
            )
            await self._fail(
                task_id,
                attempt_id,
                project_id,
                "PRODUCTION_WORKER_ERROR",
                f"Worker 执行失败：{type(exc).__name__}",
            )
        finally:
            heartbeat_task.cancel()
            await asyncio.gather(heartbeat_task, return_exceptions=True)
            self._current_signal = None
            self.current_task_id = None
            self.current_attempt_id = None

    async def _execute_or_resume(
        self,
        task_id: UUID,
        attempt_id: UUID,
        project_id: UUID,
    ) -> ExecutorResult:
        async with self.database.session_factory() as session:
            task = await session.get(ProductionTask, task_id)
            if task is None:
                raise ExecutorError("TASK_NOT_FOUND", "任务不存在")
            completed = await session.scalar(
                select(ProductionTaskCheckpoint)
                .where(
                    ProductionTaskCheckpoint.task_id == task_id,
                    ProductionTaskCheckpoint.phase == "executor_completed",
                )
                .order_by(ProductionTaskCheckpoint.created_at.desc())
                .limit(1)
            )
            if (
                completed is not None
                and completed.state.get("input_digest") == task.input_digest
                and isinstance(completed.state.get("summary"), dict)
            ):
                await append_task_event(
                    session,
                    task,
                    "task.checkpoint_resumed",
                    {
                        "checkpoint_id": str(completed.id),
                        "attempt_id": str(attempt_id),
                    },
                    actor_ref=self.worker_id,
                )
                await session.commit()
                return ExecutorResult(dict(completed.state["summary"]))
            await record_attempt_checkpoint(
                session,
                task_id=task_id,
                attempt_id=attempt_id,
                project_id=project_id,
                lease_owner=self.worker_id,
                phase="executor_started",
                state={
                    "task_type": task.task_type,
                    "input_digest": task.input_digest,
                    "target_type": task.target_type,
                    "target_id": str(task.target_id),
                    "target_version_id": (
                        str(task.target_version_id) if task.target_version_id else None
                    ),
                },
            )
            await session.commit()

        async with self.database.session_factory() as session:
            task = await session.get(ProductionTask, task_id)
            if task is None:
                raise ExecutorError("TASK_NOT_FOUND", "任务不存在")
            image_execution = None
            video_execution = None
            if task.task_type == "MEDIA_IMAGE_GENERATE":
                downloader = self.image_downloader or SecureImageDownloader.from_settings(
                    self.settings
                )
                image_execution = media_generation.ImageExecutionContext(
                    task_id=task.id,
                    attempt_id=attempt_id,
                    project_id=project_id,
                    lease_owner=self.worker_id,
                    settings=self.settings,
                    storage=self.storage,
                    provider=self.image_provider,
                    downloader=downloader,
                )
            elif task.task_type == "MEDIA_VIDEO_GENERATE":
                video_execution = video_generation.VideoExecutionContext(
                    task_id=task.id,
                    attempt_id=attempt_id,
                    project_id=project_id,
                    lease_owner=self.worker_id,
                    settings=self.settings,
                    storage=self.storage,
                )
            result = await execute_task(
                session,
                task,
                image_execution=image_execution,
                video_execution=video_execution,
            )
            if result.already_completed:
                return result
            checkpoint_state = {
                "input_digest": task.input_digest,
                "summary": result.summary,
                "output_digest": result.output_digest,
            }
            await record_attempt_checkpoint(
                session,
                task_id=task_id,
                attempt_id=attempt_id,
                project_id=project_id,
                lease_owner=self.worker_id,
                phase="executor_completed",
                state=checkpoint_state,
            )
            await append_task_event(
                session,
                task,
                "task.executor_completed",
                {
                    "executor": task.task_type,
                    "output_digest": result.output_digest,
                    "summary": result.summary,
                },
                actor_ref=self.worker_id,
            )
            await session.commit()
        return result

    async def _heartbeat(
        self,
        task_id: UUID,
        attempt_id: UUID,
        project_id: UUID,
        signal: ProductionCancellationSignal,
    ) -> None:
        while True:
            await asyncio.sleep(self.settings.production_worker_heartbeat_seconds)
            async with self.database.session_factory() as session:
                task = await session.scalar(
                    select(ProductionTask).where(ProductionTask.id == task_id).with_for_update()
                )
                attempt = await session.scalar(
                    select(ProductionTaskAttempt)
                    .where(
                        ProductionTaskAttempt.id == attempt_id,
                        ProductionTaskAttempt.task_id == task_id,
                    )
                    .with_for_update()
                )
                if task is None or attempt is None:
                    signal.cancel()
                    return
                now = utcnow()
                if (
                    task.status != ProductionTaskStatus.RUNNING.value
                    or task.current_attempt_id != attempt_id
                    or task.cancel_requested_at is not None
                    or (task.deadline_at is not None and task.deadline_at <= now)
                    or attempt.status != ProductionAttemptStatus.RUNNING.value
                    or attempt.lease_owner != self.worker_id
                    or attempt.lease_expires_at is None
                    or attempt.lease_expires_at < now
                ):
                    signal.cancel()
                    return
                attempt.heartbeat_at = now
                attempt.lease_expires_at = now + timedelta(
                    seconds=self.settings.production_worker_lease_seconds
                )
                attempt.updated_at = now
                await session.commit()

    async def _release_after_stop(
        self,
        task_id: UUID,
        attempt_id: UUID,
        project_id: UUID,
    ) -> None:
        try:
            async with self.database.session_factory() as session:
                await release_worker_attempt(
                    session,
                    task_id=task_id,
                    attempt_id=attempt_id,
                    project_id=project_id,
                    lease_owner=self.worker_id,
                    reason="Production Worker 正常停止",
                )
                await session.commit()
        except Exception:
            pass

    async def _fail(
        self,
        task_id: UUID,
        attempt_id: UUID,
        project_id: UUID,
        code: str,
        message: str,
    ) -> None:
        async with self.database.session_factory() as session:
            await fail_task_attempt(
                session,
                task_id=task_id,
                attempt_id=attempt_id,
                project_id=project_id,
                lease_owner=self.worker_id,
                error_code=code,
                error_summary=message,
                actor_ref=self.worker_id,
            )
            job = await session.scalar(
                select(MediaGenerationJob)
                .where(
                    MediaGenerationJob.production_task_id == task_id,
                    MediaGenerationJob.project_id == project_id,
                )
                .with_for_update()
            )
            if job is not None and job.status not in {
                "SUCCEEDED",
                "SIMULATED_SUCCEEDED",
                "DOWNLOAD_FAILED",
                "TIMED_OUT",
                "CANCELLED",
            }:
                timed_out = code == "TASK_TIMEOUT"
                job.status = "TIMED_OUT" if job.media_type == "VIDEO" and timed_out else "FAILED"
                job.error_class = "SIMULATION" if job.media_type == "VIDEO" else "WORKER"
                job.error_code = code[:120]
                job.error_summary = message[:500]
                job.completed_at = utcnow()
                job.revision += 1
                attempt = await session.scalar(
                    select(MediaGenerationAttempt)
                    .where(MediaGenerationAttempt.job_id == job.id)
                    .order_by(MediaGenerationAttempt.attempt_no.desc())
                    .limit(1)
                    .with_for_update()
                )
                if attempt is not None:
                    attempt.status = (
                        "TIMED_OUT" if job.media_type == "VIDEO" and timed_out else "FAILED"
                    )
                    attempt.error_class = job.error_class
                    attempt.error_code = code[:120]
                    attempt.error_summary = message[:500]
                    attempt.finished_at = utcnow()
            await session.commit()
