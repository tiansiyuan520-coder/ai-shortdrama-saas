from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.common import get_media_or_404, get_project_or_404
from app.application.story_content_common import require_current_mutation
from app.application.version_governance import (
    assert_dependency_acyclic,
    digest_value,
    enforce_current_unlocked,
    propagate_stale,
    recalculate_current,
    resolve_reference_source,
    resolve_version_target,
    validate_artifact_target,
)
from app.core.errors import ApiError
from app.infrastructure.production_governance_models import (
    ArtifactDependencyEdge,
    ArtifactInput,
    ArtifactMediaRef,
    ProductionArtifact,
    ProductionArtifactVersion,
)
from app.schemas.asset_content import VersionActivation
from app.schemas.governance import (
    ArtifactCreate,
    ArtifactDependencyCreate,
    ArtifactDependencyRead,
    ArtifactInputRead,
    ArtifactMediaRead,
    ArtifactStableRead,
    ArtifactVersionCreate,
    ArtifactVersionRead,
    RecalculateArtifact,
    StaleTrigger,
)


async def get_artifact_or_404(
    session: AsyncSession,
    artifact_id: UUID,
    project_id: UUID,
    *,
    lock: bool = False,
) -> ProductionArtifact:
    await get_project_or_404(session, project_id)
    statement = select(ProductionArtifact).where(
        ProductionArtifact.id == artifact_id,
        ProductionArtifact.project_id == project_id,
        ProductionArtifact.status != "ARCHIVED",
    )
    if lock:
        statement = statement.with_for_update()
    artifact = await session.scalar(statement)
    if artifact is None:
        raise ApiError(404, "PRODUCTION_ARTIFACT_NOT_FOUND", "Artifact 不存在")
    return artifact


async def create_artifact(
    session: AsyncSession,
    project_id: UUID,
    payload: ArtifactCreate,
) -> ArtifactStableRead:
    project = await get_project_or_404(session, project_id)
    await validate_artifact_target(session, project_id, payload.target_type, payload.target_id)
    artifact = ProductionArtifact(
        id=uuid4(),
        organization_id=project.organization_id,
        project_id=project_id,
        name=payload.name,
        artifact_type=payload.artifact_type,
        target_type=payload.target_type,
        target_id=payload.target_id,
        revision=1,
        currency_status="MISSING",
        status="DRAFT",
    )
    session.add(artifact)
    await session.flush()
    return ArtifactStableRead.model_validate(artifact)


async def list_artifacts(
    session: AsyncSession,
    project_id: UUID,
) -> list[ArtifactStableRead]:
    await get_project_or_404(session, project_id)
    rows = list(
        (
            await session.scalars(
                select(ProductionArtifact)
                .where(
                    ProductionArtifact.project_id == project_id,
                    ProductionArtifact.status != "ARCHIVED",
                )
                .order_by(ProductionArtifact.created_at)
            )
        ).all()
    )
    return [ArtifactStableRead.model_validate(row) for row in rows]


