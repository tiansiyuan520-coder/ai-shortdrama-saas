from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path, PurePosixPath
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.inspection import inspect
from starlette.concurrency import run_in_threadpool

from app.application.common import get_media_or_404, get_project_or_404, utcnow
from app.application.version_governance import resolve_version_target
from app.core.config import Settings
from app.core.errors import ApiError
from app.domain.version_contract import canonical_json, content_digest
from app.infrastructure.asset_models import (
    AssetVariant,
    CharacterOutfit,
    CharacterState,
)
from app.infrastructure.database_models import Asset, MediaAsset, Project
from app.infrastructure.production_export_models import (
    ProductionExport,
    ProductionExportItem,
    ProductionExportVersion,
)
from app.infrastructure.production_governance_models import (
    ProductionArtifact,
    Prompt,
)
from app.infrastructure.production_storyboard_models import Scene, Shot, Storyboard
from app.infrastructure.storage import MediaStoragePort, StorageObjectNotFoundError
from app.infrastructure.story_models import StructuredScript
from app.schemas.asset_content import VersionActivation
from app.schemas.export import (
    ExportCreate,
    ExportItemRead,
    ExportRead,
    ExportSourceRead,
    ExportSourceType,
    ExportVerificationRead,
    ExportVersionCreate,
    ExportVersionRead,
    ExportVersionSummary,
)

MANIFEST_SCHEMA_VERSION = 1
CONTENT_SCHEMA_VERSION = "phase5-production-v1"
MANIFEST_PATH = "manifest.json"
FIXED_ZIP_TIME = (1980, 1, 1, 0, 0, 0)

SOURCE_LABELS = {
    "STRUCTURED_SCRIPT_VERSION": "结构化剧本",
    "ASSET_VERSION": "资产版本",
    "ASSET_VARIANT_VERSION": "资产变体版本",
    "CHARACTER_STATE_VERSION": "角色状态版本",
    "CHARACTER_OUTFIT_VERSION": "角色造型版本",
    "SCENE_VERSION": "场景版本",
    "SHOT_VERSION": "镜头版本",
    "STORYBOARD_VERSION": "分镜版本",
    "PROMPT_VERSION": "Prompt 版本",
    "PRODUCTION_ARTIFACT_VERSION": "Artifact 版本",
    "MEDIA": "素材文件",
}


class AsyncBytesReader:
    def __init__(self, payload: bytes) -> None:
        self._stream = io.BytesIO(payload)

    async def read(self, size: int = -1) -> bytes:
        return self._stream.read(size)


def _jsonable(value: object) -> object:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _safe_zip_path(value: str) -> bool:
    if (
        not value
        or len(value.encode("utf-8")) > 500
        or "\x00" in value
        or "\\" in value
        or ":" in value
    ):
        return False
    path = PurePosixPath(value)
    return (
        not path.is_absolute()
        and bool(path.parts)
        and all(part not in {"", ".", ".."} for part in path.parts)
        and path.as_posix() == value
    )


def _safe_media_filename(value: str) -> str:
    name = Path(value.replace("\\", "/")).name
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    return name[:120] or "file.bin"


def _version_snapshot(version: object) -> dict[str, object]:
    result: dict[str, object] = {}
    for column in inspect(version).mapper.column_attrs:
        key = column.key
        if key in {"organization_id", "project_id"}:
            continue
        result[key] = _jsonable(getattr(version, key))
    return result


def _version_summary(row: ProductionExportVersion) -> ExportVersionSummary:
    return ExportVersionSummary.model_validate(row)


def _item_read(row: ProductionExportItem) -> ExportItemRead:
    return ExportItemRead.model_validate(row)


async def get_export_or_404(
    session: AsyncSession,
    export_id: UUID,
    project_id: UUID,
    *,
    lock: bool = False,
) -> ProductionExport:
    await get_project_or_404(session, project_id)
    statement = select(ProductionExport).where(
        ProductionExport.id == export_id,
        ProductionExport.project_id == project_id,
        ProductionExport.status != "ARCHIVED",
    )
    if lock:
        statement = statement.with_for_update()
    row = await session.scalar(statement)
    if row is None:
        raise ApiError(404, "PRODUCTION_EXPORT_NOT_FOUND", "导出不存在或无权访问")
    return row


