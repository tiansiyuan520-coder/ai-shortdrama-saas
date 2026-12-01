from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.story_content_common import (
    activate_version,
    digest_payload,
    get_project_for_content,
    get_source_version_or_404,
    require_current_mutation,
)
from app.core.errors import ApiError
from app.domain.script_structure import STORY_RULE_TYPES
from app.infrastructure.database_models import StoryBible, StoryBibleVersion, StoryRuleItem
from app.schemas.story_content import (
    StoryBibleVersionCreate,
    StoryBibleVersionRead,
    StoryRuleRead,
    VersionActivation,
)


async def get_or_create_story_bible(
    session: AsyncSession,
    project_id: UUID,
    *,
    lock: bool = False,
) -> StoryBible:
    project = await get_project_for_content(session, project_id)
    await session.execute(
        select(func.pg_advisory_xact_lock(func.hashtext(f"story-bible:{project.id}")))
    )
    statement = select(StoryBible).where(StoryBible.project_id == project_id)
    if lock:
        statement = statement.with_for_update()
    bible = await session.scalar(statement)
    if bible is None:
        bible = StoryBible(
            organization_id=project.organization_id,
            project_id=project.id,
            current_version_id=None,
            revision=1,
            status="DRAFT",
        )
        session.add(bible)
        await session.flush()
    return bible


async def _rules_for_version(
    session: AsyncSession,
    version_ids: list[UUID],
) -> dict[UUID, list[StoryRuleItem]]:
    if not version_ids:
        return {}
    rows = list(
        (
            await session.scalars(
                select(StoryRuleItem)
                .where(StoryRuleItem.story_bible_version_id.in_(version_ids))
                .order_by(StoryRuleItem.story_bible_version_id, StoryRuleItem.ordinal)
            )
        ).all()
    )
    grouped: dict[UUID, list[StoryRuleItem]] = {}
    for row in rows:
        grouped.setdefault(row.story_bible_version_id, []).append(row)
    return grouped


def story_version_read(
    version: StoryBibleVersion,
    rules: list[StoryRuleItem],
) -> StoryBibleVersionRead:
    data = StoryBibleVersionRead.model_validate(version).model_dump()
    data["rules"] = [
        StoryRuleRead(
            id=rule.id,
            rule_type=rule.rule_type,
            ordinal=rule.ordinal,
            text=rule.text,
        )
        for rule in rules
    ]
    return StoryBibleVersionRead.model_validate(data)


async def list_story_versions(
    session: AsyncSession,
    project_id: UUID,
) -> list[StoryBibleVersionRead]:
    bible = await get_or_create_story_bible(session, project_id)
    versions = list(
        (
            await session.scalars(
                select(StoryBibleVersion)
                .where(StoryBibleVersion.story_bible_id == bible.id)
                .order_by(StoryBibleVersion.version_no.desc())
            )
        ).all()
    )
    rules = await _rules_for_version(session, [version.id for version in versions])
    return [story_version_read(version, rules.get(version.id, [])) for version in versions]


async def create_story_version(
    session: AsyncSession,
    project_id: UUID,
    payload: StoryBibleVersionCreate,
    *,
    actor_ref: str = "development-user",
) -> StoryBibleVersionRead:
    bible = await get_or_create_story_bible(session, project_id, lock=True)
    if payload.make_current:
        require_current_mutation(
            bible,
            base_revision=payload.base_revision or 0,
            expected_current_version_id=payload.expected_current_version_id,
        )
    if payload.source_version_id is not None:
        await get_source_version_or_404(session, payload.source_version_id, project_id)
    ordinals = [rule.ordinal for rule in payload.rules]
    if len(ordinals) != len(set(ordinals)):
        raise ApiError(422, "STORY_BIBLE_RULE_INVALID", "故事规则 ordinal 不能重复")
    normalized_rules = []
    for rule in payload.rules:
        normalized_type = rule.rule_type.upper()
        if normalized_type not in STORY_RULE_TYPES:
            raise ApiError(422, "STORY_BIBLE_RULE_INVALID", "未知的故事规则类型")
        normalized_rules.append(rule.model_copy(update={"rule_type": normalized_type}))
    next_no = (
        int(
            await session.scalar(
                select(func.coalesce(func.max(StoryBibleVersion.version_no), 0)).where(
                    StoryBibleVersion.story_bible_id == bible.id
                )
            )
            or 0
        )
        + 1
    )
    content = {
        "premise": payload.premise,
        "theme": payload.theme,
        "logline": payload.logline,
        "worldview": payload.worldview,
        "core_conflict": payload.core_conflict,
        "narrative_voice": payload.narrative_voice,
        "tone": payload.tone,
        "visual_premise": payload.visual_premise,
        "rules": [rule.model_dump(mode="json") for rule in normalized_rules],
    }
    version = StoryBibleVersion(
        organization_id=bible.organization_id,
        project_id=bible.project_id,
        story_bible_id=bible.id,
        version_no=next_no,
        premise=payload.premise,
        theme=payload.theme,
        logline=payload.logline,
        worldview=payload.worldview,
        core_conflict=payload.core_conflict,
        narrative_voice=payload.narrative_voice,
        tone=payload.tone,
        visual_premise=payload.visual_premise,
        source_version_id=payload.source_version_id,
        content_digest=digest_payload(content=content),
        basis_digest=digest_payload(source_version_id=payload.source_version_id),
        created_by=actor_ref[:120],
    )
    session.add(version)
    await session.flush()
    rules = [
        StoryRuleItem(
            organization_id=bible.organization_id,
            project_id=bible.project_id,
            story_bible_version_id=version.id,
            rule_type=rule.rule_type.upper(),
            ordinal=rule.ordinal,
            text=rule.text,
        )
        for rule in normalized_rules
    ]
    session.add_all(rules)
    if payload.make_current:
        activate_version(bible, version, version.id)
    await session.flush()
    return story_version_read(version, rules)


async def activate_story_version(
    session: AsyncSession,
    project_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
) -> StoryBibleVersionRead:
    bible = await get_or_create_story_bible(session, project_id, lock=True)
    require_current_mutation(
        bible,
        base_revision=payload.base_revision,
        expected_current_version_id=payload.expected_current_version_id,
    )
    version = await session.scalar(
        select(StoryBibleVersion).where(
            StoryBibleVersion.id == version_id,
            StoryBibleVersion.project_id == project_id,
            StoryBibleVersion.story_bible_id == bible.id,
        )
    )
    if version is None:
        raise ApiError(404, "STORY_BIBLE_VERSION_NOT_FOUND", "故事 Bible 版本不存在")
    activate_version(bible, version, version.id)
    await session.flush()
    rules = await _rules_for_version(session, [version.id])
    return story_version_read(version, rules.get(version.id, []))
