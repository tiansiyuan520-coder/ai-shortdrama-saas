from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.api.v1.dependencies import SessionDep
from app.application import style_catalog
from app.schemas.style_catalog import StyleCatalogItemRead, StyleCatalogListRead

router = APIRouter(prefix="/style-catalog", tags=["style-catalog"])


@router.get("", response_model=StyleCatalogListRead)
async def list_style_catalog(
    session: SessionDep,
    production_type: Annotated[str | None, Query(max_length=30)] = None,
    genre: Annotated[str | None, Query(max_length=40)] = None,
    tag: Annotated[str | None, Query(max_length=80)] = None,
    q: Annotated[str | None, Query(max_length=120)] = None,
) -> StyleCatalogListRead:
    return await style_catalog.list_style_catalog(
        session,
        production_type=production_type,
        genre_key=genre,
        tag_key=tag,
        query=q,
    )


@router.get("/{style_id}", response_model=StyleCatalogItemRead)
async def get_style_item(style_id: UUID, session: SessionDep) -> StyleCatalogItemRead:
    return await style_catalog.get_style_item(session, style_id)
