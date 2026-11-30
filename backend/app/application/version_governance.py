from __future__ import annotations

import hashlib
from collections.abc import Mapping
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.common import get_media_or_404, get_project_or_404
from app.core.errors import ApiError
from app.domain.version_contract import content_digest
from app.infrastructure.asset_models import (
    AssetVariant,
    AssetVariantVersion,
    AssetVersion,
    CharacterOutfit,
    CharacterOutfitVersion,
    CharacterState,
    CharacterStateVersion,
)
from app.infrastructure.database_models import Asset, Episode, Script
from app.infrastructure.production_governance_models import (
    ArtifactDependencyEdge,
    ArtifactInput,
    ArtifactStaleEvent,
    ProductionArtifact,
    ProductionArtifactVersion,
    ProductionVersionLock,
    Prompt,
    PromptVersion,
)
from app.infrastructure.production_storyboard_models import (
    Scene,
    SceneVersion,
    Shot,
    ShotVersion,
    Storyboard,
    StoryboardVersion,
)
from app.infrastructure.story_models import StructuredScript, StructuredScriptVersion

VERSION_TARGETS: dict[str, tuple[type, str]] = {
    "STRUCTURED_SCRIPT_VERSION": (StructuredScriptVersion, "structured_script_id"),
    "ASSET_VERSION": (AssetVersion, "asset_id"),
    "ASSET_VARIANT_VERSION": (AssetVariantVersion, "variant_id"),
    "CHARACTER_STATE_VERSION": (CharacterStateVersion, "state_id"),
    "CHARACTER_OUTFIT_VERSION": (CharacterOutfitVersion, "outfit_id"),
    "SCENE_VERSION": (SceneVersion, "scene_id"),
    "SHOT_VERSION": (ShotVersion, "shot_id"),
    "STORYBOARD_VERSION": (StoryboardVersion, "storyboard_id"),
    "PROMPT_VERSION": (PromptVersion, "prompt_id"),
    "PRODUCTION_ARTIFACT_VERSION": (ProductionArtifactVersion, "artifact_id"),
}

CURRENT_PARENTS: dict[str, type] = {
    "ASSET_VERSION": Asset,
    "ASSET_VARIANT_VERSION": AssetVariant,
    "CHARACTER_STATE_VERSION": CharacterState,
    "CHARACTER_OUTFIT_VERSION": CharacterOutfit,
    "STRUCTURED_SCRIPT_VERSION": StructuredScript,
    "SCENE_VERSION": Scene,
    "SHOT_VERSION": Shot,
    "STORYBOARD_VERSION": Storyboard,
    "PROMPT_VERSION": Prompt,
    "PRODUCTION_ARTIFACT_VERSION": ProductionArtifact,
}

STABLE_TARGETS: dict[str, tuple[type, str, str | None]] = {
    "SCRIPT": (Script, "id", None),
    "EPISODE": (Episode, "id", None),
    "SCENE": (Scene, "id", "SCENE_VERSION"),
    "SHOT": (Shot, "id", "SHOT_VERSION"),
    "STORYBOARD": (Storyboard, "id", "STORYBOARD_VERSION"),
    "ASSET": (Asset, "id", "ASSET_VERSION"),
    "CHARACTER_STATE": (CharacterState, "id", "CHARACTER_STATE_VERSION"),
    "PROMPT": (Prompt, "id", "PROMPT_VERSION"),
}


def _jsonable(value: object) -> object:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def digest_value(value: object) -> str:
    return content_digest(_jsonable(value))


async def resolve_version_target(
    session: AsyncSession,
    project_id: UUID,
    target_type: str,
    target_version_id: UUID,
) -> tuple[object, UUID, str, str]:
    await get_project_or_404(session, project_id)
    mapping = VERSION_TARGETS.get(target_type)
    if target_type == "MEDIA":
        media = await get_media_or_404(session, target_version_id, project_id)
        return media, media.id, str(media.sha256), str(media.sha256)
    if mapping is None:
        raise ApiError(422, "TARGET_TYPE_UNSUPPORTED", "不支持的目标版本类型")
    model, parent_field = mapping
    version = await session.scalar(
        select(model).where(model.id == target_version_id, model.project_id == project_id)
    )
    if version is None:
        raise ApiError(404, "TARGET_VERSION_NOT_FOUND", "目标版本不存在或无权访问")
    stable_id = getattr(version, parent_field)
    return (
        version,
        stable_id,
        str(version.content_digest),
        str(version.basis_digest),
    )


