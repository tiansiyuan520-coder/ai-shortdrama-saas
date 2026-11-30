import asyncio
import io
import json
import os
import tracemalloc
import warnings
import zipfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, update
from sqlalchemy.exc import DBAPIError

from app.application.exports import (
    _safe_zip_path,
    _verify_zip,
)
from app.core.config import Settings
from app.infrastructure.asset_models import AssetVersion
from app.infrastructure.database import Database
from app.infrastructure.production_export_models import (
    ProductionExport,
    ProductionExportItem,
    ProductionExportVersion,
)
from app.main import create_app

pytestmark = pytest.mark.integration


class NoopCache:
    async def check(self) -> float:
        return 1.0

    async def aclose(self) -> None:
        return None


@asynccontextmanager
async def export_client(settings: Settings) -> AsyncIterator[AsyncClient]:
    database = Database(settings)
    app = create_app(settings=settings, database=database, cache=NoopCache())  # type: ignore[arg-type]
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://export",
            timeout=60,
        ) as client:
            yield client


def settings_for(tmp_path: Path, **overrides: object) -> Settings:
    return Settings(
        environment="test",
        database_url=os.environ["TEST_DATABASE_URL"],
        database_pool_size=6,
        media_root=str(tmp_path / "media"),
        **overrides,
    )


