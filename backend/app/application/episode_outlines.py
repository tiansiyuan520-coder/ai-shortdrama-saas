from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.story_content_common import (
    activate_version,
    digest_payload,
    get_character_asset_or_404,
    get_episode_or_404,
    get_project_for_content,
    lock_project_for_content,
    require_current_mutation,
    validate_source_anchor_binding,
)
from app.core.errors import ApiError
from app.infrastructure.database_models import (
    EpisodeOutline,
    EpisodeOutlineCharacter,
    EpisodeOutlineSource,
    EpisodeOutlineVersion,
)
from app.schemas.story_content import (
    EpisodeOutlineCharacterRead,
    EpisodeOutlineSourceRead,
    EpisodeOutlineVersionCreate,
    EpisodeOutlineVersionRead,
    VersionActivation,
)


async def get_or_create_episode_outline(
    session: AsyncSession,
    episode_id: UUID,
    project_id: UUID,
    *,
    lock: bool = False,
) -> EpisodeOutline:
    episode = await get_episode_or_404(session, episode_id, project_id)
    await session.execute(
        insert(EpisodeOutline)
        .values(
            id=uuid4(),
            organization_id=episode.organization_id,
            project_id=episode.project_id,
            episode_id=episode.id,
            revision=1,
            status="DRAFT",
        )
        .on_conflict_do_nothing(index_elements=[EpisodeOutline.episode_id])
    )
    statement = select(EpisodeOutline).where(
        EpisodeOutline.episode_id == episode.id,
        EpisodeOutline.project_id == project_id,
    )
    if lock:
        statement = statement.with_for_update()
    return await session.scalar(statement)


async def _children_for_versions(
    session: AsyncSession,
    version_ids: list[UUID],
) -> tuple[dict[UUID, list[EpisodeOutlineCharacter]], dict[UUID, list[EpisodeOutlineSource]]]:
    if not version_ids:
        return {}, {}
    character_rows = list(
        (
            await session.scalars(
                select(EpisodeOutlineCharacter)
                .where(EpisodeOutlineCharacter.episode_outline_version_id.in_(version_ids))
                .order_by(EpisodeOutlineCharacter.ordinal)
            )
        ).all()
    )
    source_rows = list(
        (
            await session.scalars(
                select(EpisodeOutlineSource)
                .where(EpisodeOutlineSource.episode_outline_version_id.in_(version_ids))
                .order_by(EpisodeOutlineSource.ordinal)
            )
        ).all()
    )
    characters: dict[UUID, list[EpisodeOutlineCharacter]] = {}
    sources: dict[UUID, list[EpisodeOutlineSource]] = {}
    for row in character_rows:
        characters.setdefault(row.episode_outline_version_id, []).append(row)
    for row in source_rows:
        sources.setdefault(row.episode_outline_version_id, []).append(row)
    return characters, sources


def outline_version_read(
    version: EpisodeOutlineVersion,
    characters: list[EpisodeOutlineCharacter],
    sources: list[EpisodeOutlineSource],
) -> EpisodeOutlineVersionRead:
    data = EpisodeOutlineVersionRead.model_validate(version).model_dump()
    data["characters"] = [
        EpisodeOutlineCharacterRead(
            character_asset_id=row.character_asset_id,
            role_in_episode=row.role_in_episode,
            ordinal=row.ordinal,
        )
        for row in characters
    ]
    data["sources"] = [
        EpisodeOutlineSourceRead(
            source_version_id=row.source_version_id,
            start_codepoint=row.start_codepoint,
            end_codepoint=row.end_codepoint,
            anchor_digest=row.anchor_digest,
            ordinal=row.ordinal,
        )
        for row in sources
    ]
    return EpisodeOutlineVersionRead.model_validate(data)