async def get_export_version_or_404(
    session: AsyncSession,
    export_id: UUID,
    version_id: UUID,
    project_id: UUID,
    *,
    lock: bool = False,
) -> ProductionExportVersion:
    await get_export_or_404(session, export_id, project_id)
    statement = select(ProductionExportVersion).where(
        ProductionExportVersion.id == version_id,
        ProductionExportVersion.export_id == export_id,
        ProductionExportVersion.project_id == project_id,
    )
    if lock:
        statement = statement.with_for_update()
    row = await session.scalar(statement)
    if row is None:
        raise ApiError(404, "PRODUCTION_EXPORT_VERSION_NOT_FOUND", "导出版本不存在")
    return row


async def _version_items(session: AsyncSession, version_id: UUID) -> list[ProductionExportItem]:
    return list(
        (
            await session.scalars(
                select(ProductionExportItem)
                .where(ProductionExportItem.export_version_id == version_id)
                .order_by(ProductionExportItem.ordinal)
            )
        ).all()
    )


async def _version_read(session: AsyncSession, row: ProductionExportVersion) -> ExportVersionRead:
    items = await _version_items(session, row.id)
    return ExportVersionRead(
        **_version_summary(row).model_dump(),
        items=[_item_read(item) for item in items],
    )


async def _export_read(session: AsyncSession, row: ProductionExport) -> ExportRead:
    current = None
    if row.current_version_id is not None:
        version = await get_export_version_or_404(
            session, row.id, row.current_version_id, row.project_id
        )
        current = await _version_read(session, version)
    return ExportRead(
        id=row.id,
        project_id=row.project_id,
        name=row.name,
        status=row.status,
        revision=row.revision,
        current_version_id=row.current_version_id,
        current_version=current,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


async def list_exports(session: AsyncSession, project_id: UUID) -> tuple[list[ExportRead], int]:
    await get_project_or_404(session, project_id)
    rows = list(
        (
            await session.scalars(
                select(ProductionExport)
                .where(
                    ProductionExport.project_id == project_id,
                    ProductionExport.status != "ARCHIVED",
                )
                .order_by(ProductionExport.created_at.desc())
            )
        ).all()
    )
    return [await _export_read(session, row) for row in rows], len(rows)


async def get_export(session: AsyncSession, export_id: UUID, project_id: UUID) -> ExportRead:
    return await _export_read(session, await get_export_or_404(session, export_id, project_id))


async def list_versions(
    session: AsyncSession,
    export_id: UUID,
    project_id: UUID,
) -> list[ExportVersionRead]:
    await get_export_or_404(session, export_id, project_id)
    rows = list(
        (
            await session.scalars(
                select(ProductionExportVersion)
                .where(
                    ProductionExportVersion.export_id == export_id,
                    ProductionExportVersion.project_id == project_id,
                )
                .order_by(ProductionExportVersion.version_no.desc())
            )
        ).all()
    )
    return [await _version_read(session, row) for row in rows]


async def get_version(
    session: AsyncSession,
    export_id: UUID,
    version_id: UUID,
    project_id: UUID,
) -> ExportVersionRead:
    return await _version_read(
        session,
        await get_export_version_or_404(session, export_id, version_id, project_id),
    )


async def _idempotent_version(
    session: AsyncSession,
    project_id: UUID,
    idempotency_key: str,
    request_digest: str,
) -> tuple[ProductionExport, ProductionExportVersion] | None:
    version = await session.scalar(
        select(ProductionExportVersion).where(
            ProductionExportVersion.project_id == project_id,
            ProductionExportVersion.idempotency_key == idempotency_key,
        )
    )
    if version is None:
        return None
    if version.request_digest != request_digest:
        raise ApiError(
            409,
            "EXPORT_IDEMPOTENCY_CONFLICT",
            "相同幂等键被用于不同导出内容",
        )
    export = await get_export_or_404(session, version.export_id, project_id)
    return export, version


async def _lock_idempotency(session: AsyncSession, key: str) -> None:
    await session.execute(select(func.pg_advisory_xact_lock(func.hashtext(key))))


async def _resolve_export_item(
    session: AsyncSession,
    storage: MediaStoragePort,
    settings: Settings,
    project_id: UUID,
    source_type: ExportSourceType,
    source_id: UUID,
    source_version_id: UUID,
    ordinal: int,
) -> dict[str, object]:
    if source_type == "MEDIA":
        media = await get_media_or_404(session, source_id, project_id)
        if media.status != "active" or media.deleted_at is not None:
            raise ApiError(404, "EXPORT_MEDIA_NOT_FOUND", "导出素材不存在")
        if source_version_id != media.id:
            raise ApiError(422, "EXPORT_MEDIA_VERSION_MISMATCH", "素材版本引用不匹配")
        try:
            path = storage.path_for(media.storage_key)
        except StorageObjectNotFoundError as exc:
            raise ApiError(404, "EXPORT_MEDIA_FILE_MISSING", "导出素材文件缺失") from exc
        size = await run_in_threadpool(lambda: path.stat().st_size)
        if size <= 0 or size > settings.export_max_item_bytes:
            raise ApiError(413, "EXPORT_ITEM_TOO_LARGE", "单个导出项超过大小限制")
        payload = await run_in_threadpool(path.read_bytes)
        actual_sha = sha256(payload).hexdigest()
        if actual_sha != media.sha256:
            raise ApiError(409, "EXPORT_MEDIA_HASH_MISMATCH", "素材文件摘要不一致")
        relative_path = f"media/{ordinal:04d}-{_safe_media_filename(media.original_filename)}"
        return {
            "ordinal": ordinal,
            "relative_path": relative_path,
            "source_type": source_type,
            "source_id": source_id,
            "source_version_id": source_version_id,
            "media_id": media.id,
            "sha256": actual_sha,
            "mime_type": media.mime_type,
            "size_bytes": size,
            "payload": payload,
            "source_digest": media.sha256,
        }

    version, stable_id, source_digest, source_basis_digest = await resolve_version_target(
        session, project_id, source_type, source_version_id
    )
    if stable_id != source_id:
        raise ApiError(422, "EXPORT_SOURCE_PARENT_MISMATCH", "导出版本不属于指定稳定对象")
    document = {
        "schema_version": 1,
        "source_type": source_type,
        "source_id": str(source_id),
        "source_version_id": str(source_version_id),
        "source_content_digest": source_digest,
        "source_basis_digest": source_basis_digest,
        "snapshot": _version_snapshot(version),
    }
    payload = (canonical_json(document) + "\n").encode("utf-8")
    if len(payload) > settings.export_max_item_bytes:
        raise ApiError(413, "EXPORT_ITEM_TOO_LARGE", "单个导出项超过大小限制")
    relative_path = (
        f"items/{ordinal:04d}-{source_type.lower().replace('_', '-')}-{source_version_id}.json"
    )
    return {
        "ordinal": ordinal,
        "relative_path": relative_path,
        "source_type": source_type,
        "source_id": source_id,
        "source_version_id": source_version_id,
        "media_id": None,
        "sha256": sha256(payload).hexdigest(),
        "mime_type": "application/json",
        "size_bytes": len(payload),
        "payload": payload,
        "source_digest": source_digest,
    }


def _manifest(
    *,
    project: Project,
    export: ProductionExport,
    version_id: UUID,
    version_no: int,
    generated_at: datetime,
    application_version: str,
    basis_digest: str,
    items: Sequence[dict[str, object]],
) -> dict[str, object]:
    manifest = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "application_version": application_version,
        "content_schema_version": CONTENT_SCHEMA_VERSION,
        "project": {
            "id": str(project.id),
            "name": project.name,
            "content_mode": project.project_type,
        },
        "export": {
            "id": str(export.id),
            "name": export.name,
            "version_id": str(version_id),
            "version_no": version_no,
        },
        "generated_at": _iso(generated_at),
        "basis": {
            "digest": basis_digest,
            "items": [
                {
                    "source_type": item["source_type"],
                    "source_id": item["source_id"],
                    "source_version_id": item["source_version_id"],
                    "source_digest": item["source_digest"],
                    "ordinal": item["ordinal"],
                }
                for item in items
            ],
        },
        "files": [
            {
                "relative_path": item["relative_path"],
                "sha256": item["sha256"],
                "mime_type": item["mime_type"],
                "size_bytes": item["size_bytes"],
                "ordinal": item["ordinal"],
                "source_type": item["source_type"],
                "source_id": item["source_id"],
                "source_version_id": item["source_version_id"],
                "media_id": item["media_id"],
            }
            for item in items
        ],
    }
    return _jsonable(manifest)  # type: ignore[return-value]