async def resolve_reference_source(
    session: AsyncSession,
    project_id: UUID,
    source_type: str,
    source_id: UUID,
    source_version_id: UUID | None,
) -> tuple[UUID, UUID, str]:
    if source_type == "MEDIA":
        media = await get_media_or_404(session, source_id, project_id)
        if source_version_id is not None and source_version_id != media.id:
            raise ApiError(422, "MEDIA_REFERENCE_MISMATCH", "Media 版本引用无效")
        return media.id, media.id, media.sha256
    if source_type not in VERSION_TARGETS:
        raise ApiError(422, "REFERENCE_TYPE_UNSUPPORTED", "不支持的引用来源类型")
    if source_version_id is None:
        raise ApiError(422, "REFERENCE_VERSION_REQUIRED", "业务引用必须提供版本 ID")
    version, stable_id, content, _ = await resolve_version_target(
        session,
        project_id,
        source_type,
        source_version_id,
    )
    if stable_id != source_id:
        raise ApiError(422, "REFERENCE_PARENT_MISMATCH", "引用版本不属于指定稳定对象")
    return stable_id, version.id, content


async def resolve_current_source_version(
    session: AsyncSession,
    project_id: UUID,
    source_type: str,
    source_id: UUID,
) -> tuple[UUID, str]:
    if source_type == "MEDIA":
        media = await get_media_or_404(session, source_id, project_id)
        return media.id, media.sha256
    model = CURRENT_PARENTS.get(source_type)
    if model is None:
        raise ApiError(422, "REFERENCE_TYPE_UNSUPPORTED", "不支持的引用来源类型")
    row = await session.scalar(
        select(model).where(model.id == source_id, model.project_id == project_id)
    )
    if row is None:
        raise ApiError(404, "REFERENCE_SOURCE_NOT_FOUND", "引用来源不存在或无权访问")
    version_id = row.current_version_id
    if version_id is None:
        raise ApiError(409, "REFERENCE_CURRENT_REQUIRED", "引用来源缺少 current 版本")
    version, _, content, _ = await resolve_version_target(
        session, project_id, source_type, version_id
    )
    return version.id, content


async def validate_prompt_target(
    session: AsyncSession,
    project_id: UUID,
    target_type: str,
    target_id: UUID,
) -> None:
    if target_type == "ASSET_VERSION":
        await resolve_version_target(session, project_id, target_type, target_id)
        return
    await _get_stable_target(session, project_id, target_type, target_id)


async def validate_artifact_target(
    session: AsyncSession,
    project_id: UUID,
    target_type: str,
    target_id: UUID,
) -> dict[str, object]:
    if target_type == "ASSET_VERSION":
        version, stable_id, content_digest, basis_digest = await resolve_version_target(
            session, project_id, target_type, target_id
        )
        return {
            "target_type": target_type,
            "target_id": str(target_id),
            "target_version_id": str(version.id),
            "target_content_digest": content_digest,
            "target_basis_digest": basis_digest,
            "stable_target_id": str(stable_id),
        }
    row, version_type = await _get_stable_target(
        session, project_id, target_type, target_id, return_version_type=True
    )
    current_version_id = getattr(row, "current_version_id", None)
    snapshot: dict[str, object] = {
        "target_type": target_type,
        "target_id": str(target_id),
        "target_version_id": (str(current_version_id) if current_version_id is not None else None),
    }
    if current_version_id is not None and version_type is not None:
        version, _, content_digest, basis_digest = await resolve_version_target(
            session, project_id, version_type, current_version_id
        )
        snapshot.update(
            {
                "target_version_id": str(version.id),
                "target_content_digest": content_digest,
                "target_basis_digest": basis_digest,
            }
        )
    return snapshot


