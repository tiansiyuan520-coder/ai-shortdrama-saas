from __future__ import annotations

from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.story_content_common import (
    activate_version,
    digest_payload,
    get_character_asset_or_404,
    get_project_for_content,
    require_current_mutation,
)
from app.core.errors import ApiError
from app.domain.script_structure import RelationshipDirection
from app.infrastructure.database_models import (
    CharacterBible,
    CharacterBibleVersion,
    CharacterRelationship,
    CharacterRelationshipVersion,
)
from app.schemas.story_content import (
    CharacterBibleCreate,
    CharacterBibleVersionCreate,
    CharacterRelationshipCreate,
    CharacterRelationshipVersionCreate,
    VersionActivation,
)


async def get_character_bible_or_404(
    session: AsyncSession,
    character_bible_id: UUID,
    project_id: UUID,
    *,
    lock: bool = False,
) -> CharacterBible:
    await get_project_for_content(session, project_id)
    statement = select(CharacterBible).where(
        CharacterBible.id == character_bible_id,
        CharacterBible.project_id == project_id,
    )
    if lock:
        statement = statement.with_for_update()
    bible = await session.scalar(statement)
    if bible is None:
        raise ApiError(404, "CHARACTER_BIBLE_NOT_FOUND", "角色 Bible 不存在或无权访问")
    return bible


async def list_character_bibles(session: AsyncSession, project_id: UUID) -> list[CharacterBible]:
    await get_project_for_content(session, project_id)
    return list(
        (
            await session.scalars(
                select(CharacterBible)
                .where(CharacterBible.project_id == project_id)
                .order_by(CharacterBible.created_at.asc())
            )
        ).all()
    )


async def create_character_bible(
    session: AsyncSession,
    project_id: UUID,
    payload: CharacterBibleCreate,
) -> CharacterBible:
    project = await get_project_for_content(session, project_id)
    asset = await get_character_asset_or_404(session, payload.asset_id, project_id)
    existing = await session.scalar(
        select(CharacterBible).where(
            CharacterBible.project_id == project_id,
            CharacterBible.asset_id == asset.id,
        )
    )
    if existing is not None:
        raise ApiError(409, "CHARACTER_BIBLE_ALREADY_EXISTS", "该角色已有 Character Bible")
    bible = CharacterBible(
        organization_id=project.organization_id,
        project_id=project.id,
        asset_id=asset.id,
        revision=1,
        status="DRAFT",
    )
    session.add(bible)
    await session.flush()
    return bible


async def list_character_bible_versions(
    session: AsyncSession,
    character_bible_id: UUID,
    project_id: UUID,
) -> list[CharacterBibleVersion]:
    await get_character_bible_or_404(session, character_bible_id, project_id)
    return list(
        (
            await session.scalars(
                select(CharacterBibleVersion)
                .where(
                    CharacterBibleVersion.character_bible_id == character_bible_id,
                    CharacterBibleVersion.project_id == project_id,
                )
                .order_by(CharacterBibleVersion.version_no.desc())
            )
        ).all()
    )


async def create_character_bible_version(
    session: AsyncSession,
    character_bible_id: UUID,
    project_id: UUID,
    payload: CharacterBibleVersionCreate,
    *,
    actor_ref: str = "development-user",
) -> CharacterBibleVersion:
    bible = await get_character_bible_or_404(
        session,
        character_bible_id,
        project_id,
        lock=True,
    )
    if payload.make_current:
        require_current_mutation(
            bible,
            base_revision=payload.base_revision or 0,
            expected_current_version_id=payload.expected_current_version_id,
        )
    next_no = (
        int(
            await session.scalar(
                select(func.coalesce(func.max(CharacterBibleVersion.version_no), 0)).where(
                    CharacterBibleVersion.character_bible_id == bible.id
                )
            )
            or 0
        )
        + 1
    )
    values = payload.model_dump(
        exclude={"make_current", "base_revision", "expected_current_version_id"}
    )
    version = CharacterBibleVersion(
        organization_id=bible.organization_id,
        project_id=bible.project_id,
        character_bible_id=bible.id,
        version_no=next_no,
        **values,
        content_digest=digest_payload(content=values),
        basis_digest=digest_payload(asset_id=bible.asset_id),
        created_by=actor_ref[:120],
    )
    session.add(version)
    await session.flush()
    if payload.make_current:
        activate_version(bible, version, version.id)
    await session.flush()
    return version


