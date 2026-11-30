import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient

from app.application.asset_versions import (
    MediaSnapshotItem,
    _asset_content_digest,
)
from app.core.config import Settings
from app.infrastructure.database import Database
from app.infrastructure.database_models import Asset
from app.main import create_app

pytestmark = pytest.mark.integration


class NoopCache:
    async def check(self) -> float:
        return 1.0

    async def aclose(self) -> None:
        return None


@asynccontextmanager
async def asset_client(settings: Settings) -> AsyncIterator[AsyncClient]:
    database = Database(settings)
    app = create_app(settings=settings, database=database, cache=NoopCache())  # type: ignore[arg-type]
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://assets",
            timeout=30,
        ) as client:
            yield client


def settings_for(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_url=os.environ["TEST_DATABASE_URL"],
        database_pool_size=4,
        media_root=str(tmp_path / "media"),
    )


async def create_project(client: AsyncClient, name: str) -> str:
    response = await client.post(
        "/api/v1/projects",
        json={"name": name, "content_mode": "drama", "planned_episode_count": 2},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def create_asset(
    client: AsyncClient,
    project_id: str,
    asset_type: str,
    name: str,
    **extra: object,
) -> dict:
    response = await client.post(
        f"/api/v1/projects/{project_id}/assets",
        json={"asset_type": asset_type, "name": name, **extra},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def create_script_episode(
    client: AsyncClient,
    project_id: str,
) -> tuple[str, str]:
    script = await client.post(
        f"/api/v1/projects/{project_id}/scripts",
        json={"title": "资产连续性", "description": "", "content": "正文", "status": "draft"},
    )
    assert script.status_code == 201, script.text
    episode = await client.post(
        f"/api/v1/projects/{project_id}/episodes",
        json={
            "script_id": script.json()["id"],
            "title": "第一集",
            "summary": "",
            "content": "正文",
            "duration_seconds": 90,
            "status": "draft",
        },
    )
    assert episode.status_code == 201, episode.text
    return script.json()["id"], episode.json()["id"]


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_asset_versions_variants_continuity_and_legacy_compatibility(
    tmp_path: Path,
) -> None:
    async with asset_client(settings_for(tmp_path)) as client:
        project_id = await create_project(client, "版本化资产核心")
        other_project_id = await create_project(client, "跨项目资产")
        character = await create_asset(
            client,
            project_id,
            "character",
            "林砚",
            gender="女",
            role="主角",
            appearance="深色大衣",
            aliases="小林、阿砚",
        )
        assert character["current_version_id"]
        assert character["current_version_no"] == 1
        assert character["revision"] == 1
        assert character["legacy"] is False
        assert character["role"] == "主角"
        character_id = character["id"]
        first_version_id = character["current_version_id"]

        versions = await client.get(
            f"/api/v1/assets/{character_id}/versions",
            params={"project_id": project_id},
        )
        assert versions.status_code == 200, versions.text
        assert versions.json()["total"] == 1
        assert versions.json()["items"][0]["detail"]["appearance"] == "深色大衣"

        updated = await client.patch(
            f"/api/v1/assets/{character_id}",
            json={"name": "林砚（雨夜）", "appearance": "湿透的深色大衣", "role": "调查者"},
        )
        assert updated.status_code == 200, updated.text
        updated_body = updated.json()
        assert updated_body["name"] == "林砚（雨夜）"
        assert updated_body["current_version_no"] == 2
        assert updated_body["revision"] == 2
        assert updated_body["current_version_id"] != first_version_id

        old_version = await client.get(
            f"/api/v1/asset-versions/{first_version_id}",
            params={"project_id": project_id},
        )
        assert old_version.status_code == 200
        assert old_version.json()["display_name"] == "林砚"
        assert old_version.json()["detail"]["appearance"] == "深色大衣"
        assert old_version.json()["detail"]["role"] == "主角"

        activated = await client.post(
            f"/api/v1/asset-versions/{first_version_id}/activate",
            params={"project_id": project_id},
            json={
                "base_revision": 2,
                "expected_current_version_id": updated_body["current_version_id"],
            },
        )
        assert activated.status_code == 200, activated.text
        current_old = await client.get(f"/api/v1/assets/{character_id}")
        assert current_old.json()["name"] == "林砚"
        assert current_old.json()["revision"] == 3

        current_new_version = await client.post(
            f"/api/v1/asset-versions/{updated_body['current_version_id']}/activate",
            params={"project_id": project_id},
            json={
                "base_revision": 3,
                "expected_current_version_id": first_version_id,
            },
        )
        assert current_new_version.status_code == 200, current_new_version.text

        scene = await create_asset(client, project_id, "scene", "档案室", location="旧档案馆")
        prop = await create_asset(client, project_id, "prop", "旧卷宗", prop_type="关键线索")
        for asset, expected_field, expected_value in (
            (scene, "location", "旧档案馆"),
            (prop, "prop_type", "关键线索"),
        ):
            response = await client.get(
                f"/api/v1/assets/{asset['id']}/versions",
                params={"project_id": project_id},
            )
            assert response.status_code == 200
            assert response.json()["items"][0]["detail"][expected_field] == expected_value

        alias = await client.post(
            f"/api/v1/assets/{character_id}/aliases",
            params={"project_id": project_id},
            json={"alias": "  ALICE  ", "locale": "ZH-CN", "source": "user"},
        )
        assert alias.status_code == 201, alias.text
        assert alias.json()["normalized_alias"] == "alice"
        duplicate = await client.post(
            f"/api/v1/assets/{character_id}/aliases",
            params={"project_id": project_id},
            json={"alias": "alice", "locale": "zh-cn"},
        )
        assert duplicate.status_code == 409
        preview = await client.get(
            f"/api/v1/assets/{character_id}/aliases/import-preview",
            params={"project_id": project_id},
        )
        assert preview.status_code == 200
        assert preview.json()["candidates"] == ["小林", "阿砚"]

        media_response = await client.post(
            f"/api/v1/projects/{project_id}/media",
            files={"file": ("reference.png", b"\x89PNG\r\n\x1a\nbatch4a", "image/png")},
            data={"display_name": "林砚参考图"},
        )
        assert media_response.status_code == 201, media_response.text
        media_id = media_response.json()["id"]
        current_version = (await client.get(f"/api/v1/assets/{character_id}")).json()[
            "current_version_id"
        ]
        digest_before_media = (
            await client.get(
                f"/api/v1/asset-versions/{current_version}",
                params={"project_id": project_id},
            )
        ).json()["content_digest"]
        binding = await client.post(
            f"/api/v1/asset-versions/{current_version}/media",
            params={"project_id": project_id},
            json={"media_id": media_id, "role": "reference", "ordinal": 0},
        )
        assert binding.status_code == 201, binding.text
        assert binding.json()["role"] == "REFERENCE"
        tied_version_id = binding.json()["asset_version_id"]
        assert tied_version_id != current_version
        digest_with_media = (
            await client.get(
                f"/api/v1/asset-versions/{tied_version_id}",
                params={"project_id": project_id},
            )
        ).json()["content_digest"]
        assert digest_with_media != digest_before_media
        historical_media = await client.get(
            f"/api/v1/asset-versions/{current_version}/media",
            params={"project_id": project_id},
        )
        assert historical_media.json() == []
        original_digest_unchanged = (
            await client.get(
                f"/api/v1/asset-versions/{current_version}",
                params={"project_id": project_id},
            )
        ).json()["content_digest"]
        assert original_digest_unchanged == digest_before_media
        versions_before_duplicate = await client.get(
            f"/api/v1/assets/{character_id}/versions",
            params={"project_id": project_id},
        )
        duplicate_binding = await client.post(
            f"/api/v1/asset-versions/{tied_version_id}/media",
            params={"project_id": project_id},
            json={"media_id": media_id, "role": "REFERENCE", "ordinal": 1},
        )
        assert duplicate_binding.status_code == 409
        versions_after_duplicate = await client.get(
            f"/api/v1/assets/{character_id}/versions",
            params={"project_id": project_id},
        )
        assert versions_after_duplicate.json() == versions_before_duplicate.json()
        media_delete_in_use = await client.delete(f"/api/v1/media/{media_id}")
        assert media_delete_in_use.status_code == 409
        assert media_delete_in_use.json()["error"]["code"] == "MEDIA_IN_USE"
        current_media = await client.get(
            f"/api/v1/asset-versions/{tied_version_id}/media",
            params={"project_id": project_id},
        )
        binding_id = current_media.json()[0]["id"]
        digest_before_remove = (
            await client.get(
                f"/api/v1/asset-versions/{tied_version_id}",
                params={"project_id": project_id},
            )
        ).json()["content_digest"]
        removed = await client.delete(
            f"/api/v1/asset-versions/{tied_version_id}/media/{binding_id}",
            params={"project_id": project_id},
        )
        assert removed.status_code == 204
        current_after_remove = (await client.get(f"/api/v1/assets/{character_id}")).json()
        assert current_after_remove["reference_media"] == []
        assert current_after_remove["content_digest"] != digest_before_remove
        media_delete_after_detach = await client.delete(f"/api/v1/media/{media_id}")
        assert media_delete_after_detach.status_code == 409
        assert media_delete_after_detach.json()["error"]["code"] == "MEDIA_IN_USE"
        still_historical = await client.get(
            f"/api/v1/asset-versions/{tied_version_id}/media",
            params={"project_id": project_id},
        )
        assert len(still_historical.json()) == 1
        immutable_write = await client.post(
            f"/api/v1/asset-versions/{tied_version_id}/media",
            params={"project_id": project_id},
            json={"media_id": media_id, "role": "REFERENCE"},
        )
        assert immutable_write.status_code == 409
        assert immutable_write.json()["error"]["code"] == "ASSET_VERSION_IMMUTABLE"
        patch_media = await client.post(
            f"/api/v1/projects/{project_id}/media",
            files={"file": ("patch.png", b"\x89PNG\r\n\x1a\npatch", "image/png")},
            data={"display_name": "旧 PATCH 参考图"},
        )
        assert patch_media.status_code == 201
        patch_media_id = patch_media.json()["id"]
        version_before_patch = (await client.get(f"/api/v1/assets/{character_id}")).json()
        patched = await client.patch(
            f"/api/v1/assets/{character_id}",
            json={
                "summary": "旧接口携带媒体快照",
                "reference_media_id": patch_media_id,
            },
        )
        assert patched.status_code == 200, patched.text
        patched_version = (
            await client.get(
                f"/api/v1/asset-versions/{patched.json()['current_version_id']}",
                params={"project_id": project_id},
            )
        ).json()
        assert patched_version["content_digest"] != version_before_patch["content_digest"]
        assert patched_version["media_bindings"][0]["media_id"] == patch_media_id
        expected_patch_digest = _asset_content_digest(
            common={
                "display_name": patched_version["display_name"],
                "summary": patched_version["summary"],
                "description": patched_version["description"],
                "alias_summary": patched_version["alias_summary"],
                "status": patched_version["status"],
            },
            asset_type="character",
            detail=patched_version["detail"],
            media=[
                MediaSnapshotItem(
                    media_id=UUID(patch_media_id),
                    role="REFERENCE",
                    ordinal=0,
                    sha256=patch_media.json()["sha256"],
                )
            ],
        )
        assert patched_version["content_digest"] == expected_patch_digest
        unbound_media = await client.post(
            f"/api/v1/projects/{project_id}/media",
            files={"file": ("unbound.png", b"\x89PNG\r\n\x1a\nunbound", "image/png")},
            data={"display_name": "未绑定素材"},
        )
        assert unbound_media.status_code == 201
        unbound_media_id = unbound_media.json()["id"]
        media_delete_unbound = await client.delete(f"/api/v1/media/{unbound_media_id}")
        assert media_delete_unbound.status_code == 204
        legacy_attach = await client.post(
            f"/api/v1/assets/{character_id}/media",
            json={"media_id": media_id, "role": "voice"},
        )
        assert legacy_attach.status_code == 201, legacy_attach.text
        assert legacy_attach.json()["role"] == "VOICE"
        legacy_current = (await client.get(f"/api/v1/assets/{character_id}")).json()
        assert any(item["role"] == "VOICE" for item in legacy_current["reference_media"])
        legacy_detach = await client.delete(
            f"/api/v1/assets/{character_id}/media/{media_id}",
            params={"role": "voice"},
        )
        assert legacy_detach.status_code == 204
        legacy_after_detach = (await client.get(f"/api/v1/assets/{character_id}")).json()
        assert [
            item for item in legacy_after_detach["reference_media"] if item["role"] == "VOICE"
        ] == []

        variant_response = await client.post(
            f"/api/v1/assets/{character_id}/variants",
            params={"project_id": project_id},
            json={"variant_type": "costume", "name": "雨夜大衣"},
        )
        assert variant_response.status_code == 201, variant_response.text
        variant = variant_response.json()
        assert variant["variant_type"] == "COSTUME"
        current_asset_before_variant = (await client.get(f"/api/v1/assets/{character_id}")).json()
        variant_version = await client.post(
            f"/api/v1/asset-variants/{variant['id']}/versions",
            params={"project_id": project_id},
            json={
                "display_name": "雨夜大衣造型",
                "description": "冷色、湿润质感",
                "attributes": {"coat": "dark wool", "weather": "rain"},
                "attributes_schema_version": 1,
                "make_current": True,
                "base_revision": 1,
            },
        )
        assert variant_version.status_code == 201, variant_version.text
        variant_version_id = variant_version.json()["id"]
        assert (
            variant_version.json()["source_asset_version_id"]
            == current_asset_before_variant["current_version_id"]
        )
        assert (
            variant_version.json()["source_asset_version_digest"]
            == current_asset_before_variant["content_digest"]
        )
        valid_variant_source = variant_version.json()["content_digest"]
        variant_media = await client.post(
            f"/api/v1/asset-variant-versions/{variant_version_id}/media",
            params={"project_id": project_id},
            json={"media_id": media_id, "role": "MODEL_SHEET", "ordinal": 0},
        )
        assert variant_media.status_code == 201, variant_media.text
        assert variant_media.json()["asset_version_id"] is None
        assert variant_media.json()["asset_variant_version_id"] != variant_version_id
        variant_with_media_id = variant_media.json()["asset_variant_version_id"]
        variant_with_media = (
            await client.get(
                f"/api/v1/asset-variants/{variant['id']}", params={"project_id": project_id}
            )
        ).json()
        assert variant_with_media["current_version_id"] == variant_with_media_id
        variant_versions_after_media = await client.get(
            f"/api/v1/asset-variants/{variant['id']}/versions",
            params={"project_id": project_id},
        )
        current_variant = next(
            item
            for item in variant_versions_after_media.json()
            if item["id"] == variant_with_media_id
        )
        assert current_variant["content_digest"] != valid_variant_source
        assert (
            current_variant["source_asset_version_id"]
            == current_asset_before_variant["current_version_id"]
        )
        duplicate_variant_media = await client.post(
            f"/api/v1/asset-variant-versions/{variant_with_media_id}/media",
            params={"project_id": project_id},
            json={"media_id": media_id, "role": "MODEL_SHEET", "ordinal": 1},
        )
        assert duplicate_variant_media.status_code == 409
        variant_count_after_duplicate = await client.get(
            f"/api/v1/asset-variants/{variant['id']}/versions",
            params={"project_id": project_id},
        )
        assert variant_count_after_duplicate.json() == variant_versions_after_media.json()
        historical_variant_write = await client.post(
            f"/api/v1/asset-variant-versions/{variant_version_id}/media",
            params={"project_id": project_id},
            json={"media_id": media_id, "role": "REFERENCE"},
        )
        assert historical_variant_write.status_code == 409
        assert historical_variant_write.json()["error"]["code"] == "ASSET_VERSION_IMMUTABLE"
        variant_media_id = variant_media.json()["id"]
        digest_before_variant_remove = current_variant["content_digest"]
        removed_variant_media = await client.delete(
            f"/api/v1/asset-variant-versions/{variant_with_media_id}/media/{variant_media_id}",
            params={"project_id": project_id},
        )
        assert removed_variant_media.status_code == 204
        variant_after_remove = await client.get(
            f"/api/v1/asset-variants/{variant['id']}",
            params={"project_id": project_id},
        )
        variant_versions_after_remove = await client.get(
            f"/api/v1/asset-variants/{variant['id']}/versions",
            params={"project_id": project_id},
        )
        current_variant_after_remove = next(
            item
            for item in variant_versions_after_remove.json()
            if item["id"] == variant_after_remove.json()["current_version_id"]
        )
        assert current_variant_after_remove["content_digest"] != digest_before_variant_remove
        variant_version_id = current_variant_after_remove["id"]
        wrong_variant_source = await client.post(
            f"/api/v1/asset-variants/{variant['id']}/versions",
            params={"project_id": project_id},
            json={
                "display_name": "错误来源造型",
                "source_asset_version_id": scene["current_version_id"],
            },
        )
        assert wrong_variant_source.status_code == 422
        assert wrong_variant_source.json()["error"]["code"] == "ASSET_VARIANT_SOURCE_MISMATCH"
        variant_after = await client.get(
            f"/api/v1/asset-variants/{variant['id']}",
            params={"project_id": project_id},
        )
        assert variant_after.json()["current_version_id"] == variant_version_id
        assert variant_after.json()["revision"] == 4
        oversized = await client.post(
            f"/api/v1/asset-variants/{variant['id']}/versions",
            params={"project_id": project_id},
            json={"display_name": "过大属性", "attributes": {"blob": "x" * 20_000}},
        )
        assert oversized.status_code == 422

        _, episode_one_id = await create_script_episode(client, project_id)
        _, episode_two_id = await create_script_episode(client, project_id)
        state = await client.post(
            f"/api/v1/assets/{character_id}/states",
            params={"project_id": project_id},
            json={"name": "雨夜调查中"},
        )
        assert state.status_code == 201, state.text
        state_version = await client.post(
            f"/api/v1/character-states/{state.json()['id']}/versions",
            params={"project_id": project_id},
            json={
                "age_description": "25 岁左右",
                "injury_state": "左臂擦伤",
                "emotion_state": "克制但警觉",
                "knowledge_state": "知道卷宗缺页",
                "physical_state": "衣物潮湿",
                "valid_from_episode_id": episode_one_id,
                "valid_to_episode_id": episode_two_id,
                "reason": "雨夜进入旧档案馆",
                "make_current": True,
                "base_revision": 1,
            },
        )
        assert state_version.status_code == 201, state_version.text
        state_version_id = state_version.json()["id"]

        invalid_episode_range = await client.post(
            f"/api/v1/character-states/{state.json()['id']}/versions",
            params={"project_id": project_id},
            json={
                "valid_from_episode_id": episode_two_id,
                "valid_to_episode_id": episode_one_id,
            },
        )
        assert invalid_episode_range.status_code == 422

        outfit = await client.post(
            f"/api/v1/assets/{character_id}/outfits",
            params={"project_id": project_id},
            json={"name": "雨夜大衣"},
        )
        assert outfit.status_code == 201, outfit.text
        outfit_version = await client.post(
            f"/api/v1/character-outfits/{outfit.json()['id']}/versions",
            params={"project_id": project_id},
            json={
                "display_name": "雨夜大衣",
                "description": "深灰羊毛大衣",
                "asset_variant_version_id": variant_version_id,
                "make_current": True,
                "base_revision": 1,
            },
        )
        assert outfit_version.status_code == 201, outfit_version.text
        outfit_version_id = outfit_version.json()["id"]

        link = await client.post(
            f"/api/v1/character-state-versions/{state_version_id}/outfits",
            params={"project_id": project_id},
            json={"character_outfit_version_id": outfit_version_id, "role": "primary"},
        )
        assert link.status_code == 201, link.text
        assert link.json()["role"] == "PRIMARY"
        linked = await client.get(
            f"/api/v1/character-state-versions/{state_version_id}/outfits",
            params={"project_id": project_id},
        )
        assert linked.json()[0]["outfit_display_name"] == "雨夜大衣"

        other_character = await create_asset(client, project_id, "character", "陈默", role="对手")
        other_outfit = await client.post(
            f"/api/v1/assets/{other_character['id']}/outfits",
            params={"project_id": project_id},
            json={"name": "保安制服"},
        )
        other_outfit_version = await client.post(
            f"/api/v1/character-outfits/{other_outfit.json()['id']}/versions",
            params={"project_id": project_id},
            json={"display_name": "保安制服", "make_current": True, "base_revision": 1},
        )
        mismatch = await client.post(
            f"/api/v1/character-state-versions/{state_version_id}/outfits",
            params={"project_id": project_id},
            json={"character_outfit_version_id": other_outfit_version.json()["id"]},
        )
        assert mismatch.status_code == 422
        assert mismatch.json()["error"]["code"] == "CHARACTER_STATE_OUTFIT_MISMATCH"

        cross_variant = await client.post(
            f"/api/v1/character-outfits/{outfit.json()['id']}/versions",
            params={"project_id": project_id},
            json={
                "display_name": "错误造型",
                "asset_variant_version_id": (
                    await client.post(
                        f"/api/v1/assets/{other_character['id']}/variants",
                        params={"project_id": project_id},
                        json={"variant_type": "COSTUME", "name": "错误 Variant"},
                    )
                ).json()["id"],
            },
        )
        assert cross_variant.status_code in {404, 422}

        other_asset = await create_asset(client, other_project_id, "character", "跨项目角色")
        cross_project = await client.get(
            f"/api/v1/assets/{character_id}/versions",
            params={"project_id": other_project_id},
        )
        assert cross_project.status_code == 404
        cross_version = await client.get(
            f"/api/v1/asset-versions/{first_version_id}",
            params={"project_id": other_project_id},
        )
        assert cross_version.status_code == 404
        assert other_asset["project_id"] == other_project_id

        bible = await client.post(
            f"/api/v1/projects/{project_id}/character-bibles",
            json={"asset_id": character_id},
        )
        assert bible.status_code == 201, bible.text
        episode_asset = await client.post(
            f"/api/v1/episodes/{episode_one_id}/assets",
            json={"asset_id": character_id, "role": "主角", "note": "稳定资产兼容"},
        )
        assert episode_asset.status_code == 201, episode_asset.text
        episode_assets = await client.get(f"/api/v1/episodes/{episode_one_id}/assets")
        assert episode_assets.json()[0]["name"] == "林砚（雨夜）"

        revision_conflict = await client.post(
            f"/api/v1/asset-versions/{updated_body['current_version_id']}/activate",
            params={"project_id": project_id},
            json={"base_revision": 2, "expected_current_version_id": first_version_id},
        )
        assert revision_conflict.status_code == 409
        no_current_asset = await create_asset(client, project_id, "character", "无当前版本角色")
        no_current_variant = await client.post(
            f"/api/v1/assets/{no_current_asset['id']}/variants",
            params={"project_id": project_id},
            json={"variant_type": "COSTUME", "name": "无来源造型"},
        )
        assert no_current_variant.status_code == 201
        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
        async with database.session_factory() as session:
            asset_row = await session.get(Asset, UUID(no_current_asset["id"]))
            assert asset_row is not None
            asset_row.current_version_id = None
            await session.commit()
        missing_source = await client.post(
            f"/api/v1/asset-variants/{no_current_variant.json()['id']}/versions",
            params={"project_id": project_id},
            json={"display_name": "无来源造型版本"},
        )
        assert missing_source.status_code == 409
        assert missing_source.json()["error"]["code"] == "ASSET_VERSION_REQUIRED"

        current_before_delete = (await client.get(f"/api/v1/assets/{character_id}")).json()[
            "current_version_id"
        ]
        link_id = link.json()["id"]
        await client.delete(f"/api/v1/projects/{project_id}")
        direct_after_delete = [
            ("GET", f"/api/v1/assets/{character_id}/versions", {"project_id": project_id}),
            (
                "POST",
                f"/api/v1/assets/{character_id}/versions",
                {"project_id": project_id},
                {"display_name": "deleted"},
            ),
            (
                "GET",
                f"/api/v1/asset-versions/{first_version_id}",
                {"project_id": project_id},
            ),
            (
                "POST",
                f"/api/v1/asset-versions/{current_before_delete}/activate",
                {"project_id": project_id},
                {"base_revision": 1, "expected_current_version_id": None},
            ),
            (
                "GET",
                f"/api/v1/asset-versions/{tied_version_id}/media",
                {"project_id": project_id},
            ),
            (
                "POST",
                f"/api/v1/asset-versions/{current_before_delete}/media",
                {"project_id": project_id},
                {"media_id": media_id, "role": "REFERENCE"},
            ),
            (
                "DELETE",
                f"/api/v1/asset-versions/{tied_version_id}/media/{binding_id}",
                {"project_id": project_id},
            ),
            (
                "GET",
                f"/api/v1/assets/{character_id}/aliases",
                {"project_id": project_id},
            ),
            (
                "GET",
                f"/api/v1/assets/{character_id}/aliases/import-preview",
                {"project_id": project_id},
            ),
            (
                "POST",
                f"/api/v1/assets/{character_id}/aliases",
                {"project_id": project_id},
                {"alias": "deleted"},
            ),
            (
                "DELETE",
                f"/api/v1/assets/{character_id}/aliases/{alias.json()['id']}",
                {"project_id": project_id},
            ),
            (
                "GET",
                f"/api/v1/assets/{character_id}/variants",
                {"project_id": project_id},
            ),
            (
                "POST",
                f"/api/v1/assets/{character_id}/variants",
                {"project_id": project_id},
                {"variant_type": "COSTUME", "name": "deleted"},
            ),
            (
                "GET",
                f"/api/v1/asset-variants/{variant['id']}",
                {"project_id": project_id},
            ),
            (
                "GET",
                f"/api/v1/asset-variants/{variant['id']}/versions",
                {"project_id": project_id},
            ),
            (
                "POST",
                f"/api/v1/asset-variants/{variant['id']}/versions",
                {"project_id": project_id},
                {"display_name": "deleted"},
            ),
            (
                "POST",
                f"/api/v1/asset-variant-versions/{variant_version_id}/activate",
                {"project_id": project_id},
                {"base_revision": 1, "expected_current_version_id": None},
            ),
            (
                "GET",
                f"/api/v1/assets/{character_id}/states",
                {"project_id": project_id},
            ),
            (
                "POST",
                f"/api/v1/assets/{character_id}/states",
                {"project_id": project_id},
                {"name": "deleted"},
            ),
            (
                "GET",
                f"/api/v1/character-states/{state.json()['id']}/versions",
                {"project_id": project_id},
            ),
            (
                "POST",
                f"/api/v1/character-states/{state.json()['id']}/versions",
                {"project_id": project_id},
                {"reason": "deleted"},
            ),
            (
                "POST",
                f"/api/v1/character-state-versions/{state_version_id}/activate",
                {"project_id": project_id},
                {"base_revision": 1, "expected_current_version_id": None},
            ),
            (
                "GET",
                f"/api/v1/assets/{character_id}/outfits",
                {"project_id": project_id},
            ),
            (
                "POST",
                f"/api/v1/assets/{character_id}/outfits",
                {"project_id": project_id},
                {"name": "deleted"},
            ),
            (
                "GET",
                f"/api/v1/character-outfits/{outfit.json()['id']}/versions",
                {"project_id": project_id},
            ),
            (
                "POST",
                f"/api/v1/character-outfits/{outfit.json()['id']}/versions",
                {"project_id": project_id},
                {"display_name": "deleted"},
            ),
            (
                "POST",
                f"/api/v1/character-outfit-versions/{outfit_version_id}/activate",
                {"project_id": project_id},
                {"base_revision": 1, "expected_current_version_id": None},
            ),
            (
                "GET",
                f"/api/v1/character-state-versions/{state_version_id}/outfits",
                {"project_id": project_id},
            ),
            (
                "POST",
                f"/api/v1/character-state-versions/{state_version_id}/outfits",
                {"project_id": project_id},
                {"character_outfit_version_id": outfit_version_id},
            ),
            (
                "DELETE",
                f"/api/v1/character-state-versions/{state_version_id}/outfits/{link_id}",
                {"project_id": project_id},
            ),
        ]
        for item in direct_after_delete:
            method, path, params = item[:3]
            body = item[3] if len(item) > 3 else None
            response = await client.request(
                method,
                path,
                params=params,
                json=body,
            )
            assert response.status_code == 404, (path, response.text)
            assert response.json()["error"]["code"] == "PROJECT_NOT_FOUND"
        await client.delete(f"/api/v1/projects/{other_project_id}")


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_concurrent_asset_version_creation_and_activation(tmp_path: Path) -> None:
    async with asset_client(settings_for(tmp_path)) as client:
        project_id = await create_project(client, "资产版本并发")
        asset = await create_asset(client, project_id, "character", "并发角色")
        database: Database = client._transport.app.state.database  # type: ignore[attr-defined]
        from app.application import asset_versions
        from app.schemas.asset_content import AssetVersionCreate

        async def create_version(index: int) -> str:
            async with database.session_factory() as session:
                version = await asset_versions.create_asset_version(
                    session,
                    UUID(asset["id"]),
                    UUID(project_id),
                    AssetVersionCreate(
                        display_name=f"并发版本 {index}",
                        make_current=False,
                    ),
                )
                await session.commit()
                return str(version.version_no)

        numbers = await asyncio.gather(create_version(1), create_version(2))
        assert sorted(numbers) == ["2", "3"]

        versions = await client.get(
            f"/api/v1/assets/{asset['id']}/versions",
            params={"project_id": project_id},
        )
        historical = [
            item for item in versions.json()["items"] if item["id"] != asset["current_version_id"]
        ]
        version_id = historical[0]["id"]

        async def activate() -> int:
            return (
                await client.post(
                    f"/api/v1/asset-versions/{version_id}/activate",
                    params={"project_id": project_id},
                    json={
                        "base_revision": 1,
                        "expected_current_version_id": asset["current_version_id"],
                    },
                )
            ).status_code

        outcomes = await asyncio.gather(activate(), activate())
        assert sorted(outcomes) == [200, 409]
        await client.delete(f"/api/v1/projects/{project_id}")
