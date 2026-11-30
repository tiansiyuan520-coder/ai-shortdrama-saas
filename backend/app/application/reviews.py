from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.common import get_project_or_404
from app.application.version_governance import (
    active_lock_for_version,
    digest_value,
    resolve_reference_source,
    resolve_version_target,
)
from app.core.errors import ApiError
from app.infrastructure.production_governance_models import (
    ProductionVersionLock,
    ProductionVersionLockEvent,
    ReviewDecision,
    ReviewEvidenceRef,
)
from app.schemas.governance import (
    LockRequest,
    ReviewDecisionCreate,
    ReviewDecisionRead,
    ReviewEvidenceRead,
    UnlockRequest,
    VersionLockRead,
)


async def get_review_or_404(
    session: AsyncSession,
    review_id: UUID,
    project_id: UUID,
) -> ReviewDecision:
    await get_project_or_404(session, project_id)
    review = await session.scalar(
        select(ReviewDecision).where(
            ReviewDecision.id == review_id,
            ReviewDecision.project_id == project_id,
        )
    )
    if review is None:
        raise ApiError(404, "REVIEW_DECISION_NOT_FOUND", "审核决定不存在")
    return review


async def create_review_decision(
    session: AsyncSession,
    project_id: UUID,
    payload: ReviewDecisionCreate,
) -> ReviewDecisionRead:
    project = await get_project_or_404(session, project_id)
    version, target_id, content_digest, basis_digest = await resolve_version_target(
        session,
        project_id,
        payload.target_type,
        payload.target_version_id,
    )
    if target_id != payload.target_id:
        raise ApiError(422, "REVIEW_TARGET_MISMATCH", "目标稳定对象与版本不匹配")
    previous: ReviewDecision | None = None
    if payload.supersedes_review_id:
        previous = await get_review_or_404(session, payload.supersedes_review_id, project_id)
        if (
            previous.target_type != payload.target_type
            or previous.target_id != payload.target_id
            or previous.target_version_id != payload.target_version_id
        ):
            raise ApiError(
                422,
                "REVIEW_SUPERSEDE_MISMATCH",
                "只能 supersede 同目标同版本的审核决定",
            )
        successor = await session.scalar(
            select(ReviewDecision.id).where(
                ReviewDecision.project_id == project_id,
                ReviewDecision.supersedes_review_id == previous.id,
            )
        )
        if successor is not None:
            raise ApiError(
                409,
                "REVIEW_ALREADY_SUPERSEDED",
                "该审核决定已有后继决定，不能再次 supersede",
            )
    resolved_evidence = []
    for ref in payload.evidence:
        stable_id, version_id, digest = await resolve_reference_source(
            session,
            project_id,
            ref.source_type,
            ref.source_id,
            ref.source_version_id,
        )
        resolved_evidence.append(
            {
                **ref.model_dump(mode="json"),
                "source_id": stable_id,
                "source_version_id": version_id,
                "source_content_digest": digest,
            }
        )
    review = ReviewDecision(
        id=uuid4(),
        organization_id=project.organization_id,
        project_id=project_id,
        target_type=payload.target_type,
        target_id=target_id,
        target_version_id=version.id,
        target_content_digest=content_digest,
        target_basis_digest=basis_digest,
        review_type=payload.review_type,
        decision=payload.decision,
        reviewer_ref=payload.reviewer_ref,
        reviewer_role=payload.reviewer_role,
        note=payload.note,
        decided_at=datetime.now(UTC),
        supersedes_review_id=payload.supersedes_review_id,
        extra_evidence=payload.extra_evidence,
        extra_evidence_schema_version=payload.extra_evidence_schema_version,
        extra_evidence_digest=digest_value(payload.extra_evidence),
        created_by=payload.reviewer_ref,
    )
    session.add(review)
    await session.flush()
    for ref in resolved_evidence:
        session.add(
            ReviewEvidenceRef(
                organization_id=project.organization_id,
                project_id=project_id,
                review_id=review.id,
                source_type=ref["source_type"],
                source_id=ref["source_id"],
                source_version_id=ref["source_version_id"],
                source_content_digest=ref["source_content_digest"],
                role=ref["role"],
                ordinal=ref["ordinal"],
            )
        )
    await session.flush()
    return await review_decision_read(session, review)


async def review_decision_read(
    session: AsyncSession,
    review: ReviewDecision,
) -> ReviewDecisionRead:
    evidence = list(
        (
            await session.scalars(
                select(ReviewEvidenceRef)
                .where(ReviewEvidenceRef.review_id == review.id)
                .order_by(ReviewEvidenceRef.ordinal)
            )
        ).all()
    )
    return ReviewDecisionRead(
        **{
            field: getattr(review, field)
            for field in ReviewDecisionRead.model_fields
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
            for row in evidence
        ],
    )


