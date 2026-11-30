from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.common import get_project_or_404
from app.application.storyboard_workspace import (
    create_shot,
    create_shot_version,
    shot_version_read,
)
from app.core.errors import ApiError
from app.infrastructure.production_storyboard_models import Shot, ShotVersion
from app.schemas.completeness import ShotMergeRequest, ShotTransformRequest
from app.schemas.storyboard import (
    ShotAssetRefInput,
    ShotContinuityRefInput,
    ShotCreate,
    ShotScriptLineRefInput,
    ShotVersionCreate,
    ShotVersionRead,
)


async def _current_version(session: AsyncSession, shot: Shot, project_id: UUID) -> ShotVersionRead:
    if shot.current_version_id is None:
        raise ApiError(409, "SHOT_VERSION_REQUIRED", "镜头缺少 current 版本")
    version = await session.get(ShotVersion, shot.current_version_id)
    if version is None or version.project_id != project_id:
        raise ApiError(404, "SHOT_VERSION_NOT_FOUND", "镜头版本不存在")
    return await shot_version_read(session, version)


async def _next_shot_order(
    session: AsyncSession,
    project_id: UUID,
    episode_id: UUID,
) -> int:
    current_max = await session.scalar(
        select(func.max(Shot.item_order)).where(
            Shot.project_id == project_id,
            Shot.episode_id == episode_id,
        )
    )
    return int(current_max if current_max is not None else -1) + 1


def _payload_from_version(
    version: ShotVersionRead,
    *,
    duration_ms: int | None = None,
    visual_action: str | None = None,
    movement: str | None = None,
) -> ShotVersionCreate:
    return ShotVersionCreate(
        shot_size=version.shot_size,
        angle=version.angle,
        camera_position=version.camera_position,
        movement=movement if movement is not None else version.movement,
        duration_ms=duration_ms if duration_ms is not None else version.duration_ms,
        visual_action=visual_action if visual_action is not None else version.visual_action,
        dialogue_summary=version.dialogue_summary,
        sound_design=version.sound_design,
        transition=version.transition,
        production_notes=version.production_notes,
        action_source_note=version.action_source_note or "镜头编辑复制来源",
        asset_refs=[ShotAssetRefInput(**item.model_dump()) for item in version.asset_refs],
        script_lines=[ShotScriptLineRefInput(**item.model_dump()) for item in version.script_lines],
        continuity_refs=[
            ShotContinuityRefInput(**item.model_dump()) for item in version.continuity_refs
        ],
        make_current=True,
        base_revision=1,
        expected_current_version_id=None,
    )


async def copy_shot(session: AsyncSession, shot_id: UUID, project_id: UUID) -> ShotVersionRead:
    await get_project_or_404(session, project_id)
    shot = await session.scalar(
        select(Shot).where(Shot.id == shot_id, Shot.project_id == project_id)
    )
    if shot is None or shot.scene_id is None:
        raise ApiError(404, "SHOT_NOT_FOUND", "镜头不存在或缺少场景")
    source = await _current_version(session, shot, project_id)
    created = await create_shot(
        session,
        project_id,
        ShotCreate(
            episode_id=shot.episode_id,
            scene_id=shot.scene_id,
            name=f"{shot.name}（副本）",
            shot_order=await _next_shot_order(session, project_id, shot.episode_id),
        ),
    )
    return await create_shot_version(session, created.id, project_id, _payload_from_version(source))


async def split_shot(
    session: AsyncSession,
    shot_id: UUID,
    project_id: UUID,
    payload: ShotTransformRequest,
) -> ShotVersionRead:
    await get_project_or_404(session, project_id)
    shot = await session.scalar(
        select(Shot).where(Shot.id == shot_id, Shot.project_id == project_id).with_for_update()
    )
    if shot is None or shot.scene_id is None:
        raise ApiError(404, "SHOT_NOT_FOUND", "镜头不存在或缺少场景")
    if (
        shot.revision != payload.base_revision
        or shot.current_version_id != payload.expected_current_version_id
    ):
        raise ApiError(409, "REVISION_CONFLICT", "镜头已被更新，请刷新后重试")
    source = await _current_version(session, shot, project_id)
    if payload.split_at_ms >= (source.duration_ms or 0):
        raise ApiError(422, "SHOT_SPLIT_POINT_INVALID", "拆分点必须早于镜头结束")
    created = await create_shot(
        session,
        project_id,
        ShotCreate(
            episode_id=shot.episode_id,
            scene_id=shot.scene_id,
            name=f"{shot.name}（拆分后半）",
            shot_order=await _next_shot_order(session, project_id, shot.episode_id),
        ),
    )
    return await create_shot_version(
        session,
        created.id,
        project_id,
        _payload_from_version(
            source,
            duration_ms=(source.duration_ms or payload.split_at_ms) - payload.split_at_ms,
            visual_action=f"{source.visual_action} | 拆分点 {payload.split_at_ms}ms 后动作",
            movement="拆分后半镜头",
        ),
    )


async def merge_shots(
    session: AsyncSession,
    shot_id: UUID,
    project_id: UUID,
    payload: ShotMergeRequest,
) -> ShotVersionRead:
    await get_project_or_404(session, project_id)
    left = await session.scalar(
        select(Shot).where(Shot.id == shot_id, Shot.project_id == project_id).with_for_update()
    )
    right = await session.scalar(
        select(Shot)
        .where(
            Shot.id == payload.target_shot_id,
            Shot.project_id == project_id,
        )
        .with_for_update()
    )
    if left is None or right is None or left.scene_id != right.scene_id or left.scene_id is None:
        raise ApiError(422, "SHOT_MERGE_INVALID", "只能合并同场景镜头")
    if (
        left.revision != payload.base_revision
        or left.current_version_id != payload.expected_current_version_id
    ):
        raise ApiError(409, "REVISION_CONFLICT", "镜头已被更新，请刷新后重试")
    source = await _current_version(session, left, project_id)
    target = await _current_version(session, right, project_id)
    created = await create_shot(
        session,
        project_id,
        ShotCreate(
            episode_id=left.episode_id,
            scene_id=left.scene_id,
            name=f"{left.name} + {right.name}",
            shot_order=await _next_shot_order(session, project_id, left.episode_id),
        ),
    )
    return await create_shot_version(
        session,
        created.id,
        project_id,
        _payload_from_version(
            source,
            duration_ms=(source.duration_ms or 0) + (target.duration_ms or 0),
            visual_action=f"{source.visual_action} → {target.visual_action}",
            movement=f"{source.movement} → {target.movement}",
        ),
    )
