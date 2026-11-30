from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.common import get_project_or_404
from app.application.production_profiles import get_profile
from app.application.story_content_common import require_current_mutation
from app.application.version_governance import (
    digest_value,
    enforce_current_unlocked,
    propagate_stale,
    resolve_prompt_target_snapshot,
    resolve_reference_source,
    validate_prompt_target,
)
from app.core.errors import ApiError
from app.domain.prompt_adapters import resolve_prompt_adapter
from app.infrastructure.database_models import ProductionTask
from app.infrastructure.production_governance_models import (
    Prompt,
    PromptConstraint,
    PromptReferenceSlot,
    PromptVersion,
)
from app.schemas.asset_content import VersionActivation
from app.schemas.governance import (
    PromptConstraintInput,
    PromptCreate,
    PromptReferenceRead,
    PromptVersionCreate,
    PromptVersionRead,
    StablePromptRead,
)


async def get_prompt_or_404(
    session: AsyncSession,
    prompt_id: UUID,
    project_id: UUID,
    *,
    lock: bool = False,
) -> Prompt:
    await get_project_or_404(session, project_id)
    statement = select(Prompt).where(
        Prompt.id == prompt_id,
        Prompt.project_id == project_id,
        Prompt.status != "ARCHIVED",
    )
    if lock:
        statement = statement.with_for_update()
    prompt = await session.scalar(statement)
    if prompt is None:
        raise ApiError(404, "PROMPT_NOT_FOUND", "Prompt 不存在或无权访问")
    return prompt


async def create_prompt(
    session: AsyncSession,
    project_id: UUID,
    payload: PromptCreate,
) -> StablePromptRead:
    project = await get_project_or_404(session, project_id)
    await validate_prompt_target(session, project_id, payload.target_type, payload.target_id)
    row = Prompt(
        organization_id=project.organization_id,
        project_id=project_id,
        name=payload.name,
        purpose=payload.purpose,
        target_type=payload.target_type,
        target_id=payload.target_id,
        revision=1,
        status="DRAFT",
    )
    session.add(row)
    await session.flush()
    return StablePromptRead.model_validate(row)


async def list_prompts(session: AsyncSession, project_id: UUID) -> list[StablePromptRead]:
    await get_project_or_404(session, project_id)
    rows = list(
        (
            await session.scalars(
                select(Prompt)
                .where(Prompt.project_id == project_id, Prompt.status != "ARCHIVED")
                .order_by(Prompt.created_at)
            )
        ).all()
    )
    return [StablePromptRead.model_validate(row) for row in rows]