async def create_project(client: AsyncClient, name: str) -> str:
    response = await client.post(
        "/api/v1/projects",
        json={"name": name, "content_mode": "drama", "planned_episode_count": 1},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def create_asset(client: AsyncClient, project_id: str) -> dict[str, object]:
    response = await client.post(
        f"/api/v1/projects/{project_id}/assets",
        json={
            "asset_type": "character",
            "name": "林夏",
            "summary": "雨夜调查者",
            "role": "主角",
            "status": "active",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_export_zip_manifest_versions_and_scope(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with export_client(settings) as client:
        project_id = await create_project(client, "第九批导出验收")
        other_project_id = await create_project(client, "第九批跨项目")
        asset = await create_asset(client, project_id)
        original_asset_version_id = str(asset["current_version_id"])
        media_payload = b"\x89PNG\r\n\x1a\nreal-export-source"
        uploaded = await client.post(
            f"/api/v1/projects/{project_id}/media",
            files={"file": ("reference.png", media_payload, "image/png")},
            data={"display_name": "林夏参考图"},
        )
        assert uploaded.status_code == 201, uploaded.text
        media_id = uploaded.json()["id"]

        sources = await client.get(f"/api/v1/projects/{project_id}/export-sources")
        assert sources.status_code == 200, sources.text
        source_types = {item["source_type"] for item in sources.json()["items"]}
        assert {"ASSET_VERSION", "MEDIA"} <= source_types

        payload = {
            "name": "单集交付包",
            "items": [
                {
                    "source_type": "ASSET_VERSION",
                    "source_id": asset["id"],
                    "source_version_id": original_asset_version_id,
                },
                {
                    "source_type": "MEDIA",
                    "source_id": media_id,
                    "source_version_id": media_id,
                },
            ],
        }
        headers = {"Idempotency-Key": "export-main-001"}
        created, concurrent_repeat = await asyncio.gather(
            client.post(
                f"/api/v1/projects/{project_id}/exports",
                json=payload,
                headers=headers,
            ),
            client.post(
                f"/api/v1/projects/{project_id}/exports",
                json=payload,
                headers=headers,
            ),
        )
        assert created.status_code == 201, created.text
        assert concurrent_repeat.status_code == 201, concurrent_repeat.text
        export = created.json()
        assert concurrent_repeat.json()["id"] == export["id"]
        assert export["current_version"]["item_count"] == 2
        assert export["current_version"]["export_digest"] == (
            export["current_version"]["export_digest"].lower()
        )
        assert len(export["current_version"]["export_digest"]) == 64
        version_id = export["current_version_id"]

        repeated = await client.post(
            f"/api/v1/projects/{project_id}/exports",
            json=payload,
            headers=headers,
        )
        assert repeated.status_code == 201, repeated.text
        assert repeated.json()["id"] == export["id"]
        conflict_payload = {**payload, "name": "不同名称"}
        conflict = await client.post(
            f"/api/v1/projects/{project_id}/exports",
            json=conflict_payload,
            headers=headers,
        )
        assert conflict.status_code == 409
        assert conflict.json()["error"]["code"] == "EXPORT_IDEMPOTENCY_CONFLICT"

        manifest_response = await client.get(
            f"/api/v1/exports/{export['id']}/versions/{version_id}/manifest",
            params={"project_id": project_id},
        )
        assert manifest_response.status_code == 200
        assert manifest_response.headers["content-type"].startswith("application/json")
        assert (
            manifest_response.headers["x-export-sha256"]
            == (export["current_version"]["export_digest"])
        )
        manifest = json.loads(manifest_response.content)
        assert manifest["schema_version"] == 1
        assert manifest["project"]["id"] == project_id
        assert manifest["export"]["version_id"] == version_id
        assert len(manifest["files"]) == 2
        assert all(not item["relative_path"].startswith("/") for item in manifest["files"])

        package = await client.get(
            f"/api/v1/exports/{export['id']}/versions/{version_id}/package",
            params={"project_id": project_id},
        )
        assert package.status_code == 200
        assert package.headers["content-type"] == "application/zip"
        assert package.headers["x-export-sha256"] == (export["current_version"]["export_digest"])
        with zipfile.ZipFile(io.BytesIO(package.content)) as archive:
            assert archive.testzip() is None
            names = archive.namelist()
            assert "manifest.json" in names
            assert len(names) == 3
            assert archive.read("manifest.json") == manifest_response.content
            media_entry = next(name for name in names if name.startswith("media/"))
            assert archive.read(media_entry) == media_payload

        verification = await client.get(
            f"/api/v1/exports/{export['id']}/versions/{version_id}/verify",
            params={"project_id": project_id},
        )
        assert verification.status_code == 200, verification.text
        assert verification.json()["valid"] is True
        assert all(verification.json()["controls"].values())

        cross_project = await client.get(
            f"/api/v1/exports/{export['id']}",
            params={"project_id": other_project_id},
        )
        assert cross_project.status_code == 404

        source_delete = await client.delete(f"/api/v1/media/{media_id}")
        assert source_delete.status_code == 409
        assert source_delete.json()["error"]["code"] == "MEDIA_IN_USE"
        package_media_id = export["current_version"]["zip_media_id"]
        package_delete = await client.delete(f"/api/v1/media/{package_media_id}")
        assert package_delete.status_code == 409

        updated_asset = await client.patch(
            f"/api/v1/assets/{asset['id']}",
            json={"name": "林夏·最终版", "appearance": "湿透的黑色风衣"},
        )
        assert updated_asset.status_code == 200, updated_asset.text
        updated_version_id = updated_asset.json()["current_version_id"]
        new_version = await client.post(
            f"/api/v1/exports/{export['id']}/versions",
            params={"project_id": project_id},
            headers={"Idempotency-Key": "export-main-002"},
            json={
                "base_revision": export["revision"],
                "expected_current_version_id": version_id,
                "items": [
                    {
                        "source_type": "ASSET_VERSION",
                        "source_id": asset["id"],
                        "source_version_id": updated_version_id,
                    }
                ],
            },
        )
        assert new_version.status_code == 201, new_version.text
        second_version_id = new_version.json()["id"]
        assert new_version.json()["version_no"] == 2
        repeated_version = await client.post(
            f"/api/v1/exports/{export['id']}/versions",
            params={"project_id": project_id},
            headers={"Idempotency-Key": "export-main-002"},
            json={
                "base_revision": export["revision"],
                "expected_current_version_id": version_id,
                "items": [
                    {
                        "source_type": "ASSET_VERSION",
                        "source_id": asset["id"],
                        "source_version_id": updated_version_id,
                    }
                ],
            },
        )
        assert repeated_version.status_code == 201
        assert repeated_version.json()["id"] == second_version_id
        history = await client.get(
            f"/api/v1/exports/{export['id']}/versions",
            params={"project_id": project_id},
        )
        assert len(history.json()) == 2

        activation_responses = await asyncio.gather(
            client.post(
                f"/api/v1/exports/{export['id']}/versions/{version_id}/activate",
                params={"project_id": project_id},
                json={
                    "base_revision": export["revision"] + 1,
                    "expected_current_version_id": second_version_id,
                },
            ),
            client.post(
                f"/api/v1/exports/{export['id']}/versions/{version_id}/activate",
                params={"project_id": project_id},
                json={
                    "base_revision": export["revision"] + 1,
                    "expected_current_version_id": second_version_id,
                },
            ),
        )
        assert [response.status_code for response in activation_responses] == [200, 200]
        export_after_activation = await client.get(
            f"/api/v1/exports/{export['id']}",
            params={"project_id": project_id},
        )
        assert export_after_activation.json()["current_version_id"] == version_id
        revision_after_activation = export_after_activation.json()["revision"]
        assert revision_after_activation == export["revision"] + 2
        stale_activation = await client.post(
            f"/api/v1/exports/{export['id']}/versions/{second_version_id}/activate",
            params={"project_id": project_id},
            json={
                "base_revision": export["revision"],
                "expected_current_version_id": second_version_id,
            },
        )
        assert stale_activation.status_code == 409
        activated_again = await client.post(
            f"/api/v1/exports/{export['id']}/versions/{version_id}/activate",
            params={"project_id": project_id},
            json={
                "base_revision": revision_after_activation,
                "expected_current_version_id": version_id,
            },
        )
        assert activated_again.status_code == 200
        assert (
            await client.get(
                f"/api/v1/exports/{export['id']}",
                params={"project_id": project_id},
            )
        ).json()["revision"] == revision_after_activation

        async with client._transport.app.state.database.session_factory() as session:  # type: ignore[attr-defined]
            with pytest.raises(DBAPIError):
                await session.execute(
                    update(ProductionExportVersion)
                    .where(ProductionExportVersion.id == UUID(second_version_id))
                    .values(created_by="tamper")
                )
                await session.commit()
            await session.rollback()

        await client.delete(f"/api/v1/projects/{project_id}")


def test_zip_security_helpers_reject_traversal_and_duplicate_paths(tmp_path: Path) -> None:
    assert _safe_zip_path("items/0000-asset.json")
    assert not _safe_zip_path("../secret")
    assert not _safe_zip_path("/absolute")
    assert not _safe_zip_path("C:/secret")
    assert not _safe_zip_path(r"items\\secret")

    settings = Settings(environment="test", media_root=str(tmp_path / "media"))
    buffer = io.BytesIO()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("../manifest.json", b"{}")
            archive.writestr("../manifest.json", b"{}")
    result = _verify_zip(buffer.getvalue(), items=[], manifest_payload=b"{}\n", settings=settings)
    assert result.valid is False
    assert result.controls["paths_safe"] is False
    assert result.controls["paths_unique"] is False


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_export_rejects_cross_project_source(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    async with export_client(settings) as client:
        project_id = await create_project(client, "导出源项目")
        other_project_id = await create_project(client, "导出其他项目")
        foreign_asset = await create_asset(client, other_project_id)
        response = await client.post(
            f"/api/v1/projects/{project_id}/exports",
            headers={"Idempotency-Key": "cross-project-export"},
            json={
                "name": "非法跨项目包",
                "items": [
                    {
                        "source_type": "ASSET_VERSION",
                        "source_id": foreign_asset["id"],
                        "source_version_id": foreign_asset["current_version_id"],
                    }
                ],
            },
        )
        assert response.status_code == 404
        async with client._transport.app.state.database.session_factory() as session:  # type: ignore[attr-defined]
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(ProductionExport)
                    .where(ProductionExport.project_id == UUID(project_id))
                )
                == 0
            )
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(ProductionExportItem)
                    .where(ProductionExportItem.project_id == UUID(project_id))
                )
                == 0
            )
        await client.delete(f"/api/v1/projects/{project_id}")
        await client.delete(f"/api/v1/projects/{other_project_id}")


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_export_thousand_items_performance_gate(tmp_path: Path) -> None:
    settings = settings_for(
        tmp_path,
        export_max_total_bytes=128 * 1024 * 1024,
    )
    async with export_client(settings) as client:
        project_id = await create_project(client, "第九批一千项导出性能")
        asset = await create_asset(client, project_id)
        project_uuid = UUID(project_id)
        asset_uuid = UUID(str(asset["id"]))
        async with client._transport.app.state.database.session_factory() as session:  # type: ignore[attr-defined]
            rows = [
                AssetVersion(
                    organization_id=UUID(str(asset["organization_id"]))
                    if "organization_id" in asset
                    else UUID("00000000-0000-0000-0000-000000000001"),
                    project_id=project_uuid,
                    asset_id=asset_uuid,
                    version_no=version_no,
                    display_name=f"批量版本 {version_no}",
                    summary="1000 项导出性能门禁真实版本",
                    description="",
                    alias_summary="",
                    status="active",
                    content_digest=sha256(f"content-{version_no}".encode()).hexdigest(),
                    basis_digest=sha256(f"basis-{version_no}".encode()).hexdigest(),
                    created_by="performance-test",
                )
                for version_no in range(2, 1001)
            ]
            session.add_all(rows)
            await session.commit()
            version_ids = [str(asset["current_version_id"]), *[str(row.id) for row in rows]]

        items = [
            {
                "source_type": "ASSET_VERSION",
                "source_id": str(asset["id"]),
                "source_version_id": version_id,
            }
            for version_id in version_ids
        ]
        tracemalloc.start()
        started = perf_counter()
        response = await client.post(
            f"/api/v1/projects/{project_id}/exports",
            headers={"Idempotency-Key": "export-performance-1000"},
            json={"name": "一千项性能导出", "items": items},
            timeout=60,
        )
        elapsed_seconds = perf_counter() - started
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        assert response.status_code == 201, response.text
        export = response.json()
        version = export["current_version"]
        assert version["item_count"] == 1000
        assert len(version["items"]) == 1000

        package = await client.get(
            f"/api/v1/exports/{export['id']}/versions/{export['current_version_id']}/package",
            params={"project_id": project_id},
        )
        assert package.status_code == 200
        with zipfile.ZipFile(io.BytesIO(package.content)) as archive:
            assert len(archive.infolist()) == 1001
            assert archive.testzip() is None
        verification = await client.get(
            f"/api/v1/exports/{export['id']}/versions/{export['current_version_id']}/verify",
            params={"project_id": project_id},
        )
        assert verification.status_code == 200
        assert verification.json()["valid"] is True
        assert elapsed_seconds < 30
        assert peak_bytes < 128 * 1024 * 1024
        print(
            "BATCH9_EXPORT_PERF="
            + json.dumps(
                {
                    "items": 1000,
                    "elapsed_seconds": round(elapsed_seconds, 3),
                    "peak_bytes": peak_bytes,
                    "zip_bytes": len(package.content),
                    "zip_entries": 1001,
                    "sha256": version["export_digest"],
                    "valid": True,
                }
            )
        )
        await client.delete(f"/api/v1/projects/{project_id}")
