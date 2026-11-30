from __future__ import annotations

from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.asset_versions import (
    get_asset_or_404,
    get_asset_variant_version_or_404,
)
from app.application.common import get_project_or_404
from app.application.story_content_common import digest_payload, require_current_mutation
from app.application.version_governance import enforce_current_unlocked, propagate_stale
from app.core.errors import ApiError
from app.infrastructure.asset_models import (
    AssetVariantVersion,
    CharacterOutfit,
    CharacterOutfitVersion,
    CharacterState,
    CharacterStateOutfitLink,
    CharacterStateVersion,
)
from app.infrastructure.database_models import Asset, Episode
from app.schemas.asset_content import (
    CharacterOutfitCreate,
    CharacterOutfitRead,
    CharacterOutfitVersionCreate,
    CharacterOutfitVersionRead,
    CharacterStateCreate,
    CharacterStateOutfitLinkCreate,
    CharacterStateOutfitLinkRead,
    CharacterStateRead,
    CharacterStateVersionCreate,
    CharacterStateVersionRead,
    VersionActivation,
)


async def _get_character_asset(
    session: AsyncSession,
    character_asset_id: UUID,
    project_id: UUID,
    *,
    lock: bool = False,
) -> Asset:
    asset = await get_asset_or_404(session, character_asset_id, project_id, lock=lock)
    if asset.asset_type != "character":
        raise ApiError(422, "CHARACTER_ASSET_INVALID", "连续性对象只能绑定 character Asset")
    return asset


async def get_state_or_404(
    session: AsyncSession,
    state_id: UUID,
    project_id: UUID,
    *,
    lock: bool = False,
) -> CharacterState:
    await get_project_or_404(session, project_id)
    statement = select(CharacterState).where(
        CharacterState.id == state_id,
        CharacterState.project_id == project_id,
    )
    if lock:
        statement = statement.with_for_update()
    state = await session.scalar(statement)
    if state is None:
        raise ApiError(404, "CHARACTER_STATE_NOT_FOUND", "角色状态不存在或无权访问")
    await _get_character_asset(session, state.character_asset_id, project_id)
    return state


async def get_state_version_or_404(
    session: AsyncSession,
    version_id: UUID,
    project_id: UUID,
) -> CharacterStateVersion:
    await get_project_or_404(session, project_id)
    version = await session.scalar(
        select(CharacterStateVersion).where(
            CharacterStateVersion.id == version_id,
            CharacterStateVersion.project_id == project_id,
        )
    )
    if version is None:
        raise ApiError(404, "CHARACTER_STATE_VERSION_NOT_FOUND", "角色状态版本不存在或无权访问")
    await _get_character_asset(session, version.character_asset_id, project_id)
    return version


async def get_outfit_or_404(
    session: AsyncSession,
    outfit_id: UUID,
    project_id: UUID,
    *,
    lock: bool = False,
) -> CharacterOutfit:
    await get_project_or_404(session, project_id)
    statement = select(CharacterOutfit).where(
        CharacterOutfit.id == outfit_id,
        CharacterOutfit.project_id == project_id,
    )
    if lock:
        statement = statement.with_for_update()
    outfit = await session.scalar(statement)
    if outfit is None:
        raise ApiError(404, "CHARACTER_OUTFIT_NOT_FOUND", "角色服装不存在或无权访问")
    await _get_character_asset(session, outfit.character_asset_id, project_id)
    return outfit


async def get_outfit_version_or_404(
    session: AsyncSession,
    version_id: UUID,
    project_id: UUID,
) -> CharacterOutfitVersion:
    await get_project_or_404(session, project_id)
    version = await session.scalar(
        select(CharacterOutfitVersion).where(
            CharacterOutfitVersion.id == version_id,
            CharacterOutfitVersion.project_id == project_id,
        )
    )
    if version is None:
        raise ApiError(404, "CHARACTER_OUTFIT_VERSION_NOT_FOUND", "角色服装版本不存在或无权访问")
    await _get_character_asset(session, version.character_asset_id, project_id)
    return version