async def list_outline_versions(
    session: AsyncSession,
    episode_id: UUID,
    project_id: UUID,
) -> list[EpisodeOutlineVersionRead]:
    outline = await get_or_create_episode_outline(session, episode_id, project_id)
    versions = list(
        (
            await session.scalars(
                select(EpisodeOutlineVersion)
                .where(EpisodeOutlineVersion.episode_outline_id == outline.id)
                .order_by(EpisodeOutlineVersion.version_no.desc())
            )
        ).all()
    )
    characters, sources = await _children_for_versions(
        session,
        [version.id for version in versions],
    )
    return [
        outline_version_read(
            version,
            characters.get(version.id, []),
            sources.get(version.id, []),
        )
        for version in versions
    ]


async def _validate_outline_inputs(
    session: AsyncSession,
    project_id: UUID,
    payload: EpisodeOutlineVersionCreate,
) -> None:
    character_ids = [row.character_asset_id for row in payload.characters]
    ordinals = [row.ordinal for row in payload.characters]
    if len(character_ids) != len(set(character_ids)) or len(ordinals) != len(set(ordinals)):
        raise ApiError(422, "EPISODE_OUTLINE_INVALID", "大纲角色或序号不能重复")
    for character_id in character_ids:
        await get_character_asset_or_404(
            session,
            character_id,
            project_id,
            error_code="EPISODE_OUTLINE_INVALID",
        )
    source_ordinals = [row.ordinal for row in payload.sources]
    if len(source_ordinals) != len(set(source_ordinals)):
        raise ApiError(422, "EPISODE_OUTLINE_INVALID", "大纲源文区间序号不能重复")
    ordered_sources = sorted(payload.sources, key=lambda row: row.start_codepoint)
    for previous, current in zip(ordered_sources, ordered_sources[1:], strict=False):
        if current.start_codepoint < previous.end_codepoint:
            raise ApiError(409, "OUTLINE_SOURCE_OVERLAP", "同一大纲的源文区间不能重叠")
    for source in payload.sources:
        await validate_source_anchor_binding(
            session,
            project_id=project_id,
            source_version_id=source.source_version_id,
            start_codepoint=source.start_codepoint,
            end_codepoint=source.end_codepoint,
            anchor_digest=source.anchor_digest,
        )


async def _check_cross_episode_overlap(
    session: AsyncSession,
    outline: EpisodeOutline,
    payload: EpisodeOutlineVersionCreate,
) -> None:
    for source in payload.sources:
        overlap = await session.scalar(
            select(EpisodeOutlineSource.id)
            .join(
                EpisodeOutlineVersion,
                EpisodeOutlineVersion.id == EpisodeOutlineSource.episode_outline_version_id,
            )
            .join(
                EpisodeOutline,
                EpisodeOutline.id == EpisodeOutlineVersion.episode_outline_id,
            )
            .where(
                EpisodeOutline.project_id == outline.project_id,
                EpisodeOutline.episode_id != outline.episode_id,
                EpisodeOutline.current_version_id == EpisodeOutlineVersion.id,
                EpisodeOutlineSource.source_version_id == source.source_version_id,
                EpisodeOutlineSource.start_codepoint < source.end_codepoint,
                EpisodeOutlineSource.end_codepoint > source.start_codepoint,
            )
            .limit(1)
        )
        if overlap is not None:
            raise ApiError(
                409,
                "OUTLINE_SOURCE_OVERLAP",
                "当前正式分集大纲的源文区间不能重叠",
            )


