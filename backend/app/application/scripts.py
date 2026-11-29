from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.common import get_project_or_404, utcnow
from app.core.errors import ApiError
from app.infrastructure.database_models import Episode, Script, ScriptRevision
from app.schemas.studio import (
    ScriptCreate,
    ScriptRead,
    ScriptRevisionRead,
    ScriptSave,
    ScriptUpdate,
)


def script_dto(script: Script) -> ScriptRead:
    return ScriptRead.model_validate(script)


async def get_script_or_404(session: AsyncSession, script_id: UUID) -> Script:
    script = await session.scalar(
        select(Script).where(Script.id == script_id, Script.deleted_at.is_(None))
    )
    if script is None:
        raise ApiError(404, "SCRIPT_NOT_FOUND", "剧本不存在或无权访问")
    await get_project_or_404(session, script.project_id)
    return script


async def list_scripts(session: AsyncSession, project_id: UUID) -> tuple[list[ScriptRead], int]:
    await get_project_or_404(session, project_id)
    rows = list(
        (
            await session.scalars(
                select(Script)
                .where(Script.project_id == project_id, Script.deleted_at.is_(None))
                .order_by(Script.created_at.asc())
            )
        ).all()
    )
    return [script_dto(row) for row in rows], len(rows)


async def create_script(
    session: AsyncSession, project_id: UUID, payload: ScriptCreate
) -> ScriptRead:
    project = await get_project_or_404(session, project_id)
    script = Script(
        organization_id=project.organization_id,
        project_id=project.id,
        **payload.model_dump(),
        current_revision=1,
    )
    session.add(script)
    await session.flush()
    session.add(
        ScriptRevision(
            organization_id=project.organization_id,
            project_id=project.id,
            script_id=script.id,
            version_no=1,
            content=script.content,
            note="初始版本",
        )
    )
    await session.flush()
    return script_dto(script)


async def update_script(
    session: AsyncSession, script_id: UUID, payload: ScriptUpdate
) -> ScriptRead:
    script = await get_script_or_404(session, script_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(script, field, value)
    await session.flush()
    await session.refresh(script)
    return script_dto(script)


async def save_script_content(
    session: AsyncSession, script_id: UUID, payload: ScriptSave
) -> ScriptRead:
    script = await get_script_or_404(session, script_id)
    if payload.status is not None:
        script.status = payload.status
    if payload.content == script.content:
        await session.flush()
        return script_dto(script)

    script.content = payload.content
    script.current_revision += 1
    session.add(
        ScriptRevision(
            organization_id=script.organization_id,
            project_id=script.project_id,
            script_id=script.id,
            version_no=script.current_revision,
            content=payload.content,
            note=payload.note or f"保存第 {script.current_revision} 版",
        )
    )
    await session.flush()
    await session.refresh(script)
    return script_dto(script)


async def list_script_revisions(session: AsyncSession, script_id: UUID) -> list[ScriptRevisionRead]:
    await get_script_or_404(session, script_id)
    revisions = list(
        (
            await session.scalars(
                select(ScriptRevision)
                .where(ScriptRevision.script_id == script_id)
                .order_by(ScriptRevision.version_no.desc())
            )
        ).all()
    )
    return [ScriptRevisionRead.model_validate(row) for row in revisions]


async def delete_script(session: AsyncSession, script_id: UUID) -> None:
    script = await get_script_or_404(session, script_id)
    active_episodes = await session.scalar(
        select(func.count())
        .select_from(Episode)
        .where(Episode.script_id == script_id, Episode.deleted_at.is_(None))
    )
    if active_episodes:
        raise ApiError(
            409,
            "SCRIPT_HAS_EPISODES",
            "该剧本仍关联分集，请先移动或删除分集",
            {"active_episode_count": active_episodes},
        )
    script.deleted_at = utcnow()
    script.status = "archived"
    await session.flush()