async def create_artifact_version(
    session: AsyncSession,
    artifact_id: UUID,
    project_id: UUID,
    payload: ArtifactVersionCreate,
) -> ArtifactVersionRead:
    artifact = await get_artifact_or_404(session, artifact_id, project_id, lock=True)
    if payload.make_current:
        require_current_mutation(
            artifact,
            base_revision=payload.base_revision or 0,
            expected_current_version_id=payload.expected_current_version_id,
        )
        await enforce_current_unlocked(
            session,
            project_id,
            "PRODUCTION_ARTIFACT_VERSION",
            artifact.current_version_id,
        )
    resolved_inputs = []
    for item in payload.inputs:
        stable_id, version_id, digest = await resolve_reference_source(
            session,
            project_id,
            item.source_type,
            item.source_id,
            item.source_version_id,
        )
        resolved_inputs.append(
            {
                **item.model_dump(mode="json"),
                "source_id": stable_id,
                "source_version_id": version_id,
                "source_content_digest": digest,
            }
        )
    resolved_media = []
    for item in payload.media:
        media = await get_media_or_404(session, item.media_id, project_id)
        resolved_media.append(
            {
                "media_id": media.id,
                "media_sha256": media.sha256,
                "role": item.role,
                "ordinal": item.ordinal,
            }
        )
    target_snapshot = await validate_artifact_target(
        session,
        project_id,
        artifact.target_type,
        artifact.target_id,
    )
    version_no = (
        int(
            await session.scalar(
                select(func.coalesce(func.max(ProductionArtifactVersion.version_no), 0)).where(
                    ProductionArtifactVersion.artifact_id == artifact.id
                )
            )
            or 0
        )
        + 1
    )
    content = {
        "payload_type": payload.payload_type,
        "payload": payload.payload,
        "payload_schema_version": payload.payload_schema_version,
        "summary": payload.summary,
        "media": resolved_media,
    }
    basis = {
        "artifact_id": artifact.id,
        "artifact_type": artifact.artifact_type,
        "target_type": artifact.target_type,
        "target_id": artifact.target_id,
        "target": target_snapshot,
        "inputs": resolved_inputs,
    }
    version = ProductionArtifactVersion(
        id=uuid4(),
        organization_id=artifact.organization_id,
        project_id=project_id,
        artifact_id=artifact.id,
        version_no=version_no,
        payload_type=payload.payload_type,
        payload=payload.payload,
        payload_schema_version=payload.payload_schema_version,
        summary=payload.summary,
        content_digest=digest_value(content),
        basis_digest=digest_value(basis),
        created_by="development-user",
    )
    session.add(version)
    await session.flush()
    for item in resolved_inputs:
        session.add(
            ArtifactInput(
                organization_id=artifact.organization_id,
                project_id=project_id,
                artifact_version_id=version.id,
                source_type=item["source_type"],
                source_id=item["source_id"],
                source_version_id=item["source_version_id"],
                source_content_digest=item["source_content_digest"],
                role=item["role"],
                ordinal=item["ordinal"],
            )
        )
    for item in resolved_media:
        session.add(
            ArtifactMediaRef(
                organization_id=artifact.organization_id,
                project_id=project_id,
                artifact_version_id=version.id,
                media_id=item["media_id"],
                media_sha256=item["media_sha256"],
                role=item["role"],
                ordinal=item["ordinal"],
            )
        )
    if payload.make_current:
        artifact.current_version_id = version.id
        artifact.revision += 1
        artifact.currency_status = "CURRENT"
        artifact.status = "ACTIVE"
        await propagate_stale(
            session,
            project_id,
            trigger_type="ARTIFACT_VERSION",
            source_type="PRODUCTION_ARTIFACT_VERSION",
            source_id=artifact.id,
            source_version_id=version.id,
            actor_ref=version.created_by,
        )
    await session.flush()
    return await artifact_version_read(session, version)


async def artifact_version_read(
    session: AsyncSession,
    version: ProductionArtifactVersion,
) -> ArtifactVersionRead:
    inputs = list(
        (
            await session.scalars(
                select(ArtifactInput)
                .where(ArtifactInput.artifact_version_id == version.id)
                .order_by(ArtifactInput.ordinal)
            )
        ).all()
    )
    media = list(
        (
            await session.scalars(
                select(ArtifactMediaRef)
                .where(ArtifactMediaRef.artifact_version_id == version.id)
                .order_by(ArtifactMediaRef.ordinal)
            )
        ).all()
    )
    return ArtifactVersionRead(
        **{
            field: getattr(version, field)
            for field in ArtifactVersionRead.model_fields
            if field not in {"inputs", "media"}
        },
        inputs=[
            ArtifactInputRead(
                source_type=row.source_type,
                source_id=row.source_id,
                source_version_id=row.source_version_id,
                role=row.role,
                ordinal=row.ordinal,
                source_content_digest=row.source_content_digest,
            )
            for row in inputs
        ],
        media=[
            ArtifactMediaRead(
                media_id=row.media_id,
                role=row.role,
                ordinal=row.ordinal,
                media_sha256=row.media_sha256,
            )
            for row in media
        ],
    )


async def list_artifact_versions(
    session: AsyncSession,
    artifact_id: UUID,
    project_id: UUID,
) -> list[ArtifactVersionRead]:
    artifact = await get_artifact_or_404(session, artifact_id, project_id)
    rows = list(
        (
            await session.scalars(
                select(ProductionArtifactVersion)
                .where(ProductionArtifactVersion.artifact_id == artifact.id)
                .order_by(ProductionArtifactVersion.version_no.desc())
            )
        ).all()
    )
    return [await artifact_version_read(session, row) for row in rows]


async def activate_artifact_version(
    session: AsyncSession,
    artifact_id: UUID,
    version_id: UUID,
    project_id: UUID,
    payload: VersionActivation,
) -> ArtifactVersionRead:
    artifact = await get_artifact_or_404(session, artifact_id, project_id, lock=True)
    version = await session.scalar(
        select(ProductionArtifactVersion).where(
            ProductionArtifactVersion.id == version_id,
            ProductionArtifactVersion.artifact_id == artifact.id,
            ProductionArtifactVersion.project_id == project_id,
        )
    )
    if version is None:
        raise ApiError(404, "ARTIFACT_VERSION_NOT_FOUND", "Artifact 版本不存在")
    require_current_mutation(
        artifact,
        base_revision=payload.base_revision,
        expected_current_version_id=payload.expected_current_version_id,
    )
    await enforce_current_unlocked(
        session,
        project_id,
        "PRODUCTION_ARTIFACT_VERSION",
        artifact.current_version_id,
    )
    previous_current_version_id = artifact.current_version_id
    artifact.current_version_id = version.id
    artifact.revision += 1
    artifact.currency_status = "CURRENT" if previous_current_version_id == version.id else "STALE"
    artifact.status = "ACTIVE"
    await propagate_stale(
        session,
        project_id,
        trigger_type="ARTIFACT_VERSION",
        source_type="PRODUCTION_ARTIFACT_VERSION",
        source_id=artifact.id,
        source_version_id=version.id,
        actor_ref="artifact-activation",
    )
    await session.flush()
    return await artifact_version_read(session, version)


