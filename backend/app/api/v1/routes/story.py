from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, status

from app.api.v1.dependencies import SessionDep
from app.application import (
    character_bibles,
    episode_outlines,
    source_documents,
    story_bibles,
    structured_scripts,
)
from app.schemas.story_content import (
    CharacterBibleCreate,
    CharacterBibleListRead,
    CharacterBibleRead,
    CharacterBibleVersionCreate,
    CharacterBibleVersionRead,
    CharacterRelationshipCreate,
    CharacterRelationshipListRead,
    CharacterRelationshipRead,
    CharacterRelationshipVersionCreate,
    CharacterRelationshipVersionRead,
    EpisodeOutlineRead,
    EpisodeOutlineVersionCreate,
    EpisodeOutlineVersionRead,
    SourceAnchorRead,
    SourceDocumentCreate,
    SourceDocumentListRead,
    SourceDocumentRead,
    SourceVersionCreate,
    SourceVersionRead,
    StoryBibleRead,
    StoryBibleVersionCreate,
    StoryBibleVersionRead,
    VersionActivation,
)
from app.schemas.structured_script import (
    StructuredScriptRead,
    StructuredScriptVersionCreate,
    StructuredScriptVersionRead,
)

router = APIRouter(tags=["story"])


@router.get(
    "/projects/{project_id}/source-documents",
    response_model=SourceDocumentListRead,
)
async def list_source_documents(
    project_id: UUID,
    session: SessionDep,
) -> SourceDocumentListRead:
    rows, total = await source_documents.list_source_documents(session, project_id)
    return SourceDocumentListRead(
        items=[SourceDocumentRead.model_validate(row) for row in rows],
        total=total,
    )


