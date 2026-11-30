from __future__ import annotations

from difflib import unified_diff
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.authorization import authorize_project, ensure_organization_member
from app.application.common import get_project_or_404
from app.application.production_profiles import ensure_profile
from app.application.structured_scripts import structured_version_read
from app.core.errors import ApiError
from app.domain.version_contract import content_digest
from app.infrastructure.completeness_models import (
    ProjectMembership,
    ProjectTypeConversionEvent,
)
from app.infrastructure.database_models import (
    Asset,
    ProductionTask,
    PromptVersion,
    StructuredScriptVersion,
)
from app.infrastructure.production_governance_models import (
    ArtifactDependencyEdge,
    ArtifactInput,
    ProductionArtifact,
    ProductionArtifactVersion,
    ProductionVersionLock,
    Prompt,
    PromptReferenceSlot,
)
from app.infrastructure.production_storyboard_models import (
    Scene,
    Shot,
    ShotScriptLineRef,
)
from app.infrastructure.style_catalog_models import ProjectStyleSelection
from app.schemas.completeness import (
    ProjectMembershipCreate,
    ProjectMembershipRead,
    ProjectTypeConversionPreview,
    ProjectTypeConversionRead,
    ProjectTypeConversionRequest,
    ScriptImpactSummary,
    ScriptVersionDiffRead,
)


async def _count(session: AsyncSession, model: object, project_id: UUID) -> int:
    return int(
        await session.scalar(
            select(func.count()).select_from(model).where(model.project_id == project_id)  # type: ignore[attr-defined]
        )
        or 0
    )


async def conversion_counts(session: AsyncSession, project_id: UUID) -> dict[str, int]:
    return {
        "assets": await _count(session, Asset, project_id),
        "scenes": await _count(session, Scene, project_id),
        "shots": await _count(session, Shot, project_id),
        "prompts": await _count(session, Prompt, project_id),
        "artifacts": await _count(session, ProductionArtifact, project_id),
        "tasks": await _count(session, ProductionTask, project_id),
        "style_selections": await _count(session, ProjectStyleSelection, project_id),
        "active_locks": int(
            await session.scalar(
                select(func.count())
                .select_from(ProductionVersionLock)
                .where(
                    ProductionVersionLock.project_id == project_id,
                    ProductionVersionLock.status == "ACTIVE",
                )
            )
            or 0
        ),
    }


async def preview_conversion(
    session: AsyncSession,
    project_id: UUID,
    target_type: str,
) -> ProjectTypeConversionPreview:
    if target_type not in {"LIVE_ACTION", "ANIME_2D", "ANIME_3D", "MOTION_COMIC"}:
        raise ApiError(422, "PRODUCTION_TYPE_INVALID", "未知制作类型")
    await get_project_or_404(session, project_id)
    profile = await ensure_profile(session, project=await get_project_or_404(session, project_id))
    counts = await conversion_counts(session, project_id)
    formal = (
        counts["assets"]
        + counts["scenes"]
        + counts["shots"]
        + counts["prompts"]
        + counts["artifacts"]
        + counts["style_selections"]
    )
    blockers: list[str] = []
    if formal:
        blockers.append("项目已有正式制作资料，不能仅修改制作类型")
    if counts["active_locks"]:
        blockers.append("项目存在 ACTIVE 版本锁，必须先走治理流程")
    warnings = [
        "历史对象和稳定 ID 保留；旧专业资料不会自动转换",
        "ANIME_3D 仅结构预研，不可生产",
    ]
    digest = content_digest(
        {
            "project_id": str(project_id),
            "from": profile.production_type,
            "to": target_type,
            "profile_revision": profile.revision,
            "counts": counts,
        }
    )
    return ProjectTypeConversionPreview(
        project_id=project_id,
        current_type=profile.production_type,
        target_type=target_type,  # type: ignore[arg-type]
        profile_revision=profile.revision,
        counts=counts,
        blocked=bool(blockers),
        blockers=blockers,
        warnings=warnings,
        preview_digest=digest,
    )