async def get_artifact_version_or_404(
    session: AsyncSession,
    version_id: UUID,
    project_id: UUID,
) -> ProductionArtifactVersion:
    await get_project_or_404(session, project_id)
    version = await session.scalar(
        select(ProductionArtifactVersion).where(
            ProductionArtifactVersion.id == version_id,
            ProductionArtifactVersion.project_id == project_id,
        )
    )
    if version is None:
        raise ApiError(404, "ARTIFACT_VERSION_NOT_FOUND", "Artifact 版本不存在")
    return version


async def add_dependency(
    session: AsyncSession,
    project_id: UUID,
    payload: ArtifactDependencyCreate,
) -> ArtifactDependencyRead:
    project = await get_project_or_404(session, project_id)
    downstream = await get_artifact_version_or_404(
        session, payload.downstream_artifact_version_id, project_id
    )
    upstream_version: ProductionArtifactVersion | None = None
    if payload.upstream_artifact_version_id:
        upstream_version = await get_artifact_version_or_404(
            session, payload.upstream_artifact_version_id, project_id
        )
        await assert_dependency_acyclic(
            session,
            project_id,
            upstream_version.id,
            downstream.id,
        )
    else:
        assert payload.upstream_business_type
        assert payload.upstream_business_version_id
        _, stable_id, _, _ = await resolve_version_target(
            session,
            project_id,
            payload.upstream_business_type,
            payload.upstream_business_version_id,
        )
        if stable_id != payload.upstream_business_id:
            raise ApiError(
                422,
                "ARTIFACT_BUSINESS_INPUT_MISMATCH",
                "业务输入稳定对象与版本不匹配",
            )
    edge = ArtifactDependencyEdge(
        id=uuid4(),
        organization_id=project.organization_id,
        project_id=project_id,
        upstream_artifact_version_id=(
            upstream_version.id if upstream_version is not None else None
        ),
        upstream_business_type=payload.upstream_business_type,
        upstream_business_id=payload.upstream_business_id,
        upstream_business_version_id=payload.upstream_business_version_id,
        downstream_artifact_version_id=downstream.id,
        relation_type=payload.relation_type,
        ordinal=payload.ordinal,
    )
    session.add(edge)
    await session.flush()
    return ArtifactDependencyRead.model_validate(edge)


async def list_dependencies(
    session: AsyncSession,
    artifact_version_id: UUID,
    project_id: UUID,
) -> list[ArtifactDependencyRead]:
    await get_artifact_version_or_404(session, artifact_version_id, project_id)
    rows = list(
        (
            await session.scalars(
                select(ArtifactDependencyEdge)
                .where(
                    ArtifactDependencyEdge.project_id == project_id,
                    ArtifactDependencyEdge.downstream_artifact_version_id == artifact_version_id,
                )
                .order_by(ArtifactDependencyEdge.ordinal)
            )
        ).all()
    )
    return [ArtifactDependencyRead.model_validate(row) for row in rows]


async def trigger_stale(
    session: AsyncSession,
    project_id: UUID,
    payload: StaleTrigger,
) -> list[ArtifactStableRead]:
    if payload.trigger_type == "ARTIFACT_VERSION":
        version = await get_artifact_version_or_404(session, payload.source_version_id, project_id)
        source_id = version.artifact_id
    else:
        _, source_id, _, _ = await resolve_version_target(
            session,
            project_id,
            payload.source_type,
            payload.source_version_id,
        )
    rows = await propagate_stale(
        session,
        project_id,
        trigger_type=payload.trigger_type,
        source_type=payload.source_type,
        source_id=source_id,
        source_version_id=payload.source_version_id,
        actor_ref=payload.actor_ref,
    )
    return [ArtifactStableRead.model_validate(row) for row in rows]


async def recalculate_artifact(
    session: AsyncSession,
    artifact_id: UUID,
    project_id: UUID,
    payload: RecalculateArtifact,
) -> ArtifactStableRead:
    artifact = await recalculate_current(session, artifact_id, project_id, payload.actor_ref)
    return ArtifactStableRead.model_validate(artifact)
