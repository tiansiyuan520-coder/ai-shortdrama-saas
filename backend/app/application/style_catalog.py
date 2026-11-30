from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.authorization import Actor, actor_from_session, authorize_project
from app.application.common import get_project_or_404
from app.application.production_profiles import ensure_profile
from app.core.errors import ApiError
from app.infrastructure.database_models import Project, ProjectProductionProfile
from app.infrastructure.style_catalog_models import (
    ProjectStyleSelection,
    StyleCatalogGenre,
    StyleCatalogMedia,
    StyleCatalogStyle,
    StyleCatalogVersion,
    StyleCatalogVersionGenre,
    StyleCatalogVersionTag,
)
from app.schemas.style_catalog import (
    ProjectStyleSelectionRead,
    ProjectStyleSelectionWrite,
    StyleCatalogItemRead,
    StyleCatalogListRead,
    StyleGenreRead,
    StyleMediaRead,
    StyleTagRead,
)

PRODUCTION_TYPES = {"LIVE_ACTION", "ANIME_2D", "ANIME_3D", "MOTION_COMIC"}


def _media_read(row: StyleCatalogMedia) -> StyleMediaRead:
    return StyleMediaRead.model_validate(row)


def _item_from_rows(
    *,
    style: StyleCatalogStyle,
    version: StyleCatalogVersion,
    media: Sequence[StyleCatalogMedia],
    genres: Sequence[StyleCatalogGenre],
    tags: Sequence[StyleCatalogVersionTag],
) -> StyleCatalogItemRead:
    covers = [row for row in media if row.media_role == "COVER"]
    if len(covers) != 1:
        raise ApiError(
            500,
            "STYLE_CATALOG_MEDIA_INVALID",
            "风格目录缺少唯一的封面素材",
        )
    references = [row for row in media if row.media_role in {"CHARACTER", "SCENE", "ATMOSPHERE"}]
    return StyleCatalogItemRead(
        style_id=style.id,
        style_key=style.style_key,
        production_type=style.production_type,
        version_id=version.id,
        version_no=version.version_no,
        name=version.name,
        one_line_description=version.one_line_description,
        color_palette=version.color_palette,
        lighting=version.lighting,
        materials=version.materials,
        character_proportion=version.character_proportion,
        camera_language=version.camera_language,
        render_features=version.render_features,
        recommendation_reason=version.recommendation_reason,
        ai_recommended=version.ai_recommended,
        beginner_friendly=version.beginner_friendly,
        popular=version.popular,
        sample_status=version.sample_status,
        sample_verification_note=version.sample_verification_note,
        commercial_clearance_status=version.commercial_clearance_status,
        cover=_media_read(covers[0]),
        references=[_media_read(row) for row in references],
        genres=[StyleGenreRead(genre_key=row.genre_key, label=row.label) for row in genres],
        tags=[
            StyleTagRead(dimension=row.dimension, tag_key=row.tag_key, label=row.label)
            for row in tags
        ],
    )


