import os
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from copy import deepcopy
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.config import Settings
from app.infrastructure.database import Database
from app.infrastructure.database_models import WorkflowVersion
from app.main import create_app

pytestmark = pytest.mark.integration


class NoopCache:
    async def check(self) -> float:
        return 1.0

    async def aclose(self) -> None:
        return None


@asynccontextmanager
async def workflow_client(settings: Settings) -> AsyncIterator[AsyncClient]:
    database = Database(settings)
    app = create_app(settings=settings, database=database, cache=NoopCache())  # type: ignore[arg-type]
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://workflow",
            timeout=30,
        ) as client:
            yield client


def settings_for(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_url=os.environ["TEST_DATABASE_URL"],
        database_pool_size=1,
        media_root=str(tmp_path / "media"),
    )


async def replace_version_business_ref(
    settings: Settings,
    workflow_id: str,
    version_no: int,
    node_type_id: str,
    business_ref_id: str,
) -> None:
    database = Database(settings)
    try:
        async with database.session_factory() as session:
            version = await session.scalar(
                select(WorkflowVersion).where(
                    WorkflowVersion.workflow_id == UUID(workflow_id),
                    WorkflowVersion.version_no == version_no,
                )
            )
            assert version is not None
            snapshot = deepcopy(version.snapshot)
            matching = [item for item in snapshot["nodes"] if item["node_type_id"] == node_type_id]
            assert len(matching) == 1
            matching[0]["business_ref"]["id"] = business_ref_id
            version.snapshot = snapshot
            await session.commit()
    finally:
        await database.dispose()


