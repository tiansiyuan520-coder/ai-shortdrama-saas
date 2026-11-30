from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.asset_versions import (
    CHARACTER_FIELDS,
    SCENE_FIELDS,
    _media_snapshot,
    _normalize_detail,
    _resolve_media_item,
    add_media_binding,
    asset_read,
    create_asset_version,
    create_initial_asset_version,
    remove_media_binding,
)
from app.application.common import get_media_or_404, get_project_or_404, utcnow
from app.core.errors import ApiError
from app.infrastructure.asset_models import AssetMediaBinding, AssetVersion
from app.infrastructure.database_models import (
    Asset,
    AssetMediaLink,
    CharacterDetail,
    PropDetail,
    SceneDetail,
)
from app.schemas.asset_content import AssetVersionCreate, MediaBindingCreate
from app.schemas.studio import (
    AssetCreate,
    AssetRead,
    AssetType,
    AssetUpdate,
    MediaLinkCreate,
    MediaReferenceRead,
)


async def get_asset_or_404(session: AsyncSession, asset_id: UUID) -> Asset:
    asset = await session.scalar(
        select(Asset).where(Asset.id == asset_id, Asset.deleted_at.is_(None))
    )
    if asset is None:
        raise ApiError(404, "ASSET_NOT_FOUND", "资产不存在或无权访问")
    await get_project_or_404(session, asset.project_id)
    return asset


def _payload_detail(asset_type: str, payload: AssetCreate | AssetUpdate) -> dict[str, object]:
    values = payload.model_dump(exclude_unset=True)
    if asset_type == "character":
        fields = CHARACTER_FIELDS
    elif asset_type == "scene":
        fields = SCENE_FIELDS
    else:
        fields = ("prop_type", "prop_appearance", "usage_status")
    detail = {field: str(values.get(field, "")) for field in fields}
    if asset_type == "prop":
        detail["appearance"] = detail["prop_appearance"]
    return _normalize_detail(asset_type, detail)


def _add_legacy_detail(session: AsyncSession, asset: Asset, detail: dict[str, object]) -> None:
    if asset.asset_type == "character":
        session.add(
            CharacterDetail(
                asset_id=asset.id,
                **{field: str(detail.get(field, "")) for field in CHARACTER_FIELDS},
            )
        )
    elif asset.asset_type == "scene":
        session.add(
            SceneDetail(
                asset_id=asset.id,
                **{field: str(detail.get(field, "")) for field in SCENE_FIELDS},
            )
        )
    else:
        session.add(
            PropDetail(
                asset_id=asset.id,
                prop_type=str(detail.get("prop_type", "")),
                appearance=str(detail.get("prop_appearance", detail.get("appearance", ""))),
                usage_status=str(detail.get("usage_status", "")),
            )
        )


async def asset_dto(session: AsyncSession, asset: Asset) -> AssetRead:
    return await asset_read(session, asset)


async def list_assets(
    session: AsyncSession, project_id: UUID, asset_type: AssetType | None = None
) -> tuple[list[AssetRead], int]:
    await get_project_or_404(session, project_id)
    statement = select(Asset).where(Asset.project_id == project_id, Asset.deleted_at.is_(None))
    if asset_type is not None:
        statement = statement.where(Asset.asset_type == asset_type)
    rows = list((await session.scalars(statement.order_by(Asset.updated_at.desc()))).all())
    return [await asset_read(session, row) for row in rows], len(rows)


async def create_asset(session: AsyncSession, project_id: UUID, payload: AssetCreate) -> AssetRead:
    project = await get_project_or_404(session, project_id)
    if payload.reference_media_id is not None:
        await get_media_or_404(session, payload.reference_media_id, project_id)
    data = payload.model_dump(
        exclude={
            *CHARACTER_FIELDS,
            *SCENE_FIELDS,
            "prop_type",
            "prop_appearance",
            "usage_status",
            "reference_media_id",
        }
    )
    asset = Asset(
        organization_id=project.organization_id,
        project_id=project.id,
        current_version_id=None,
        revision=1,
        **data,
    )
    session.add(asset)
    await session.flush()
    detail = _payload_detail(asset.asset_type, payload)
    _add_legacy_detail(session, asset, detail)
    await create_initial_asset_version(
        session,
        asset,
        detail=detail,
        reference_media_id=payload.reference_media_id,
        actor_ref="asset-create-v1",
    )
    if payload.reference_media_id is not None:
        session.add(
            AssetMediaLink(
                organization_id=project.organization_id,
                project_id=project.id,
                asset_id=asset.id,
                media_id=payload.reference_media_id,
                role="reference",
            )
        )
    await session.flush()
    await session.refresh(asset)
    return await asset_read(session, asset)