async def _build_items(
    session: AsyncSession,
    versions: Sequence[StyleCatalogVersion],
) -> list[StyleCatalogItemRead]:
    if not versions:
        return []
    style_ids = {row.style_id for row in versions}
    version_ids = [row.id for row in versions]
    styles = {
        row.id: row
        for row in (
            await session.scalars(
                select(StyleCatalogStyle).where(StyleCatalogStyle.id.in_(style_ids))
            )
        ).all()
    }
    media_rows = list(
        (
            await session.scalars(
                select(StyleCatalogMedia)
                .where(StyleCatalogMedia.style_version_id.in_(version_ids))
                .order_by(StyleCatalogMedia.media_role, StyleCatalogMedia.ordinal)
            )
        ).all()
    )
    genre_rows = list(
        (
            await session.scalars(
                select(StyleCatalogGenre)
                .join(
                    StyleCatalogVersionGenre,
                    StyleCatalogVersionGenre.genre_key == StyleCatalogGenre.genre_key,
                )
                .where(StyleCatalogVersionGenre.style_version_id.in_(version_ids))
                .order_by(StyleCatalogGenre.display_order, StyleCatalogGenre.label)
            )
        ).all()
    )
    version_genres = list(
        (
            await session.scalars(
                select(StyleCatalogVersionGenre).where(
                    StyleCatalogVersionGenre.style_version_id.in_(version_ids)
                )
            )
        ).all()
    )
    tag_rows = list(
        (
            await session.scalars(
                select(StyleCatalogVersionTag)
                .where(StyleCatalogVersionTag.style_version_id.in_(version_ids))
                .order_by(StyleCatalogVersionTag.ordinal)
            )
        ).all()
    )
    genre_by_key = {row.genre_key: row for row in genre_rows}
    genre_keys_by_version: dict[UUID, set[str]] = {}
    for row in version_genres:
        genre_keys_by_version.setdefault(row.style_version_id, set()).add(row.genre_key)
    media_by_version: dict[UUID, list[StyleCatalogMedia]] = {}
    for row in media_rows:
        media_by_version.setdefault(row.style_version_id, []).append(row)
    tags_by_version: dict[UUID, list[StyleCatalogVersionTag]] = {}
    for row in tag_rows:
        tags_by_version.setdefault(row.style_version_id, []).append(row)

    items: list[StyleCatalogItemRead] = []
    for version in versions:
        style = styles[version.style_id]
        items.append(
            _item_from_rows(
                style=style,
                version=version,
                media=media_by_version.get(version.id, []),
                genres=[
                    genre_by_key[key]
                    for key in sorted(
                        genre_keys_by_version.get(version.id, set()),
                        key=lambda item: genre_by_key[item].display_order,
                    )
                ],
                tags=tags_by_version.get(version.id, []),
            )
        )
    return items


async def _catalog_filter_options(
    session: AsyncSession,
    production_type: str | None,
) -> tuple[list[StyleGenreRead], list[StyleTagRead]]:
    version_query: Select[tuple[UUID]] = select(StyleCatalogVersion.id).join(
        StyleCatalogStyle,
        StyleCatalogStyle.current_version_id == StyleCatalogVersion.id,
    )
    if production_type is not None:
        version_query = version_query.where(
            StyleCatalogStyle.production_type == production_type,
            StyleCatalogStyle.status == "ACTIVE",
        )
    version_ids = list((await session.scalars(version_query)).all())
    if not version_ids:
        return [], []
    genres = list(
        (
            await session.scalars(
                select(StyleCatalogGenre)
                .join(
                    StyleCatalogVersionGenre,
                    StyleCatalogVersionGenre.genre_key == StyleCatalogGenre.genre_key,
                )
                .where(StyleCatalogVersionGenre.style_version_id.in_(version_ids))
                .distinct()
                .order_by(StyleCatalogGenre.display_order, StyleCatalogGenre.label)
            )
        ).all()
    )
    tags = list(
        (
            await session.scalars(
                select(StyleCatalogVersionTag)
                .where(StyleCatalogVersionTag.style_version_id.in_(version_ids))
                .distinct()
                .order_by(StyleCatalogVersionTag.ordinal)
            )
        ).all()
    )
    return (
        [StyleGenreRead(genre_key=row.genre_key, label=row.label) for row in genres],
        [
            StyleTagRead(dimension=row.dimension, tag_key=row.tag_key, label=row.label)
            for row in tags
        ],
    )