@router.post(
    "/projects/{project_id}/source-documents",
    response_model=SourceDocumentRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_source_document(
    project_id: UUID,
    payload: SourceDocumentCreate,
    session: SessionDep,
) -> SourceDocumentRead:
    row = await source_documents.create_source_document(session, project_id, payload)
    await session.commit()
    await session.refresh(row)
    return SourceDocumentRead.model_validate(row)


@router.get("/source-documents/{source_document_id}", response_model=SourceDocumentRead)
async def get_source_document(
    source_document_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> SourceDocumentRead:
    row = await source_documents.get_source_document_or_404(
        session,
        source_document_id,
        project_id,
    )
    return SourceDocumentRead.model_validate(row)


@router.post(
    "/source-documents/{source_document_id}/versions",
    response_model=SourceVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_source_version(
    source_document_id: UUID,
    project_id: UUID,
    payload: SourceVersionCreate,
    session: SessionDep,
) -> SourceVersionRead:
    row = await source_documents.create_source_version(
        session,
        source_document_id,
        project_id,
        payload,
    )
    await session.commit()
    await session.refresh(row)
    return SourceVersionRead.model_validate(row)


@router.get(
    "/source-documents/{source_document_id}/versions",
    response_model=list[SourceVersionRead],
)
async def list_source_versions(
    source_document_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> list[SourceVersionRead]:
    rows = await source_documents.list_source_versions(
        session,
        source_document_id,
        project_id,
    )
    return [SourceVersionRead.model_validate(row) for row in rows]


@router.get(
    "/source-versions/{source_version_id}/anchors",
    response_model=list[SourceAnchorRead],
)
async def list_source_anchors(
    source_version_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> list[SourceAnchorRead]:
    rows = await source_documents.list_source_anchors(session, source_version_id, project_id)
    return [SourceAnchorRead.model_validate(row) for row in rows]


@router.get("/projects/{project_id}/story-bible", response_model=StoryBibleRead)
async def get_story_bible(project_id: UUID, session: SessionDep) -> StoryBibleRead:
    row = await story_bibles.get_or_create_story_bible(session, project_id)
    await session.commit()
    await session.refresh(row)
    return StoryBibleRead.model_validate(row)


@router.post(
    "/projects/{project_id}/story-bible/versions",
    response_model=StoryBibleVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_story_bible_version(
    project_id: UUID,
    payload: StoryBibleVersionCreate,
    session: SessionDep,
) -> StoryBibleVersionRead:
    row = await story_bibles.create_story_version(session, project_id, payload)
    await session.commit()
    return row


@router.get(
    "/projects/{project_id}/story-bible/versions",
    response_model=list[StoryBibleVersionRead],
)
async def list_story_bible_versions(
    project_id: UUID,
    session: SessionDep,
) -> list[StoryBibleVersionRead]:
    rows = await story_bibles.list_story_versions(session, project_id)
    await session.commit()
    return rows


@router.post(
    "/story-bible-versions/{version_id}/activate",
    response_model=StoryBibleVersionRead,
)
async def activate_story_bible_version(
    version_id: UUID,
    project_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> StoryBibleVersionRead:
    row = await story_bibles.activate_story_version(
        session,
        project_id,
        version_id,
        payload,
    )
    await session.commit()
    return row


@router.get(
    "/projects/{project_id}/character-bibles",
    response_model=CharacterBibleListRead,
)
async def list_character_bibles(
    project_id: UUID,
    session: SessionDep,
) -> CharacterBibleListRead:
    rows = await character_bibles.list_character_bibles(session, project_id)
    return CharacterBibleListRead(
        items=[CharacterBibleRead.model_validate(row) for row in rows],
        total=len(rows),
    )


@router.post(
    "/projects/{project_id}/character-bibles",
    response_model=CharacterBibleRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_character_bible(
    project_id: UUID,
    payload: CharacterBibleCreate,
    session: SessionDep,
) -> CharacterBibleRead:
    row = await character_bibles.create_character_bible(session, project_id, payload)
    await session.commit()
    await session.refresh(row)
    return CharacterBibleRead.model_validate(row)


@router.get("/character-bibles/{character_bible_id}", response_model=CharacterBibleRead)
async def get_character_bible(
    character_bible_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> CharacterBibleRead:
    row = await character_bibles.get_character_bible_or_404(
        session,
        character_bible_id,
        project_id,
    )
    return CharacterBibleRead.model_validate(row)


@router.post(
    "/character-bibles/{character_bible_id}/versions",
    response_model=CharacterBibleVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_character_bible_version(
    character_bible_id: UUID,
    project_id: UUID,
    payload: CharacterBibleVersionCreate,
    session: SessionDep,
) -> CharacterBibleVersionRead:
    row = await character_bibles.create_character_bible_version(
        session,
        character_bible_id,
        project_id,
        payload,
    )
    await session.commit()
    await session.refresh(row)
    return CharacterBibleVersionRead.model_validate(row)


@router.get(
    "/character-bibles/{character_bible_id}/versions",
    response_model=list[CharacterBibleVersionRead],
)
async def list_character_bible_versions(
    character_bible_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> list[CharacterBibleVersionRead]:
    rows = await character_bibles.list_character_bible_versions(
        session,
        character_bible_id,
        project_id,
    )
    return [CharacterBibleVersionRead.model_validate(row) for row in rows]


@router.post(
    "/character-bible-versions/{version_id}/activate",
    response_model=CharacterBibleVersionRead,
)
async def activate_character_bible_version(
    version_id: UUID,
    project_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> CharacterBibleVersionRead:
    row = await character_bibles.activate_character_bible_version(
        session,
        project_id,
        version_id,
        payload,
    )
    await session.commit()
    return CharacterBibleVersionRead.model_validate(row)


@router.get(
    "/projects/{project_id}/character-relationships",
    response_model=CharacterRelationshipListRead,
)
async def list_character_relationships(
    project_id: UUID,
    session: SessionDep,
) -> CharacterRelationshipListRead:
    rows = await character_bibles.list_character_relationships(session, project_id)
    return CharacterRelationshipListRead(
        items=[CharacterRelationshipRead.model_validate(row) for row in rows],
        total=len(rows),
    )


@router.post(
    "/projects/{project_id}/character-relationships",
    response_model=CharacterRelationshipRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_character_relationship(
    project_id: UUID,
    payload: CharacterRelationshipCreate,
    session: SessionDep,
) -> CharacterRelationshipRead:
    row = await character_bibles.create_character_relationship(
        session,
        project_id,
        payload,
    )
    await session.commit()
    await session.refresh(row)
    return CharacterRelationshipRead.model_validate(row)


@router.get(
    "/character-relationships/{relationship_id}",
    response_model=CharacterRelationshipRead,
)
async def get_character_relationship(
    relationship_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> CharacterRelationshipRead:
    row = await character_bibles.get_character_relationship_or_404(
        session,
        relationship_id,
        project_id,
    )
    return CharacterRelationshipRead.model_validate(row)


@router.post(
    "/character-relationships/{relationship_id}/versions",
    response_model=CharacterRelationshipVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_character_relationship_version(
    relationship_id: UUID,
    project_id: UUID,
    payload: CharacterRelationshipVersionCreate,
    session: SessionDep,
) -> CharacterRelationshipVersionRead:
    row = await character_bibles.create_character_relationship_version(
        session,
        relationship_id,
        project_id,
        payload,
    )
    await session.commit()
    await session.refresh(row)
    return CharacterRelationshipVersionRead.model_validate(row)


@router.get(
    "/character-relationships/{relationship_id}/versions",
    response_model=list[CharacterRelationshipVersionRead],
)
async def list_character_relationship_versions(
    relationship_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> list[CharacterRelationshipVersionRead]:
    rows = await character_bibles.list_character_relationship_versions(
        session,
        relationship_id,
        project_id,
    )
    return [CharacterRelationshipVersionRead.model_validate(row) for row in rows]


@router.post(
    "/character-relationship-versions/{version_id}/activate",
    response_model=CharacterRelationshipVersionRead,
)
async def activate_character_relationship_version(
    version_id: UUID,
    project_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> CharacterRelationshipVersionRead:
    row = await character_bibles.activate_character_relationship_version(
        session,
        project_id,
        version_id,
        payload,
    )
    await session.commit()
    return CharacterRelationshipVersionRead.model_validate(row)


@router.get(
    "/episodes/{episode_id}/outline",
    response_model=EpisodeOutlineRead,
)
async def get_episode_outline(
    episode_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> EpisodeOutlineRead:
    row = await episode_outlines.get_or_create_episode_outline(
        session,
        episode_id,
        project_id,
    )
    await session.commit()
    await session.refresh(row)
    return EpisodeOutlineRead.model_validate(row)


@router.post(
    "/episodes/{episode_id}/outline/versions",
    response_model=EpisodeOutlineVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_episode_outline_version(
    episode_id: UUID,
    project_id: UUID,
    payload: EpisodeOutlineVersionCreate,
    session: SessionDep,
) -> EpisodeOutlineVersionRead:
    row = await episode_outlines.create_outline_version(
        session,
        episode_id,
        project_id,
        payload,
    )
    await session.commit()
    return row


@router.get(
    "/episodes/{episode_id}/outline/versions",
    response_model=list[EpisodeOutlineVersionRead],
)
async def list_episode_outline_versions(
    episode_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> list[EpisodeOutlineVersionRead]:
    rows = await episode_outlines.list_outline_versions(session, episode_id, project_id)
    await session.commit()
    return rows


@router.post(
    "/episode-outline-versions/{version_id}/activate",
    response_model=EpisodeOutlineVersionRead,
)
async def activate_episode_outline_version(
    version_id: UUID,
    project_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> EpisodeOutlineVersionRead:
    row = await episode_outlines.activate_outline_version(
        session,
        project_id,
        version_id,
        payload,
    )
    await session.commit()
    return row


@router.get(
    "/episodes/{episode_id}/structured-script",
    response_model=StructuredScriptRead,
)
async def get_structured_script(
    episode_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> StructuredScriptRead:
    row = await structured_scripts.get_or_create_structured_script(
        session,
        episode_id,
        project_id,
    )
    await session.commit()
    await session.refresh(row)
    return StructuredScriptRead.model_validate(row)


@router.post(
    "/episodes/{episode_id}/structured-script/versions",
    response_model=StructuredScriptVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_structured_script_version(
    episode_id: UUID,
    project_id: UUID,
    payload: StructuredScriptVersionCreate,
    session: SessionDep,
) -> StructuredScriptVersionRead:
    row = await structured_scripts.create_structured_script_version(
        session,
        episode_id,
        project_id,
        payload,
    )
    await session.commit()
    return row


@router.get(
    "/episodes/{episode_id}/structured-script/versions",
    response_model=list[StructuredScriptVersionRead],
)
async def list_structured_script_versions(
    episode_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> list[StructuredScriptVersionRead]:
    rows = await structured_scripts.list_structured_script_versions(
        session,
        episode_id,
        project_id,
    )
    await session.commit()
    return rows


@router.get(
    "/structured-script-versions/{version_id}",
    response_model=StructuredScriptVersionRead,
)
async def get_structured_script_version(
    version_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> StructuredScriptVersionRead:
    return await structured_scripts.get_structured_script_version(
        session,
        version_id,
        project_id,
    )


@router.post(
    "/structured-script-versions/{version_id}/activate",
    response_model=StructuredScriptVersionRead,
)
async def activate_structured_script_version(
    version_id: UUID,
    project_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> StructuredScriptVersionRead:
    row = await structured_scripts.activate_structured_script_version(
        session,
        project_id,
        version_id,
        payload,
    )
    await session.commit()
    return row