async def create_outline_version(
    session: AsyncSession,
    episode_id: UUID,
    project_id: UUID,
    payload: EpisodeOutlineVersionCreate,
    *,
    actor_ref: str = "development-user",
) -> EpisodeOutlineVersionRead:
    if payload.make_current:
        await lock_project_for_content(session, project_id)
    else:
        await get_project_for_content(session, project_id)
    outline = await get_or_create_episode_outline(
        session,
        episode_id,
        project_id,
        lock=True,
    )
    if payload.make_current:
        require_current_mutation(
            outline,
            base_revision=payload.base_revision or 0,
            expected_current_version_id=payload.expected_current_version_id,
        )
    await _validate_outline_inputs(session, project_id, payload)
    if payload.make_current:
        await _check_cross_episode_overlap(session, outline, payload)
    next_no = (
        int(
            await session.scalar(
                select(func.coalesce(func.max(EpisodeOutlineVersion.version_no), 0)).where(
                    EpisodeOutlineVersion.episode_outline_id == outline.id
                )
            )
            or 0
        )
        + 1
    )
    content = payload.model_dump(
        exclude={"make_current", "base_revision", "expected_current_version_id"}
    )
    version = EpisodeOutlineVersion(
        organization_id=outline.organization_id,
        project_id=outline.project_id,
        episode_outline_id=outline.id,
        version_no=next_no,
        title=payload.title,
        hook=payload.hook,
        summary=payload.summary,
        core_event=payload.core_event,
        conflict=payload.conflict,
        climax=payload.climax,
        ending_hook=payload.ending_hook,
        target_duration_seconds=payload.target_duration_seconds,
        content_digest=digest_payload(content=content),
        basis_digest=digest_payload(
            sources=[source.model_dump(mode="json") for source in payload.sources],
            characters=[row.model_dump(mode="json") for row in payload.characters],
        ),
        created_by=actor_ref[:120],
    )
    session.add(version)
    await session.flush()
    character_rows = [
        EpisodeOutlineCharacter(
            organization_id=outline.organization_id,
            project_id=outline.project_id,
            episode_outline_version_id=version.id,
            character_asset_id=row.character_asset_id,
            role_in_episode=row.role_in_episode,
            ordinal=row.ordinal,
        )
        for row in payload.characters
    ]
    source_rows = [
        EpisodeOutlineSource(
            organization_id=outline.organization_id,
            project_id=outline.project_id,
            episode_outline_version_id=version.id,
            source_version_id=row.source_version_id,
            start_codepoint=row.start_codepoint,
            end_codepoint=row.end_codepoint,
            anchor_digest=row.anchor_digest,
            ordinal=row.ordinal,
        )
        for row in payload.sources
    ]
    session.add_all([*character_rows, *source_rows])
    await session.flush()
    if payload.make_current:
        activate_version(outline, version, version.id)
    await session.flush()
    return outline_version_read(version, character_rows, source_rows)


async def activate_outline_version(
    session: AsyncSession,
    project_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
) -> EpisodeOutlineVersionRead:
    await lock_project_for_content(session, project_id)
    version = await session.scalar(
        select(EpisodeOutlineVersion).where(
            EpisodeOutlineVersion.id == version_id,
            EpisodeOutlineVersion.project_id == project_id,
        )
    )
    if version is None:
        raise ApiError(404, "EPISODE_OUTLINE_VERSION_NOT_FOUND", "分集大纲版本不存在")
    outline = await session.scalar(
        select(EpisodeOutline)
        .where(EpisodeOutline.id == version.episode_outline_id)
        .with_for_update()
    )
    if outline is None:
        raise ApiError(404, "EPISODE_OUTLINE_NOT_FOUND", "分集大纲不存在")
    require_current_mutation(
        outline,
        base_revision=payload.base_revision,
        expected_current_version_id=payload.expected_current_version_id,
    )
    characters, sources = await _children_for_versions(session, [version.id])
    outline_payload = EpisodeOutlineVersionCreate(
        title=version.title,
        sources=[
            {
                "source_version_id": row.source_version_id,
                "start_codepoint": row.start_codepoint,
                "end_codepoint": row.end_codepoint,
                "anchor_digest": row.anchor_digest,
                "ordinal": row.ordinal,
            }
            for row in sources.get(version.id, [])
        ],
        make_current=True,
        base_revision=payload.base_revision,
        expected_current_version_id=payload.expected_current_version_id,
    )
    await _check_cross_episode_overlap(session, outline, outline_payload)
    activate_version(outline, version, version.id)
    await session.flush()
    return outline_version_read(
        version,
        characters.get(version.id, []),
        sources.get(version.id, []),
    )