def _zip_info(path: str) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(path, date_time=FIXED_ZIP_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o100644 << 16
    info.create_system = 3
    return info


def _build_zip(
    items: Sequence[dict[str, object]],
    manifest_payload: bytes,
) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", allowZip64=True) as archive:
        archive.writestr(_zip_info(MANIFEST_PATH), manifest_payload, compresslevel=6)
        for item in sorted(items, key=lambda row: str(row["relative_path"])):
            archive.writestr(
                _zip_info(str(item["relative_path"])),
                item["payload"],
                compresslevel=6,
            )
    return buffer.getvalue()


def _verify_zip(
    payload: bytes,
    *,
    items: Sequence[dict[str, object]],
    manifest_payload: bytes,
    settings: Settings,
) -> ExportVerificationRead:
    errors: list[str] = []
    controls = {
        "zip_readable": False,
        "crc_valid": False,
        "entry_count_valid": False,
        "paths_safe": False,
        "paths_unique": False,
        "manifest_exact": False,
        "hashes_match": False,
        "sizes_match": False,
        "within_size_limits": False,
        "compression_ratio_safe": False,
    }
    if len(payload) > settings.export_max_package_bytes:
        errors.append("ZIP 包超过大小限制")
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload))
    except zipfile.BadZipFile:
        errors.append("ZIP 无法解析")
        return ExportVerificationRead(
            export_id=UUID(int=0),
            version_id=UUID(int=0),
            valid=False,
            export_digest=sha256(payload).hexdigest(),
            manifest_digest=sha256(manifest_payload).hexdigest(),
            zip_sha256=sha256(payload).hexdigest(),
            item_count=len(items),
            zip_entry_count=0,
            total_bytes=sum(int(item["size_bytes"]) for item in items),
            controls=controls,
            errors=errors,
        )
    infos = archive.infolist()
    names = [info.filename for info in infos]
    controls["zip_readable"] = True
    controls["entry_count_valid"] = len(infos) == len(items) + 1
    controls["paths_safe"] = all(_safe_zip_path(name) for name in names)
    controls["paths_unique"] = len(names) == len(set(names))
    if not controls["entry_count_valid"]:
        errors.append("ZIP 条目数与数据库不一致")
    if not controls["paths_safe"]:
        errors.append("ZIP 含绝对路径、穿越路径或不安全字符")
    if not controls["paths_unique"]:
        errors.append("ZIP 含重复路径")
    item_by_path = {str(item["relative_path"]): item for item in items}
    expected_names = {MANIFEST_PATH, *item_by_path}
    if set(names) != expected_names:
        errors.append("ZIP 条目集合与 manifest/数据库不一致")
    total_uncompressed = 0
    hashes_match = True
    sizes_match = True
    ratio_safe = True
    crc_valid = True
    for info in infos:
        if info.is_dir() or info.flag_bits & 0x1:
            errors.append(f"ZIP 条目不可接受：{info.filename}")
            crc_valid = False
            continue
        if not _safe_zip_path(info.filename):
            continue
        total_uncompressed += info.file_size
        if info.file_size > settings.export_max_item_bytes:
            errors.append(f"ZIP 单项超限：{info.filename}")
            hashes_match = False
            sizes_match = False
            continue
        if total_uncompressed > settings.export_max_total_bytes:
            errors.append(f"ZIP 累计解压大小超限：{info.filename}")
            hashes_match = False
            sizes_match = False
            continue
        if (
            info.file_size > 1024
            and info.compress_size > 0
            and info.file_size / info.compress_size > settings.export_max_compression_ratio
        ):
            ratio_safe = False
            errors.append(f"ZIP 条目压缩比异常：{info.filename}")
            hashes_match = False
            sizes_match = False
            continue
        try:
            content = archive.read(info)
        except (zipfile.BadZipFile, RuntimeError):
            crc_valid = False
            errors.append(f"ZIP CRC/读取失败：{info.filename}")
            continue
        if info.filename == MANIFEST_PATH:
            if content != manifest_payload:
                errors.append("ZIP manifest 与数据库重建结果不一致")
            controls["manifest_exact"] = content == manifest_payload
            continue
        item = item_by_path.get(info.filename)
        if item is None:
            continue
        if sha256(content).hexdigest() != item["sha256"]:
            hashes_match = False
            errors.append(f"文件摘要不一致：{info.filename}")
        if len(content) != item["size_bytes"]:
            sizes_match = False
            errors.append(f"文件大小不一致：{info.filename}")
    controls["crc_valid"] = crc_valid
    controls["hashes_match"] = hashes_match
    controls["sizes_match"] = sizes_match
    controls["manifest_exact"] = (
        MANIFEST_PATH in names
        and MANIFEST_PATH in expected_names
        and not any(error.startswith("ZIP manifest") for error in errors)
    )
    controls["within_size_limits"] = (
        len(payload) <= settings.export_max_package_bytes
        and total_uncompressed <= settings.export_max_total_bytes
    )
    controls["compression_ratio_safe"] = ratio_safe
    return ExportVerificationRead(
        export_id=UUID(int=0),
        version_id=UUID(int=0),
        valid=not errors and all(controls.values()),
        export_digest=sha256(payload).hexdigest(),
        manifest_digest=sha256(manifest_payload).hexdigest(),
        zip_sha256=sha256(payload).hexdigest(),
        item_count=len(items),
        zip_entry_count=len(infos),
        total_bytes=total_uncompressed,
        controls=controls,
        errors=errors,
    )