async def list_style_catalog(
    session: AsyncSession,
    *,
    production_type: str | None = None,
    genre_key: str | None = None,
    tag_key: str | None = None,
    query: str | None = None,
) -> StyleCatalogListRead:
    if production_type is not None and production_type not in PRODUCTION_TYPES:
        raise ApiError(422, "PRODUCTION_TYPE_INVALID", "未知制作类型")
    statement = (
        select(StyleCatalogStyle, StyleCatalogVersion)
        .join(
            StyleCatalogVersion,
            StyleCatalogStyle.current_version_id == StyleCatalogVersion.id,
        )
        .where(StyleCatalogStyle.status == "ACTIVE")
    )
    if production_type is not None:
        statement = statement.where(StyleCatalogStyle.production_type == production_type)
    if genre_key:
        statement = statement.where(
            select(StyleCatalogVersionGenre)
            .where(
                StyleCatalogVersionGenre.style_version_id == StyleCatalogVersion.id,
                StyleCatalogVersionGenre.genre_key == genre_key,
            )
            .exists()
        )
    if tag_key:
        statement = statement.where(
            select(StyleCatalogVersionTag)
            .where(
                StyleCatalogVersionTag.style_version_id == StyleCatalogVersion.id,
                StyleCatalogVersionTag.tag_key == tag_key,
            )
            .exists()
        )
    if query:
        normalized_query = query.strip()
        if normalized_query:
            pattern = f"%{normalized_query}%"
            statement = statement.where(
                or_(
                    StyleCatalogVersion.name.ilike(pattern),
                    StyleCatalogVersion.one_line_description.ilike(pattern),
                )
            )
    rows = list((await session.execute(statement.order_by(StyleCatalogStyle.display_order))).all())
    versions = [version for _, version in rows]
    items = await _build_items(session, versions)
    genres, tags = await _catalog_filter_options(session, production_type)
    return StyleCatalogListRead(
        items=items,
        total=len(items),
        production_type=production_type,
        genres=genres,
        tags=tags,
    )


async def get_style_item(session: AsyncSession, style_id: UUID) -> StyleCatalogItemRead:
    row = (
        await session.execute(
            select(StyleCatalogStyle, StyleCatalogVersion)
            .join(
                StyleCatalogVersion,
                StyleCatalogStyle.current_version_id == StyleCatalogVersion.id,
            )
            .where(
                StyleCatalogStyle.id == style_id,
                StyleCatalogStyle.status == "ACTIVE",
            )
        )
    ).one_or_none()
    if row is None:
        raise ApiError(404, "STYLE_NOT_FOUND", "视觉风格不存在或未开放")
    return (await _build_items(session, [row[1]]))[0]


async def _get_selected_item(
    session: AsyncSession,
    selection: ProjectStyleSelection,
) -> StyleCatalogItemRead:
    style = await session.get(StyleCatalogStyle, selection.style_id)
    version = await session.get(StyleCatalogVersion, selection.style_version_id)
    if style is None or version is None:
        raise ApiError(
            409,
            "STYLE_SELECTION_REFERENCE_INVALID",
            "项目选择引用的视觉风格已不可用",
        )
    return (await _build_items(session, [version]))[0]


async def _selection_read(
    session: AsyncSession,
    selection: ProjectStyleSelection,
) -> ProjectStyleSelectionRead:
    genre = await session.get(StyleCatalogGenre, selection.genre_key)
    if genre is None:
        raise ApiError(
            409,
            "STYLE_SELECTION_REFERENCE_INVALID",
            "项目选择引用的故事题材已不可用",
        )
    item = await _get_selected_item(session, selection)
    return ProjectStyleSelectionRead(
        project_id=selection.project_id,
        production_type=selection.production_type,
        genre=StyleGenreRead(genre_key=genre.genre_key, label=genre.label),
        style=item,
        selected_by=selection.selected_by,
        updated_at=selection.updated_at,
    )


async def get_project_style_selection(
    session: AsyncSession,
    project_id: UUID,
) -> ProjectStyleSelectionRead | None:
    await get_project_or_404(session, project_id)
    selection = await session.scalar(
        select(ProjectStyleSelection).where(ProjectStyleSelection.project_id == project_id)
    )
    return None if selection is None else await _selection_read(session, selection)