async def apply_conversion(
    session: AsyncSession,
    project_id: UUID,
    payload: ProjectTypeConversionRequest,
) -> ProjectTypeConversionRead:
    actor = await authorize_project(session, project_id, minimum_role="OWNER")
    project = await get_project_or_404(session, project_id)
    profile = await ensure_profile(session, project)
    await session.execute(
        select(type(profile)).where(type(profile).id == profile.id).with_for_update()
    )
    if profile.revision != payload.base_revision:
        raise ApiError(409, "REVISION_CONFLICT", "项目制作配置已被更新")
    if profile.production_type != payload.expected_current_type:
        raise ApiError(409, "PRODUCTION_TYPE_CONFLICT", "项目制作类型已变化")
    preview = await preview_conversion(session, project_id, payload.target_type)
    if preview.preview_digest != payload.preview_digest:
        raise ApiError(409, "CONVERSION_PREVIEW_STALE", "转换预览已失效")
    if preview.blocked:
        raise ApiError(409, "PRODUCTION_TYPE_CONVERSION_BLOCKED", preview.blockers[0])
    event = ProjectTypeConversionEvent(
        organization_id=project.organization_id,
        project_id=project.id,
        from_type=profile.production_type,
        to_type=payload.target_type,
        actor_ref=actor.user_ref,
        profile_revision=profile.revision + 1,
        preview_digest=preview.preview_digest,
        counts=preview.counts,
    )
    session.add(event)
    profile.production_type = payload.target_type
    profile.generation_route = "STORYBOARD"
    profile.capability_status = "SCHEMA_ONLY" if payload.target_type == "ANIME_3D" else "READY"
    profile.revision += 1
    await session.flush()
    return ProjectTypeConversionRead(
        event_id=event.id,
        project_id=project.id,
        from_type=event.from_type,
        to_type=event.to_type,
        profile_revision=profile.revision,
        counts=event.counts,
        actor_ref=event.actor_ref,
        created_at=event.created_at,
    )


async def list_memberships(session: AsyncSession, project_id: UUID) -> list[ProjectMembershipRead]:
    await authorize_project(session, project_id)
    rows = list(
        (
            await session.scalars(
                select(ProjectMembership)
                .where(ProjectMembership.project_id == project_id)
                .order_by(ProjectMembership.created_at)
            )
        ).all()
    )
    return [ProjectMembershipRead.model_validate(row) for row in rows]


async def add_membership(
    session: AsyncSession,
    project_id: UUID,
    payload: ProjectMembershipCreate,
) -> ProjectMembershipRead:
    await authorize_project(session, project_id, minimum_role="OWNER")
    project = await get_project_or_404(session, project_id)
    existing = await session.scalar(
        select(ProjectMembership).where(
            ProjectMembership.project_id == project.id,
            ProjectMembership.user_ref == payload.user_ref,
        )
    )
    if existing is not None:
        raise ApiError(409, "PROJECT_MEMBERSHIP_EXISTS", "该主体已是项目成员")
    await ensure_organization_member(
        session,
        organization_id=project.organization_id,
        user_ref=payload.user_ref,
    )
    row = ProjectMembership(
        organization_id=project.organization_id,
        project_id=project.id,
        user_ref=payload.user_ref,
        role=payload.role,
        status="ACTIVE",
    )
    session.add(row)
    await session.flush()
    return ProjectMembershipRead.model_validate(row)


async def structured_script_diff(
    session: AsyncSession,
    project_id: UUID,
    from_version_id: UUID,
    to_version_id: UUID,
) -> ScriptVersionDiffRead:
    await get_project_or_404(session, project_id)
    left = await session.get(StructuredScriptVersion, from_version_id)
    right = await session.get(StructuredScriptVersion, to_version_id)
    if (
        left is None
        or right is None
        or left.project_id != project_id
        or right.project_id != project_id
    ):
        raise ApiError(404, "STRUCTURED_SCRIPT_VERSION_NOT_FOUND", "剧本版本不存在")
    if left.structured_script_id != right.structured_script_id:
        raise ApiError(
            422,
            "STRUCTURED_SCRIPT_DIFF_PARENT_MISMATCH",
            "只能比较同一分集的结构化剧本版本",
        )
    left_read = await structured_version_read(session, left)
    right_read = await structured_version_read(session, right)
    left_lines = [
        f"{scene.heading}: {line.text}"
        for scene in left_read.scenes
        for block in scene.blocks
        for line in block.lines
    ]
    right_lines = [
        f"{scene.heading}: {line.text}"
        for scene in right_read.scenes
        for block in scene.blocks
        for line in block.lines
    ]
    diff = list(
        unified_diff(
            left_lines,
            right_lines,
            fromfile=f"v{left.version_no}",
            tofile=f"v{right.version_no}",
            lineterm="",
        )
    )
    impact = await structured_script_impact(
        session,
        project_id,
        from_version_id,
        comparison_version_ids=[to_version_id],
    )
    return ScriptVersionDiffRead(
        from_version_id=left.id,
        to_version_id=right.id,
        unified_diff="\n".join(diff),
        added_lines=sum(1 for line in diff if line.startswith("+") and not line.startswith("+++")),
        removed_lines=sum(
            1 for line in diff if line.startswith("-") and not line.startswith("---")
        ),
        impact=impact,
    )


