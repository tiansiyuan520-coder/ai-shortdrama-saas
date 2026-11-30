from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.storage import MediaStoragePort


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.database.session_factory() as session:
        session.info["settings"] = request.app.state.settings
        yield session


def get_storage(request: Request) -> MediaStoragePort:
    return request.app.state.storage


SessionDep = Annotated[AsyncSession, Depends(get_session)]
StorageDep = Annotated[MediaStoragePort, Depends(get_storage)]
