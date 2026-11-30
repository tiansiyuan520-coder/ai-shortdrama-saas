from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError

ROLE_RANK = {"VIEWER": 10, "REVIEWER": 20, "EDITOR": 30, "OWNER": 40}


@dataclass(frozen=True)
class Actor:
    user_ref: str


def actor_from_session(session: AsyncSession) -> Actor:
    actor_ref = str(session.info.get("actor_ref") or "")
    if not actor_ref:
        if session.info.get("environment") == "production":
            raise ApiError(401, "AUTHENTICATION_REQUIRED", "生产环境需要可信认证主体")
        actor_ref = "development-user"
    return Actor(actor_ref)


async def authorize_project(
    session: AsyncSession,
    project_id: UUID,
    *,
    minimum_role: str = "VIEWER",
) -> Actor:
    actor = actor_from_session(session)
    await authorize_project_for_user(
        session,
        project_id,
        actor.user_ref,
        minimum_role=minimum_role,
    )
    return actor


async def authorize_project_for_user(
    session: AsyncSession,
    project_id: UUID,
    user_ref: str,
    *,
    minimum_role: str = "VIEWER",
) -> str:
    from app.infrastructure.completeness_models import (
        OrganizationMembership,
        ProjectMembership,
    )

    membership = await session.scalar(
        select(ProjectMembership).where(
            ProjectMembership.project_id == project_id,
            ProjectMembership.user_ref == user_ref,
        )
    )
    if membership is None:
        raise ApiError(403, "PROJECT_ACCESS_DENIED", "当前主体无权访问该项目")
    if membership.status != "ACTIVE":
        raise ApiError(403, "PROJECT_MEMBERSHIP_DISABLED", "当前项目成员已禁用")
    organization_membership = await session.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == membership.organization_id,
            OrganizationMembership.user_ref == user_ref,
        )
    )
    if organization_membership is None:
        raise ApiError(403, "ORGANIZATION_ACCESS_DENIED", "当前主体不是组织成员")
    if organization_membership.status != "ACTIVE":
        raise ApiError(403, "ORGANIZATION_MEMBERSHIP_DISABLED", "当前组织成员已禁用")
    if ROLE_RANK.get(membership.role, 0) < ROLE_RANK[minimum_role]:
        raise ApiError(403, "PROJECT_ROLE_INSUFFICIENT", "当前项目角色权限不足")
    # Portable application-layer context for Worker/Tool Use Cases that share
    # this session after authenticating a stored Agent Session actor.
    session.info["actor_ref"] = user_ref
    return user_ref


async def ensure_organization_owner(
    session: AsyncSession,
    *,
    organization_id: UUID,
    user_ref: str,
) -> None:
    from app.infrastructure.completeness_models import OrganizationMembership

    membership = await session.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_ref == user_ref,
        )
    )
    if membership is None:
        session.add(
            OrganizationMembership(
                organization_id=organization_id,
                user_ref=user_ref[:120],
                role="OWNER",
                status="ACTIVE",
            )
        )
        await session.flush()
        return
    if membership.status != "ACTIVE":
        raise ApiError(403, "ORGANIZATION_MEMBERSHIP_DISABLED", "当前组织成员已禁用")


async def add_project_owner(
    session: AsyncSession,
    *,
    organization_id: UUID,
    project_id: UUID,
    user_ref: str,
) -> None:
    from app.infrastructure.completeness_models import ProjectMembership

    await ensure_organization_owner(
        session,
        organization_id=organization_id,
        user_ref=user_ref,
    )
    session.add(
        ProjectMembership(
            organization_id=organization_id,
            project_id=project_id,
            user_ref=user_ref[:120],
            role="OWNER",
            status="ACTIVE",
        )
    )


async def ensure_organization_member(
    session: AsyncSession,
    *,
    organization_id: UUID,
    user_ref: str,
) -> None:
    from app.infrastructure.completeness_models import OrganizationMembership

    membership = await session.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_ref == user_ref,
        )
    )
    if membership is None:
        session.add(
            OrganizationMembership(
                organization_id=organization_id,
                user_ref=user_ref[:120],
                role="VIEWER",
                status="ACTIVE",
            )
        )
        await session.flush()
        return
    if membership.status != "ACTIVE":
        raise ApiError(403, "ORGANIZATION_MEMBERSHIP_DISABLED", "目标主体组织成员已禁用")