async def create_state(
    session: AsyncSession,
    character_asset_id: UUID,
    project_id: UUID,
    payload: CharacterStateCreate,
) -> CharacterStateRead:
    asset = await _get_character_asset(session, character_asset_id, project_id)
    duplicate = await session.scalar(
        select(CharacterState).where(
            CharacterState.character_asset_id == asset.id,
            CharacterState.name == payload.name,
        )
    )
    if duplicate is not None:
        raise ApiError(409, "CHARACTER_STATE_CONFLICT", "该角色已存在同名状态")
    row = CharacterState(
        organization_id=asset.organization_id,
        project_id=asset.project_id,
        character_asset_id=asset.id,
        name=payload.name,
        status=payload.status,
        revision=1,
    )
    session.add(row)
    await session.flush()
    return CharacterStateRead.model_validate(row)


async def list_states(
    session: AsyncSession,
    character_asset_id: UUID,
    project_id: UUID,
) -> list[CharacterStateRead]:
    await _get_character_asset(session, character_asset_id, project_id)
    rows = list(
        (
            await session.scalars(
                select(CharacterState)
                .where(
                    CharacterState.character_asset_id == character_asset_id,
                    CharacterState.project_id == project_id,
                )
                .order_by(CharacterState.created_at.asc())
            )
        ).all()
    )
    return [CharacterStateRead.model_validate(row) for row in rows]


async def _validate_episode_range(
    session: AsyncSession,
    project_id: UUID,
    from_episode_id: UUID | None,
    to_episode_id: UUID | None,
) -> None:
    episodes: dict[UUID, Episode] = {}
    for episode_id in (from_episode_id, to_episode_id):
        if episode_id is None:
            continue
        episode = await session.scalar(
            select(Episode).where(
                Episode.id == episode_id,
                Episode.project_id == project_id,
                Episode.deleted_at.is_(None),
            )
        )
        if episode is None:
            raise ApiError(404, "EPISODE_NOT_FOUND", "角色状态有效期分集不存在或无权访问")
        episodes[episode_id] = episode
    if from_episode_id and to_episode_id:
        start = episodes[from_episode_id].order_index
        end = episodes[to_episode_id].order_index
        if start > end:
            raise ApiError(
                422,
                "CHARACTER_STATE_EPISODE_RANGE_INVALID",
                "角色状态起始分集不能晚于结束分集",
            )


async def create_state_version(
    session: AsyncSession,
    state_id: UUID,
    project_id: UUID,
    payload: CharacterStateVersionCreate,
    *,
    actor_ref: str = "development-user",
) -> CharacterStateVersion:
    state = await get_state_or_404(session, state_id, project_id, lock=True)
    if payload.make_current:
        require_current_mutation(
            state,
            base_revision=payload.base_revision or 0,
            expected_current_version_id=payload.expected_current_version_id,
        )
        await enforce_current_unlocked(
            session, project_id, "CHARACTER_STATE_VERSION", state.current_version_id
        )
    await _validate_episode_range(
        session,
        project_id,
        payload.valid_from_episode_id,
        payload.valid_to_episode_id,
    )
    next_no = (
        int(
            await session.scalar(
                select(func.coalesce(func.max(CharacterStateVersion.version_no), 0)).where(
                    CharacterStateVersion.state_id == state.id
                )
            )
            or 0
        )
        + 1
    )
    values = payload.model_dump(
        exclude={"make_current", "base_revision", "expected_current_version_id"}
    )
    version = CharacterStateVersion(
        organization_id=state.organization_id,
        project_id=state.project_id,
        state_id=state.id,
        character_asset_id=state.character_asset_id,
        version_no=next_no,
        **values,
        content_digest=digest_payload(
            character_asset_id=str(state.character_asset_id),
            **values,
        ),
        basis_digest=digest_payload(
            character_asset_id=str(state.character_asset_id),
            state_id=str(state.id),
            valid_from_episode_id=payload.valid_from_episode_id,
            valid_to_episode_id=payload.valid_to_episode_id,
        ),
        created_by=actor_ref[:120],
    )
    session.add(version)
    await session.flush()
    if payload.make_current:
        state.current_version_id = version.id
        state.revision += 1
        state.status = "ACTIVE"
        await propagate_stale(
            session,
            project_id,
            trigger_type="BUSINESS_VERSION",
            source_type="CHARACTER_STATE_VERSION",
            source_id=state.id,
            source_version_id=version.id,
            actor_ref=version.created_by,
        )
    await session.flush()
    return version


