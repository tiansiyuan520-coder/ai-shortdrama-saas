from uuid import UUID

from fastapi import APIRouter, Response, status

from app.api.v1.dependencies import SessionDep
from app.application import storyboard_workspace as service
from app.infrastructure.production_storyboard_models import (
    MotionComicSequence,
    MotionComicSequenceVersion,
    Scene,
    SceneVersion,
    Shot,
    ShotVersion,
    Storyboard,
    StoryboardVersion,
    StoryEvent,
    StoryEventVersion,
)
from app.schemas.asset_content import VersionActivation
from app.schemas.storyboard import (
    MotionComicSequenceCreate,
    MotionComicSequenceVersionCreate,
    MotionComicSequenceVersionRead,
    ReorderRequest,
    SceneCreate,
    SceneVersionCreate,
    SceneVersionRead,
    ShotCreate,
    ShotVersionCreate,
    ShotVersionRead,
    StableRead,
    StoryboardCreate,
    StoryboardVersionCreate,
    StoryboardVersionRead,
    StoryEventCreate,
    StoryEventVersionCreate,
    StoryEventVersionRead,
)

router = APIRouter(tags=["storyboard workspace"])


async def _read_scene_version(session, row):
    return await service.scene_version_read(session, row)


async def _read_event_version(session, row):
    return await service.story_event_version_read(session, row)


async def _read_shot_version(session, row):
    return await service.shot_version_read(session, row)


async def _read_storyboard_version(session, row):
    return await service.storyboard_version_read(session, row)


async def _read_sequence_version(session, row):
    return await service.motion_sequence_version_read(session, row)


async def _activate(
    session: SessionDep,
    project_id: UUID,
    stable_model: type,
    stable_id: UUID,
    version_model: type,
    version_id: UUID,
    payload: VersionActivation,
    parent_column: str,
    reader,
):
    version = await service.activate_version(
        session,
        stable_model,
        stable_id,
        version_model,
        version_id,
        project_id,
        payload,
        parent_column=parent_column,
    )
    await session.commit()
    return await reader(session, version)


@router.get("/projects/{project_id}/scenes", response_model=list[StableRead])
async def list_scenes(
    project_id: UUID,
    episode_id: UUID,
    session: SessionDep,
) -> list[StableRead]:
    return await service.list_stables(session, Scene, project_id, episode_id)