async def _get_stable_target(
    session: AsyncSession,
    project_id: UUID,
    target_type: str,
    target_id: UUID,
    *,
    return_version_type: bool = False,
) -> object:
    mapping = STABLE_TARGETS.get(target_type)
    if mapping is None:
        raise ApiError(422, "PROMPT_TARGET_TYPE_UNSUPPORTED", "目标类型不受支持")
    model, identity_column, version_type = mapping
    statement = select(model).where(
        getattr(model, identity_column) == target_id,
        model.project_id == project_id,
    )
    if model in {Script, Episode, Asset}:
        statement = statement.where(model.deleted_at.is_(None))
    row = await session.scalar(statement)
    if row is None:
        raise ApiError(404, "PROMPT_TARGET_NOT_FOUND", "Prompt 目标不存在或无权访问")
    if return_version_type:
        return row, version_type
    return row


async def resolve_prompt_target_snapshot(
    session: AsyncSession,
    project_id: UUID,
    target_type: str,
    target_id: UUID,
) -> dict[str, object]:
    await validate_prompt_target(session, project_id, target_type, target_id)
    if target_type == "ASSET_VERSION":
        version, stable_id, content_digest, basis_digest = await resolve_version_target(
            session, project_id, target_type, target_id
        )
        return {
            "target_type": target_type,
            "target_id": str(stable_id),
            "target_version_id": str(version.id),
            "target_content_digest": content_digest,
            "target_basis_digest": basis_digest,
        }
    row, version_type = await _get_stable_target(
        session, project_id, target_type, target_id, return_version_type=True
    )
    current_version_id = getattr(row, "current_version_id", None)
    snapshot: dict[str, object] = {
        "target_type": target_type,
        "target_id": str(target_id),
        "target_version_id": (str(current_version_id) if current_version_id is not None else None),
    }
    if current_version_id is not None and version_type is not None:
        version, _, content_digest, basis_digest = await resolve_version_target(
            session, project_id, version_type, current_version_id
        )
        snapshot.update(
            {
                "target_version_id": str(version.id),
                "target_content_digest": content_digest,
                "target_basis_digest": basis_digest,
            }
        )
    return snapshot


async def active_lock_for_version(
    session: AsyncSession,
    project_id: UUID,
    target_type: str,
    target_version_id: UUID,
) -> ProductionVersionLock | None:
    project = await get_project_or_404(session, project_id)
    return await session.scalar(
        select(ProductionVersionLock).where(
            ProductionVersionLock.organization_id == project.organization_id,
            ProductionVersionLock.project_id == project_id,
            ProductionVersionLock.target_type == target_type,
            ProductionVersionLock.target_version_id == target_version_id,
            ProductionVersionLock.status == "ACTIVE",
        )
    )


async def enforce_current_unlocked(
    session: AsyncSession,
    project_id: UUID,
    target_type: str,
    current_version_id: UUID | None,
) -> None:
    if current_version_id is None:
        return
    lock = await active_lock_for_version(session, project_id, target_type, current_version_id)
    if lock is not None:
        raise ApiError(
            409,
            "CONTENT_LOCKED",
            "当前版本已锁定，必须通过受控审核流程解锁",
            {"lock_id": str(lock.id), "target_version_id": str(current_version_id)},
        )


async def _downstream_edges(
    session: AsyncSession,
    project_id: UUID,
    *,
    trigger_type: str,
    source_type: str,
    source_id: UUID,
    source_version_id: UUID,
) -> list[ArtifactDependencyEdge]:
    statement = select(ArtifactDependencyEdge).where(
        ArtifactDependencyEdge.project_id == project_id
    )
    if trigger_type == "ARTIFACT_VERSION":
        upstream_versions = select(ProductionArtifactVersion.id).where(
            ProductionArtifactVersion.project_id == project_id,
            ProductionArtifactVersion.artifact_id == source_id,
        )
        statement = statement.where(
            ArtifactDependencyEdge.upstream_artifact_version_id.in_(upstream_versions)
        )
    else:
        statement = statement.where(
            ArtifactDependencyEdge.upstream_business_type == source_type,
            ArtifactDependencyEdge.upstream_business_id == source_id,
        )
    return list((await session.scalars(statement.order_by(ArtifactDependencyEdge.ordinal))).all())