async def _create_version(
    session: AsyncSession,
    storage: MediaStoragePort,
    settings: Settings,
    project: Project,
    export: ProductionExport,
    payload: ExportVersionCreate,
    idempotency_key: str,
    created_by: str,
    request_digest: str,
) -> tuple[ProductionExportVersion, str]:
    if len(payload.items) > settings.export_max_items:
        raise ApiError(413, "EXPORT_ITEM_LIMIT_EXCEEDED", "导出项超过上限")
    existing = await _idempotent_version(session, project.id, idempotency_key, request_digest)
    if existing is not None:
        return existing[1], ""
    if export.current_version_id != payload.expected_current_version_id:
        raise ApiError(409, "EXPORT_CURRENT_CONFLICT", "导出 current 版本已变化")
    if export.revision != payload.base_revision:
        raise ApiError(409, "EXPORT_REVISION_CONFLICT", "导出 revision 已变化")

    prepared: list[dict[str, object]] = []
    for ordinal, item in enumerate(payload.items):
        prepared.append(
            await _resolve_export_item(
                session,
                storage,
                settings,
                project.id,
                item.source_type,
                item.source_id,
                item.source_version_id,
                ordinal,
            )
        )
        if sum(int(entry["size_bytes"]) for entry in prepared) > settings.export_max_total_bytes:
            raise ApiError(413, "EXPORT_TOTAL_TOO_LARGE", "导出内容超过总大小限制")

    version_no = (
        int(
            await session.scalar(
                select(func.coalesce(func.max(ProductionExportVersion.version_no), 0)).where(
                    ProductionExportVersion.export_id == export.id
                )
            )
            or 0
        )
        + 1
    )
    version_id = uuid4()
    generated_at = utcnow()
    basis_digest = content_digest(
        [
            {
                "source_type": item["source_type"],
                "source_id": str(item["source_id"]),
                "source_version_id": str(item["source_version_id"]),
                "source_digest": item["source_digest"],
                "ordinal": item["ordinal"],
            }
            for item in prepared
        ]
    )
    manifest = _manifest(
        project=project,
        export=export,
        version_id=version_id,
        version_no=version_no,
        generated_at=generated_at,
        application_version=settings.app_version,
        basis_digest=basis_digest,
        items=prepared,
    )
    manifest_payload = (canonical_json(manifest) + "\n").encode("utf-8")
    zip_payload = await run_in_threadpool(_build_zip, prepared, manifest_payload)
    verification = await run_in_threadpool(
        _verify_zip,
        zip_payload,
        items=prepared,
        manifest_payload=manifest_payload,
        settings=settings,
    )
    if not verification.valid:
        raise ApiError(
            500,
            "EXPORT_VERIFICATION_FAILED",
            "导出包生成后完整性验证失败",
            {"errors": verification.errors},
        )
    zip_sha = sha256(zip_payload).hexdigest()
    filename = f"project-export-v{version_no}.zip"
    stored = await storage.save(
        project.id,
        uuid4(),
        filename,
        AsyncBytesReader(zip_payload),
    )
    if stored.sha256 != zip_sha or stored.size_bytes != len(zip_payload):
        await storage.archive(stored.key)
        raise ApiError(500, "EXPORT_STORAGE_MISMATCH", "导出 ZIP 持久化摘要不一致")

    try:
        zip_media = MediaAsset(
            id=uuid4(),
            organization_id=project.organization_id,
            project_id=project.id,
            storage_key=stored.key,
            original_filename=filename,
            display_name=f"{export.name} v{version_no}",
            media_kind="other",
            mime_type="application/zip",
            size_bytes=stored.size_bytes,
            sha256=stored.sha256,
            description="版本化项目导出包",
        )
        session.add(zip_media)
        await session.flush()
        version = ProductionExportVersion(
            id=version_id,
            organization_id=project.organization_id,
            project_id=project.id,
            export_id=export.id,
            version_no=version_no,
            manifest_schema_version=MANIFEST_SCHEMA_VERSION,
            application_version=settings.app_version,
            content_schema_version=CONTENT_SCHEMA_VERSION,
            export_digest=zip_sha,
            basis_digest=basis_digest,
            zip_media_id=zip_media.id,
            item_count=len(prepared),
            total_bytes=sum(int(item["size_bytes"]) for item in prepared),
            generated_at=generated_at,
            idempotency_key=idempotency_key,
            request_digest=request_digest,
            created_by=created_by,
        )
        session.add(version)
        await session.flush()
        for item in prepared:
            session.add(
                ProductionExportItem(
                    organization_id=project.organization_id,
                    project_id=project.id,
                    export_version_id=version.id,
                    ordinal=item["ordinal"],
                    relative_path=item["relative_path"],
                    source_type=item["source_type"],
                    source_id=item["source_id"],
                    source_version_id=item["source_version_id"],
                    media_id=item["media_id"],
                    source_content_digest=item["source_digest"],
                    sha256=item["sha256"],
                    mime_type=item["mime_type"],
                    size_bytes=item["size_bytes"],
                )
            )
        export.current_version_id = version.id
        export.revision += 1
        export.status = "ACTIVE"
        await session.flush()
    except Exception:
        await storage.archive(stored.key)
        raise
    return version, stored.key


