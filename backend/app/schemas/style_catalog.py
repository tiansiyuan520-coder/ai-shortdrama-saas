from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class StyleCatalogModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class StyleGenreRead(StyleCatalogModel):
    genre_key: str
    label: str


class StyleTagRead(StyleCatalogModel):
    dimension: str
    tag_key: str
    label: str


class StyleMediaRead(StyleCatalogModel):
    id: UUID
    media_role: str
    ordinal: int
    content_url: str
    preview_url: str
    alt_text: str
    width: int
    height: int
    size_bytes: int
    sha256: str
    source_reference: str
    source_sha256: str
    rights_status: str
    usage_note: str


class StyleCatalogItemRead(StyleCatalogModel):
    style_id: UUID
    style_key: str
    production_type: str
    version_id: UUID
    version_no: int
    name: str
    one_line_description: str
    color_palette: str
    lighting: str
    materials: str
    character_proportion: str
    camera_language: str
    render_features: str
    recommendation_reason: str
    ai_recommended: bool
    beginner_friendly: bool
    popular: bool
    sample_status: str
    sample_verification_note: str
    commercial_clearance_status: str
    cover: StyleMediaRead
    references: list[StyleMediaRead]
    genres: list[StyleGenreRead]
    tags: list[StyleTagRead]


class StyleCatalogListRead(StyleCatalogModel):
    items: list[StyleCatalogItemRead]
    total: int
    production_type: str | None
    genres: list[StyleGenreRead]
    tags: list[StyleTagRead]


class ProjectStyleSelectionWrite(StyleCatalogModel):
    style_id: UUID
    genre_key: str = Field(min_length=1, max_length=40)


class ProjectStyleSelectionRead(StyleCatalogModel):
    project_id: UUID
    production_type: str
    genre: StyleGenreRead
    style: StyleCatalogItemRead
    selected_by: str
    updated_at: datetime