async def propagate_stale(
    session: AsyncSession,
    project_id: UUID,
    *,
    trigger_type: str,
    source_type: str,
    source_id: UUID,
    source_version_id: UUID,
    actor_ref: str,
) -> list[ProductionArtifact]:
    await get_project_or_404(session, project_id)
    edges = await _downstream_edges(
        session,
        project_id,
        trigger_type=trigger_type,
        source_type=source_type,
        source_id=source_id,
        source_version_id=source_version_id,
    )
    frontier: list[tuple[UUID, int]] = [(edge.downstream_artifact_version_id, 1) for edge in edges]
    seen_versions: set[UUID] = set()
    updated: list[ProductionArtifact] = []
    max_depth = 20
    while frontier:
        version_id, depth = frontier.pop(0)
        if depth > max_depth:
            raise ApiError(409, "STALE_DEPTH_EXCEEDED", "Stale 传播超过最大深度")
        if version_id in seen_versions:
            continue
        seen_versions.add(version_id)
        artifacts = list(
            (
                await session.scalars(
                    select(ProductionArtifact)
                    .where(
                        ProductionArtifact.project_id == project_id,
                        ProductionArtifact.current_version_id == version_id,
                    )
                    .with_for_update()
                )
            ).all()
        )
        for artifact in artifacts:
            key_source = (
                f"{trigger_type}:{source_type}:{source_id}:{source_version_id}:"
                f"{artifact.id}:{version_id}"
            )
            key = hashlib.sha256(key_source.encode("utf-8")).hexdigest()
            event_exists = await session.scalar(
                select(ArtifactStaleEvent.id).where(
                    ArtifactStaleEvent.artifact_id == artifact.id,
                    ArtifactStaleEvent.propagation_key == key,
                )
            )
            previous = artifact.currency_status
            new_status = previous
            if previous == "CURRENT":
                new_status = "STALE"
                artifact.currency_status = "STALE"
                artifact.revision += 1
                updated.append(artifact)
            if not event_exists and new_status != previous:
                session.add(
                    ArtifactStaleEvent(
                        organization_id=artifact.organization_id,
                        project_id=project_id,
                        artifact_id=artifact.id,
                        artifact_version_id=version_id,
                        trigger_type=trigger_type,
                        source_type=source_type,
                        source_id=source_id,
                        source_version_id=source_version_id,
                        previous_status=previous,
                        new_status=new_status,
                        propagation_depth=depth,
                        propagation_key=key,
                        actor_ref=actor_ref[:120],
                    )
                )
        next_edges = list(
            (
                await session.scalars(
                    select(ArtifactDependencyEdge)
                    .where(
                        ArtifactDependencyEdge.project_id == project_id,
                        ArtifactDependencyEdge.upstream_artifact_version_id == version_id,
                    )
                    .order_by(ArtifactDependencyEdge.ordinal)
                )
            ).all()
        )
        frontier.extend((edge.downstream_artifact_version_id, depth + 1) for edge in next_edges)
    await session.flush()
    for artifact in updated:
        await session.refresh(artifact)
    return updated