async def create_export(
    session: AsyncSession,
    storage: MediaStoragePort,
    settings: Settings,
    project_id: UUID,
    payload: ExportCreate,
    *,
    idempotency_key: str,
    created_by: str = "development-user",
) -> tuple[ExportRead, str]:
    project = await get_project_or_404(session, project_id)
    request_digest = content_digest(
        {
            "operation": "create_export",
            "request": payload.model_dump(mode="json"),
        }
    )
    await _lock_idempotency(session, f"export:{project_id}:{idempotency_key}")
    existing = await _idempotent_version(session, project_id, idempotency_key, request_digest)
    if existing is not None:
        return await _export_read(session, existing[0]), ""
    export = ProductionExport(
        id=uuid4(),
        organization_id=project.organization_id,
        project_id=project.id,
        name=payload.name,
        status="ACTIVE",
        revision=1,
    )
    session.add(export)
    await session.flush()
    version_payload = ExportVersionCreate(
        items=payload.items,
        base_revision=1,
        expected_current_version_id=None,
    )
    try:
        _, storage_key = await _create_version(
            session,
            storage,
            settings,
            project,
            export,
            version_payload,
            idempotency_key,
            created_by,
            request_digest,
        )
    except Exception:
        raise
    await session.flush()
    return await _export_read(session, export), storage_key