async def list_review_decisions(
    session: AsyncSession,
    project_id: UUID,
    target_type: str | None = None,
    target_id: UUID | None = None,
) -> list[ReviewDecisionRead]:
    await get_project_or_404(session, project_id)
    statement = select(ReviewDecision).where(ReviewDecision.project_id == project_id)
    if target_type is not None:
        statement = statement.where(ReviewDecision.target_type == target_type)
    if target_id is not None:
        statement = statement.where(ReviewDecision.target_id == target_id)
    rows = list((await session.scalars(statement.order_by(ReviewDecision.decided_at.desc()))).all())
    return [await review_decision_read(session, row) for row in rows]


async def lock_review(
    session: AsyncSession,
    review_id: UUID,
    project_id: UUID,
    payload: LockRequest,
) -> VersionLockRead:
    review = await get_review_or_404(session, review_id, project_id)
    successor = await session.scalar(
        select(ReviewDecision.id).where(
            ReviewDecision.project_id == project_id,
            ReviewDecision.supersedes_review_id == review.id,
        )
    )
    if successor is not None:
        raise ApiError(
            409,
            "REVIEW_SUPERSEDED",
            "只能基于目标版本的最新审核决定创建锁",
        )
    if review.decision != "APPROVED":
        raise ApiError(409, "REVIEW_NOT_APPROVED", "只有 APPROVED 决定可以创建锁")
    version, target_id, content_digest, basis_digest = await resolve_version_target(
        session, project_id, review.target_type, review.target_version_id
    )
    if (
        target_id != review.target_id
        or content_digest != review.target_content_digest
        or basis_digest != review.target_basis_digest
    ):
        raise ApiError(409, "REVIEW_DIGEST_MISMATCH", "目标版本摘要已变化，不能锁定")
    existing = await active_lock_for_version(
        session, project_id, review.target_type, review.target_version_id
    )
    if existing is not None:
        raise ApiError(
            409,
            "TARGET_ALREADY_LOCKED",
            "该版本已有有效锁",
            {"lock_id": str(existing.id)},
        )
    lock = ProductionVersionLock(
        organization_id=review.organization_id,
        project_id=project_id,
        target_type=review.target_type,
        target_id=review.target_id,
        target_version_id=review.target_version_id,
        target_content_digest=review.target_content_digest,
        target_basis_digest=review.target_basis_digest,
        review_decision_id=review.id,
        status="ACTIVE",
        locked_by=payload.locked_by,
        lock_reason=payload.reason,
    )
    session.add(lock)
    await session.flush()
    session.add(
        ProductionVersionLockEvent(
            organization_id=review.organization_id,
            project_id=project_id,
            lock_id=lock.id,
            seq=1,
            event_type="LOCKED",
            actor_ref=payload.locked_by,
            note=payload.reason,
        )
    )
    await session.flush()
    return VersionLockRead.model_validate(lock)


async def unlock_version(
    session: AsyncSession,
    lock_id: UUID,
    project_id: UUID,
    payload: UnlockRequest,
) -> VersionLockRead:
    await get_project_or_404(session, project_id)
    lock = await session.scalar(
        select(ProductionVersionLock)
        .where(
            ProductionVersionLock.id == lock_id,
            ProductionVersionLock.project_id == project_id,
        )
        .with_for_update()
    )
    if lock is None:
        raise ApiError(404, "VERSION_LOCK_NOT_FOUND", "版本锁不存在")
    if lock.status != "ACTIVE":
        return VersionLockRead.model_validate(lock)
    seq = (
        int(
            await session.scalar(
                select(func.coalesce(func.max(ProductionVersionLockEvent.seq), 0)).where(
                    ProductionVersionLockEvent.lock_id == lock.id
                )
            )
            or 0
        )
        + 1
    )
    lock.status = "RELEASED"
    lock.released_by = payload.locked_by
    lock.release_reason = payload.reason
    lock.released_at = datetime.now(UTC)
    session.add(
        ProductionVersionLockEvent(
            organization_id=lock.organization_id,
            project_id=project_id,
            lock_id=lock.id,
            seq=seq,
            event_type="RELEASED",
            actor_ref=payload.locked_by,
            note=payload.reason,
        )
    )
    await session.flush()
    return VersionLockRead.model_validate(lock)


async def list_active_locks(
    session: AsyncSession,
    project_id: UUID,
) -> list[VersionLockRead]:
    await get_project_or_404(session, project_id)
    rows = list(
        (
            await session.scalars(
                select(ProductionVersionLock)
                .where(
                    ProductionVersionLock.project_id == project_id,
                    ProductionVersionLock.status == "ACTIVE",
                )
                .order_by(ProductionVersionLock.created_at.desc())
            )
        ).all()
    )
    return [VersionLockRead.model_validate(row) for row in rows]
