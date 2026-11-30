from typing import Any
from uuid import UUID

from fastapi import APIRouter, Response, status

from app.api.v1.dependencies import SessionDep
from app.application import professional_assets as service
from app.infrastructure.professional_models import (
    AnimationTimeline,
    AnimationTimelineVersion,
    AnimeCharacterAction,
    AnimeCharacterActionVersion,
    AnimeCharacterCostumeDesign,
    AnimeCharacterCostumeDesignVersion,
    AnimeCharacterDesign,
    AnimeCharacterDesignVersion,
    AnimeCharacterExpression,
    AnimeCharacterExpressionVersion,
    AnimeCharacterModelSheetVersion,
    AnimeCharacterPose,
    AnimeCharacterPoseVersion,
    AnimePropDesign,
    AnimePropDesignVersion,
    AnimeSceneDesign,
    AnimeSceneDesignVersion,
    AnimeStyleBibleVersion,
    LiveActionCameraSetup,
    LiveActionCameraSetupVersion,
    LiveActionCharacterProfile,
    LiveActionCharacterProfileVersion,
    LiveActionPerformanceNote,
    LiveActionPerformanceNoteVersion,
    LiveActionSceneProfile,
    LiveActionSceneProfileVersion,
    LiveActionWardrobe,
    LiveActionWardrobeVersion,
    MotionComicPanel,
    MotionComicPanelVersion,
)
from app.schemas.asset_content import VersionActivation
from app.schemas.professional import (
    AnimationTimelineCreate,
    AnimationTimelineVersionCreate,
    AnimationTimelineVersionRead,
    AnimeActionCreate,
    AnimeActionVersionCreate,
    AnimeActionVersionRead,
    AnimeCharacterDesignCreate,
    AnimeCharacterDesignVersionCreate,
    AnimeCharacterDesignVersionRead,
    AnimeCostumeDesignCreate,
    AnimeCostumeDesignVersionCreate,
    AnimeCostumeDesignVersionRead,
    AnimeExpressionCreate,
    AnimeExpressionVersionCreate,
    AnimeExpressionVersionRead,
    AnimeModelSheetVersionCreate,
    AnimeModelSheetVersionRead,
    AnimePoseCreate,
    AnimePoseVersionCreate,
    AnimePoseVersionRead,
    AnimePropDesignCreate,
    AnimePropDesignVersionCreate,
    AnimePropDesignVersionRead,
    AnimeSceneDesignCreate,
    AnimeSceneDesignVersionCreate,
    AnimeSceneDesignVersionRead,
    AnimeStyleBibleRead,
    AnimeStyleBibleVersionCreate,
    AnimeStyleBibleVersionRead,
    LiveActionCameraSetupCreate,
    LiveActionCameraSetupVersionCreate,
    LiveActionCameraSetupVersionRead,
    LiveActionCharacterProfileCreate,
    LiveActionCharacterProfileVersionCreate,
    LiveActionCharacterProfileVersionRead,
    LiveActionPerformanceNoteCreate,
    LiveActionPerformanceNoteVersionCreate,
    LiveActionPerformanceNoteVersionRead,
    LiveActionSceneProfileCreate,
    LiveActionSceneProfileVersionCreate,
    LiveActionSceneProfileVersionRead,
    LiveActionWardrobeCreate,
    LiveActionWardrobeVersionCreate,
    LiveActionWardrobeVersionRead,
    MotionComicPanelCreate,
    MotionComicPanelVersionCreate,
    MotionComicPanelVersionRead,
    StableRead,
)

router = APIRouter(prefix="/projects/{project_id}/professional", tags=["professional assets"])


async def _stable(
    session: SessionDep,
    project_id: UUID,
    model: Any,
    stable_id: UUID,
    production_type: str,
) -> Any:
    await service.require_production_type(session, project_id, production_type)
    return await service.get_stable_or_404(session, model, stable_id, project_id)


