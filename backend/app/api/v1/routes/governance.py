from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.api.v1.dependencies import SessionDep
from app.application import artifacts, continuity_issues, prompts, reviews
from app.schemas.asset_content import VersionActivation
from app.schemas.governance import (
    ArtifactCreate,
    ArtifactDependencyCreate,
    ArtifactDependencyRead,
    ArtifactStableRead,
    ArtifactVersionCreate,
    ArtifactVersionRead,
    ContinuityEventRead,
    ContinuityIssueCreate,
    ContinuityIssueRead,
    ContinuityStatusChange,
    LockRequest,
    PromptCreate,
    PromptVersionCreate,
    PromptVersionRead,
    RecalculateArtifact,
    ReviewDecisionCreate,
    ReviewDecisionRead,
    StablePromptRead,
    StaleTrigger,
    UnlockRequest,
    VersionLockRead,
)

router = APIRouter(tags=["production-governance"])


@router.get("/projects/{project_id}/prompts", response_model=list[StablePromptRead])
async def list_prompts(project_id: UUID, session: SessionDep) -> list[StablePromptRead]:
    return await prompts.list_prompts(session, project_id)


@router.post(
    "/projects/{project_id}/prompts",
    response_model=StablePromptRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_prompt(
    project_id: UUID,
    payload: PromptCreate,
    session: SessionDep,
) -> StablePromptRead:
    row = await prompts.create_prompt(session, project_id, payload)
    await session.commit()
    return row


@router.get("/prompts/{prompt_id}", response_model=StablePromptRead)
async def get_prompt(
    prompt_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> StablePromptRead:
    prompt = await prompts.get_prompt_or_404(session, prompt_id, project_id)
    return StablePromptRead.model_validate(prompt)


@router.get(
    "/prompts/{prompt_id}/versions",
    response_model=list[PromptVersionRead],
)
async def list_prompt_versions(
    prompt_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> list[PromptVersionRead]:
    return await prompts.list_prompt_versions(session, prompt_id, project_id)


@router.post(
    "/prompts/{prompt_id}/versions",
    response_model=PromptVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_prompt_version(
    prompt_id: UUID,
    project_id: UUID,
    payload: PromptVersionCreate,
    session: SessionDep,
) -> PromptVersionRead:
    row = await prompts.create_prompt_version(session, prompt_id, project_id, payload)
    await session.commit()
    return row


@router.post(
    "/prompts/{prompt_id}/versions/{version_id}/activate",
    response_model=PromptVersionRead,
)
async def activate_prompt_version(
    prompt_id: UUID,
    version_id: UUID,
    project_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> PromptVersionRead:
    version = await prompts.activate_prompt_version(
        session, prompt_id, version_id, project_id, payload
    )
    await session.commit()
    return await prompts.prompt_version_read(session, version)


@router.get(
    "/projects/{project_id}/reviews",
    response_model=list[ReviewDecisionRead],
)
async def list_review_decisions(
    project_id: UUID,
    session: SessionDep,
    target_type: str | None = None,
    target_id: UUID | None = None,
) -> list[ReviewDecisionRead]:
    return await reviews.list_review_decisions(
        session, project_id, target_type=target_type, target_id=target_id
    )


@router.post(
    "/projects/{project_id}/reviews",
    response_model=ReviewDecisionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_review_decision(
    project_id: UUID,
    payload: ReviewDecisionCreate,
    session: SessionDep,
) -> ReviewDecisionRead:
    row = await reviews.create_review_decision(session, project_id, payload)
    await session.commit()
    return row


@router.get("/reviews/{review_id}", response_model=ReviewDecisionRead)
async def get_review_decision(
    review_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> ReviewDecisionRead:
    review = await reviews.get_review_or_404(session, review_id, project_id)
    return await reviews.review_decision_read(session, review)


@router.post(
    "/reviews/{review_id}/lock",
    response_model=VersionLockRead,
    status_code=status.HTTP_201_CREATED,
)
async def lock_review(
    review_id: UUID,
    project_id: UUID,
    payload: LockRequest,
    session: SessionDep,
) -> VersionLockRead:
    row = await reviews.lock_review(session, review_id, project_id, payload)
    await session.commit()
    return row


@router.get(
    "/projects/{project_id}/version-locks",
    response_model=list[VersionLockRead],
)
async def list_version_locks(
    project_id: UUID,
    session: SessionDep,
) -> list[VersionLockRead]:
    return await reviews.list_active_locks(session, project_id)


@router.post(
    "/version-locks/{lock_id}/release",
    response_model=VersionLockRead,
)
async def unlock_version(
    lock_id: UUID,
    project_id: UUID,
    payload: UnlockRequest,
    session: SessionDep,
) -> VersionLockRead:
    row = await reviews.unlock_version(session, lock_id, project_id, payload)
    await session.commit()
    return row


@router.get(
    "/projects/{project_id}/continuity-issues",
    response_model=list[ContinuityIssueRead],
)
async def list_continuity_issues(
    project_id: UUID,
    session: SessionDep,
) -> list[ContinuityIssueRead]:
    return await continuity_issues.list_issues(session, project_id)


@router.post(
    "/projects/{project_id}/continuity-issues",
    response_model=ContinuityIssueRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_continuity_issue(
    project_id: UUID,
    payload: ContinuityIssueCreate,
    session: SessionDep,
) -> ContinuityIssueRead:
    row = await continuity_issues.create_issue(session, project_id, payload)
    await session.commit()
    return row


@router.get(
    "/continuity-issues/{issue_id}",
    response_model=ContinuityIssueRead,
)
async def get_continuity_issue(
    issue_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> ContinuityIssueRead:
    issue = await continuity_issues.get_issue_or_404(session, issue_id, project_id)
    return await continuity_issues.issue_read(session, issue)


@router.get(
    "/continuity-issues/{issue_id}/events",
    response_model=list[ContinuityEventRead],
)
async def list_continuity_events(
    issue_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> list[ContinuityEventRead]:
    return await continuity_issues.list_issue_events(session, issue_id, project_id)


@router.post(
    "/continuity-issues/{issue_id}/status",
    response_model=ContinuityIssueRead,
)
async def change_continuity_status(
    issue_id: UUID,
    project_id: UUID,
    payload: ContinuityStatusChange,
    session: SessionDep,
) -> ContinuityIssueRead:
    row = await continuity_issues.change_issue_status(session, issue_id, project_id, payload)
    await session.commit()
    return row


@router.get(
    "/projects/{project_id}/artifacts",
    response_model=list[ArtifactStableRead],
)
async def list_artifacts(
    project_id: UUID,
    session: SessionDep,
) -> list[ArtifactStableRead]:
    return await artifacts.list_artifacts(session, project_id)


@router.post(
    "/projects/{project_id}/artifacts",
    response_model=ArtifactStableRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_artifact(
    project_id: UUID,
    payload: ArtifactCreate,
    session: SessionDep,
) -> ArtifactStableRead:
    row = await artifacts.create_artifact(session, project_id, payload)
    await session.commit()
    return row


@router.get("/artifacts/{artifact_id}", response_model=ArtifactStableRead)
async def get_artifact(
    artifact_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> ArtifactStableRead:
    artifact = await artifacts.get_artifact_or_404(session, artifact_id, project_id)
    return ArtifactStableRead.model_validate(artifact)


@router.get(
    "/artifacts/{artifact_id}/versions",
    response_model=list[ArtifactVersionRead],
)
async def list_artifact_versions(
    artifact_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> list[ArtifactVersionRead]:
    return await artifacts.list_artifact_versions(session, artifact_id, project_id)


@router.post(
    "/artifacts/{artifact_id}/versions",
    response_model=ArtifactVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_artifact_version(
    artifact_id: UUID,
    project_id: UUID,
    payload: ArtifactVersionCreate,
    session: SessionDep,
) -> ArtifactVersionRead:
    row = await artifacts.create_artifact_version(session, artifact_id, project_id, payload)
    await session.commit()
    return row


@router.get(
    "/artifact-versions/{version_id}",
    response_model=ArtifactVersionRead,
)
async def get_artifact_version(
    version_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> ArtifactVersionRead:
    version = await artifacts.get_artifact_version_or_404(session, version_id, project_id)
    return await artifacts.artifact_version_read(session, version)


@router.post(
    "/artifacts/{artifact_id}/versions/{version_id}/activate",
    response_model=ArtifactVersionRead,
)
async def activate_artifact_version(
    artifact_id: UUID,
    version_id: UUID,
    project_id: UUID,
    payload: VersionActivation,
    session: SessionDep,
) -> ArtifactVersionRead:
    row = await artifacts.activate_artifact_version(
        session, artifact_id, version_id, project_id, payload
    )
    await session.commit()
    return row


@router.get(
    "/artifact-versions/{version_id}/dependencies",
    response_model=list[ArtifactDependencyRead],
)
async def list_artifact_dependencies(
    version_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> list[ArtifactDependencyRead]:
    return await artifacts.list_dependencies(session, version_id, project_id)


@router.post(
    "/projects/{project_id}/artifact-dependency-edges",
    response_model=ArtifactDependencyRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_artifact_dependency(
    project_id: UUID,
    payload: ArtifactDependencyCreate,
    session: SessionDep,
) -> ArtifactDependencyRead:
    row = await artifacts.add_dependency(session, project_id, payload)
    await session.commit()
    return row


@router.post(
    "/projects/{project_id}/stale-propagation",
    response_model=list[ArtifactStableRead],
)
async def trigger_stale_propagation(
    project_id: UUID,
    payload: StaleTrigger,
    session: SessionDep,
) -> list[ArtifactStableRead]:
    rows = await artifacts.trigger_stale(session, project_id, payload)
    await session.commit()
    return rows


@router.post(
    "/artifacts/{artifact_id}/recalculate",
    response_model=ArtifactStableRead,
)
async def recalculate_artifact(
    artifact_id: UUID,
    project_id: UUID,
    payload: RecalculateArtifact,
    session: SessionDep,
) -> ArtifactStableRead:
    row = await artifacts.recalculate_artifact(session, artifact_id, project_id, payload)
    await session.commit()
    return row


@router.get(
    "/projects/{project_id}/reviews/search",
    response_model=list[ReviewDecisionRead],
    include_in_schema=False,
)
async def list_review_decisions_query(
    project_id: UUID,
    session: SessionDep,
    target_type: Annotated[str, Query(min_length=1, max_length=40)],
    target_id: Annotated[UUID, Query()],
) -> list[ReviewDecisionRead]:
    return await reviews.list_review_decisions(
        session, project_id, target_type=target_type, target_id=target_id
    )