async def _assign_style_selection(
    session: AsyncSession,
    *,
    project: Project,
    profile: ProjectProductionProfile,
    payload: ProjectStyleSelectionWrite,
    actor: Actor,
    existing: ProjectStyleSelection | None = None,
) -> ProjectStyleSelection:
    if profile.production_type not in PRODUCTION_TYPES:
        raise ApiError(
            409,
            "STYLE_PRODUCTION_TYPE_REQUIRED",
            "请先确认作品类型，再选择视觉风格",
        )
    style = await session.get(StyleCatalogStyle, payload.style_id)
    if style is None or style.status != "ACTIVE" or style.current_version_id is None:
        raise ApiError(409, "STYLE_NOT_AVAILABLE", "该视觉风格未开放或已归档")
    if style.production_type != profile.production_type:
        raise ApiError(
            409,
            "STYLE_PRODUCTION_TYPE_MISMATCH",
            "该视觉风格不属于当前作品类型",
        )
    genre = await session.get(StyleCatalogGenre, payload.genre_key)
    if genre is None:
        raise ApiError(409, "STYLE_GENRE_NOT_FOUND", "故事题材不存在")
    link = await session.get(
        StyleCatalogVersionGenre,
        (style.current_version_id, payload.genre_key),
    )
    if link is None:
        raise ApiError(
            409,
            "STYLE_GENRE_MISMATCH",
            "该视觉风格不支持当前故事题材",
        )
    version = await session.get(StyleCatalogVersion, style.current_version_id)
    if version is None:
        raise ApiError(500, "STYLE_CURRENT_VERSION_MISSING", "视觉风格缺少当前版本")

    if existing is None:
        selection = ProjectStyleSelection(
            organization_id=project.organization_id,
            project_id=project.id,
            style_id=style.id,
            style_version_id=version.id,
            production_type=style.production_type,
            genre_key=genre.genre_key,
            selected_by=actor.user_ref[:120],
        )
        session.add(selection)
    else:
        selection = existing
        selection.style_id = style.id
        selection.style_version_id = version.id
        selection.production_type = style.production_type
        selection.genre_key = genre.genre_key
        selection.selected_by = actor.user_ref[:120]
    project.genre = genre.label
    project.style = version.name
    await session.flush()
    await session.refresh(selection)
    return selection


async def assign_for_new_project(
    session: AsyncSession,
    *,
    project: Project,
    profile: ProjectProductionProfile,
    style_id: UUID,
    genre_key: str,
) -> None:
    actor = actor_from_session(session)
    await _assign_style_selection(
        session,
        project=project,
        profile=profile,
        payload=ProjectStyleSelectionWrite(style_id=style_id, genre_key=genre_key),
        actor=actor,
    )


async def update_project_style_selection(
    session: AsyncSession,
    project_id: UUID,
    payload: ProjectStyleSelectionWrite,
) -> ProjectStyleSelectionRead:
    actor = await authorize_project(session, project_id, minimum_role="EDITOR")
    project = (
        await session.scalars(
            select(Project)
            .where(
                Project.id == project_id,
                Project.deleted_at.is_(None),
            )
            .with_for_update()
        )
    ).one_or_none()
    if project is None:
        raise ApiError(404, "PROJECT_NOT_FOUND", "项目不存在或无权访问")
    profile = await ensure_profile(session, project)
    existing = await session.scalar(
        select(ProjectStyleSelection)
        .where(ProjectStyleSelection.project_id == project_id)
        .with_for_update()
    )
    selection = await _assign_style_selection(
        session,
        project=project,
        profile=profile,
        payload=payload,
        actor=actor,
        existing=existing,
    )
    return await _selection_read(session, selection)


async def count_selections(session: AsyncSession, project_id: UUID) -> int:
    return int(
        await session.scalar(
            select(func.count())
            .select_from(ProjectStyleSelection)
            .where(ProjectStyleSelection.project_id == project_id)
        )
        or 0
    )
