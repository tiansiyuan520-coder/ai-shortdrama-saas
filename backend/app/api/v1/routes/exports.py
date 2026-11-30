from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Query, Response, status
from fastapi.responses import FileResponse

from app.api.v1.dependencies import SessionDep, StorageDep
from app.application import exports as export_service
from app.schemas.asset_content import VersionActivation
from app.schemas.export import (
    ExportCreate,
    ExportListRead,
    ExportRead,
    ExportSourceListRead,
    ExportVerificationRead,
    ExportVersionCreate,
    ExportVersionRead,
)

router = APIRouter(tags=["exports"])


@router.get("/projects/{project_id}/exports", response_model=ExportListRead)
async def list_exports(project_id: UUID, session: SessionDep) -> ExportListRead:
    items, total = await export_service.list_exports(session, project_id)
    return ExportListRead(items=items, total=total)


@router.post(
    "/projects/{project_id}/exports",
    response_model=ExportRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_export(
    project_id: UUID,
    payload: ExportCreate,
    session: SessionDep,
    storage: StorageDep,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=120)],
) -> ExportRead:
    result, storage_key = await export_service.create_export(
        session,
        storage,
        session.info["settings"],
        project_id,
        payload,
        idempotency_key=idempotency_key,
    )
    try:
        await session.commit()
    except Exception:
        if storage_key:
            await storage.archive(storage_key)
        raise
    return result


@router.get("/exports/{export_id}", response_model=ExportRead)
async def get_export(
    export_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> ExportRead:
    return await export_service.get_export(session, export_id, project_id)


@router.get(
    "/projects/{project_id}/export-sources",
    response_model=ExportSourceListRead,
)
async def list_export_sources(
    project_id: UUID,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=1000)] = 1000,
) -> ExportSourceListRead:
    settings = session.info["settings"]
    effective_limit = min(limit, int(settings.export_max_items))
    items, total = await export_service.list_sources(session, project_id, effective_limit)
    return ExportSourceListRead(
        items=items,
        total=total,
        limited=total > effective_limit,
    )


@router.get(
    "/exports/{export_id}/versions",
    response_model=list[ExportVersionRead],
)
async def list_export_versions(
    export_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> list[ExportVersionRead]:
    return await export_service.list_versions(session, export_id, project_id)


@router.post(
    "/exports/{export_id}/versions",
    response_model=ExportVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_export_version(
    export_id: UUID,
    payload: ExportVersionCreate,
    project_id: UUID,
    session: SessionDep,
    storage: StorageDep,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=120)],
) -> ExportVersionRead:
    result, storage_key = await export_service.create_version(
        session,
        storage,
        session.info["settings"],
        export_id,
        project_id,
        payload,
        idempotency_key=idempotency_key,
    )
    try:
        await session.commit()
    except Exception:
        if storage_key:
            await storage.archive(storage_key)
        raise
    return result


@router.get(
    "/exports/{export_id}/versions/{version_id}",
    response_model=ExportVersionRead,
)
async def get_export_version(
    export_id: UUID,
    version_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> ExportVersionRead:
    return await export_service.get_version(session, export_id, version_id, project_id)


@router.post(
    "/exports/{export_id}/versions/{version_id}/activate",
    response_model=ExportVersionRead,
)
async def activate_export_version(
    export_id: UUID,
    version_id: UUID,
    project_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> ExportVersionRead:
    result = await export_service.activate_version(
        session, export_id, version_id, project_id, payload
    )
    await session.commit()
    return result


@router.get("/exports/{export_id}/versions/{version_id}/manifest")
async def download_manifest(
    export_id: UUID,
    version_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> Response:
    payload, version = await export_service.manifest(session, export_id, version_id, project_id)
    return Response(
        content=payload,
        media_type="application/json",
        headers={
            "Content-Disposition": (f'attachment; filename="manifest-v{version.version_no}.json"'),
            "X-Export-SHA256": version.export_digest,
            "X-Manifest-SHA256": export_service.sha256(payload).hexdigest(),
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/exports/{export_id}/versions/{version_id}/package")
async def download_package(
    export_id: UUID,
    version_id: UUID,
    project_id: UUID,
    session: SessionDep,
    storage: StorageDep,
) -> FileResponse:
    path, media, version = await export_service.package_path(
        session, storage, export_id, version_id, project_id
    )
    return FileResponse(
        path,
        media_type="application/zip",
        filename=f"project-export-v{version.version_no}.zip",
        headers={
            "X-Export-SHA256": version.export_digest,
            "X-Media-SHA256": media.sha256,
            "ETag": f'"{version.export_digest}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get(
    "/exports/{export_id}/versions/{version_id}/verify",
    response_model=ExportVerificationRead,
)
async def verify_export(
    export_id: UUID,
    version_id: UUID,
    project_id: UUID,
    session: SessionDep,
    storage: StorageDep,
) -> ExportVerificationRead:
    return await export_service.verify(
        session,
        storage,
        session.info["settings"],
        export_id,
        version_id,
        project_id,
    )