async def create_version(
    session: AsyncSession,
    storage: MediaStoragePort,
    settings: Settings,
    export_id: UUID,
    project_id: UUID,
    payload: ExportVersionCreate,
    *,
    idempotency_key: str,
    created_by: str = "development-user",
) -> tuple[ExportVersionRead, str]:
    project = await get_project_or_404(session, project_id)
    await _lock_idempotency(session, f"export:{project_id}:{idempotency_key}")
    export = await get_export_or_404(session, export_id, project_id, lock=True)
    request_digest = content_digest(
        {
            "operation": "append_version",
            "export_id": str(export_id),
            "request": payload.model_dump(mode="json"),
        }
    )
    version, storage_key = await _create_version(
        session,
        storage,
        settings,
        project,
        export,
        payload,
        idempotency_key,
        created_by,
        request_digest,
    )
    return await _version_read(session, version), storage_key


async def activate_version(
    session: AsyncSession,
    export_id: UUID,
    version_id: UUID,
    project_id: UUID,
    payload: VersionActivation,
) -> ExportVersionRead:
    export = await get_export_or_404(session, export_id, project_id, lock=True)
    version = await get_export_version_or_404(session, export_id, version_id, project_id)
    if export.current_version_id == version.id:
        return await _version_read(session, version)
    if (
        export.revision != payload.base_revision
        or export.current_version_id != payload.expected_current_version_id
    ):
        raise ApiError(409, "EXPORT_CURRENT_CONFLICT", "导出 current 版本已变化")
    export.current_version_id = version.id
    export.revision += 1
    await session.flush()
    return await _version_read(session, version)


