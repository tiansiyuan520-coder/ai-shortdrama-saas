from uuid import UUID

from fastapi import APIRouter, Response, status

from app.api.v1.dependencies import SessionDep
from app.application import asset_continuity, asset_versions
from app.schemas.asset_content import (
    AssetAliasCreate,
    AssetAliasImportPreview,
    AssetAliasRead,
    AssetMediaBindingRead,
    AssetVariantCreate,
    AssetVariantListRead,
    AssetVariantRead,
    AssetVariantVersionCreate,
    AssetVariantVersionRead,
    AssetVersionCreate,
    AssetVersionListRead,
    AssetVersionRead,
    CharacterOutfitCreate,
    CharacterOutfitListRead,
    CharacterOutfitRead,
    CharacterOutfitVersionCreate,
    CharacterOutfitVersionRead,
    CharacterStateCreate,
    CharacterStateListRead,
    CharacterStateOutfitLinkCreate,
    CharacterStateOutfitLinkRead,
    CharacterStateRead,
    CharacterStateVersionCreate,
    CharacterStateVersionRead,
    MediaBindingCreate,
    VersionActivation,
)

router = APIRouter(tags=["asset content"])


@router.get(
    "/assets/{asset_id}/versions",
    response_model=AssetVersionListRead,
)
async def list_asset_versions(
    asset_id: UUID,
    session: SessionDep,
    project_id: UUID,
) -> AssetVersionListRead:
    asset = await asset_versions.get_asset_or_404(session, asset_id, project_id)
    rows = await asset_versions.list_asset_versions(session, asset_id, project_id)
    items = [
        await asset_versions.asset_version_read(session, row, asset.asset_type) for row in rows
    ]
    return AssetVersionListRead(items=items, total=len(items))


