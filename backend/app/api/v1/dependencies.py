from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.storage import MediaStoragePort


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.database.session_factory() as session:
        settings = request.app.state.settings
        if settings.environment == "production":
            # X-Actor-Ref is a development/test fixture only. Until a trusted
            # authentication adapter is integrated, production must fail closed.
            from app.core.errors import ApiError

            raise ApiError(401, "AUTHENTICATION_REQUIRED", "生产环境默认拒绝未认证访问")
        actor_ref = request.headers.get("X-Actor-Ref", "").strip()
        if not actor_ref:
            actor_ref = "development-user"
        session.info["settings"] = settings
        session.info["actor_ref"] = actor_ref
        session.info["environment"] = settings.environment
        yield session


def get_storage(request: Request) -> MediaStoragePort:
    return request.app.state.storage


SessionDep = Annotated[AsyncSession, Depends(get_session)]
StorageDep = Annotated[MediaStoragePort, Depends(get_storage)]