def _manifest_payload(
    *,
    project: Project,
    export: ProductionExport,
    version: ProductionExportVersion,
    items: Sequence[ProductionExportItem],
) -> bytes:
    manifest = _manifest(
        project=project,
        export=export,
        version_id=version.id,
        version_no=version.version_no,
        generated_at=version.generated_at,
        application_version=version.application_version,
        basis_digest=version.basis_digest,
        items=[
            {
                "ordinal": item.ordinal,
                "relative_path": item.relative_path,
                "source_type": item.source_type,
                "source_id": str(item.source_id),
                "source_version_id": str(item.source_version_id),
                "source_digest": item.source_content_digest,
                "media_id": str(item.media_id) if item.media_id else None,
                "sha256": item.sha256,
                "mime_type": item.mime_type,
                "size_bytes": item.size_bytes,
            }
            for item in items
        ],
    )
    return (canonical_json(manifest) + "\n").encode("utf-8")


async def manifest(
    session: AsyncSession,
    export_id: UUID,
    version_id: UUID,
    project_id: UUID,
) -> tuple[bytes, ProductionExportVersion]:
    export = await get_export_or_404(session, export_id, project_id)
    project = await get_project_or_404(session, project_id)
    version = await get_export_version_or_404(session, export_id, version_id, project_id)
    items = await _version_items(session, version.id)
    return (
        _manifest_payload(
            project=project,
            export=export,
            version=version,
            items=items,
        ),
        version,
    )


async def verify(
    session: AsyncSession,
    storage: MediaStoragePort,
    settings: Settings,
    export_id: UUID,
    version_id: UUID,
    project_id: UUID,
) -> ExportVerificationRead:
    export = await get_export_or_404(session, export_id, project_id)
    project = await get_project_or_404(session, project_id)
    version = await get_export_version_or_404(session, export_id, version_id, project_id)
    media = await get_media_or_404(session, version.zip_media_id, project_id)
    try:
        path = storage.path_for(media.storage_key)
        zip_payload = await run_in_threadpool(path.read_bytes)
    except StorageObjectNotFoundError as exc:
        raise ApiError(404, "EXPORT_PACKAGE_MISSING", "导出包文件缺失") from exc
    items = await _version_items(session, version.id)
    item_values = [
        {
            "ordinal": item.ordinal,
            "relative_path": item.relative_path,
            "source_type": item.source_type,
            "source_id": str(item.source_id),
            "source_version_id": str(item.source_version_id),
            "media_id": str(item.media_id) if item.media_id else None,
            "source_digest": item.source_content_digest,
            "sha256": item.sha256,
            "mime_type": item.mime_type,
            "size_bytes": item.size_bytes,
        }
        for item in items
    ]
    manifest_payload = _manifest_payload(
        project=project,
        export=export,
        version=version,
        items=items,
    )
    result = await run_in_threadpool(
        _verify_zip,
        zip_payload,
        items=item_values,
        manifest_payload=manifest_payload,
        settings=settings,
    )
    result.export_id = export.id
    result.version_id = version.id
    if result.export_digest != version.export_digest:
        result.valid = False
        result.controls["database_digest_valid"] = False
        result.errors.append("ZIP 摘要与版本记录不一致")
    else:
        result.controls["database_digest_valid"] = True
    result.valid = result.valid and result.controls["database_digest_valid"]
    return result