async def activate_character_bible_version(
    session: AsyncSession,
    project_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
) -> CharacterBibleVersion:
    await get_project_for_content(session, project_id)
    version = await session.scalar(
        select(CharacterBibleVersion).where(
            CharacterBibleVersion.id == version_id,
            CharacterBibleVersion.project_id == project_id,
        )
    )
    if version is None:
        raise ApiError(404, "CHARACTER_BIBLE_VERSION_NOT_FOUND", "角色 Bible 版本不存在")
    bible = await get_character_bible_or_404(
        session,
        version.character_bible_id,
        project_id,
        lock=True,
    )
    require_current_mutation(
        bible,
        base_revision=payload.base_revision,
        expected_current_version_id=payload.expected_current_version_id,
    )
    activate_version(bible, version, version.id)
    await session.flush()
    return version


async def get_character_relationship_or_404(
    session: AsyncSession,
    relationship_id: UUID,
    project_id: UUID,
    *,
    lock: bool = False,
) -> CharacterRelationship:
    await get_project_for_content(session, project_id)
    statement = select(CharacterRelationship).where(
        CharacterRelationship.id == relationship_id,
        CharacterRelationship.project_id == project_id,
    )
    if lock:
        statement = statement.with_for_update()
    relationship = await session.scalar(statement)
    if relationship is None:
        raise ApiError(404, "CHARACTER_RELATIONSHIP_NOT_FOUND", "角色关系不存在或无权访问")
    return relationship


async def list_character_relationships(
    session: AsyncSession,
    project_id: UUID,
) -> list[CharacterRelationship]:
    await get_project_for_content(session, project_id)
    return list(
        (
            await session.scalars(
                select(CharacterRelationship)
                .where(CharacterRelationship.project_id == project_id)
                .order_by(CharacterRelationship.created_at.asc())
            )
        ).all()
    )


async def create_character_relationship(
    session: AsyncSession,
    project_id: UUID,
    payload: CharacterRelationshipCreate,
) -> CharacterRelationship:
    project = await get_project_for_content(session, project_id)
    if payload.from_character_asset_id == payload.to_character_asset_id:
        raise ApiError(422, "CHARACTER_RELATIONSHIP_INVALID", "角色不能与自身建立关系")
    await get_character_asset_or_404(
        session,
        payload.from_character_asset_id,
        project_id,
        error_code="CHARACTER_RELATIONSHIP_INVALID",
    )
    await get_character_asset_or_404(
        session,
        payload.to_character_asset_id,
        project_id,
        error_code="CHARACTER_RELATIONSHIP_INVALID",
    )
    direction = payload.direction_type.upper()
    try:
        direction_enum = RelationshipDirection(direction)
    except ValueError as exc:
        raise ApiError(422, "CHARACTER_RELATIONSHIP_INVALID", "未知的关系方向") from exc
    existing_key = await session.scalar(
        select(CharacterRelationship).where(
            CharacterRelationship.project_id == project_id,
            CharacterRelationship.relation_key == payload.relation_key,
        )
    )
    if existing_key is not None:
        raise ApiError(409, "CHARACTER_RELATIONSHIP_INVALID", "关系键已存在")
    if direction_enum == RelationshipDirection.BIDIRECTIONAL:
        duplicate = await session.scalar(
            select(CharacterRelationship).where(
                CharacterRelationship.project_id == project_id,
                CharacterRelationship.direction_type == "BIDIRECTIONAL",
                or_(
                    and_(
                        CharacterRelationship.from_character_asset_id
                        == payload.from_character_asset_id,
                        CharacterRelationship.to_character_asset_id
                        == payload.to_character_asset_id,
                    ),
                    and_(
                        CharacterRelationship.from_character_asset_id
                        == payload.to_character_asset_id,
                        CharacterRelationship.to_character_asset_id
                        == payload.from_character_asset_id,
                    ),
                ),
            )
        )
        if duplicate is not None:
            raise ApiError(
                409,
                "CHARACTER_RELATIONSHIP_INVALID",
                "双向关系已存在相同角色组合",
            )
    relationship = CharacterRelationship(
        organization_id=project.organization_id,
        project_id=project.id,
        from_character_asset_id=payload.from_character_asset_id,
        to_character_asset_id=payload.to_character_asset_id,
        relation_key=payload.relation_key,
        direction_type=direction_enum.value,
        revision=1,
        status="DRAFT",
    )
    session.add(relationship)
    await session.flush()
    return relationship