async def create_project(client: AsyncClient, name: str) -> dict[str, Any]:
    response = await client.post(
        "/api/v1/projects",
        json={
            "name": name,
            "description": "第三阶段真实业务引用验收",
            "project_type": "drama",
            "genre": "悬疑",
            "style": "电影感",
            "target_audience": "年轻观众",
            "planned_episode_count": 12,
            "episode_duration_seconds": 90,
            "status": "planning",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def create_studio_entities(client: AsyncClient, project_id: str) -> dict[str, str]:
    script_response = await client.post(
        f"/api/v1/projects/{project_id}/scripts",
        json={
            "title": "第三阶段主剧本",
            "description": "真实剧本",
            "content": "节点只引用剧本 ID，不复制全文。",
            "status": "writing",
        },
    )
    assert script_response.status_code == 201, script_response.text
    script = script_response.json()

    episode_response = await client.post(
        f"/api/v1/projects/{project_id}/episodes",
        json={
            "script_id": script["id"],
            "title": "雨夜相遇",
            "summary": "真实分集",
            "content": "真实分集正文",
            "duration_seconds": 90,
            "status": "ready",
        },
    )
    assert episode_response.status_code == 201, episode_response.text

    asset_payloads = {
        "character": {
            "asset_type": "character",
            "name": "林夏",
            "summary": "记者",
            "gender": "女",
            "role": "主角",
            "status": "active",
        },
        "scene": {
            "asset_type": "scene",
            "name": "旧报社",
            "scene_type": "室内",
            "location": "三楼",
            "status": "active",
        },
        "prop": {
            "asset_type": "prop",
            "name": "旧录音笔",
            "prop_type": "线索",
            "status": "active",
        },
    }
    assets: dict[str, str] = {}
    for kind, payload in asset_payloads.items():
        response = await client.post(
            f"/api/v1/projects/{project_id}/assets",
            json=payload,
        )
        assert response.status_code == 201, response.text
        assets[kind] = response.json()["id"]

    png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDAT\x08\xd7c\xf8\xcf"
        b"\xc0\xf0\x0f\x00\x05\x00\x01\xff\x89\x99=\x1d\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    media_response = await client.post(
        f"/api/v1/projects/{project_id}/media",
        data={"display_name": "林夏参考图", "description": "真实媒体引用"},
        files={"file": ("reference.png", png, "image/png")},
    )
    assert media_response.status_code == 201, media_response.text

    return {
        "script": script["id"],
        "episode": episode_response.json()["id"],
        "character": assets["character"],
        "scene": assets["scene"],
        "prop": assets["prop"],
        "media": media_response.json()["id"],
    }


def node(
    node_type_id: str, name: str, x: int, *, ref: tuple[str, str] | None = None
) -> dict[str, Any]:
    return {
        "id": str(uuid4()),
        "node_type_id": node_type_id,
        "node_type_version": 1,
        "name": name,
        "position": {"x": x, "y": 100},
        "width": 260,
        "height": 140,
        "z_index": 0,
        "parent_node_id": None,
        "business_ref": {"kind": ref[0], "id": ref[1]} if ref else None,
    }


def config(
    node_id: str, *, text: str = "", parameters: dict[str, Any] | None = None
) -> dict[str, Any]:
    return {
        "node_id": node_id,
        "parameters": parameters or {},
        "input_config": {},
        "output_config": {},
        "text_content": text,
        "schema_version": 1,
    }


def edge(
    source: str,
    source_port: str,
    target: str,
    target_port: str,
) -> dict[str, Any]:
    return {
        "id": str(uuid4()),
        "source_node_id": source,
        "source_port_id": source_port,
        "target_node_id": target,
        "target_port_id": target_port,
        "edge_type": "dependency",
    }


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_workflow_business_refs_copy_versions_and_delete_guard(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with workflow_client(settings) as client:
        project = await create_project(client, "第三阶段业务关联验收")
        project_id = project["id"]
        entities = await create_studio_entities(client, project_id)

        workflow_response = await client.post(
            f"/api/v1/projects/{project_id}/workflows",
            json={"name": "第三阶段主工作流", "description": "引用第二阶段真实业务数据"},
        )
        assert workflow_response.status_code == 201, workflow_response.text
        workflow = workflow_response.json()
        workflow_id = workflow["id"]

        references = [
            ("business.project", "项目", ("project", project_id)),
            ("business.script", "剧本", ("script", entities["script"])),
            ("business.episode", "分集", ("episode", entities["episode"])),
            ("business.character", "角色", ("character", entities["character"])),
            ("business.scene", "场景", ("scene", entities["scene"])),
            ("business.prop", "道具", ("prop", entities["prop"])),
            ("business.media", "素材", ("media", entities["media"])),
        ]
        nodes = [
            node(node_type, name, index * 300, ref=ref)
            for index, (node_type, name, ref) in enumerate(references)
        ]
        text_one = node("data.text", "文本一", 2_300)
        text_two = node("data.text", "文本二", 2_600)
        nodes.extend([text_one, text_two])
        configs = [config(item["id"]) for item in nodes[:7]]
        configs.extend(
            [
                config(text_one["id"], text="只允许有限节点文本"),
                config(text_two["id"], text="第二段文本"),
            ]
        )
        edges = [edge(text_one["id"], "text", text_two["id"], "text")]
        payload = {
            "base_revision": workflow["revision"],
            "client_sequence": 1,
            "idempotency_key": "initial-save",
            "viewport": {"x": -100, "y": 50, "zoom": 0.8},
            "nodes": nodes,
            "node_configs": configs,
            "edges": edges,
        }
        saved = await client.put(f"/api/v1/workflows/{workflow_id}/canvas", json=payload)
        assert saved.status_code == 200, saved.text
        assert saved.json()["revision"] == 2

        duplicate = await client.put(f"/api/v1/workflows/{workflow_id}/canvas", json=payload)
        assert duplicate.status_code == 200
        assert duplicate.json()["revision"] == 2

        reused_key = await client.put(
            f"/api/v1/workflows/{workflow_id}/canvas",
            json={**payload, "viewport": {"x": -90, "y": 50, "zoom": 0.8}},
        )
        assert reused_key.status_code == 409
        assert reused_key.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"
        after_reused_key = await client.get(f"/api/v1/workflows/{workflow_id}/canvas")
        assert after_reused_key.json()["workflow"]["revision"] == 2

        stale_sequence = await client.put(
            f"/api/v1/workflows/{workflow_id}/canvas",
            json={**payload, "idempotency_key": "late-old-request"},
        )
        assert stale_sequence.status_code == 409
        assert stale_sequence.json()["error"]["code"] == "STALE_CLIENT_SEQUENCE"

        stale_revision = await client.put(
            f"/api/v1/workflows/{workflow_id}/canvas",
            json={
                **payload,
                "idempotency_key": "old-base-request",
                "client_sequence": 2,
            },
        )
        assert stale_revision.status_code == 409
        assert stale_revision.json()["error"]["code"] == "WORKFLOW_REVISION_CONFLICT"

        def invalid_payload(
            *,
            key: str,
            next_nodes: list[dict[str, Any]] | None = None,
            next_configs: list[dict[str, Any]] | None = None,
            next_edges: list[dict[str, Any]] | None = None,
        ) -> dict[str, Any]:
            return {
                **payload,
                "base_revision": 2,
                "client_sequence": 2,
                "idempotency_key": key,
                "nodes": next_nodes if next_nodes is not None else nodes,
                "node_configs": next_configs if next_configs is not None else configs,
                "edges": next_edges if next_edges is not None else edges,
            }

        async def assert_invalid(sent_payload: dict[str, Any], code: str) -> None:
            response = await client.put(
                f"/api/v1/workflows/{workflow_id}/canvas", json=sent_payload
            )
            assert response.status_code == 422, response.text
            assert response.json()["error"]["code"] == "WORKFLOW_INVALID"
            issue_codes = {issue["code"] for issue in response.json()["error"]["details"]["issues"]}
            assert code in issue_codes

        await assert_invalid(
            invalid_payload(
                key="self-edge",
                next_edges=[*edges, edge(text_two["id"], "text", text_two["id"], "text")],
            ),
            "SELF_CONNECTION",
        )
        await assert_invalid(
            invalid_payload(
                key="duplicate-edge",
                next_edges=[*edges, edge(text_one["id"], "text", text_two["id"], "text")],
            ),
            "EDGE_DUPLICATE",
        )
        await assert_invalid(
            invalid_payload(
                key="cycle",
                next_edges=[
                    *edges,
                    edge(text_two["id"], "text", text_one["id"], "text"),
                ],
            ),
            "CYCLE_NOT_ALLOWED",
        )
        await assert_invalid(
            invalid_payload(
                key="missing-port",
                next_edges=[edge(text_one["id"], "text", text_two["id"], "missing-port")],
            ),
            "EDGE_TARGET_PORT_MISSING",
        )
        await assert_invalid(
            invalid_payload(
                key="missing-node",
                next_edges=[edge(str(uuid4()), "text", text_two["id"], "text")],
            ),
            "EDGE_NODE_MISSING",
        )
        output_node = node("data.output", "输出", 3_000)
        incompatible_nodes = [*nodes, output_node]
        incompatible_configs = [*configs, config(output_node["id"])]
        await assert_invalid(
            invalid_payload(
                key="incompatible-type",
                next_nodes=incompatible_nodes,
                next_configs=incompatible_configs,
                next_edges=[
                    edge(
                        text_one["id"],
                        "text",
                        output_node["id"],
                        "value",
                    )
                ],
            ),
            "EDGE_TYPE_INCOMPATIBLE",
        )
        oversized_configs = [dict(item) for item in configs]
        oversized_configs[0]["input_config"] = {"blob": "x" * 70_000}
        await assert_invalid(
            invalid_payload(
                key="oversized-config",
                next_configs=oversized_configs,
            ),
            "NODE_CONFIG_TOO_LARGE",
        )

        normal = await client.put(
            f"/api/v1/workflows/{workflow_id}/canvas",
            json={
                **payload,
                "base_revision": 2,
                "client_sequence": 2,
                "idempotency_key": "normal-new-request",
            },
        )
        assert normal.status_code == 200, normal.text
        assert normal.json()["revision"] == 3

        canvas = await client.get(f"/api/v1/workflows/{workflow_id}/canvas")
        assert canvas.status_code == 200
        canvas_data = canvas.json()
        assert canvas_data["node_total"] == 9
        assert canvas_data["edge_total"] == 1
        assert len(canvas_data["node_configs"]) == 9
        assert all(item["execution_status"] == "not_executable" for item in canvas_data["nodes"])
        business_nodes = {
            item["node_type_id"]: item for item in canvas_data["nodes"] if item["business_ref"]
        }
        assert business_nodes["business.script"]["business_ref"]["id"] == entities["script"]
        assert business_nodes["business.script"]["business_ref"]["resolved"] is True

        renamed = await client.patch(
            f"/api/v1/assets/{entities['character']}", json={"name": "林夏（已更新）"}
        )
        assert renamed.status_code == 200
        refreshed = await client.get(f"/api/v1/workflows/{workflow_id}/canvas")
        refreshed_character = next(
            item
            for item in refreshed.json()["nodes"]
            if item["node_type_id"] == "business.character"
        )
        assert refreshed_character["business_ref"]["label"] == "林夏（已更新）"

        second_project = await create_project(client, "其他项目")
        second_script = await client.post(
            f"/api/v1/projects/{second_project['id']}/scripts",
            json={
                "title": "其他项目剧本",
                "description": "",
                "content": "",
                "status": "draft",
            },
        )
        assert second_script.status_code == 201
        cross_ref_id = second_script.json()["id"]
        cross_nodes = list(nodes)
        cross_nodes[1] = node("business.script", "跨项目剧本", 300, ref=("script", cross_ref_id))
        cross_configs = [dict(item) for item in configs]
        cross_configs[1] = config(cross_nodes[1]["id"])
        cross = await client.put(
            f"/api/v1/workflows/{workflow_id}/canvas",
            json={
                **payload,
                "base_revision": 3,
                "client_sequence": 3,
                "idempotency_key": "cross-project",
                "nodes": cross_nodes,
                "node_configs": cross_configs,
            },
        )
        assert cross.status_code == 422
        assert cross.json()["error"]["code"] == "WORKFLOW_INVALID"

        copied = await client.post(
            f"/api/v1/workflows/{workflow_id}/copy", json={"name": "工作流副本"}
        )
        assert copied.status_code == 200, copied.text
        copied_data = copied.json()
        copied_canvas = await client.get(f"/api/v1/workflows/{copied_data['id']}/canvas")
        assert copied_canvas.status_code == 200
        original_ids = {item["id"] for item in nodes}
        copied_ids = {item["id"] for item in copied_canvas.json()["nodes"]}
        assert copied_ids.isdisjoint(original_ids)
        assert copied_canvas.json()["edge_total"] == 1
        copied_edge = copied_canvas.json()["edges"][0]
        assert copied_edge["source_node_id"] in copied_ids
        assert copied_edge["target_node_id"] in copied_ids

        version_one = await client.post(
            f"/api/v1/workflows/{workflow_id}/versions",
            json={"summary": "初始业务引用版本"},
        )
        assert version_one.status_code == 201
        assert version_one.json()["version_no"] == 1

        changed_configs = [dict(item) for item in configs]
        changed_configs[-1]["text_content"] = "修改后的第二段文本"
        changed = await client.put(
            f"/api/v1/workflows/{workflow_id}/canvas",
            json={
                **payload,
                "base_revision": 3,
                "client_sequence": 3,
                "idempotency_key": "text-change",
                "node_configs": changed_configs,
            },
        )
        assert changed.status_code == 200, changed.text
        assert changed.json()["revision"] == 4

        version_two = await client.post(
            f"/api/v1/workflows/{workflow_id}/versions",
            json={"summary": "文本修改版本"},
        )
        assert version_two.status_code == 201
        assert version_two.json()["version_no"] == 2

        restored = await client.post(
            f"/api/v1/workflows/{workflow_id}/versions/1/restore",
            json={"base_revision": 4, "reason": "验收恢复旧文本"},
        )
        assert restored.status_code == 200, restored.text
        assert restored.json()["new_version_no"] == 3
        restored_canvas = await client.get(f"/api/v1/workflows/{workflow_id}/canvas")
        restored_text = next(
            item
            for item in restored_canvas.json()["node_configs"]
            if item["text_content"] == "第二段文本"
        )
        assert restored_text["node_id"] == text_two["id"]

        versions = await client.get(f"/api/v1/workflows/{workflow_id}/versions")
        assert versions.status_code == 200
        assert [item["version_no"] for item in versions.json()] == [3, 2, 1]
        restored_record = versions.json()[0]
        assert restored_record["restored_from_version"] == 1
        assert restored_record["restore_reason"] == "验收恢复旧文本"

        version_before_orphan = await client.post(
            f"/api/v1/workflows/{workflow_id}/versions",
            json={"summary": "角色删除前版本"},
        )
        assert version_before_orphan.status_code == 201
        assert version_before_orphan.json()["version_no"] == 4

        orphan_canvas = await client.get(f"/api/v1/workflows/{workflow_id}/canvas")
        assert orphan_canvas.status_code == 200
        orphan_canvas_data = orphan_canvas.json()
        deleted_character = await client.delete(f"/api/v1/assets/{entities['character']}")
        assert deleted_character.status_code == 204
        assert (await client.get(f"/api/v1/assets/{entities['character']}")).status_code == 404

        orphan_save = await client.put(
            f"/api/v1/workflows/{workflow_id}/canvas",
            json={
                "base_revision": orphan_canvas_data["workflow"]["revision"],
                "client_sequence": orphan_canvas_data["workflow"]["last_save_client_sequence"] + 1,
                "idempotency_key": "ordinary-orphan-save",
                "viewport": orphan_canvas_data["workflow"]["viewport"],
                "nodes": [
                    {
                        **{
                            key: value
                            for key, value in item.items()
                            if key
                            not in {
                                "workflow_id",
                                "execution_status",
                                "revision",
                                "created_at",
                                "updated_at",
                            }
                        },
                        "business_ref": (
                            {
                                "kind": item["business_ref"]["kind"],
                                "id": item["business_ref"]["id"],
                            }
                            if item["business_ref"]
                            else None
                        ),
                    }
                    for item in orphan_canvas_data["nodes"]
                ],
                "node_configs": [
                    {
                        key: value
                        for key, value in item.items()
                        if key not in {"workflow_id", "config_revision", "created_at", "updated_at"}
                    }
                    for item in orphan_canvas_data["node_configs"]
                ],
                "edges": [
                    {
                        key: value
                        for key, value in item.items()
                        if key not in {"workflow_id", "data_type", "created_at"}
                    }
                    for item in orphan_canvas_data["edges"]
                ],
            },
        )
        assert orphan_save.status_code == 422
        assert orphan_save.json()["error"]["code"] == "WORKFLOW_INVALID"

        orphan_restore = await client.post(
            f"/api/v1/workflows/{workflow_id}/versions/4/restore",
            json={
                "base_revision": orphan_canvas_data["workflow"]["revision"],
                "reason": "验证删除角色后的 orphaned 恢复",
            },
        )
        assert orphan_restore.status_code == 200, orphan_restore.text
        assert orphan_restore.json()["new_version_no"] == 5
        restored_orphan_canvas = await client.get(f"/api/v1/workflows/{workflow_id}/canvas")
        orphan_node = next(
            item
            for item in restored_orphan_canvas.json()["nodes"]
            if item["node_type_id"] == "business.character"
        )
        assert orphan_node["business_ref"]["resolved"] is False
        assert orphan_node["business_ref"]["label"].startswith("orphaned")
        assert (await client.get(f"/api/v1/assets/{entities['character']}")).status_code == 404

        version_with_cross_project_snapshot = await client.post(
            f"/api/v1/workflows/{workflow_id}/versions",
            json={"summary": "跨项目恢复拒绝测试版本"},
        )
        assert version_with_cross_project_snapshot.status_code == 201
        assert version_with_cross_project_snapshot.json()["version_no"] == 6
        second_character = await client.post(
            f"/api/v1/projects/{second_project['id']}/assets",
            json={
                "asset_type": "character",
                "name": "其他项目角色",
                "summary": "不能通过恢复绕过项目边界",
                "status": "active",
            },
        )
        assert second_character.status_code == 201
        await replace_version_business_ref(
            settings,
            workflow_id,
            6,
            "business.character",
            second_character.json()["id"],
        )
        cross_restore = await client.post(
            f"/api/v1/workflows/{workflow_id}/versions/6/restore",
            json={
                "base_revision": restored_orphan_canvas.json()["workflow"]["revision"],
                "reason": "跨项目引用不能通过恢复绕过",
            },
        )
        assert cross_restore.status_code == 422
        assert cross_restore.json()["error"]["code"] == "WORKFLOW_INVALID"
        issue_codes = {item["code"] for item in cross_restore.json()["error"]["details"]["issues"]}
        assert "BUSINESS_REFERENCE_INVALID" in issue_codes
        latest_versions = await client.get(f"/api/v1/workflows/{workflow_id}/versions")
        assert [item["version_no"] for item in latest_versions.json()] == [6, 5, 4, 3, 2, 1]

        deleted = await client.delete(f"/api/v1/workflows/{workflow_id}")
        assert deleted.status_code == 204
        for resource in ("scripts", "episodes"):
            response = await client.get(f"/api/v1/projects/{project_id}/{resource}")
            assert response.status_code == 200
            assert response.json()["total"] >= 1
        for asset_id in (entities["scene"], entities["prop"]):
            assert (await client.get(f"/api/v1/assets/{asset_id}")).status_code == 200
        assert (await client.get(f"/api/v1/media/{entities['media']}")).status_code == 200

        assert (await client.delete(f"/api/v1/workflows/{copied_data['id']}")).status_code == 204
        assert (await client.delete(f"/api/v1/projects/{project_id}")).status_code == 204
        assert (await client.delete(f"/api/v1/projects/{second_project['id']}")).status_code == 204


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
@pytest.mark.performance
async def test_workflow_thousand_nodes_save_read_and_restore(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with workflow_client(settings) as client:
        project = await create_project(client, "第三阶段千节点性能验收")
        project_id = project["id"]
        workflow_response = await client.post(
            f"/api/v1/projects/{project_id}/workflows",
            json={"name": "千节点工作流", "description": "性能与持久化门禁"},
        )
        assert workflow_response.status_code == 201
        workflow = workflow_response.json()
        workflow_id = workflow["id"]

        nodes: list[dict[str, Any]] = []
        configs: list[dict[str, Any]] = []
        for index in range(1_000):
            created_node = node("data.text", f"节点 {index + 1}", index * 40)
            nodes.append(created_node)
            configs.append(config(created_node["id"], text=f"节点 {index + 1}"))
        edges: list[dict[str, Any]] = [
            edge(nodes[index]["id"], "text", nodes[index + 1]["id"], "text") for index in range(999)
        ]
        edges.append(edge(nodes[0]["id"], "context", nodes[500]["id"], "context"))
        payload = {
            "base_revision": 1,
            "client_sequence": 1,
            "idempotency_key": "thousand-node-save",
            "viewport": {"x": 0, "y": 0, "zoom": 0.25},
            "nodes": nodes,
            "node_configs": configs,
            "edges": edges,
        }

        started = time.perf_counter()
        response = await client.put(f"/api/v1/workflows/{workflow_id}/canvas", json=payload)
        save_seconds = time.perf_counter() - started
        assert response.status_code == 200, response.text
        assert response.json()["node_count"] == 1_000
        assert response.json()["edge_count"] == 1_000

        started = time.perf_counter()
        loaded_nodes: list[dict[str, Any]] = []
        loaded_configs: list[dict[str, Any]] = []
        loaded_edges: list[dict[str, Any]] = []
        for offset in (0, 500):
            page = await client.get(
                f"/api/v1/workflows/{workflow_id}/canvas",
                params={
                    "node_offset": offset,
                    "node_limit": 500,
                    "edge_offset": 0 if offset == 0 else 1_000,
                    "edge_limit": 1_000,
                },
            )
            assert page.status_code == 200, page.text
            loaded_nodes.extend(page.json()["nodes"])
            loaded_configs.extend(page.json()["node_configs"])
            if offset == 0:
                loaded_edges.extend(page.json()["edges"])
        read_seconds = time.perf_counter() - started
        assert len(loaded_nodes) == 1_000
        assert len(loaded_configs) == 1_000
        assert len(loaded_edges) == 1_000

        version_response = await client.post(
            f"/api/v1/workflows/{workflow_id}/versions",
            json={"summary": "千节点版本"},
        )
        assert version_response.status_code == 201, version_response.text

        started = time.perf_counter()
        restore_response = await client.post(
            f"/api/v1/workflows/{workflow_id}/versions/1/restore",
            json={"base_revision": 2, "reason": "千节点恢复测试"},
        )
        restore_seconds = time.perf_counter() - started
        assert restore_response.status_code == 200, restore_response.text
        after_restore = await client.get(
            f"/api/v1/workflows/{workflow_id}/canvas",
            params={"node_offset": 0, "node_limit": 1, "edge_offset": 0, "edge_limit": 1},
        )
        assert after_restore.json()["node_total"] == 1_000
        assert after_restore.json()["edge_total"] == 1_000

        print(
            "PHASE3_PERFORMANCE "
            f"save_seconds={save_seconds:.3f} "
            f"read_seconds={read_seconds:.3f} "
            f"restore_seconds={restore_seconds:.3f}"
        )
        assert (await client.delete(f"/api/v1/projects/{project_id}")).status_code == 204
