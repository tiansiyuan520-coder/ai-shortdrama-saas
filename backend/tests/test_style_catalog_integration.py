import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Settings
from app.infrastructure.database import Database
from app.infrastructure.style_catalog_models import StyleCatalogStyle
from app.main import create_app

pytestmark = pytest.mark.integration


class NoopCache:
    async def check(self) -> float:
        return 1.0

    async def aclose(self) -> None:
        return None


@asynccontextmanager
async def style_client(settings: Settings) -> AsyncIterator[AsyncClient]:
    database = Database(settings)
    app = create_app(settings=settings, database=database, cache=NoopCache())  # type: ignore[arg-type]
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://style-catalog") as client:
            yield client


@pytest.fixture
def style_settings(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_url=os.environ["TEST_DATABASE_URL"],
        database_pool_size=5,
        media_root=str(tmp_path / "media"),
    )


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_catalog_serves_visual_samples_by_production_type(style_settings: Settings) -> None:
    async with style_client(style_settings) as client:
        for production_type in ("LIVE_ACTION", "ANIME_2D", "ANIME_3D", "MOTION_COMIC"):
            response = await client.get(
                "/api/v1/style-catalog",
                params={"production_type": production_type},
            )
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["total"] == 4
            assert body["production_type"] == production_type
            assert len(body["genres"]) >= 3
            assert len(body["tags"]) >= 6
            for item in body["items"]:
                assert item["production_type"] == production_type
                assert item["version_no"] == 1
                assert item["cover"]["media_role"] == "COVER"
                assert item["cover"]["content_url"].startswith("/style-assets/")
                assert len(item["references"]) == 3
                assert {row["media_role"] for row in item["references"]} == {
                    "CHARACTER",
                    "SCENE",
                    "ATMOSPHERE",
                }
                assert item["genres"]
                assert len(item["tags"]) >= 6
                assert item["sample_status"] == "DEVELOPMENT_SAMPLE"
                assert item["commercial_clearance_status"] == "PENDING_REVIEW"
                assert item["cover"]["rights_status"] == (
                    "USER_PROVIDED_PROTOTYPE_COMMERCIAL_CLEARANCE_PENDING"
                )
                assert item["cover"]["source_reference"].startswith(
                    r"D:\AI片场\prototype\assets\looks\original"
                )
                assert item["cover"]["sha256"] != item["cover"]["source_sha256"]

        animation_3d = await client.get(
            "/api/v1/style-catalog",
            params={"production_type": "ANIME_3D"},
        )
        assert animation_3d.status_code == 200
        assert all(
            "3D" in item["sample_verification_note"] for item in animation_3d.json()["items"]
        )
        assert all(
            "3D_PBR" in {tag["tag_key"] for tag in item["tags"]} or "3D" in item["render_features"]
            for item in animation_3d.json()["items"]
        )


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_catalog_filters_genre_and_tag_and_keeps_theme_separate(
    style_settings: Settings,
) -> None:
    async with style_client(style_settings) as client:
        mystery = await client.get(
            "/api/v1/style-catalog",
            params={"production_type": "LIVE_ACTION", "genre": "MYSTERY"},
        )
        assert mystery.status_code == 200, mystery.text
        assert {item["name"] for item in mystery.json()["items"]} == {"暗夜电影感"}

        tagged = await client.get(
            "/api/v1/style-catalog",
            params={"production_type": "LIVE_ACTION", "tag": "WINDOW_SHADOW"},
        )
        assert tagged.status_code == 200, tagged.text
        assert {item["name"] for item in tagged.json()["items"]} == {"暗夜电影感"}
        assert all(
            "WINDOW_SHADOW" in {tag["tag_key"] for tag in item["tags"]}
            for item in tagged.json()["items"]
        )
        assert all(
            item["name"] not in {genre["label"] for genre in item["genres"]}
            for item in mystery.json()["items"]
        )


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_project_creation_selection_update_and_refresh_persistence(
    style_settings: Settings,
) -> None:
    async with style_client(style_settings) as client:
        catalog = await client.get(
            "/api/v1/style-catalog",
            params={"production_type": "LIVE_ACTION"},
        )
        assert catalog.status_code == 200
        noir = next(item for item in catalog.json()["items"] if item["style_key"] == "live-noir")

        create = await client.post(
            "/api/v1/projects",
            json={
                "name": "风格选择持久化",
                "project_type": "drama",
                "production_type": "LIVE_ACTION",
                "style_id": noir["style_id"],
                "genre_key": "MYSTERY",
            },
        )
        assert create.status_code == 201, create.text
        project_id = create.json()["id"]
        assert create.json()["genre"] == "悬疑"
        assert create.json()["style"] == "暗夜电影感"

        selection = await client.get(f"/api/v1/projects/{project_id}/style-selection")
        assert selection.status_code == 200, selection.text
        selection_body = selection.json()
        assert selection_body["style"]["style_id"] == noir["style_id"]
        assert selection_body["genre"] == {"genre_key": "MYSTERY", "label": "悬疑"}
        assert selection_body["production_type"] == "LIVE_ACTION"

        replacement = await client.put(
            f"/api/v1/projects/{project_id}/style-selection",
            json={"style_id": noir["style_id"], "genre_key": "URBAN"},
        )
        assert replacement.status_code == 200, replacement.text
        assert replacement.json()["genre"]["label"] == "都市"

        genre_mismatch = await client.put(
            f"/api/v1/projects/{project_id}/style-selection",
            json={"style_id": noir["style_id"], "genre_key": "ROMANCE"},
        )
        assert genre_mismatch.status_code == 409
        assert genre_mismatch.json()["error"]["code"] == "STYLE_GENRE_MISMATCH"

        style_3d = await client.get(
            "/api/v1/style-catalog",
            params={"production_type": "ANIME_3D"},
        )
        assert style_3d.status_code == 200
        mismatch = await client.put(
            f"/api/v1/projects/{project_id}/style-selection",
            json={"style_id": style_3d.json()["items"][0]["style_id"], "genre_key": "URBAN"},
        )
        assert mismatch.status_code == 409
        assert mismatch.json()["error"]["code"] == "STYLE_PRODUCTION_TYPE_MISMATCH"

        second = await client.post(
            "/api/v1/projects",
            json={
                "name": "另一个风格项目",
                "project_type": "drama",
                "production_type": "ANIME_2D",
            },
        )
        assert second.status_code == 201
        second_selection = await client.get(
            f"/api/v1/projects/{second.json()['id']}/style-selection"
        )
        assert second_selection.status_code == 200
        assert second_selection.json() is None

    async with style_client(style_settings) as client:
        persisted = await client.get(f"/api/v1/projects/{project_id}/style-selection")
        assert persisted.status_code == 200
        assert persisted.json()["style"]["style_id"] == noir["style_id"]
        assert persisted.json()["genre"]["genre_key"] == "URBAN"


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_selection_rejects_archived_style_and_serializes_first_write(
    style_settings: Settings,
) -> None:
    async with style_client(style_settings) as client:
        catalog = await client.get(
            "/api/v1/style-catalog",
            params={"production_type": "MOTION_COMIC"},
        )
        comic_style = catalog.json()["items"][0]
        selected_style = catalog.json()["items"][1]
        project = await client.post(
            "/api/v1/projects",
            json={
                "name": "风格并发与禁用",
                "project_type": "drama",
                "production_type": "MOTION_COMIC",
            },
        )
        assert project.status_code == 201, project.text
        project_id = project.json()["id"]

        compatible_genre = selected_style["genres"][0]["genre_key"]
        first, second = await asyncio.gather(
            client.put(
                f"/api/v1/projects/{project_id}/style-selection",
                json={
                    "style_id": selected_style["style_id"],
                    "genre_key": compatible_genre,
                },
            ),
            client.put(
                f"/api/v1/projects/{project_id}/style-selection",
                json={
                    "style_id": selected_style["style_id"],
                    "genre_key": compatible_genre,
                },
            ),
        )
        assert first.status_code == 200, first.text
        assert second.status_code == 200, second.text
        current = await client.get(f"/api/v1/projects/{project_id}/style-selection")
        assert current.status_code == 200
        assert current.json()["style"]["style_id"] == selected_style["style_id"]

        engine = create_async_engine(style_settings.normalized_database_url)
        try:
            async with engine.begin() as connection:
                await connection.execute(
                    update(StyleCatalogStyle)
                    .where(StyleCatalogStyle.id == comic_style["style_id"])
                    .values(status="ARCHIVED")
                )
            rejected = await client.put(
                f"/api/v1/projects/{project_id}/style-selection",
                json={
                    "style_id": comic_style["style_id"],
                    "genre_key": comic_style["genres"][0]["genre_key"],
                },
            )
            assert rejected.status_code == 409
            assert rejected.json()["error"]["code"] == "STYLE_NOT_AVAILABLE"
        finally:
            async with engine.begin() as connection:
                await connection.execute(
                    update(StyleCatalogStyle)
                    .where(StyleCatalogStyle.id == comic_style["style_id"])
                    .values(status="ACTIVE")
                )
            await engine.dispose()