async def package_path(
    session: AsyncSession,
    storage: MediaStoragePort,
    export_id: UUID,
    version_id: UUID,
    project_id: UUID,
) -> tuple[Path, MediaAsset, ProductionExportVersion]:
    await get_export_or_404(session, export_id, project_id)
    version = await get_export_version_or_404(session, export_id, version_id, project_id)
    media = await get_media_or_404(session, version.zip_media_id, project_id)
    try:
        return storage.path_for(media.storage_key), media, version
    except StorageObjectNotFoundError as exc:
        raise ApiError(404, "EXPORT_PACKAGE_MISSING", "导出包文件缺失") from exc


async def list_sources(
    session: AsyncSession,
    project_id: UUID,
    limit: int,
) -> tuple[list[ExportSourceRead], int]:
    await get_project_or_404(session, project_id)
    items: list[ExportSourceRead] = []

    async def add_current(
        mapping: Sequence[tuple[type, ExportSourceType, str]],
    ) -> None:
        for model, source_type, label_field in mapping:
            rows = list(
                (
                    await session.scalars(
                        select(model)
                        .where(
                            model.project_id == project_id,
                            model.current_version_id.is_not(None),
                        )
                        .order_by(model.created_at)
                    )
                ).all()
            )
            for row in rows:
                version, _, digest, _ = await resolve_version_target(
                    session, project_id, source_type, row.current_version_id
                )
                label = getattr(row, label_field, None) or SOURCE_LABELS[source_type]
                items.append(
                    ExportSourceRead(
                        source_type=source_type,
                        source_id=row.id,
                        source_version_id=version.id,
                        label=f"{SOURCE_LABELS[source_type]} · {label}",
                        content_digest=digest,
                    )
                )

    await add_current(
        (
            (StructuredScript, "STRUCTURED_SCRIPT_VERSION", "id"),
            (Asset, "ASSET_VERSION", "name"),
            (AssetVariant, "ASSET_VARIANT_VERSION", "name"),
            (CharacterState, "CHARACTER_STATE_VERSION", "name"),
            (CharacterOutfit, "CHARACTER_OUTFIT_VERSION", "name"),
            (Scene, "SCENE_VERSION", "name"),
            (Shot, "SHOT_VERSION", "name"),
            (Storyboard, "STORYBOARD_VERSION", "name"),
            (Prompt, "PROMPT_VERSION", "name"),
            (ProductionArtifact, "PRODUCTION_ARTIFACT_VERSION", "name"),
        )
    )
    media_rows = list(
        (
            await session.scalars(
                select(MediaAsset)
                .where(
                    MediaAsset.project_id == project_id,
                    MediaAsset.status == "active",
                    MediaAsset.deleted_at.is_(None),
                )
                .order_by(MediaAsset.created_at)
            )
        ).all()
    )
    for media in media_rows:
        items.append(
            ExportSourceRead(
                source_type="MEDIA",
                source_id=media.id,
                source_version_id=media.id,
                label=f"素材 · {media.display_name}",
                content_digest=media.sha256,
                size_bytes=media.size_bytes,
                mime_type=media.mime_type,
            )
        )
    items.sort(key=lambda item: (item.source_type, item.label, str(item.source_id)))
    total = len(items)
    return items[:limit], total
