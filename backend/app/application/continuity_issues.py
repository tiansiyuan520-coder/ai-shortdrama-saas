from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.common import get_project_or_404
from app.application.version_governance import (
    resolve_reference_source,
    resolve_version_target,
)
from app.core.errors import ApiError
from app.infrastructure.database_models import Asset, Episode
from app.infrastructure.production_governance_models import (
    ContinuityIssue,
    ContinuityIssueEvent,
    ContinuityIssueEvidenceRef,
)
from app.infrastructure.production_storyboard_models import Scene, Shot
from app.schemas.governance import (
    ContinuityEventRead,
    ContinuityIssueCreate,
    ContinuityIssueRead,
    ContinuityStatusChange,
    ReviewEvidenceRead,
)


async def get_issue_or_404(
    session: AsyncSession,
    issue_id: UUID,
    project_id: UUID,
    *,
    lock: bool = False,
) -> ContinuityIssue:
    await get_project_or_404(session, project_id)
    statement = select(ContinuityIssue).where(
        ContinuityIssue.id == issue_id,
        ContinuityIssue.project_id == project_id,
    )
    if lock:
        statement = statement.with_for_update()
    issue = await session.scalar(statement)
    if issue is None:
        raise ApiError(404, "CONTINUITY_ISSUE_NOT_FOUND", "连续性问题不存在")
    return issue


async def _validate_scope(
    session: AsyncSession,
    project_id: UUID,
    payload: ContinuityIssueCreate,
) -> None:
    checks = (
        (Episode, "id", payload.episode_id),
        (Scene, "id", payload.scene_id),
        (Shot, "id", payload.shot_id),
        (Asset, "id", payload.asset_id),
    )
    for model, column_name, value in checks:
        if value is None:
            continue
        row = await session.scalar(
            select(model).where(
                getattr(model, column_name) == value,
                model.project_id == project_id,
            )
        )
        if row is None:
            raise ApiError(404, "CONTINUITY_SCOPE_NOT_FOUND", "连续性问题范围不存在")
        if model is Scene and payload.episode_id is not None:
            if row.episode_id != payload.episode_id:
                raise ApiError(
                    422,
                    "CONTINUITY_SCOPE_MISMATCH",
                    "场景不属于指定分集",
                )
        if model is Shot:
            if payload.episode_id is not None and row.episode_id != payload.episode_id:
                raise ApiError(
                    422,
                    "CONTINUITY_SCOPE_MISMATCH",
                    "镜头不属于指定分集",
                )
            if payload.scene_id is not None and row.scene_id != payload.scene_id:
                raise ApiError(
                    422,
                    "CONTINUITY_SCOPE_MISMATCH",
                    "镜头不属于指定场景",
                )
    if payload.source_version_id and payload.source_version_type:
        await resolve_version_target(
            session,
            project_id,
            payload.source_version_type,
            payload.source_version_id,
        )
    if payload.downstream_version_id and payload.downstream_version_type:
        await resolve_version_target(
            session,
            project_id,
            payload.downstream_version_type,
            payload.downstream_version_id,
        )


async def create_issue(
    session: AsyncSession,
    project_id: UUID,
    payload: ContinuityIssueCreate,
) -> ContinuityIssueRead:
    project = await get_project_or_404(session, project_id)
    await _validate_scope(session, project_id, payload)
    issue = ContinuityIssue(
        id=uuid4(),
        organization_id=project.organization_id,
        project_id=project_id,
        episode_id=payload.episode_id,
        scene_id=payload.scene_id,
        shot_id=payload.shot_id,
        asset_id=payload.asset_id,
        issue_type=payload.issue_type,
        severity=payload.severity,
        description=payload.description,
        status="OPEN",
        source_version_type=payload.source_version_type,
        source_version_id=payload.source_version_id,
        downstream_version_type=payload.downstream_version_type,
        downstream_version_id=payload.downstream_version_id,
    )
    session.add(issue)
    await session.flush()
    for ref in payload.evidence:
        stable_id, version_id, digest = await resolve_reference_source(
            session,
            project_id,
            ref.source_type,
            ref.source_id,
            ref.source_version_id,
        )
        session.add(
            ContinuityIssueEvidenceRef(
                organization_id=project.organization_id,
                project_id=project_id,
                issue_id=issue.id,
                source_type=ref.source_type,
                source_id=stable_id,
                source_version_id=version_id,
                source_content_digest=digest,
                role=ref.role,
                ordinal=ref.ordinal,
            )
        )
    session.add(
        ContinuityIssueEvent(
            organization_id=project.organization_id,
            project_id=project_id,
            issue_id=issue.id,
            seq=1,
            previous_status=None,
            status="OPEN",
            actor_ref="development-user",
            note="Issue created",
        )
    )
    await session.flush()
    await session.refresh(issue)
    return await issue_read(session, issue)