async def _archive(
    session: SessionDep,
    project_id: UUID,
    model: Any,
    stable_id: UUID,
    production_type: str,
) -> Response:
    await service.archive_stable(
        session,
        model,
        stable_id,
        project_id,
        production_type=production_type,
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


async def _activate(
    session: SessionDep,
    project_id: UUID,
    stable_model: Any,
    stable_id: UUID,
    version_model: Any,
    version_id: UUID,
    parent_column: str,
    production_type: str,
    payload: VersionActivation,
    reader: Any,
) -> Any:
    version = await service.activate_version(
        session,
        stable_model,
        stable_id,
        version_model,
        version_id,
        project_id,
        payload,
        production_type=production_type,
        parent_column=parent_column,
    )
    await session.commit()
    return await reader(session, version)


@router.get("/live/character-profiles", response_model=list[StableRead])
async def list_character_profiles(project_id: UUID, session: SessionDep) -> list[StableRead]:
    await service.require_live_type(session, project_id)
    return await service.list_stables(session, LiveActionCharacterProfile, project_id)


@router.post(
    "/live/character-profiles",
    response_model=StableRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_character_profile(
    project_id: UUID,
    payload: LiveActionCharacterProfileCreate,
    session: SessionDep,
) -> StableRead:
    result = await service.create_asset_stable(
        session,
        LiveActionCharacterProfile,
        project_id,
        payload,
        production_type="LIVE_ACTION",
        asset_type="character",
        asset_field="character_asset_id",
    )
    await session.commit()
    return result


@router.get("/live/character-profiles/{stable_id}", response_model=StableRead)
async def get_character_profile(
    project_id: UUID, stable_id: UUID, session: SessionDep
) -> StableRead:
    row = await _stable(session, project_id, LiveActionCharacterProfile, stable_id, "LIVE_ACTION")
    return service._stable_read(row)


@router.delete("/live/character-profiles/{stable_id}", status_code=204)
async def archive_character_profile(
    project_id: UUID, stable_id: UUID, session: SessionDep
) -> Response:
    return await _archive(
        session,
        project_id,
        LiveActionCharacterProfile,
        stable_id,
        "LIVE_ACTION",
    )


@router.get(
    "/live/character-profiles/{stable_id}/versions",
    response_model=list[LiveActionCharacterProfileVersionRead],
)
async def list_character_profile_versions(
    project_id: UUID, stable_id: UUID, session: SessionDep
) -> list[LiveActionCharacterProfileVersionRead]:
    await service.require_live_type(session, project_id)
    await service.get_stable_or_404(session, LiveActionCharacterProfile, stable_id, project_id)
    rows = await service.list_versions(
        session,
        LiveActionCharacterProfileVersion,
        LiveActionCharacterProfileVersion.profile_id,
        stable_id,
        project_id,
    )
    return [await service.live_character_profile_version_read(session, row) for row in rows]


@router.post(
    "/live/character-profiles/{stable_id}/versions",
    response_model=LiveActionCharacterProfileVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_character_profile_version(
    project_id: UUID,
    stable_id: UUID,
    payload: LiveActionCharacterProfileVersionCreate,
    session: SessionDep,
) -> LiveActionCharacterProfileVersionRead:
    result = await service.create_live_character_profile_version(
        session, stable_id, project_id, payload
    )
    await session.commit()
    return result


@router.post(
    "/live/character-profiles/{stable_id}/versions/{version_id}/activate",
    response_model=LiveActionCharacterProfileVersionRead,
)
async def activate_character_profile_version(
    project_id: UUID,
    stable_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> LiveActionCharacterProfileVersionRead:
    return await _activate(
        session,
        project_id,
        LiveActionCharacterProfile,
        stable_id,
        LiveActionCharacterProfileVersion,
        version_id,
        "profile_id",
        "LIVE_ACTION",
        payload,
        service.live_character_profile_version_read,
    )


@router.get("/live/wardrobes", response_model=list[StableRead])
async def list_wardrobes(project_id: UUID, session: SessionDep) -> list[StableRead]:
    await service.require_live_type(session, project_id)
    return await service.list_stables(session, LiveActionWardrobe, project_id)


@router.post(
    "/live/wardrobes",
    response_model=StableRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_wardrobe(
    project_id: UUID, payload: LiveActionWardrobeCreate, session: SessionDep
) -> StableRead:
    result = await service.create_asset_stable(
        session,
        LiveActionWardrobe,
        project_id,
        payload,
        production_type="LIVE_ACTION",
        asset_type="character",
        asset_field="character_asset_id",
    )
    await session.commit()
    return result


@router.get("/live/wardrobes/{stable_id}", response_model=StableRead)
async def get_wardrobe(project_id: UUID, stable_id: UUID, session: SessionDep) -> StableRead:
    row = await _stable(session, project_id, LiveActionWardrobe, stable_id, "LIVE_ACTION")
    return service._stable_read(row)


@router.delete("/live/wardrobes/{stable_id}", status_code=204)
async def archive_wardrobe(project_id: UUID, stable_id: UUID, session: SessionDep) -> Response:
    return await _archive(session, project_id, LiveActionWardrobe, stable_id, "LIVE_ACTION")


@router.get(
    "/live/wardrobes/{stable_id}/versions",
    response_model=list[LiveActionWardrobeVersionRead],
)
async def list_wardrobe_versions(
    project_id: UUID, stable_id: UUID, session: SessionDep
) -> list[LiveActionWardrobeVersionRead]:
    await service.require_live_type(session, project_id)
    await service.get_stable_or_404(session, LiveActionWardrobe, stable_id, project_id)
    rows = await service.list_versions(
        session,
        LiveActionWardrobeVersion,
        LiveActionWardrobeVersion.wardrobe_id,
        stable_id,
        project_id,
    )
    return [await service.live_wardrobe_version_read(session, row) for row in rows]


@router.post(
    "/live/wardrobes/{stable_id}/versions",
    response_model=LiveActionWardrobeVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_wardrobe_version(
    project_id: UUID,
    stable_id: UUID,
    payload: LiveActionWardrobeVersionCreate,
    session: SessionDep,
) -> LiveActionWardrobeVersionRead:
    result = await service.create_live_wardrobe_version(session, stable_id, project_id, payload)
    await session.commit()
    return result


@router.post(
    "/live/wardrobes/{stable_id}/versions/{version_id}/activate",
    response_model=LiveActionWardrobeVersionRead,
)
async def activate_wardrobe_version(
    project_id: UUID,
    stable_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> LiveActionWardrobeVersionRead:
    return await _activate(
        session,
        project_id,
        LiveActionWardrobe,
        stable_id,
        LiveActionWardrobeVersion,
        version_id,
        "wardrobe_id",
        "LIVE_ACTION",
        payload,
        service.live_wardrobe_version_read,
    )


@router.get("/live/scene-profiles", response_model=list[StableRead])
async def list_scene_profiles(project_id: UUID, session: SessionDep) -> list[StableRead]:
    await service.require_live_type(session, project_id)
    return await service.list_stables(session, LiveActionSceneProfile, project_id)


@router.post(
    "/live/scene-profiles",
    response_model=StableRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_scene_profile(
    project_id: UUID, payload: LiveActionSceneProfileCreate, session: SessionDep
) -> StableRead:
    result = await service.create_asset_stable(
        session,
        LiveActionSceneProfile,
        project_id,
        payload,
        production_type="LIVE_ACTION",
        asset_type="scene",
        asset_field="scene_asset_id",
    )
    await session.commit()
    return result


@router.get("/live/scene-profiles/{stable_id}", response_model=StableRead)
async def get_scene_profile(project_id: UUID, stable_id: UUID, session: SessionDep) -> StableRead:
    row = await _stable(session, project_id, LiveActionSceneProfile, stable_id, "LIVE_ACTION")
    return service._stable_read(row)


@router.delete("/live/scene-profiles/{stable_id}", status_code=204)
async def archive_scene_profile(project_id: UUID, stable_id: UUID, session: SessionDep) -> Response:
    return await _archive(session, project_id, LiveActionSceneProfile, stable_id, "LIVE_ACTION")


@router.get(
    "/live/scene-profiles/{stable_id}/versions",
    response_model=list[LiveActionSceneProfileVersionRead],
)
async def list_scene_profile_versions(
    project_id: UUID, stable_id: UUID, session: SessionDep
) -> list[LiveActionSceneProfileVersionRead]:
    await service.require_live_type(session, project_id)
    await service.get_stable_or_404(session, LiveActionSceneProfile, stable_id, project_id)
    rows = await service.list_versions(
        session,
        LiveActionSceneProfileVersion,
        LiveActionSceneProfileVersion.profile_id,
        stable_id,
        project_id,
    )
    return [await service.live_scene_profile_version_read(session, row) for row in rows]


@router.post(
    "/live/scene-profiles/{stable_id}/versions",
    response_model=LiveActionSceneProfileVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_scene_profile_version(
    project_id: UUID,
    stable_id: UUID,
    payload: LiveActionSceneProfileVersionCreate,
    session: SessionDep,
) -> LiveActionSceneProfileVersionRead:
    result = await service.create_live_scene_profile_version(
        session, stable_id, project_id, payload
    )
    await session.commit()
    return result


@router.post(
    "/live/scene-profiles/{stable_id}/versions/{version_id}/activate",
    response_model=LiveActionSceneProfileVersionRead,
)
async def activate_scene_profile_version(
    project_id: UUID,
    stable_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> LiveActionSceneProfileVersionRead:
    return await _activate(
        session,
        project_id,
        LiveActionSceneProfile,
        stable_id,
        LiveActionSceneProfileVersion,
        version_id,
        "profile_id",
        "LIVE_ACTION",
        payload,
        service.live_scene_profile_version_read,
    )


@router.get("/live/camera-setups", response_model=list[StableRead])
async def list_camera_setups(project_id: UUID, session: SessionDep) -> list[StableRead]:
    await service.require_live_type(session, project_id)
    return await service.list_stables(session, LiveActionCameraSetup, project_id)


@router.post(
    "/live/camera-setups",
    response_model=StableRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_camera_setup(
    project_id: UUID, payload: LiveActionCameraSetupCreate, session: SessionDep
) -> StableRead:
    result = await service.create_asset_stable(
        session,
        LiveActionCameraSetup,
        project_id,
        payload,
        production_type="LIVE_ACTION",
        asset_type="scene",
        asset_field="scene_asset_id",
    )
    await session.commit()
    return result


@router.get("/live/camera-setups/{stable_id}", response_model=StableRead)
async def get_camera_setup(project_id: UUID, stable_id: UUID, session: SessionDep) -> StableRead:
    row = await _stable(session, project_id, LiveActionCameraSetup, stable_id, "LIVE_ACTION")
    return service._stable_read(row)


@router.delete("/live/camera-setups/{stable_id}", status_code=204)
async def archive_camera_setup(project_id: UUID, stable_id: UUID, session: SessionDep) -> Response:
    return await _archive(session, project_id, LiveActionCameraSetup, stable_id, "LIVE_ACTION")


@router.get(
    "/live/camera-setups/{stable_id}/versions",
    response_model=list[LiveActionCameraSetupVersionRead],
)
async def list_camera_setup_versions(
    project_id: UUID, stable_id: UUID, session: SessionDep
) -> list[LiveActionCameraSetupVersionRead]:
    await service.require_live_type(session, project_id)
    await service.get_stable_or_404(session, LiveActionCameraSetup, stable_id, project_id)
    rows = await service.list_versions(
        session,
        LiveActionCameraSetupVersion,
        LiveActionCameraSetupVersion.setup_id,
        stable_id,
        project_id,
    )
    return [await service.live_camera_version_read(session, row) for row in rows]


@router.post(
    "/live/camera-setups/{stable_id}/versions",
    response_model=LiveActionCameraSetupVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_camera_setup_version(
    project_id: UUID,
    stable_id: UUID,
    payload: LiveActionCameraSetupVersionCreate,
    session: SessionDep,
) -> LiveActionCameraSetupVersionRead:
    result = await service.create_live_camera_version(session, stable_id, project_id, payload)
    await session.commit()
    return result


@router.post(
    "/live/camera-setups/{stable_id}/versions/{version_id}/activate",
    response_model=LiveActionCameraSetupVersionRead,
)
async def activate_camera_setup_version(
    project_id: UUID,
    stable_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> LiveActionCameraSetupVersionRead:
    return await _activate(
        session,
        project_id,
        LiveActionCameraSetup,
        stable_id,
        LiveActionCameraSetupVersion,
        version_id,
        "setup_id",
        "LIVE_ACTION",
        payload,
        service.live_camera_version_read,
    )


@router.get("/live/performance-notes", response_model=list[StableRead])
async def list_performance_notes(project_id: UUID, session: SessionDep) -> list[StableRead]:
    await service.require_live_type(session, project_id)
    return await service.list_stables(session, LiveActionPerformanceNote, project_id)


@router.post(
    "/live/performance-notes",
    response_model=StableRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_performance_note(
    project_id: UUID, payload: LiveActionPerformanceNoteCreate, session: SessionDep
) -> StableRead:
    result = await service.create_asset_stable(
        session,
        LiveActionPerformanceNote,
        project_id,
        payload,
        production_type="LIVE_ACTION",
        asset_type="character",
        asset_field="character_asset_id",
    )
    await session.commit()
    return result


@router.get("/live/performance-notes/{stable_id}", response_model=StableRead)
async def get_performance_note(
    project_id: UUID, stable_id: UUID, session: SessionDep
) -> StableRead:
    row = await _stable(session, project_id, LiveActionPerformanceNote, stable_id, "LIVE_ACTION")
    return service._stable_read(row)


@router.delete("/live/performance-notes/{stable_id}", status_code=204)
async def archive_performance_note(
    project_id: UUID, stable_id: UUID, session: SessionDep
) -> Response:
    return await _archive(session, project_id, LiveActionPerformanceNote, stable_id, "LIVE_ACTION")


@router.get(
    "/live/performance-notes/{stable_id}/versions",
    response_model=list[LiveActionPerformanceNoteVersionRead],
)
async def list_performance_note_versions(
    project_id: UUID, stable_id: UUID, session: SessionDep
) -> list[LiveActionPerformanceNoteVersionRead]:
    await service.require_live_type(session, project_id)
    await service.get_stable_or_404(session, LiveActionPerformanceNote, stable_id, project_id)
    rows = await service.list_versions(
        session,
        LiveActionPerformanceNoteVersion,
        LiveActionPerformanceNoteVersion.note_id,
        stable_id,
        project_id,
    )
    return [await service.live_performance_version_read(session, row) for row in rows]


@router.post(
    "/live/performance-notes/{stable_id}/versions",
    response_model=LiveActionPerformanceNoteVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_performance_note_version(
    project_id: UUID,
    stable_id: UUID,
    payload: LiveActionPerformanceNoteVersionCreate,
    session: SessionDep,
) -> LiveActionPerformanceNoteVersionRead:
    result = await service.create_live_performance_version(session, stable_id, project_id, payload)
    await session.commit()
    return result


@router.post(
    "/live/performance-notes/{stable_id}/versions/{version_id}/activate",
    response_model=LiveActionPerformanceNoteVersionRead,
)
async def activate_performance_note_version(
    project_id: UUID,
    stable_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> LiveActionPerformanceNoteVersionRead:
    return await _activate(
        session,
        project_id,
        LiveActionPerformanceNote,
        stable_id,
        LiveActionPerformanceNoteVersion,
        version_id,
        "note_id",
        "LIVE_ACTION",
        payload,
        service.live_performance_version_read,
    )


@router.get("/anime/style-bible", response_model=AnimeStyleBibleRead | None)
async def get_style_bible(project_id: UUID, session: SessionDep) -> AnimeStyleBibleRead | None:
    row = await service.get_optional_style_bible(session, project_id)
    return service._style_bible_read(row) if row is not None else None


@router.post(
    "/anime/style-bible",
    response_model=AnimeStyleBibleRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_style_bible(project_id: UUID, session: SessionDep) -> AnimeStyleBibleRead:
    result = await service.create_style_bible(session, project_id)
    await session.commit()
    return result


@router.get(
    "/anime/style-bible/versions",
    response_model=list[AnimeStyleBibleVersionRead],
)
async def list_style_bible_versions(
    project_id: UUID, session: SessionDep
) -> list[AnimeStyleBibleVersionRead]:
    bible = await service.get_style_bible(session, project_id)
    rows = await service.list_versions(
        session,
        AnimeStyleBibleVersion,
        AnimeStyleBibleVersion.style_bible_id,
        bible.id,
        project_id,
    )
    return [AnimeStyleBibleVersionRead.model_validate(row) for row in rows]


@router.post(
    "/anime/style-bible/versions",
    response_model=AnimeStyleBibleVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_style_bible_version(
    project_id: UUID,
    payload: AnimeStyleBibleVersionCreate,
    session: SessionDep,
) -> AnimeStyleBibleVersionRead:
    result = await service.create_style_version(session, project_id, payload)
    await session.commit()
    return result


@router.post(
    "/anime/style-bible/versions/{version_id}/activate",
    response_model=AnimeStyleBibleVersionRead,
)
async def activate_style_bible_version(
    project_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> AnimeStyleBibleVersionRead:
    await service.require_anime_type(session, project_id)
    bible = await service.get_style_bible(session, project_id, lock=True)
    from app.application.story_content_common import require_current_mutation

    require_current_mutation(
        bible,
        base_revision=payload.base_revision,
        expected_current_version_id=payload.expected_current_version_id,
    )
    version = await service.get_version_or_404(
        session, AnimeStyleBibleVersion, version_id, project_id
    )
    if version.style_bible_id != bible.id:
        from app.core.errors import ApiError

        raise ApiError(404, "PROFESSIONAL_VERSION_NOT_FOUND", "专业资料版本不存在")
    service._activate(bible, version)
    await session.commit()
    return AnimeStyleBibleVersionRead.model_validate(version)


@router.get("/anime/character-designs", response_model=list[StableRead])
async def list_character_designs(project_id: UUID, session: SessionDep) -> list[StableRead]:
    await service.require_anime_type(session, project_id)
    return await service.list_stables(session, AnimeCharacterDesign, project_id)


@router.post(
    "/anime/character-designs",
    response_model=StableRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_character_design(
    project_id: UUID, payload: AnimeCharacterDesignCreate, session: SessionDep
) -> StableRead:
    result = await service.create_asset_stable(
        session,
        AnimeCharacterDesign,
        project_id,
        payload,
        production_type="ANIME_2D",
        asset_type="character",
        asset_field="character_asset_id",
    )
    await session.commit()
    return result


@router.get("/anime/character-designs/{stable_id}", response_model=StableRead)
async def get_character_design(
    project_id: UUID, stable_id: UUID, session: SessionDep
) -> StableRead:
    row = await _stable(session, project_id, AnimeCharacterDesign, stable_id, "ANIME_2D")
    return service._stable_read(row)


@router.delete("/anime/character-designs/{stable_id}", status_code=204)
async def archive_character_design(
    project_id: UUID, stable_id: UUID, session: SessionDep
) -> Response:
    return await _archive(session, project_id, AnimeCharacterDesign, stable_id, "ANIME_2D")


@router.get(
    "/anime/character-designs/{stable_id}/versions",
    response_model=list[AnimeCharacterDesignVersionRead],
)
async def list_character_design_versions(
    project_id: UUID, stable_id: UUID, session: SessionDep
) -> list[AnimeCharacterDesignVersionRead]:
    await service.require_anime_type(session, project_id)
    await service.get_stable_or_404(session, AnimeCharacterDesign, stable_id, project_id)
    rows = await service.list_versions(
        session,
        AnimeCharacterDesignVersion,
        AnimeCharacterDesignVersion.design_id,
        stable_id,
        project_id,
    )
    return [await service.anime_character_design_version_read(session, row) for row in rows]


@router.post(
    "/anime/character-designs/{stable_id}/versions",
    response_model=AnimeCharacterDesignVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_character_design_version(
    project_id: UUID,
    stable_id: UUID,
    payload: AnimeCharacterDesignVersionCreate,
    session: SessionDep,
) -> AnimeCharacterDesignVersionRead:
    result = await service.create_anime_character_design_version(
        session, stable_id, project_id, payload
    )
    await session.commit()
    return result


@router.post(
    "/anime/character-designs/{stable_id}/versions/{version_id}/activate",
    response_model=AnimeCharacterDesignVersionRead,
)
async def activate_character_design_version(
    project_id: UUID,
    stable_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> AnimeCharacterDesignVersionRead:
    return await _activate(
        session,
        project_id,
        AnimeCharacterDesign,
        stable_id,
        AnimeCharacterDesignVersion,
        version_id,
        "design_id",
        "ANIME_2D",
        payload,
        service.anime_character_design_version_read,
    )


@router.post(
    "/anime/model-sheets",
    response_model=AnimeModelSheetVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_model_sheet(
    project_id: UUID, payload: AnimeModelSheetVersionCreate, session: SessionDep
) -> AnimeModelSheetVersionRead:
    result = await service.create_model_sheet_version(session, project_id, payload)
    await session.commit()
    return result


@router.get(
    "/anime/character-design-versions/{design_version_id}/model-sheets",
    response_model=list[AnimeModelSheetVersionRead],
)
async def list_model_sheets(
    project_id: UUID, design_version_id: UUID, session: SessionDep
) -> list[AnimeModelSheetVersionRead]:
    await service.require_anime_type(session, project_id)
    design_version = await service.get_version_or_404(
        session, AnimeCharacterDesignVersion, design_version_id, project_id
    )
    rows = await service.list_versions(
        session,
        AnimeCharacterModelSheetVersion,
        AnimeCharacterModelSheetVersion.design_version_id,
        design_version.id,
        project_id,
    )
    return [await service.model_sheet_version_read(session, row) for row in rows]


@router.get(
    "/anime/model-sheets/{version_id}",
    response_model=AnimeModelSheetVersionRead,
)
async def get_model_sheet(
    project_id: UUID, version_id: UUID, session: SessionDep
) -> AnimeModelSheetVersionRead:
    await service.require_anime_type(session, project_id)
    row = await service.get_version_or_404(
        session, AnimeCharacterModelSheetVersion, version_id, project_id
    )
    return await service.model_sheet_version_read(session, row)


async def _create_design_child(
    model: Any,
    project_id: UUID,
    payload: Any,
    session: SessionDep,
) -> StableRead:
    result = await service.create_design_child_stable(session, model, project_id, payload)
    await session.commit()
    return result


async def _list_design_children(
    model: Any,
    project_id: UUID,
    session: SessionDep,
    design_id: UUID | None = None,
) -> list[StableRead]:
    await service.require_anime_type(session, project_id)
    return await service.list_stables(
        session,
        model,
        project_id,
        parent_column=model.design_id,
        parent_id=design_id,
    )


@router.get("/anime/expressions", response_model=list[StableRead])
async def list_expressions(
    project_id: UUID,
    session: SessionDep,
    design_id: UUID | None = None,
) -> list[StableRead]:
    return await _list_design_children(AnimeCharacterExpression, project_id, session, design_id)


@router.post(
    "/anime/expressions",
    response_model=StableRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_expression(
    project_id: UUID, payload: AnimeExpressionCreate, session: SessionDep
) -> StableRead:
    return await _create_design_child(AnimeCharacterExpression, project_id, payload, session)


@router.get(
    "/anime/expressions/{stable_id}/versions",
    response_model=list[AnimeExpressionVersionRead],
)
async def list_expression_versions(
    project_id: UUID, stable_id: UUID, session: SessionDep
) -> list[AnimeExpressionVersionRead]:
    await service.require_anime_type(session, project_id)
    await service.get_stable_or_404(session, AnimeCharacterExpression, stable_id, project_id)
    rows = await service.list_versions(
        session,
        AnimeCharacterExpressionVersion,
        AnimeCharacterExpressionVersion.expression_id,
        stable_id,
        project_id,
    )
    return [await service.expression_version_read(session, row) for row in rows]


@router.post(
    "/anime/expressions/{stable_id}/versions",
    response_model=AnimeExpressionVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_expression_version(
    project_id: UUID,
    stable_id: UUID,
    payload: AnimeExpressionVersionCreate,
    session: SessionDep,
) -> AnimeExpressionVersionRead:
    result = await service.create_expression_version(session, stable_id, project_id, payload)
    await session.commit()
    return result


@router.post(
    "/anime/expressions/{stable_id}/versions/{version_id}/activate",
    response_model=AnimeExpressionVersionRead,
)
async def activate_expression_version(
    project_id: UUID,
    stable_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> AnimeExpressionVersionRead:
    return await _activate(
        session,
        project_id,
        AnimeCharacterExpression,
        stable_id,
        AnimeCharacterExpressionVersion,
        version_id,
        "expression_id",
        "ANIME_2D",
        payload,
        service.expression_version_read,
    )


@router.get("/anime/poses", response_model=list[StableRead])
async def list_poses(
    project_id: UUID,
    session: SessionDep,
    design_id: UUID | None = None,
) -> list[StableRead]:
    return await _list_design_children(AnimeCharacterPose, project_id, session, design_id)


@router.post(
    "/anime/poses",
    response_model=StableRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_pose(
    project_id: UUID, payload: AnimePoseCreate, session: SessionDep
) -> StableRead:
    return await _create_design_child(AnimeCharacterPose, project_id, payload, session)


@router.get(
    "/anime/poses/{stable_id}/versions",
    response_model=list[AnimePoseVersionRead],
)
async def list_pose_versions(
    project_id: UUID, stable_id: UUID, session: SessionDep
) -> list[AnimePoseVersionRead]:
    await service.require_anime_type(session, project_id)
    await service.get_stable_or_404(session, AnimeCharacterPose, stable_id, project_id)
    rows = await service.list_versions(
        session,
        AnimeCharacterPoseVersion,
        AnimeCharacterPoseVersion.pose_id,
        stable_id,
        project_id,
    )
    return [await service.pose_version_read(session, row) for row in rows]


@router.post(
    "/anime/poses/{stable_id}/versions",
    response_model=AnimePoseVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_pose_version(
    project_id: UUID,
    stable_id: UUID,
    payload: AnimePoseVersionCreate,
    session: SessionDep,
) -> AnimePoseVersionRead:
    result = await service.create_pose_version(session, stable_id, project_id, payload)
    await session.commit()
    return result


@router.post(
    "/anime/poses/{stable_id}/versions/{version_id}/activate",
    response_model=AnimePoseVersionRead,
)
async def activate_pose_version(
    project_id: UUID,
    stable_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> AnimePoseVersionRead:
    return await _activate(
        session,
        project_id,
        AnimeCharacterPose,
        stable_id,
        AnimeCharacterPoseVersion,
        version_id,
        "pose_id",
        "ANIME_2D",
        payload,
        service.pose_version_read,
    )


@router.get("/anime/actions", response_model=list[StableRead])
async def list_actions(
    project_id: UUID,
    session: SessionDep,
    design_id: UUID | None = None,
) -> list[StableRead]:
    return await _list_design_children(AnimeCharacterAction, project_id, session, design_id)


@router.post(
    "/anime/actions",
    response_model=StableRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_action(
    project_id: UUID, payload: AnimeActionCreate, session: SessionDep
) -> StableRead:
    return await _create_design_child(AnimeCharacterAction, project_id, payload, session)


@router.get(
    "/anime/actions/{stable_id}/versions",
    response_model=list[AnimeActionVersionRead],
)
async def list_action_versions(
    project_id: UUID, stable_id: UUID, session: SessionDep
) -> list[AnimeActionVersionRead]:
    await service.require_anime_type(session, project_id)
    await service.get_stable_or_404(session, AnimeCharacterAction, stable_id, project_id)
    rows = await service.list_versions(
        session,
        AnimeCharacterActionVersion,
        AnimeCharacterActionVersion.action_id,
        stable_id,
        project_id,
    )
    return [await service.action_version_read(session, row) for row in rows]


@router.post(
    "/anime/actions/{stable_id}/versions",
    response_model=AnimeActionVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_action_version(
    project_id: UUID,
    stable_id: UUID,
    payload: AnimeActionVersionCreate,
    session: SessionDep,
) -> AnimeActionVersionRead:
    result = await service.create_action_version(session, stable_id, project_id, payload)
    await session.commit()
    return result


@router.post(
    "/anime/actions/{stable_id}/versions/{version_id}/activate",
    response_model=AnimeActionVersionRead,
)
async def activate_action_version(
    project_id: UUID,
    stable_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> AnimeActionVersionRead:
    return await _activate(
        session,
        project_id,
        AnimeCharacterAction,
        stable_id,
        AnimeCharacterActionVersion,
        version_id,
        "action_id",
        "ANIME_2D",
        payload,
        service.action_version_read,
    )


@router.get("/anime/costume-designs", response_model=list[StableRead])
async def list_costume_designs(project_id: UUID, session: SessionDep) -> list[StableRead]:
    await service.require_anime_type(session, project_id)
    return await service.list_stables(session, AnimeCharacterCostumeDesign, project_id)


@router.post(
    "/anime/costume-designs",
    response_model=StableRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_costume_design(
    project_id: UUID, payload: AnimeCostumeDesignCreate, session: SessionDep
) -> StableRead:
    result = await service.create_asset_stable(
        session,
        AnimeCharacterCostumeDesign,
        project_id,
        payload,
        production_type="ANIME_2D",
        asset_type="character",
        asset_field="character_asset_id",
    )
    await session.commit()
    return result


@router.get(
    "/anime/costume-designs/{stable_id}/versions",
    response_model=list[AnimeCostumeDesignVersionRead],
)
async def list_costume_versions(
    project_id: UUID, stable_id: UUID, session: SessionDep
) -> list[AnimeCostumeDesignVersionRead]:
    await service.require_anime_type(session, project_id)
    await service.get_stable_or_404(session, AnimeCharacterCostumeDesign, stable_id, project_id)
    rows = await service.list_versions(
        session,
        AnimeCharacterCostumeDesignVersion,
        AnimeCharacterCostumeDesignVersion.costume_design_id,
        stable_id,
        project_id,
    )
    return [await service.costume_version_read(session, row) for row in rows]


@router.post(
    "/anime/costume-designs/{stable_id}/versions",
    response_model=AnimeCostumeDesignVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_costume_version(
    project_id: UUID,
    stable_id: UUID,
    payload: AnimeCostumeDesignVersionCreate,
    session: SessionDep,
) -> AnimeCostumeDesignVersionRead:
    result = await service.create_costume_version(session, stable_id, project_id, payload)
    await session.commit()
    return result


@router.post(
    "/anime/costume-designs/{stable_id}/versions/{version_id}/activate",
    response_model=AnimeCostumeDesignVersionRead,
)
async def activate_costume_version(
    project_id: UUID,
    stable_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> AnimeCostumeDesignVersionRead:
    return await _activate(
        session,
        project_id,
        AnimeCharacterCostumeDesign,
        stable_id,
        AnimeCharacterCostumeDesignVersion,
        version_id,
        "costume_design_id",
        "ANIME_2D",
        payload,
        service.costume_version_read,
    )


@router.get("/anime/scene-designs", response_model=list[StableRead])
async def list_scene_designs(project_id: UUID, session: SessionDep) -> list[StableRead]:
    await service.require_anime_type(session, project_id)
    return await service.list_stables(session, AnimeSceneDesign, project_id)


@router.post(
    "/anime/scene-designs",
    response_model=StableRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_scene_design(
    project_id: UUID, payload: AnimeSceneDesignCreate, session: SessionDep
) -> StableRead:
    result = await service.create_asset_stable(
        session,
        AnimeSceneDesign,
        project_id,
        payload,
        production_type="ANIME_2D",
        asset_type="scene",
        asset_field="scene_asset_id",
    )
    await session.commit()
    return result


@router.get(
    "/anime/scene-designs/{stable_id}/versions",
    response_model=list[AnimeSceneDesignVersionRead],
)
async def list_scene_versions(
    project_id: UUID, stable_id: UUID, session: SessionDep
) -> list[AnimeSceneDesignVersionRead]:
    await service.require_anime_type(session, project_id)
    await service.get_stable_or_404(session, AnimeSceneDesign, stable_id, project_id)
    rows = await service.list_versions(
        session,
        AnimeSceneDesignVersion,
        AnimeSceneDesignVersion.design_id,
        stable_id,
        project_id,
    )
    return [await service.scene_version_read(session, row) for row in rows]


@router.post(
    "/anime/scene-designs/{stable_id}/versions",
    response_model=AnimeSceneDesignVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_scene_version(
    project_id: UUID,
    stable_id: UUID,
    payload: AnimeSceneDesignVersionCreate,
    session: SessionDep,
) -> AnimeSceneDesignVersionRead:
    result = await service.create_scene_version(session, stable_id, project_id, payload)
    await session.commit()
    return result


@router.post(
    "/anime/scene-designs/{stable_id}/versions/{version_id}/activate",
    response_model=AnimeSceneDesignVersionRead,
)
async def activate_scene_version(
    project_id: UUID,
    stable_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> AnimeSceneDesignVersionRead:
    return await _activate(
        session,
        project_id,
        AnimeSceneDesign,
        stable_id,
        AnimeSceneDesignVersion,
        version_id,
        "design_id",
        "ANIME_2D",
        payload,
        service.scene_version_read,
    )


@router.get("/anime/prop-designs", response_model=list[StableRead])
async def list_prop_designs(project_id: UUID, session: SessionDep) -> list[StableRead]:
    await service.require_anime_type(session, project_id)
    return await service.list_stables(session, AnimePropDesign, project_id)


@router.post(
    "/anime/prop-designs",
    response_model=StableRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_prop_design(
    project_id: UUID, payload: AnimePropDesignCreate, session: SessionDep
) -> StableRead:
    result = await service.create_asset_stable(
        session,
        AnimePropDesign,
        project_id,
        payload,
        production_type="ANIME_2D",
        asset_type="prop",
        asset_field="prop_asset_id",
    )
    await session.commit()
    return result


@router.get(
    "/anime/prop-designs/{stable_id}/versions",
    response_model=list[AnimePropDesignVersionRead],
)
async def list_prop_versions(
    project_id: UUID, stable_id: UUID, session: SessionDep
) -> list[AnimePropDesignVersionRead]:
    await service.require_anime_type(session, project_id)
    await service.get_stable_or_404(session, AnimePropDesign, stable_id, project_id)
    rows = await service.list_versions(
        session,
        AnimePropDesignVersion,
        AnimePropDesignVersion.design_id,
        stable_id,
        project_id,
    )
    return [await service.prop_version_read(session, row) for row in rows]


@router.post(
    "/anime/prop-designs/{stable_id}/versions",
    response_model=AnimePropDesignVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_prop_version(
    project_id: UUID,
    stable_id: UUID,
    payload: AnimePropDesignVersionCreate,
    session: SessionDep,
) -> AnimePropDesignVersionRead:
    result = await service.create_prop_version(session, stable_id, project_id, payload)
    await session.commit()
    return result


@router.post(
    "/anime/prop-designs/{stable_id}/versions/{version_id}/activate",
    response_model=AnimePropDesignVersionRead,
)
async def activate_prop_version(
    project_id: UUID,
    stable_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> AnimePropDesignVersionRead:
    return await _activate(
        session,
        project_id,
        AnimePropDesign,
        stable_id,
        AnimePropDesignVersion,
        version_id,
        "design_id",
        "ANIME_2D",
        payload,
        service.prop_version_read,
    )


@router.get("/anime/timelines", response_model=list[StableRead])
async def list_timelines(project_id: UUID, session: SessionDep) -> list[StableRead]:
    await service.require_anime_type(session, project_id)
    return await service.list_stables(session, AnimationTimeline, project_id)


@router.post(
    "/anime/timelines",
    response_model=StableRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_timeline(
    project_id: UUID, payload: AnimationTimelineCreate, session: SessionDep
) -> StableRead:
    result = await service.create_timeline(session, project_id, payload)
    await session.commit()
    return result


@router.get(
    "/anime/timelines/{stable_id}/versions",
    response_model=list[AnimationTimelineVersionRead],
)
async def list_timeline_versions(
    project_id: UUID, stable_id: UUID, session: SessionDep
) -> list[AnimationTimelineVersionRead]:
    await service.require_anime_type(session, project_id)
    await service.get_stable_or_404(session, AnimationTimeline, stable_id, project_id)
    rows = await service.list_versions(
        session,
        AnimationTimelineVersion,
        AnimationTimelineVersion.timeline_id,
        stable_id,
        project_id,
    )
    return [await service.timeline_version_read(session, row) for row in rows]


@router.post(
    "/anime/timelines/{stable_id}/versions",
    response_model=AnimationTimelineVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_timeline_version(
    project_id: UUID,
    stable_id: UUID,
    payload: AnimationTimelineVersionCreate,
    session: SessionDep,
) -> AnimationTimelineVersionRead:
    result = await service.create_timeline_version(session, stable_id, project_id, payload)
    await session.commit()
    return result


@router.post(
    "/anime/timelines/{stable_id}/versions/{version_id}/activate",
    response_model=AnimationTimelineVersionRead,
)
async def activate_timeline_version(
    project_id: UUID,
    stable_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> AnimationTimelineVersionRead:
    return await _activate(
        session,
        project_id,
        AnimationTimeline,
        stable_id,
        AnimationTimelineVersion,
        version_id,
        "timeline_id",
        "ANIME_2D",
        payload,
        service.timeline_version_read,
    )


@router.get("/motion-comic/panels", response_model=list[StableRead])
async def list_panels(project_id: UUID, session: SessionDep) -> list[StableRead]:
    await service.require_motion_type(session, project_id)
    return await service.list_stables(session, MotionComicPanel, project_id)


@router.post(
    "/motion-comic/panels",
    response_model=StableRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_panel(
    project_id: UUID, payload: MotionComicPanelCreate, session: SessionDep
) -> StableRead:
    result = await service.create_panel(session, project_id, payload)
    await session.commit()
    return result


@router.get(
    "/motion-comic/panels/{stable_id}/versions",
    response_model=list[MotionComicPanelVersionRead],
)
async def list_panel_versions(
    project_id: UUID, stable_id: UUID, session: SessionDep
) -> list[MotionComicPanelVersionRead]:
    await service.require_motion_type(session, project_id)
    await service.get_stable_or_404(session, MotionComicPanel, stable_id, project_id)
    rows = await service.list_versions(
        session,
        MotionComicPanelVersion,
        MotionComicPanelVersion.panel_id,
        stable_id,
        project_id,
    )
    return [await service.panel_version_read(session, row) for row in rows]


@router.post(
    "/motion-comic/panels/{stable_id}/versions",
    response_model=MotionComicPanelVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_panel_version(
    project_id: UUID,
    stable_id: UUID,
    payload: MotionComicPanelVersionCreate,
    session: SessionDep,
) -> MotionComicPanelVersionRead:
    result = await service.create_panel_version(session, stable_id, project_id, payload)
    await session.commit()
    return result


@router.post(
    "/motion-comic/panels/{stable_id}/versions/{version_id}/activate",
    response_model=MotionComicPanelVersionRead,
)
async def activate_panel_version(
    project_id: UUID,
    stable_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> MotionComicPanelVersionRead:
    return await _activate(
        session,
        project_id,
        MotionComicPanel,
        stable_id,
        MotionComicPanelVersion,
        version_id,
        "panel_id",
        "MOTION_COMIC",
        payload,
        service.panel_version_read,
    )


@router.get("/anime/expressions/{stable_id}", response_model=StableRead)
async def get_expression(project_id: UUID, stable_id: UUID, session: SessionDep) -> StableRead:
    row = await _stable(session, project_id, AnimeCharacterExpression, stable_id, "ANIME_2D")
    return service._stable_read(row)


@router.delete("/anime/expressions/{stable_id}", status_code=204)
async def archive_expression(project_id: UUID, stable_id: UUID, session: SessionDep) -> Response:
    return await _archive(session, project_id, AnimeCharacterExpression, stable_id, "ANIME_2D")


@router.get("/anime/poses/{stable_id}", response_model=StableRead)
async def get_pose(project_id: UUID, stable_id: UUID, session: SessionDep) -> StableRead:
    row = await _stable(session, project_id, AnimeCharacterPose, stable_id, "ANIME_2D")
    return service._stable_read(row)


@router.delete("/anime/poses/{stable_id}", status_code=204)
async def archive_pose(project_id: UUID, stable_id: UUID, session: SessionDep) -> Response:
    return await _archive(session, project_id, AnimeCharacterPose, stable_id, "ANIME_2D")


@router.get("/anime/actions/{stable_id}", response_model=StableRead)
async def get_action(project_id: UUID, stable_id: UUID, session: SessionDep) -> StableRead:
    row = await _stable(session, project_id, AnimeCharacterAction, stable_id, "ANIME_2D")
    return service._stable_read(row)


@router.delete("/anime/actions/{stable_id}", status_code=204)
async def archive_action(project_id: UUID, stable_id: UUID, session: SessionDep) -> Response:
    return await _archive(session, project_id, AnimeCharacterAction, stable_id, "ANIME_2D")


@router.get("/anime/costume-designs/{stable_id}", response_model=StableRead)
async def get_costume_design(project_id: UUID, stable_id: UUID, session: SessionDep) -> StableRead:
    row = await _stable(session, project_id, AnimeCharacterCostumeDesign, stable_id, "ANIME_2D")
    return service._stable_read(row)


@router.delete("/anime/costume-designs/{stable_id}", status_code=204)
async def archive_costume_design(
    project_id: UUID, stable_id: UUID, session: SessionDep
) -> Response:
    return await _archive(session, project_id, AnimeCharacterCostumeDesign, stable_id, "ANIME_2D")


@router.get("/anime/scene-designs/{stable_id}", response_model=StableRead)
async def get_scene_design(project_id: UUID, stable_id: UUID, session: SessionDep) -> StableRead:
    row = await _stable(session, project_id, AnimeSceneDesign, stable_id, "ANIME_2D")
    return service._stable_read(row)


@router.delete("/anime/scene-designs/{stable_id}", status_code=204)
async def archive_scene_design(project_id: UUID, stable_id: UUID, session: SessionDep) -> Response:
    return await _archive(session, project_id, AnimeSceneDesign, stable_id, "ANIME_2D")


@router.get("/anime/prop-designs/{stable_id}", response_model=StableRead)
async def get_prop_design(project_id: UUID, stable_id: UUID, session: SessionDep) -> StableRead:
    row = await _stable(session, project_id, AnimePropDesign, stable_id, "ANIME_2D")
    return service._stable_read(row)


@router.delete("/anime/prop-designs/{stable_id}", status_code=204)
async def archive_prop_design(project_id: UUID, stable_id: UUID, session: SessionDep) -> Response:
    return await _archive(session, project_id, AnimePropDesign, stable_id, "ANIME_2D")


@router.get("/anime/timelines/{stable_id}", response_model=StableRead)
async def get_timeline(project_id: UUID, stable_id: UUID, session: SessionDep) -> StableRead:
    row = await _stable(session, project_id, AnimationTimeline, stable_id, "ANIME_2D")
    return service._stable_read(row)


@router.delete("/anime/timelines/{stable_id}", status_code=204)
async def archive_timeline(project_id: UUID, stable_id: UUID, session: SessionDep) -> Response:
    return await _archive(session, project_id, AnimationTimeline, stable_id, "ANIME_2D")


@router.get("/motion-comic/panels/{stable_id}", response_model=StableRead)
async def get_panel(project_id: UUID, stable_id: UUID, session: SessionDep) -> StableRead:
    row = await _stable(session, project_id, MotionComicPanel, stable_id, "MOTION_COMIC")
    return service._stable_read(row)


@router.delete("/motion-comic/panels/{stable_id}", status_code=204)
async def archive_panel(project_id: UUID, stable_id: UUID, session: SessionDep) -> Response:
    return await _archive(session, project_id, MotionComicPanel, stable_id, "MOTION_COMIC")
