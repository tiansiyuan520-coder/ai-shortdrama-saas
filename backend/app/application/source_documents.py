from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.story_content_common import (
    activate_version,
    get_project_for_content,
    get_source_version_or_404,
    normalize_source_kind,
    normalize_source_payload,
    require_current_mutation,
)
from app.core.errors import ApiError
from app.domain.story_content import (
    SOURCE_NORMALIZER_VERSION,
    SOURCE_PARSER_VERSION,
    build_paragraph_anchors,
    source_content_digest,
)
from app.infrastructure.database_models import SourceAnchor, SourceDocument, SourceVersion
from app.schemas.story_content import (
    SourceDocumentCreate,
    SourceVersionCreate,
)


async def get_source_document_or_404(
    session: AsyncSession,
    source_document_id: UUID,
    project_id: UUID,
    *,
    lock: bool = False,
) -> SourceDocument:
    await get_project_for_content(session, project_id)
    statement = select(SourceDocument).where(
        SourceDocument.id == source_document_id,
        SourceDocument.project_id == project_id,
    )
    if lock:
        statement = statement.with_for_update()
    row = await session.scalar(statement)
    if row is None:
        raise ApiError(404, "SOURCE_DOCUMENT_NOT_FOUND", "源文不存在或无权访问")
    return row


async def list_source_documents(
    session: AsyncSession,
    project_id: UUID,
) -> tuple[list[SourceDocument], int]:
    await get_project_for_content(session, project_id)
    rows = list(
        (
            await session.scalars(
                select(SourceDocument)
                .where(SourceDocument.project_id == project_id)
                .order_by(SourceDocument.updated_at.desc())
            )
        ).all()
    )
    return rows, len(rows)


async def _add_version_and_anchors(
    session: AsyncSession,
    document: SourceDocument,
    *,
    title: str,
    normalized_text: str,
    actor_ref: str,
) -> SourceVersion:
    next_no = (
        int(
            await session.scalar(
                select(func.coalesce(func.max(SourceVersion.version_no), 0)).where(
                    SourceVersion.source_document_id == document.id
                )
            )
            or 0
        )
        + 1
    )
    anchors = build_paragraph_anchors(normalized_text)
    version = SourceVersion(
        organization_id=document.organization_id,
        project_id=document.project_id,
        source_document_id=document.id,
        version_no=next_no,
        title=title,
        source_kind=document.source_kind,
        format=document.source_kind,
        encoding="UTF-8",
        normalizer_version=SOURCE_NORMALIZER_VERSION,
        parser_version=SOURCE_PARSER_VERSION,
        text_content=normalized_text,
        content_digest=source_content_digest(normalized_text),
        parse_outcome="PARSED" if anchors else "EMPTY",
        warning_summary="" if anchors else "源文未形成非空段落锚点",
        error_summary="",
        created_by=actor_ref[:120],
    )
    session.add(version)
    await session.flush()
    session.add_all(
        [
            SourceAnchor(
                organization_id=document.organization_id,
                project_id=document.project_id,
                source_version_id=version.id,
                paragraph_index=anchor.paragraph_index,
                paragraph_path=anchor.paragraph_path,
                start_codepoint=anchor.start_codepoint,
                end_codepoint=anchor.end_codepoint,
                snippet=anchor.snippet,
                anchor_digest=anchor.anchor_digest,
                prefix_hash=anchor.prefix_hash,
                suffix_hash=anchor.suffix_hash,
                validation_status="VALID",
            )
            for anchor in anchors
        ]
    )
    await session.flush()
    return version


async def create_source_document(
    session: AsyncSession,
    project_id: UUID,
    payload: SourceDocumentCreate,
    *,
    actor_ref: str = "development-user",
) -> SourceDocument:
    project = await get_project_for_content(session, project_id)
    source_kind = normalize_source_kind(payload.source_kind)
    normalized_text = normalize_source_payload(payload.text_content)
    document = SourceDocument(
        organization_id=project.organization_id,
        project_id=project.id,
        title=payload.title,
        source_kind=source_kind,
        display_language=payload.display_language,
        status="ACTIVE",
        revision=1,
    )
    session.add(document)
    await session.flush()
    version = await _add_version_and_anchors(
        session,
        document,
        title=payload.title,
        normalized_text=normalized_text,
        actor_ref=actor_ref,
    )
    document.current_version_id = version.id
    await session.flush()
    return document


async def create_source_version(
    session: AsyncSession,
    source_document_id: UUID,
    project_id: UUID,
    payload: SourceVersionCreate,
    *,
    actor_ref: str = "development-user",
) -> SourceVersion:
    document = await get_source_document_or_404(
        session,
        source_document_id,
        project_id,
        lock=True,
    )
    normalized_text = normalize_source_payload(payload.text_content)
    version = await _add_version_and_anchors(
        session,
        document,
        title=payload.title or document.title,
        normalized_text=normalized_text,
        actor_ref=actor_ref,
    )
    if payload.make_current:
        require_current_mutation(
            document,
            base_revision=payload.base_revision or 0,
            expected_current_version_id=payload.expected_current_version_id,
        )
        activate_version(document, version, version.id)
    await session.flush()
    return version


async def list_source_versions(
    session: AsyncSession,
    source_document_id: UUID,
    project_id: UUID,
) -> list[SourceVersion]:
    await get_source_document_or_404(session, source_document_id, project_id)
    return list(
        (
            await session.scalars(
                select(SourceVersion)
                .where(
                    SourceVersion.source_document_id == source_document_id,
                    SourceVersion.project_id == project_id,
                )
                .order_by(SourceVersion.version_no.desc())
            )
        ).all()
    )


async def list_source_anchors(
    session: AsyncSession,
    source_version_id: UUID,
    project_id: UUID,
) -> list[SourceAnchor]:
    await get_source_version_or_404(session, source_version_id, project_id)
    return list(
        (
            await session.scalars(
                select(SourceAnchor)
                .where(SourceAnchor.source_version_id == source_version_id)
                .order_by(SourceAnchor.paragraph_index.asc())
            )
        ).all()
    )