async def recalculate_current(
    session: AsyncSession,
    artifact_id: UUID,
    project_id: UUID,
    actor_ref: str,
) -> ProductionArtifact:
    artifact = await session.scalar(
        select(ProductionArtifact)
        .where(
            ProductionArtifact.id == artifact_id,
            ProductionArtifact.project_id == project_id,
            ProductionArtifact.status != "ARCHIVED",
        )
        .with_for_update()
    )
    if artifact is None:
        raise ApiError(404, "PRODUCTION_ARTIFACT_NOT_FOUND", "Artifact 不存在")
    if artifact.current_version_id is None:
        raise ApiError(409, "ARTIFACT_VERSION_REQUIRED", "Artifact 缺少当前版本")
    version = await session.scalar(
        select(ProductionArtifactVersion).where(
            ProductionArtifactVersion.id == artifact.current_version_id,
            ProductionArtifactVersion.project_id == project_id,
        )
    )
    if version is None:
        raise ApiError(404, "ARTIFACT_VERSION_NOT_FOUND", "Artifact 当前版本不存在")
    inputs = list(
        (
            await session.scalars(
                select(ArtifactInput)
                .where(ArtifactInput.artifact_version_id == version.id)
                .order_by(ArtifactInput.ordinal)
            )
        ).all()
    )
    mismatches: list[dict[str, str]] = []
    for item in inputs:
        current_version_id, current_digest = await resolve_current_source_version(
            session, project_id, item.source_type, item.source_id
        )
        if (
            current_version_id != item.source_version_id
            or current_digest != item.source_content_digest
        ):
            mismatches.append(
                {
                    "source_type": item.source_type,
                    "source_id": str(item.source_id),
                }
            )
    if mismatches:
        raise ApiError(
            409,
            "ARTIFACT_BASIS_STALE",
            "Artifact 当前依据与冻结输入不一致",
            {"mismatches": mismatches},
        )
    dependency_mismatches: list[dict[str, str]] = []
    edges = list(
        (
            await session.scalars(
                select(ArtifactDependencyEdge).where(
                    ArtifactDependencyEdge.project_id == project_id,
                    ArtifactDependencyEdge.downstream_artifact_version_id == version.id,
                )
            )
        ).all()
    )
    for edge in edges:
        if edge.upstream_artifact_version_id is not None:
            upstream = await session.scalar(
                select(ProductionArtifactVersion)
                .join(
                    ProductionArtifact,
                    (ProductionArtifact.id == ProductionArtifactVersion.artifact_id)
                    & (ProductionArtifact.project_id == ProductionArtifactVersion.project_id),
                )
                .where(
                    ProductionArtifactVersion.id == edge.upstream_artifact_version_id,
                    ProductionArtifactVersion.project_id == project_id,
                    ProductionArtifact.current_version_id == ProductionArtifactVersion.id,
                )
            )
            if upstream is None:
                dependency_mismatches.append(
                    {
                        "source_type": "ARTIFACT_VERSION",
                        "source_id": str(edge.upstream_artifact_version_id),
                    }
                )
        elif edge.upstream_business_type and edge.upstream_business_id:
            current_version_id, current_digest = await resolve_current_source_version(
                session,
                project_id,
                edge.upstream_business_type,
                edge.upstream_business_id,
            )
            if current_version_id != edge.upstream_business_version_id:
                dependency_mismatches.append(
                    {
                        "source_type": edge.upstream_business_type,
                        "source_id": str(edge.upstream_business_id),
                        "current_digest": current_digest,
                    }
                )
    if dependency_mismatches:
        raise ApiError(
            409,
            "ARTIFACT_BASIS_STALE",
            "Artifact 的显式依赖仍指向非当前上游版本",
            {"mismatches": dependency_mismatches},
        )
    if artifact.currency_status == "CURRENT":
        return artifact
    previous = artifact.currency_status
    artifact.currency_status = "CURRENT"
    artifact.revision += 1
    key = f"RECALCULATION:{artifact.id}:{version.id}"
    exists = await session.scalar(
        select(ArtifactStaleEvent.id).where(
            ArtifactStaleEvent.artifact_id == artifact.id,
            ArtifactStaleEvent.propagation_key == key,
        )
    )
    if exists is None:
        session.add(
            ArtifactStaleEvent(
                organization_id=artifact.organization_id,
                project_id=project_id,
                artifact_id=artifact.id,
                artifact_version_id=version.id,
                trigger_type="RECALCULATION",
                source_type="ARTIFACT_VERSION",
                source_id=artifact.id,
                source_version_id=version.id,
                previous_status=previous,
                new_status="CURRENT",
                propagation_depth=0,
                propagation_key=key,
                actor_ref=actor_ref[:120],
            )
        )
    await session.flush()
    await session.refresh(artifact)
    return artifact


async def assert_dependency_acyclic(
    session: AsyncSession,
    project_id: UUID,
    upstream_version_id: UUID,
    downstream_version_id: UUID,
) -> None:
    if upstream_version_id == downstream_version_id:
        raise ApiError(422, "ARTIFACT_DEPENDENCY_CYCLE", "Artifact 依赖不得自环")
    frontier = [downstream_version_id]
    visited: set[UUID] = set()
    for _ in range(20):
        if not frontier:
            return
        version_id = frontier.pop(0)
        if version_id in visited:
            continue
        visited.add(version_id)
        rows = list(
            (
                await session.scalars(
                    select(ArtifactDependencyEdge).where(
                        ArtifactDependencyEdge.project_id == project_id,
                        ArtifactDependencyEdge.upstream_artifact_version_id == version_id,
                    )
                )
            ).all()
        )
        for row in rows:
            if row.downstream_artifact_version_id == upstream_version_id:
                raise ApiError(409, "ARTIFACT_DEPENDENCY_CYCLE", "依赖边将形成循环")
            frontier.append(row.downstream_artifact_version_id)
    raise ApiError(409, "STALE_DEPTH_EXCEEDED", "依赖链超过最大深度")