async def create_prompt_version(
    session: AsyncSession,
    prompt_id: UUID,
    project_id: UUID,
    payload: PromptVersionCreate,
) -> PromptVersionRead:
    prompt = await get_prompt_or_404(session, prompt_id, project_id, lock=True)
    profile = await get_profile(session, project_id)
    if payload.make_current:
        require_current_mutation(
            prompt,
            base_revision=payload.base_revision or 0,
            expected_current_version_id=payload.expected_current_version_id,
        )
        await enforce_current_unlocked(
            session, project_id, "PROMPT_VERSION", prompt.current_version_id
        )
    target_snapshot = await resolve_prompt_target_snapshot(
        session,
        project_id,
        prompt.target_type,
        prompt.target_id,
    )
    resolved_refs = []
    for ref in payload.references:
        stable_id, version_id, digest = await resolve_reference_source(
            session,
            project_id,
            ref.source_type,
            ref.source_id,
            ref.source_version_id,
        )
        resolved_refs.append(
            {
                **ref.model_dump(mode="json"),
                "source_id": stable_id,
                "source_version_id": version_id,
                "source_content_digest": digest,
            }
        )
    version_no = (
        int(
            await session.scalar(
                select(func.coalesce(func.max(PromptVersion.version_no), 0)).where(
                    PromptVersion.prompt_id == prompt.id
                )
            )
            or 0
        )
        + 1
    )
    content = {
        "instruction": payload.instruction,
        "negative_prompt": payload.negative_prompt,
        "schema_version": payload.schema_version,
        "adapter_key": payload.adapter_key,
        "adapter_version": payload.adapter_version,
        "generation_purpose": payload.generation_purpose,
        "generation_task_ref": (
            str(payload.generation_task_ref) if payload.generation_task_ref else None
        ),
    }
    if payload.adapter_key or payload.adapter_version or payload.generation_purpose:
        try:
            resolve_prompt_adapter(
                payload.adapter_key,
                payload.adapter_version,
                profile.production_type,
                payload.generation_purpose,
            )
        except ValueError as exc:
            code = str(exc)
            raise ApiError(409 if code == "CAPABILITY_UNAVAILABLE" else 422, code, code) from exc
    if payload.generation_task_ref is not None:
        task = await session.scalar(
            select(ProductionTask.id).where(
                ProductionTask.id == payload.generation_task_ref,
                ProductionTask.project_id == project_id,
            )
        )
        if task is None:
            raise ApiError(
                404,
                "GENERATION_TASK_NOT_FOUND",
                "目标生成任务不存在或不属于当前项目",
            )
    basis = {
        "prompt_id": prompt.id,
        "purpose": prompt.purpose,
        "target_type": prompt.target_type,
        "target_id": prompt.target_id,
        "target": target_snapshot,
        "references": resolved_refs,
        "constraints": [item.model_dump(mode="json") for item in payload.constraints],
    }
    version = PromptVersion(
        id=uuid4(),
        organization_id=prompt.organization_id,
        project_id=project_id,
        prompt_id=prompt.id,
        version_no=version_no,
        instruction=payload.instruction,
        negative_prompt=payload.negative_prompt,
        adapter_key=payload.adapter_key,
        adapter_version=payload.adapter_version,
        generation_purpose=payload.generation_purpose,
        generation_task_ref=payload.generation_task_ref,
        schema_version=payload.schema_version,
        content_digest=digest_value(content),
        basis_digest=digest_value(basis),
        created_by="development-user",
    )
    session.add(version)
    await session.flush()
    for ref in resolved_refs:
        session.add(
            PromptReferenceSlot(
                organization_id=prompt.organization_id,
                project_id=project_id,
                prompt_version_id=version.id,
                slot_key=ref["slot_key"],
                role=ref["role"],
                source_type=ref["source_type"],
                source_id=ref["source_id"],
                source_version_id=ref["source_version_id"],
                required=ref["required"],
                ordinal=ref["ordinal"],
                source_content_digest=ref["source_content_digest"],
            )
        )
    for item in payload.constraints:
        session.add(
            PromptConstraint(
                organization_id=prompt.organization_id,
                project_id=project_id,
                prompt_version_id=version.id,
                constraint_type=item.constraint_type,
                text=item.text,
                ordinal=item.ordinal,
            )
        )
    if payload.make_current:
        prompt.current_version_id = version.id
        prompt.revision += 1
        prompt.status = "ACTIVE"
        await propagate_stale(
            session,
            project_id,
            trigger_type="BUSINESS_VERSION",
            source_type="PROMPT_VERSION",
            source_id=prompt.id,
            source_version_id=version.id,
            actor_ref=version.created_by,
        )
    await session.flush()
    return await prompt_version_read(session, version)


async def prompt_version_read(
    session: AsyncSession,
    version: PromptVersion,
) -> PromptVersionRead:
    refs = list(
        (
            await session.scalars(
                select(PromptReferenceSlot)
                .where(PromptReferenceSlot.prompt_version_id == version.id)
                .order_by(PromptReferenceSlot.ordinal)
            )
        ).all()
    )
    constraints = list(
        (
            await session.scalars(
                select(PromptConstraint)
                .where(PromptConstraint.prompt_version_id == version.id)
                .order_by(PromptConstraint.ordinal)
            )
        ).all()
    )
    return PromptVersionRead(
        **{
            field: getattr(version, field)
            for field in PromptVersionRead.model_fields
            if field not in {"references", "constraints"}
        },
        references=[
            PromptReferenceRead(
                slot_key=row.slot_key,
                role=row.role,
                source_type=row.source_type,
                source_id=row.source_id,
                source_version_id=row.source_version_id,
                required=row.required,
                ordinal=row.ordinal,
                source_content_digest=row.source_content_digest,
            )
            for row in refs
        ],
        constraints=[
            PromptConstraintInput(
                constraint_type=row.constraint_type,
                text=row.text,
                ordinal=row.ordinal,
            )
            for row in constraints
        ],
    )


async def list_prompt_versions(
    session: AsyncSession,
    prompt_id: UUID,
    project_id: UUID,
) -> list[PromptVersionRead]:
    prompt = await get_prompt_or_404(session, prompt_id, project_id)
    rows = list(
        (
            await session.scalars(
                select(PromptVersion)
                .where(PromptVersion.prompt_id == prompt.id)
                .order_by(PromptVersion.version_no.desc())
            )
        ).all()
    )
    return [await prompt_version_read(session, row) for row in rows]