async def list_state_versions(
    session: AsyncSession,
    state_id: UUID,
    project_id: UUID,
) -> list[CharacterStateVersion]:
    await get_state_or_404(session, state_id, project_id)
    return list(
        (
            await session.scalars(
                select(CharacterStateVersion)
                .where(CharacterStateVersion.state_id == state_id)
                .order_by(CharacterStateVersion.version_no.desc())
            )
        ).all()
    )


async def activate_state_version(
    session: AsyncSession,
    version_id: UUID,
    project_id: UUID,
    payload: VersionActivation,
) -> CharacterStateVersion:
    version = await get_state_version_or_404(session, version_id, project_id)
    state = await get_state_or_404(session, version.state_id, project_id, lock=True)
    require_current_mutation(
        state,
        base_revision=payload.base_revision,
        expected_current_version_id=payload.expected_current_version_id,
    )
    await enforce_current_unlocked(
        session, project_id, "CHARACTER_STATE_VERSION", state.current_version_id
    )
    state.current_version_id = version.id
    state.revision += 1
    state.status = "ACTIVE"
    await propagate_stale(
        session,
        project_id,
        trigger_type="BUSINESS_VERSION",
        source_type="CHARACTER_STATE_VERSION",
        source_id=state.id,
        source_version_id=version.id,
        actor_ref="state-activation",
    )
    await session.flush()
    return version


async def create_outfit(
    session: AsyncSession,
    character_asset_id: UUID,
    project_id: UUID,
    payload: CharacterOutfitCreate,
) -> CharacterOutfitRead:
    asset = await _get_character_asset(session, character_asset_id, project_id)
    duplicate = await session.scalar(
        select(CharacterOutfit).where(
            CharacterOutfit.character_asset_id == asset.id,
            CharacterOutfit.name == payload.name,
        )
    )
    if duplicate is not None:
        raise ApiError(409, "CHARACTER_OUTFIT_CONFLICT", "该角色已存在同名服装")
    row = CharacterOutfit(
        organization_id=asset.organization_id,
        project_id=asset.project_id,
        character_asset_id=asset.id,
        name=payload.name,
        status=payload.status,
        revision=1,
    )
    session.add(row)
    await session.flush()
    return CharacterOutfitRead.model_validate(row)


async def list_outfits(
    session: AsyncSession,
    character_asset_id: UUID,
    project_id: UUID,
) -> list[CharacterOutfitRead]:
    await _get_character_asset(session, character_asset_id, project_id)
    rows = list(
        (
            await session.scalars(
                select(CharacterOutfit)
                .where(
                    CharacterOutfit.character_asset_id == character_asset_id,
                    CharacterOutfit.project_id == project_id,
                )
                .order_by(CharacterOutfit.created_at.asc())
            )
        ).all()
    )
    return [CharacterOutfitRead.model_validate(row) for row in rows]