async def list_character_relationship_versions(
    session: AsyncSession,
    relationship_id: UUID,
    project_id: UUID,
) -> list[CharacterRelationshipVersion]:
    await get_character_relationship_or_404(session, relationship_id, project_id)
    return list(
        (
            await session.scalars(
                select(CharacterRelationshipVersion)
                .where(
                    CharacterRelationshipVersion.character_relationship_id == relationship_id,
                    CharacterRelationshipVersion.project_id == project_id,
                )
                .order_by(CharacterRelationshipVersion.version_no.desc())
            )
        ).all()
    )


async def create_character_relationship_version(
    session: AsyncSession,
    relationship_id: UUID,
    project_id: UUID,
    payload: CharacterRelationshipVersionCreate,
    *,
    actor_ref: str = "development-user",
) -> CharacterRelationshipVersion:
    relationship = await get_character_relationship_or_404(
        session,
        relationship_id,
        project_id,
        lock=True,
    )
    if payload.make_current:
        require_current_mutation(
            relationship,
            base_revision=payload.base_revision or 0,
            expected_current_version_id=payload.expected_current_version_id,
        )
    next_no = (
        int(
            await session.scalar(
                select(func.coalesce(func.max(CharacterRelationshipVersion.version_no), 0)).where(
                    CharacterRelationshipVersion.character_relationship_id == relationship.id
                )
            )
            or 0
        )
        + 1
    )
    values = payload.model_dump(
        exclude={"make_current", "base_revision", "expected_current_version_id"}
    )
    content = {
        **values,
        "relation_key": relationship.relation_key,
        "from_character_asset_id": relationship.from_character_asset_id,
        "to_character_asset_id": relationship.to_character_asset_id,
        "direction_type": relationship.direction_type,
    }
    version = CharacterRelationshipVersion(
        organization_id=relationship.organization_id,
        project_id=relationship.project_id,
        character_relationship_id=relationship.id,
        version_no=next_no,
        **values,
        content_digest=digest_payload(content=content),
        created_by=actor_ref[:120],
    )
    session.add(version)
    await session.flush()
    if payload.make_current:
        activate_version(relationship, version, version.id)
    await session.flush()
    return version


async def activate_character_relationship_version(
    session: AsyncSession,
    project_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
) -> CharacterRelationshipVersion:
    await get_project_for_content(session, project_id)
    version = await session.scalar(
        select(CharacterRelationshipVersion).where(
            CharacterRelationshipVersion.id == version_id,
            CharacterRelationshipVersion.project_id == project_id,
        )
    )
    if version is None:
        raise ApiError(404, "CHARACTER_RELATIONSHIP_VERSION_NOT_FOUND", "角色关系版本不存在")
    relationship = await get_character_relationship_or_404(
        session,
        version.character_relationship_id,
        project_id,
        lock=True,
    )
    require_current_mutation(
        relationship,
        base_revision=payload.base_revision,
        expected_current_version_id=payload.expected_current_version_id,
    )
    activate_version(relationship, version, version.id)
    await session.flush()
    return version