@router.post(
    "/assets/{asset_id}/versions",
    response_model=AssetVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_asset_version(
    asset_id: UUID,
    payload: AssetVersionCreate,
    session: SessionDep,
    project_id: UUID,
) -> AssetVersionRead:
    asset = await asset_versions.get_asset_or_404(session, asset_id, project_id)
    row = await asset_versions.create_asset_version(
        session,
        asset_id,
        project_id,
        payload,
    )
    await session.commit()
    return await asset_versions.asset_version_read(session, row, asset.asset_type)


@router.get("/asset-versions/{version_id}", response_model=AssetVersionRead)
async def get_asset_version(
    version_id: UUID,
    session: SessionDep,
    project_id: UUID,
) -> AssetVersionRead:
    version = await asset_versions.get_asset_version_or_404(session, version_id, project_id)
    asset = await asset_versions.get_asset_or_404(session, version.asset_id, project_id)
    return await asset_versions.asset_version_read(session, version, asset.asset_type)


@router.post(
    "/asset-versions/{version_id}/activate",
    response_model=AssetVersionRead,
)
async def activate_asset_version(
    version_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
    project_id: UUID,
) -> AssetVersionRead:
    version = await asset_versions.activate_asset_version(session, version_id, project_id, payload)
    asset = await asset_versions.get_asset_or_404(session, version.asset_id, project_id)
    await session.commit()
    return await asset_versions.asset_version_read(session, version, asset.asset_type)


@router.get(
    "/assets/{asset_id}/aliases/import-preview",
    response_model=AssetAliasImportPreview,
)
async def alias_import_preview(
    asset_id: UUID,
    session: SessionDep,
    project_id: UUID,
) -> AssetAliasImportPreview:
    asset = await asset_versions.get_asset_or_404(session, asset_id, project_id)
    return asset_versions.alias_import_preview(asset)


@router.get("/assets/{asset_id}/aliases", response_model=list[AssetAliasRead])
async def list_aliases(
    asset_id: UUID,
    session: SessionDep,
    project_id: UUID,
) -> list[AssetAliasRead]:
    return await asset_versions.list_aliases(session, asset_id, project_id)


@router.post(
    "/assets/{asset_id}/aliases",
    response_model=AssetAliasRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_alias(
    asset_id: UUID,
    payload: AssetAliasCreate,
    session: SessionDep,
    project_id: UUID,
) -> AssetAliasRead:
    result = await asset_versions.create_alias(session, asset_id, project_id, payload)
    await session.commit()
    return result


@router.delete(
    "/assets/{asset_id}/aliases/{alias_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_alias(
    asset_id: UUID,
    alias_id: UUID,
    session: SessionDep,
    project_id: UUID,
) -> Response:
    await asset_versions.delete_alias(session, asset_id, alias_id, project_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/asset-versions/{version_id}/media",
    response_model=list[AssetMediaBindingRead],
)
async def list_asset_version_media(
    version_id: UUID,
    session: SessionDep,
    project_id: UUID,
) -> list[AssetMediaBindingRead]:
    return await asset_versions.list_version_media(session, version_id, project_id)


@router.post(
    "/asset-versions/{version_id}/media",
    response_model=AssetMediaBindingRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_asset_version_media(
    version_id: UUID,
    payload: MediaBindingCreate,
    session: SessionDep,
    project_id: UUID,
) -> AssetMediaBindingRead:
    result = await asset_versions.add_media_binding(session, version_id, project_id, payload)
    await session.commit()
    return result


@router.delete(
    "/asset-versions/{version_id}/media/{binding_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_asset_version_media(
    version_id: UUID,
    binding_id: UUID,
    session: SessionDep,
    project_id: UUID,
) -> Response:
    await asset_versions.remove_media_binding(session, version_id, binding_id, project_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/assets/{asset_id}/variants",
    response_model=AssetVariantListRead,
)
async def list_asset_variants(
    asset_id: UUID,
    session: SessionDep,
    project_id: UUID,
) -> AssetVariantListRead:
    items = await asset_versions.list_variants(session, asset_id, project_id)
    return AssetVariantListRead(items=items, total=len(items))


@router.post(
    "/assets/{asset_id}/variants",
    response_model=AssetVariantRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_asset_variant(
    asset_id: UUID,
    payload: AssetVariantCreate,
    session: SessionDep,
    project_id: UUID,
) -> AssetVariantRead:
    result = await asset_versions.create_variant(session, asset_id, project_id, payload)
    await session.commit()
    return result


@router.get("/asset-variants/{variant_id}", response_model=AssetVariantRead)
async def get_asset_variant(
    variant_id: UUID,
    session: SessionDep,
    project_id: UUID,
) -> AssetVariantRead:
    return AssetVariantRead.model_validate(
        await asset_versions.get_asset_variant_or_404(session, variant_id, project_id)
    )


@router.get(
    "/asset-variants/{variant_id}/versions",
    response_model=list[AssetVariantVersionRead],
)
async def list_asset_variant_versions(
    variant_id: UUID,
    session: SessionDep,
    project_id: UUID,
) -> list[AssetVariantVersionRead]:
    rows = await asset_versions.list_variant_versions(session, variant_id, project_id)
    return [await asset_versions.variant_version_read(session, row) for row in rows]


@router.post(
    "/asset-variants/{variant_id}/versions",
    response_model=AssetVariantVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_asset_variant_version(
    variant_id: UUID,
    payload: AssetVariantVersionCreate,
    session: SessionDep,
    project_id: UUID,
) -> AssetVariantVersionRead:
    row = await asset_versions.create_variant_version(session, variant_id, project_id, payload)
    await session.commit()
    return await asset_versions.variant_version_read(session, row)


@router.post(
    "/asset-variant-versions/{version_id}/activate",
    response_model=AssetVariantVersionRead,
)
async def activate_asset_variant_version(
    version_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
    project_id: UUID,
) -> AssetVariantVersionRead:
    row = await asset_versions.activate_variant_version(session, version_id, project_id, payload)
    await session.commit()
    return await asset_versions.variant_version_read(session, row)


@router.get(
    "/asset-variant-versions/{version_id}/media",
    response_model=list[AssetMediaBindingRead],
)
async def list_asset_variant_version_media(
    version_id: UUID,
    session: SessionDep,
    project_id: UUID,
) -> list[AssetMediaBindingRead]:
    return await asset_versions.list_variant_version_media(session, version_id, project_id)


@router.post(
    "/asset-variant-versions/{version_id}/media",
    response_model=AssetMediaBindingRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_asset_variant_version_media(
    version_id: UUID,
    payload: MediaBindingCreate,
    session: SessionDep,
    project_id: UUID,
) -> AssetMediaBindingRead:
    result = await asset_versions.add_variant_media_binding(
        session, version_id, project_id, payload
    )
    await session.commit()
    return result


@router.delete(
    "/asset-variant-versions/{version_id}/media/{binding_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_asset_variant_version_media(
    version_id: UUID,
    binding_id: UUID,
    session: SessionDep,
    project_id: UUID,
) -> Response:
    await asset_versions.remove_variant_media_binding(session, version_id, binding_id, project_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/assets/{character_asset_id}/states",
    response_model=CharacterStateListRead,
)
async def list_character_states(
    character_asset_id: UUID,
    session: SessionDep,
    project_id: UUID,
) -> CharacterStateListRead:
    items = await asset_continuity.list_states(session, character_asset_id, project_id)
    return CharacterStateListRead(items=items, total=len(items))


@router.post(
    "/assets/{character_asset_id}/states",
    response_model=CharacterStateRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_character_state(
    character_asset_id: UUID,
    payload: CharacterStateCreate,
    session: SessionDep,
    project_id: UUID,
) -> CharacterStateRead:
    result = await asset_continuity.create_state(session, character_asset_id, project_id, payload)
    await session.commit()
    return result


@router.get(
    "/character-states/{state_id}/versions",
    response_model=list[CharacterStateVersionRead],
)
async def list_character_state_versions(
    state_id: UUID,
    session: SessionDep,
    project_id: UUID,
) -> list[CharacterStateVersionRead]:
    rows = await asset_continuity.list_state_versions(session, state_id, project_id)
    return [CharacterStateVersionRead.model_validate(row) for row in rows]


@router.post(
    "/character-states/{state_id}/versions",
    response_model=CharacterStateVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_character_state_version(
    state_id: UUID,
    payload: CharacterStateVersionCreate,
    session: SessionDep,
    project_id: UUID,
) -> CharacterStateVersionRead:
    row = await asset_continuity.create_state_version(session, state_id, project_id, payload)
    await session.commit()
    return CharacterStateVersionRead.model_validate(row)


@router.post(
    "/character-state-versions/{version_id}/activate",
    response_model=CharacterStateVersionRead,
)
async def activate_character_state_version(
    version_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
    project_id: UUID,
) -> CharacterStateVersionRead:
    row = await asset_continuity.activate_state_version(session, version_id, project_id, payload)
    await session.commit()
    return CharacterStateVersionRead.model_validate(row)


@router.get(
    "/assets/{character_asset_id}/outfits",
    response_model=CharacterOutfitListRead,
)
async def list_character_outfits(
    character_asset_id: UUID,
    session: SessionDep,
    project_id: UUID,
) -> CharacterOutfitListRead:
    items = await asset_continuity.list_outfits(session, character_asset_id, project_id)
    return CharacterOutfitListRead(items=items, total=len(items))


@router.post(
    "/assets/{character_asset_id}/outfits",
    response_model=CharacterOutfitRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_character_outfit(
    character_asset_id: UUID,
    payload: CharacterOutfitCreate,
    session: SessionDep,
    project_id: UUID,
) -> CharacterOutfitRead:
    result = await asset_continuity.create_outfit(session, character_asset_id, project_id, payload)
    await session.commit()
    return result


@router.get(
    "/character-outfits/{outfit_id}/versions",
    response_model=list[CharacterOutfitVersionRead],
)
async def list_character_outfit_versions(
    outfit_id: UUID,
    session: SessionDep,
    project_id: UUID,
) -> list[CharacterOutfitVersionRead]:
    rows = await asset_continuity.list_outfit_versions(session, outfit_id, project_id)
    return [CharacterOutfitVersionRead.model_validate(row) for row in rows]


@router.post(
    "/character-outfits/{outfit_id}/versions",
    response_model=CharacterOutfitVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_character_outfit_version(
    outfit_id: UUID,
    payload: CharacterOutfitVersionCreate,
    session: SessionDep,
    project_id: UUID,
) -> CharacterOutfitVersionRead:
    row = await asset_continuity.create_outfit_version(session, outfit_id, project_id, payload)
    await session.commit()
    return CharacterOutfitVersionRead.model_validate(row)


@router.post(
    "/character-outfit-versions/{version_id}/activate",
    response_model=CharacterOutfitVersionRead,
)
async def activate_character_outfit_version(
    version_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
    project_id: UUID,
) -> CharacterOutfitVersionRead:
    row = await asset_continuity.activate_outfit_version(session, version_id, project_id, payload)
    await session.commit()
    return CharacterOutfitVersionRead.model_validate(row)


@router.get(
    "/character-state-versions/{version_id}/outfits",
    response_model=list[CharacterStateOutfitLinkRead],
)
async def list_state_outfits(
    version_id: UUID,
    session: SessionDep,
    project_id: UUID,
) -> list[CharacterStateOutfitLinkRead]:
    return await asset_continuity.list_state_outfits(session, version_id, project_id)


@router.post(
    "/character-state-versions/{version_id}/outfits",
    response_model=CharacterStateOutfitLinkRead,
    status_code=status.HTTP_201_CREATED,
)
async def link_state_outfit(
    version_id: UUID,
    payload: CharacterStateOutfitLinkCreate,
    session: SessionDep,
    project_id: UUID,
) -> CharacterStateOutfitLinkRead:
    result = await asset_continuity.link_state_outfit(session, version_id, project_id, payload)
    await session.commit()
    return result


@router.delete(
    "/character-state-versions/{version_id}/outfits/{link_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_state_outfit(
    version_id: UUID,
    link_id: UUID,
    session: SessionDep,
    project_id: UUID,
) -> Response:
    await asset_continuity.delete_state_outfit(session, version_id, link_id, project_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