async def create_outfit_version(
    session: AsyncSession,
    outfit_id: UUID,
    project_id: UUID,
    payload: CharacterOutfitVersionCreate,
    *,
    actor_ref: str = "development-user",
) -> CharacterOutfitVersion:
    outfit = await get_outfit_or_404(session, outfit_id, project_id, lock=True)
    if payload.make_current:
        require_current_mutation(
            outfit,
            base_revision=payload.base_revision or 0,
            expected_current_version_id=payload.expected_current_version_id,
        )
        await enforce_current_unlocked(
            session, project_id, "CHARACTER_OUTFIT_VERSION", outfit.current_version_id
        )
    if payload.asset_variant_version_id is not None:
        variant_version = await get_asset_variant_version_or_404(
            session, payload.asset_variant_version_id, project_id
        )
        if variant_version.asset_id != outfit.character_asset_id:
            raise ApiError(
                422,
                "CHARACTER_OUTFIT_VARIANT_MISMATCH",
                "服装引用的 Variant 版本不属于同一角色",
            )
    next_no = (
        int(
            await session.scalar(
                select(func.coalesce(func.max(CharacterOutfitVersion.version_no), 0)).where(
                    CharacterOutfitVersion.outfit_id == outfit.id
                )
            )
            or 0
        )
        + 1
    )
    version = CharacterOutfitVersion(
        organization_id=outfit.organization_id,
        project_id=outfit.project_id,
        outfit_id=outfit.id,
        character_asset_id=outfit.character_asset_id,
        version_no=next_no,
        display_name=payload.display_name,
        description=payload.description,
        asset_variant_version_id=payload.asset_variant_version_id,
        content_digest=digest_payload(
            character_asset_id=str(outfit.character_asset_id),
            outfit_id=str(outfit.id),
            outfit_name=outfit.name,
            display_name=payload.display_name,
            description=payload.description,
            asset_variant_version_id=payload.asset_variant_version_id,
        ),
        basis_digest=digest_payload(
            character_asset_id=str(outfit.character_asset_id),
            outfit_id=str(outfit.id),
            source_asset_variant_version_id=payload.asset_variant_version_id,
        ),
        created_by=actor_ref[:120],
    )
    session.add(version)
    await session.flush()
    if payload.make_current:
        outfit.current_version_id = version.id
        outfit.revision += 1
        outfit.status = "ACTIVE"
        await propagate_stale(
            session,
            project_id,
            trigger_type="BUSINESS_VERSION",
            source_type="CHARACTER_OUTFIT_VERSION",
            source_id=outfit.id,
            source_version_id=version.id,
            actor_ref=version.created_by,
        )
    await session.flush()
    return version


async def list_outfit_versions(
    session: AsyncSession,
    outfit_id: UUID,
    project_id: UUID,
) -> list[CharacterOutfitVersion]:
    await get_outfit_or_404(session, outfit_id, project_id)
    return list(
        (
            await session.scalars(
                select(CharacterOutfitVersion)
                .where(CharacterOutfitVersion.outfit_id == outfit_id)
                .order_by(CharacterOutfitVersion.version_no.desc())
            )
        ).all()
    )


async def activate_outfit_version(
    session: AsyncSession,
    version_id: UUID,
    project_id: UUID,
    payload: VersionActivation,
) -> CharacterOutfitVersion:
    version = await get_outfit_version_or_404(session, version_id, project_id)
    outfit = await get_outfit_or_404(session, version.outfit_id, project_id, lock=True)
    require_current_mutation(
        outfit,
        base_revision=payload.base_revision,
        expected_current_version_id=payload.expected_current_version_id,
    )
    await enforce_current_unlocked(
        session, project_id, "CHARACTER_OUTFIT_VERSION", outfit.current_version_id
    )
    outfit.current_version_id = version.id
    outfit.revision += 1
    outfit.status = "ACTIVE"
    await propagate_stale(
        session,
        project_id,
        trigger_type="BUSINESS_VERSION",
        source_type="CHARACTER_OUTFIT_VERSION",
        source_id=outfit.id,
        source_version_id=version.id,
        actor_ref="outfit-activation",
    )
    await session.flush()
    return version


async def link_state_outfit(
    session: AsyncSession,
    state_version_id: UUID,
    project_id: UUID,
    payload: CharacterStateOutfitLinkCreate,
) -> CharacterStateOutfitLinkRead:
    state_version = await get_state_version_or_404(session, state_version_id, project_id)
    outfit_version = await get_outfit_version_or_404(
        session, payload.character_outfit_version_id, project_id
    )
    if state_version.character_asset_id != outfit_version.character_asset_id:
        raise ApiError(
            422,
            "CHARACTER_STATE_OUTFIT_MISMATCH",
            "状态版本与服装版本不属于同一角色",
        )
    duplicate = await session.scalar(
        select(CharacterStateOutfitLink).where(
            CharacterStateOutfitLink.character_state_version_id == state_version.id,
            CharacterStateOutfitLink.character_outfit_version_id == outfit_version.id,
            CharacterStateOutfitLink.role == payload.role,
        )
    )
    if duplicate is not None:
        raise ApiError(409, "CHARACTER_STATE_OUTFIT_CONFLICT", "该状态与服装关联已存在")
    row = CharacterStateOutfitLink(
        organization_id=state_version.organization_id,
        project_id=state_version.project_id,
        character_asset_id=state_version.character_asset_id,
        character_state_version_id=state_version.id,
        character_outfit_version_id=outfit_version.id,
        role=payload.role.strip().upper(),
        ordinal=payload.ordinal,
    )
    session.add(row)
    await session.flush()
    return CharacterStateOutfitLinkRead(
        id=row.id,
        character_asset_id=row.character_asset_id,
        character_state_version_id=row.character_state_version_id,
        character_outfit_version_id=row.character_outfit_version_id,
        outfit_display_name=outfit_version.display_name,
        role=row.role,
        ordinal=row.ordinal,
        created_at=row.created_at,
    )