async def structured_script_impact(
    session: AsyncSession,
    project_id: UUID,
    source_version_id: UUID,
    *,
    comparison_version_ids: list[UUID] | None = None,
) -> ScriptImpactSummary:
    version_ids = [source_version_id, *(comparison_version_ids or [])]
    version_ids = list(dict.fromkeys(version_ids))
    shot_ids = set(
        (
            await session.scalars(
                select(ShotScriptLineRef.shot_id)
                .join(Shot, Shot.id == ShotScriptLineRef.shot_id)
                .where(
                    ShotScriptLineRef.project_id == project_id,
                    ShotScriptLineRef.structured_script_version_id.in_(version_ids),
                    Shot.project_id == project_id,
                )
                .distinct()
            )
        ).all()
    )
    prompt_ids = set(
        (
            await session.scalars(
                select(Prompt.id)
                .join(PromptVersion, PromptVersion.prompt_id == Prompt.id)
                .join(
                    PromptReferenceSlot,
                    PromptReferenceSlot.prompt_version_id == PromptVersion.id,
                )
                .where(
                    Prompt.project_id == project_id,
                    PromptReferenceSlot.project_id == project_id,
                    PromptReferenceSlot.source_type == "STRUCTURED_SCRIPT_VERSION",
                    PromptReferenceSlot.source_version_id.in_(version_ids),
                )
                .distinct()
            )
        ).all()
    )
    direct_artifact_versions = set(
        (
            await session.scalars(
                select(ArtifactInput.artifact_version_id).where(
                    ArtifactInput.project_id == project_id,
                    ArtifactInput.source_type == "STRUCTURED_SCRIPT_VERSION",
                    ArtifactInput.source_version_id.in_(version_ids),
                )
            )
        ).all()
    )
    artifact_ids: set[UUID] = set()
    if direct_artifact_versions:
        artifact_ids.update(
            (
                await session.scalars(
                    select(ProductionArtifactVersion.artifact_id).where(
                        ProductionArtifactVersion.project_id == project_id,
                        ProductionArtifactVersion.id.in_(direct_artifact_versions),
                    )
                )
            ).all()
        )
    direct_edge_versions = set(
        (
            await session.scalars(
                select(ArtifactDependencyEdge.downstream_artifact_version_id).where(
                    ArtifactDependencyEdge.project_id == project_id,
                    ArtifactDependencyEdge.upstream_business_type == "STRUCTURED_SCRIPT_VERSION",
                    ArtifactDependencyEdge.upstream_business_version_id.in_(version_ids),
                )
            )
        ).all()
    )
    if direct_edge_versions:
        artifact_ids.update(
            (
                await session.scalars(
                    select(ProductionArtifactVersion.artifact_id).where(
                        ProductionArtifactVersion.project_id == project_id,
                        ProductionArtifactVersion.id.in_(direct_edge_versions),
                    )
                )
            ).all()
        )

    downstream_artifact_ids: set[UUID] = set()
    frontier = set(direct_artifact_versions) | direct_edge_versions
    visited = set(frontier)
    for _ in range(20):
        if not frontier:
            break
        next_versions = set(
            (
                await session.scalars(
                    select(ArtifactDependencyEdge.downstream_artifact_version_id).where(
                        ArtifactDependencyEdge.project_id == project_id,
                        ArtifactDependencyEdge.upstream_artifact_version_id.in_(frontier),
                    )
                )
            ).all()
        )
        next_versions -= visited
        if not next_versions:
            break
        visited.update(next_versions)
        downstream_artifact_ids.update(
            (
                await session.scalars(
                    select(ProductionArtifactVersion.artifact_id).where(
                        ProductionArtifactVersion.project_id == project_id,
                        ProductionArtifactVersion.id.in_(next_versions),
                    )
                )
            ).all()
        )
        frontier = next_versions

    return ScriptImpactSummary(
        source_version_id=source_version_id,
        shots=len(shot_ids),
        prompts=len(prompt_ids),
        artifacts=len(artifact_ids),
        downstream_artifacts=len(downstream_artifact_ids - artifact_ids),
    )