async def update_asset(session: AsyncSession, asset_id: UUID, payload: AssetUpdate) -> AssetRead:
    asset = await get_asset_or_404(session, asset_id)
    values = payload.model_dump(exclude_unset=True)
    reference_media_id = values.pop("reference_media_id", None)
    if reference_media_id is not None:
        await get_media_or_404(session, reference_media_id, asset.project_id)
    detail_payload: dict[str, object] = {}
    if asset.asset_type == "character":
        character_values = {field: values[field] for field in CHARACTER_FIELDS if field in values}
        if character_values:
            detail_payload["character"] = character_values
    elif asset.asset_type == "scene":
        scene_values = {field: values[field] for field in SCENE_FIELDS if field in values}
        if scene_values:
            detail_payload["scene"] = scene_values
    else:
        prop_values = {
            field: values[field]
            for field in ("prop_type", "prop_appearance", "usage_status")
            if field in values
        }
        if prop_values:
            detail_payload["prop"] = prop_values
    source = (
        await session.get(AssetVersion, asset.current_version_id)
        if asset.current_version_id is not None
        else None
    )
    target_media = await _media_snapshot(
        session,
        asset_version_id=source.id if source is not None else None,
    )
    if reference_media_id is not None:
        reference_item = await _resolve_media_item(
            session,
            project_id=asset.project_id,
            media_id=reference_media_id,
            role="REFERENCE",
            ordinal=0,
        )
        if not any(
            item.media_id == reference_item.media_id and item.role == reference_item.role
            for item in target_media
        ):
            target_media.append(reference_item)
    await create_asset_version(
        session,
        asset.id,
        asset.project_id,
        AssetVersionCreate(
            display_name=values.get("name"),
            summary=values.get("summary"),
            description=values.get("description"),
            alias_summary=values.get("aliases"),
            status=values.get("status"),
            make_current=True,
            base_revision=asset.revision,
            expected_current_version_id=asset.current_version_id,
            **detail_payload,
        ),
        actor_ref="asset-legacy-update",
        media=target_media,
    )
    await session.flush()
    await session.refresh(asset)
    return await asset_read(session, asset)


async def delete_asset(session: AsyncSession, asset_id: UUID) -> None:
    asset = await get_asset_or_404(session, asset_id)
    asset.deleted_at = utcnow()
    asset.status = "archived"
    await session.flush()


async def link_asset_media(
    session: AsyncSession, asset_id: UUID, payload: MediaLinkCreate
) -> MediaReferenceRead:
    asset = await get_asset_or_404(session, asset_id)
    if asset.current_version_id is None:
        raise ApiError(409, "ASSET_VERSION_REQUIRED", "资产没有可写当前版本")
    binding = await add_media_binding(
        session,
        asset.current_version_id,
        asset.project_id,
        MediaBindingCreate(media_id=payload.media_id, role=payload.role, ordinal=0),
    )
    return MediaReferenceRead(
        media_id=binding.media_id,
        display_name=binding.display_name,
        media_kind=binding.media_kind,  # type: ignore[arg-type]
        role=binding.role,
        content_url=binding.content_url,
    )


async def unlink_asset_media(
    session: AsyncSession, asset_id: UUID, media_id: UUID, role: str
) -> None:
    asset = await get_asset_or_404(session, asset_id)
    if asset.current_version_id is None:
        raise ApiError(409, "ASSET_VERSION_REQUIRED", "资产没有可写当前版本")
    normalized_role = role.strip().upper() or "REFERENCE"
    binding = await session.scalar(
        select(AssetMediaBinding).where(
            AssetMediaBinding.asset_version_id == asset.current_version_id,
            AssetMediaBinding.media_id == media_id,
            AssetMediaBinding.role == normalized_role,
        )
    )
    if binding is None:
        raise ApiError(404, "MEDIA_LINK_NOT_FOUND", "资产与素材关联不存在")
    await remove_media_binding(
        session,
        asset.current_version_id,
        binding.id,
        asset.project_id,
    )