async def list_state_outfits(
    session: AsyncSession,
    state_version_id: UUID,
    project_id: UUID,
) -> list[CharacterStateOutfitLinkRead]:
    await get_state_version_or_404(session, state_version_id, project_id)
    rows = (
        await session.execute(
            select(CharacterStateOutfitLink, CharacterOutfitVersion)
            .join(
                CharacterOutfitVersion,
                CharacterOutfitVersion.id == CharacterStateOutfitLink.character_outfit_version_id,
            )
            .where(
                CharacterStateOutfitLink.character_state_version_id == state_version_id,
                CharacterStateOutfitLink.project_id == project_id,
            )
            .order_by(
                CharacterStateOutfitLink.ordinal,
                CharacterStateOutfitLink.created_at,
            )
        )
    ).all()
    return [
        CharacterStateOutfitLinkRead(
            id=link.id,
            character_asset_id=link.character_asset_id,
            character_state_version_id=link.character_state_version_id,
            character_outfit_version_id=link.character_outfit_version_id,
            outfit_display_name=outfit.display_name,
            role=link.role,
            ordinal=link.ordinal,
            created_at=link.created_at,
        )
        for link, outfit in rows
    ]


async def delete_state_outfit(
    session: AsyncSession,
    state_version_id: UUID,
    link_id: UUID,
    project_id: UUID,
) -> None:
    await get_state_version_or_404(session, state_version_id, project_id)
    result = await session.execute(
        delete(CharacterStateOutfitLink).where(
            CharacterStateOutfitLink.id == link_id,
            CharacterStateOutfitLink.character_state_version_id == state_version_id,
            CharacterStateOutfitLink.project_id == project_id,
        )
    )
    if not result.rowcount:
        raise ApiError(404, "CHARACTER_STATE_OUTFIT_NOT_FOUND", "状态与服装关联不存在")


async def state_version_read(
    session: AsyncSession,
    version: CharacterStateVersion,
) -> CharacterStateVersionRead:
    del session
    return CharacterStateVersionRead.model_validate(version)


async def outfit_version_read(
    session: AsyncSession,
    version: CharacterOutfitVersion,
) -> CharacterOutfitVersionRead:
    del session
    return CharacterOutfitVersionRead.model_validate(version)


async def available_outfit_versions(
    session: AsyncSession,
    character_asset_id: UUID,
    project_id: UUID,
) -> list[CharacterOutfitVersionRead]:
    await _get_character_asset(session, character_asset_id, project_id)
    rows = list(
        (
            await session.scalars(
                select(CharacterOutfitVersion)
                .where(
                    CharacterOutfitVersion.character_asset_id == character_asset_id,
                    CharacterOutfitVersion.project_id == project_id,
                )
                .order_by(CharacterOutfitVersion.created_at.desc())
            )
        ).all()
    )
    return [CharacterOutfitVersionRead.model_validate(row) for row in rows]


async def available_variant_versions_for_character(
    session: AsyncSession,
    character_asset_id: UUID,
    project_id: UUID,
) -> list[AssetVariantVersion]:
    await _get_character_asset(session, character_asset_id, project_id)
    return list(
        (
            await session.scalars(
                select(AssetVariantVersion)
                .where(
                    AssetVariantVersion.asset_id == character_asset_id,
                    AssetVariantVersion.project_id == project_id,
                )
                .order_by(AssetVariantVersion.created_at.desc())
            )
        ).all()
    )