async def validate_prompt_version(
    session: AsyncSession,
    project_id: UUID,
    prompt_id: UUID,
    version_id: UUID,
) -> dict[str, object]:
    prompt = await get_prompt_or_404(session, prompt_id, project_id)
    version = await session.scalar(
        select(PromptVersion).where(
            PromptVersion.id == version_id,
            PromptVersion.prompt_id == prompt.id,
            PromptVersion.project_id == project_id,
        )
    )
    if version is None:
        raise ApiError(404, "PROMPT_VERSION_NOT_FOUND", "PromptVersion 不存在")
    target_snapshot = await resolve_prompt_target_snapshot(
        session, project_id, prompt.target_type, prompt.target_id
    )
    refs = list(
        (
            await session.scalars(
                select(PromptReferenceSlot)
                .where(PromptReferenceSlot.prompt_version_id == version.id)
                .order_by(PromptReferenceSlot.ordinal)
            )
        ).all()
    )
    resolved_refs: list[dict[str, object]] = []
    for row in refs:
        stable_id, resolved_version_id, digest = await resolve_reference_source(
            session,
            project_id,
            row.source_type,
            row.source_id,
            row.source_version_id,
        )
        if (
            stable_id != row.source_id
            or resolved_version_id != row.source_version_id
            or digest != row.source_content_digest
        ):
            raise ApiError(
                409,
                "PROMPT_REFERENCE_STALE",
                "Prompt 引用版本或摘要已变化",
                {"slot_key": row.slot_key},
            )
        resolved_refs.append(
            {
                "slot_key": row.slot_key,
                "role": row.role,
                "source_type": row.source_type,
                "source_id": row.source_id,
                "source_version_id": row.source_version_id,
                "required": row.required,
                "ordinal": row.ordinal,
                "source_content_digest": row.source_content_digest,
            }
        )
    constraints = list(
        (
            await session.scalars(
                select(PromptConstraint)
                .where(PromptConstraint.prompt_version_id == version.id)
                .order_by(PromptConstraint.ordinal)
            )
        ).all()
    )
    content = {
        "instruction": version.instruction,
        "negative_prompt": version.negative_prompt,
        "schema_version": version.schema_version,
        "adapter_key": version.adapter_key,
        "adapter_version": version.adapter_version,
        "generation_purpose": version.generation_purpose,
        "generation_task_ref": (
            str(version.generation_task_ref) if version.generation_task_ref else None
        ),
    }
    basis = {
        "prompt_id": prompt.id,
        "purpose": prompt.purpose,
        "target_type": prompt.target_type,
        "target_id": prompt.target_id,
        "target": target_snapshot,
        "references": resolved_refs,
        "constraints": [
            {
                "constraint_type": row.constraint_type,
                "text": row.text,
                "ordinal": row.ordinal,
            }
            for row in constraints
        ],
    }
    if digest_value(content) != version.content_digest:
        raise ApiError(409, "PROMPT_DIGEST_MISMATCH", "PromptVersion 内容摘要不一致")
    if digest_value(basis) != version.basis_digest:
        raise ApiError(409, "PROMPT_BASIS_STALE", "PromptVersion 当前 Basis 已变化")
    return {
        "prompt_id": str(prompt.id),
        "version_id": str(version.id),
        "version_no": version.version_no,
        "content_digest": version.content_digest,
        "basis_digest": version.basis_digest,
        "reference_count": len(refs),
        "constraint_count": len(constraints),
    }


async def activate_prompt_version(
    session: AsyncSession,
    prompt_id: UUID,
    version_id: UUID,
    project_id: UUID,
    payload: VersionActivation,
) -> PromptVersion:
    prompt = await get_prompt_or_404(session, prompt_id, project_id, lock=True)
    version = await session.scalar(
        select(PromptVersion).where(
            PromptVersion.id == version_id,
            PromptVersion.prompt_id == prompt.id,
            PromptVersion.project_id == project_id,
        )
    )
    if version is None:
        raise ApiError(404, "PROMPT_VERSION_NOT_FOUND", "Prompt 版本不存在")
    require_current_mutation(
        prompt,
        base_revision=payload.base_revision,
        expected_current_version_id=payload.expected_current_version_id,
    )
    await enforce_current_unlocked(session, project_id, "PROMPT_VERSION", prompt.current_version_id)
    prompt.current_version_id = version.id
    prompt.revision += 1
    prompt.status = "ACTIVE"
    await propagate_stale(
        session,
        project_id,
        trigger_type="BUSINESS_VERSION",
        source_type="PROMPT_VERSION",
        source_id=prompt.id,
        source_version_id=version.id,
        actor_ref="prompt-activation",
    )
    await session.flush()
    return version


async def archive_prompt(session: AsyncSession, prompt_id: UUID, project_id: UUID) -> None:
    prompt = await get_prompt_or_404(session, prompt_id, project_id, lock=True)
    await enforce_current_unlocked(session, project_id, "PROMPT_VERSION", prompt.current_version_id)
    prompt.status = "ARCHIVED"
    await session.flush()