@router.post(
    "/projects/{project_id}/scenes",
    response_model=StableRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_scene(
    project_id: UUID,
    payload: SceneCreate,
    session: SessionDep,
) -> StableRead:
    result = await service.create_scene(session, project_id, payload)
    await session.commit()
    return result


@router.post(
    "/projects/{project_id}/episodes/{episode_id}/scenes/reorder",
    response_model=list[StableRead],
)
async def reorder_scenes(
    project_id: UUID,
    episode_id: UUID,
    payload: ReorderRequest,
    session: SessionDep,
) -> list[StableRead]:
    result = await service.reorder_stables(session, Scene, project_id, episode_id, payload)
    await session.commit()
    return result


@router.get("/projects/{project_id}/scenes/{stable_id}", response_model=StableRead)
async def get_scene(
    project_id: UUID,
    stable_id: UUID,
    session: SessionDep,
) -> StableRead:
    row = await service.get_stable_or_404(session, Scene, stable_id, project_id)
    return service._stable_read(row)


@router.delete("/projects/{project_id}/scenes/{stable_id}", status_code=204)
async def archive_scene(
    project_id: UUID,
    stable_id: UUID,
    session: SessionDep,
) -> Response:
    await service.archive_scene(session, stable_id, project_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/projects/{project_id}/scenes/{stable_id}/versions",
    response_model=list[SceneVersionRead],
)
async def list_scene_versions(
    project_id: UUID,
    stable_id: UUID,
    session: SessionDep,
) -> list[SceneVersionRead]:
    await service.get_stable_or_404(session, Scene, stable_id, project_id)
    rows = await service.list_versions(
        session,
        SceneVersion,
        SceneVersion.scene_id,
        stable_id,
        project_id,
    )
    return [await service.scene_version_read(session, row) for row in rows]


@router.post(
    "/projects/{project_id}/scenes/{stable_id}/versions",
    response_model=SceneVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_scene_version(
    project_id: UUID,
    stable_id: UUID,
    payload: SceneVersionCreate,
    session: SessionDep,
) -> SceneVersionRead:
    result = await service.create_scene_version(session, stable_id, project_id, payload)
    await session.commit()
    return result


@router.post(
    "/projects/{project_id}/scenes/{stable_id}/versions/{version_id}/activate",
    response_model=SceneVersionRead,
)
async def activate_scene_version(
    project_id: UUID,
    stable_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> SceneVersionRead:
    return await _activate(
        session,
        project_id,
        Scene,
        stable_id,
        SceneVersion,
        version_id,
        payload,
        "scene_id",
        _read_scene_version,
    )


@router.get("/projects/{project_id}/story-events", response_model=list[StableRead])
async def list_story_events(
    project_id: UUID,
    episode_id: UUID,
    session: SessionDep,
) -> list[StableRead]:
    return await service.list_stables(session, StoryEvent, project_id, episode_id)


@router.post(
    "/projects/{project_id}/story-events",
    response_model=StableRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_story_event(
    project_id: UUID,
    payload: StoryEventCreate,
    session: SessionDep,
) -> StableRead:
    result = await service.create_story_event(session, project_id, payload)
    await session.commit()
    return result


@router.post(
    "/projects/{project_id}/episodes/{episode_id}/story-events/reorder",
    response_model=list[StableRead],
)
async def reorder_story_events(
    project_id: UUID,
    episode_id: UUID,
    payload: ReorderRequest,
    session: SessionDep,
) -> list[StableRead]:
    result = await service.reorder_stables(session, StoryEvent, project_id, episode_id, payload)
    await session.commit()
    return result


@router.get(
    "/projects/{project_id}/story-events/{stable_id}",
    response_model=StableRead,
)
async def get_story_event(
    project_id: UUID,
    stable_id: UUID,
    session: SessionDep,
) -> StableRead:
    row = await service.get_stable_or_404(session, StoryEvent, stable_id, project_id)
    return service._stable_read(row)


@router.delete("/projects/{project_id}/story-events/{stable_id}", status_code=204)
async def archive_story_event(
    project_id: UUID,
    stable_id: UUID,
    session: SessionDep,
) -> Response:
    await service.archive_stable(session, StoryEvent, stable_id, project_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/projects/{project_id}/story-events/{stable_id}/versions",
    response_model=list[StoryEventVersionRead],
)
async def list_story_event_versions(
    project_id: UUID,
    stable_id: UUID,
    session: SessionDep,
) -> list[StoryEventVersionRead]:
    await service.get_stable_or_404(session, StoryEvent, stable_id, project_id)
    rows = await service.list_versions(
        session,
        StoryEventVersion,
        StoryEventVersion.event_id,
        stable_id,
        project_id,
    )
    return [await service.story_event_version_read(session, row) for row in rows]


@router.post(
    "/projects/{project_id}/story-events/{stable_id}/versions",
    response_model=StoryEventVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_story_event_version(
    project_id: UUID,
    stable_id: UUID,
    payload: StoryEventVersionCreate,
    session: SessionDep,
) -> StoryEventVersionRead:
    result = await service.create_story_event_version(session, stable_id, project_id, payload)
    await session.commit()
    return result


@router.post(
    "/projects/{project_id}/story-events/{stable_id}/versions/{version_id}/activate",
    response_model=StoryEventVersionRead,
)
async def activate_story_event_version(
    project_id: UUID,
    stable_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> StoryEventVersionRead:
    return await _activate(
        session,
        project_id,
        StoryEvent,
        stable_id,
        StoryEventVersion,
        version_id,
        payload,
        "event_id",
        _read_event_version,
    )


@router.get("/projects/{project_id}/shots", response_model=list[StableRead])
async def list_shots(
    project_id: UUID,
    episode_id: UUID,
    session: SessionDep,
) -> list[StableRead]:
    return await service.list_stables(session, Shot, project_id, episode_id)


@router.post(
    "/projects/{project_id}/shots",
    response_model=StableRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_shot(
    project_id: UUID,
    payload: ShotCreate,
    session: SessionDep,
) -> StableRead:
    result = await service.create_shot(session, project_id, payload)
    await session.commit()
    return result


@router.post(
    "/projects/{project_id}/episodes/{episode_id}/shots/reorder",
    response_model=list[StableRead],
)
async def reorder_shots(
    project_id: UUID,
    episode_id: UUID,
    payload: ReorderRequest,
    session: SessionDep,
) -> list[StableRead]:
    result = await service.reorder_stables(session, Shot, project_id, episode_id, payload)
    await session.commit()
    return result


@router.get("/projects/{project_id}/shots/{stable_id}", response_model=StableRead)
async def get_shot(
    project_id: UUID,
    stable_id: UUID,
    session: SessionDep,
) -> StableRead:
    row = await service.get_stable_or_404(session, Shot, stable_id, project_id)
    return service._stable_read(row)


@router.delete("/projects/{project_id}/shots/{stable_id}", status_code=204)
async def archive_shot(
    project_id: UUID,
    stable_id: UUID,
    session: SessionDep,
) -> Response:
    await service.archive_shot(session, stable_id, project_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/projects/{project_id}/shots/{stable_id}/versions",
    response_model=list[ShotVersionRead],
)
async def list_shot_versions(
    project_id: UUID,
    stable_id: UUID,
    session: SessionDep,
) -> list[ShotVersionRead]:
    await service.get_stable_or_404(session, Shot, stable_id, project_id)
    rows = await service.list_versions(
        session,
        ShotVersion,
        ShotVersion.shot_id,
        stable_id,
        project_id,
    )
    return [await service.shot_version_read(session, row) for row in rows]


@router.post(
    "/projects/{project_id}/shots/{stable_id}/versions",
    response_model=ShotVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_shot_version(
    project_id: UUID,
    stable_id: UUID,
    payload: ShotVersionCreate,
    session: SessionDep,
) -> ShotVersionRead:
    result = await service.create_shot_version(session, stable_id, project_id, payload)
    await session.commit()
    return result


@router.post(
    "/projects/{project_id}/shots/{stable_id}/versions/{version_id}/activate",
    response_model=ShotVersionRead,
)
async def activate_shot_version(
    project_id: UUID,
    stable_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> ShotVersionRead:
    return await _activate(
        session,
        project_id,
        Shot,
        stable_id,
        ShotVersion,
        version_id,
        payload,
        "shot_id",
        _read_shot_version,
    )


@router.get("/projects/{project_id}/storyboards", response_model=list[StableRead])
async def list_storyboards(
    project_id: UUID,
    episode_id: UUID,
    session: SessionDep,
) -> list[StableRead]:
    return await service.list_stables(session, Storyboard, project_id, episode_id)


@router.post(
    "/projects/{project_id}/storyboards",
    response_model=StableRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_storyboard(
    project_id: UUID,
    payload: StoryboardCreate,
    session: SessionDep,
) -> StableRead:
    result = await service.create_storyboard(session, project_id, payload)
    await session.commit()
    return result


@router.get(
    "/projects/{project_id}/storyboards/{stable_id}",
    response_model=StableRead,
)
async def get_storyboard(
    project_id: UUID,
    stable_id: UUID,
    session: SessionDep,
) -> StableRead:
    row = await service.get_stable_or_404(session, Storyboard, stable_id, project_id)
    return service._stable_read(row)


@router.delete("/projects/{project_id}/storyboards/{stable_id}", status_code=204)
async def archive_storyboard(
    project_id: UUID,
    stable_id: UUID,
    session: SessionDep,
) -> Response:
    await service.archive_stable(session, Storyboard, stable_id, project_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/projects/{project_id}/storyboards/{stable_id}/versions",
    response_model=list[StoryboardVersionRead],
)
async def list_storyboard_versions(
    project_id: UUID,
    stable_id: UUID,
    session: SessionDep,
) -> list[StoryboardVersionRead]:
    await service.get_stable_or_404(session, Storyboard, stable_id, project_id)
    rows = await service.list_versions(
        session,
        StoryboardVersion,
        StoryboardVersion.storyboard_id,
        stable_id,
        project_id,
    )
    return [await service.storyboard_version_read(session, row) for row in rows]


@router.post(
    "/projects/{project_id}/storyboards/{stable_id}/versions",
    response_model=StoryboardVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_storyboard_version(
    project_id: UUID,
    stable_id: UUID,
    payload: StoryboardVersionCreate,
    session: SessionDep,
) -> StoryboardVersionRead:
    result = await service.create_storyboard_version(session, stable_id, project_id, payload)
    await session.commit()
    return result


@router.post(
    "/projects/{project_id}/storyboards/{stable_id}/versions/{version_id}/activate",
    response_model=StoryboardVersionRead,
)
async def activate_storyboard_version(
    project_id: UUID,
    stable_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> StoryboardVersionRead:
    return await _activate(
        session,
        project_id,
        Storyboard,
        stable_id,
        StoryboardVersion,
        version_id,
        payload,
        "storyboard_id",
        _read_storyboard_version,
    )


@router.get(
    "/projects/{project_id}/motion-comic-sequences",
    response_model=list[StableRead],
)
async def list_motion_sequences(
    project_id: UUID,
    episode_id: UUID,
    session: SessionDep,
) -> list[StableRead]:
    return await service.list_stables(session, MotionComicSequence, project_id, episode_id)


@router.post(
    "/projects/{project_id}/motion-comic-sequences",
    response_model=StableRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_motion_sequence(
    project_id: UUID,
    payload: MotionComicSequenceCreate,
    session: SessionDep,
) -> StableRead:
    result = await service.create_motion_sequence(session, project_id, payload)
    await session.commit()
    return result


@router.get(
    "/projects/{project_id}/motion-comic-sequences/{stable_id}",
    response_model=StableRead,
)
async def get_motion_sequence(
    project_id: UUID,
    stable_id: UUID,
    session: SessionDep,
) -> StableRead:
    row = await service.get_stable_or_404(session, MotionComicSequence, stable_id, project_id)
    return service._stable_read(row)


@router.delete("/projects/{project_id}/motion-comic-sequences/{stable_id}", status_code=204)
async def archive_motion_sequence(
    project_id: UUID,
    stable_id: UUID,
    session: SessionDep,
) -> Response:
    await service.archive_stable(
        session,
        MotionComicSequence,
        stable_id,
        project_id,
        motion_comic_only=True,
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/projects/{project_id}/motion-comic-sequences/{stable_id}/versions",
    response_model=list[MotionComicSequenceVersionRead],
)
async def list_motion_sequence_versions(
    project_id: UUID,
    stable_id: UUID,
    session: SessionDep,
) -> list[MotionComicSequenceVersionRead]:
    await service.get_stable_or_404(session, MotionComicSequence, stable_id, project_id)
    rows = await service.list_versions(
        session,
        MotionComicSequenceVersion,
        MotionComicSequenceVersion.sequence_id,
        stable_id,
        project_id,
    )
    return [await service.motion_sequence_version_read(session, row) for row in rows]


@router.post(
    "/projects/{project_id}/motion-comic-sequences/{stable_id}/versions",
    response_model=MotionComicSequenceVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_motion_sequence_version(
    project_id: UUID,
    stable_id: UUID,
    payload: MotionComicSequenceVersionCreate,
    session: SessionDep,
) -> MotionComicSequenceVersionRead:
    result = await service.create_motion_sequence_version(session, stable_id, project_id, payload)
    await session.commit()
    return result


@router.post(
    "/projects/{project_id}/motion-comic-sequences/{stable_id}/versions/{version_id}/activate",
    response_model=MotionComicSequenceVersionRead,
)
async def activate_motion_sequence_version(
    project_id: UUID,
    stable_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> MotionComicSequenceVersionRead:
    return await _activate(
        session,
        project_id,
        MotionComicSequence,
        stable_id,
        MotionComicSequenceVersion,
        version_id,
        payload,
        "sequence_id",
        _read_sequence_version,
    )