async def issue_read(
    session: AsyncSession,
    issue: ContinuityIssue,
) -> ContinuityIssueRead:
    rows = list(
        (
            await session.scalars(
                select(ContinuityIssueEvidenceRef)
                .where(ContinuityIssueEvidenceRef.issue_id == issue.id)
                .order_by(ContinuityIssueEvidenceRef.ordinal)
            )
        ).all()
    )
    return ContinuityIssueRead(
        **{
            field: getattr(issue, field)
            for field in ContinuityIssueRead.model_fields
            if field != "evidence"
        },
        evidence=[
            ReviewEvidenceRead(
                source_type=row.source_type,
                source_id=row.source_id,
                source_version_id=row.source_version_id,
                role=row.role,
                ordinal=row.ordinal,
                source_content_digest=row.source_content_digest,
            )
            for row in rows
        ],
    )


async def list_issues(
    session: AsyncSession,
    project_id: UUID,
) -> list[ContinuityIssueRead]:
    await get_project_or_404(session, project_id)
    rows = list(
        (
            await session.scalars(
                select(ContinuityIssue)
                .where(ContinuityIssue.project_id == project_id)
                .order_by(ContinuityIssue.created_at.desc())
            )
        ).all()
    )
    return [await issue_read(session, row) for row in rows]


async def change_issue_status(
    session: AsyncSession,
    issue_id: UUID,
    project_id: UUID,
    payload: ContinuityStatusChange,
) -> ContinuityIssueRead:
    issue = await get_issue_or_404(session, issue_id, project_id, lock=True)
    if issue.status == payload.status:
        return await issue_read(session, issue)
    seq = (
        int(
            await session.scalar(
                select(func.coalesce(func.max(ContinuityIssueEvent.seq), 0)).where(
                    ContinuityIssueEvent.issue_id == issue.id
                )
            )
            or 0
        )
        + 1
    )
    previous = issue.status
    issue.status = payload.status
    if payload.status in {"RESOLVED", "WAIVED"}:
        issue.resolved_by = payload.actor_ref
        issue.resolution_note = payload.note
        issue.resolved_at = datetime.now(UTC)
    else:
        issue.resolved_by = None
        issue.resolution_note = None
        issue.resolved_at = None
    session.add(
        ContinuityIssueEvent(
            organization_id=issue.organization_id,
            project_id=project_id,
            issue_id=issue.id,
            seq=seq,
            previous_status=previous,
            status=payload.status,
            actor_ref=payload.actor_ref,
            note=payload.note,
        )
    )
    await session.flush()
    await session.refresh(issue)
    return await issue_read(session, issue)


async def list_issue_events(
    session: AsyncSession,
    issue_id: UUID,
    project_id: UUID,
) -> list[ContinuityEventRead]:
    await get_issue_or_404(session, issue_id, project_id)
    rows = list(
        (
            await session.scalars(
                select(ContinuityIssueEvent)
                .where(ContinuityIssueEvent.issue_id == issue_id)
                .order_by(ContinuityIssueEvent.seq)
            )
        ).all()
    )
    return [ContinuityEventRead.model_validate(row) for row in rows]
