from __future__ import annotations

from enum import StrEnum


class ProductionType(StrEnum):
    LIVE_ACTION = "LIVE_ACTION"
    ANIME_2D = "ANIME_2D"
    ANIME_3D = "ANIME_3D"
    MOTION_COMIC = "MOTION_COMIC"
    UNSPECIFIED = "UNSPECIFIED"


class GenerationRoute(StrEnum):
    UNSPECIFIED = "UNSPECIFIED"
    STORYBOARD = "STORYBOARD"
    REFERENCE_VIDEO = "REFERENCE_VIDEO"


class CapabilityStatus(StrEnum):
    READY = "READY"
    SCHEMA_ONLY = "SCHEMA_ONLY"
    UNAVAILABLE = "UNAVAILABLE"


class ProductionProfileStatus(StrEnum):
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    BLOCKED = "BLOCKED"
    ARCHIVED = "ARCHIVED"


class ProductionTaskStatus(StrEnum):
    CREATED = "CREATED"
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    WAITING_INPUT = "WAITING_INPUT"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    BLOCKED = "BLOCKED"


class ProductionAttemptStatus(StrEnum):
    CREATED = "CREATED"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class TaskDependencyType(StrEnum):
    FINISH_TO_START = "FINISH_TO_START"
    INPUT_VERSION = "INPUT_VERSION"
    APPROVAL = "APPROVAL"


class TaskBlockerStatus(StrEnum):
    ACTIVE = "ACTIVE"
    RELEASED = "RELEASED"


class DataOrigin(StrEnum):
    USER = "USER"
    AGENT = "AGENT"
    IMPORT = "IMPORT"


class TaskTargetType(StrEnum):
    PROJECT = "PROJECT"
    SCRIPT = "SCRIPT"
    EPISODE = "EPISODE"
    ASSET = "ASSET"
    WORKFLOW = "WORKFLOW"
    STRUCTURED_SCRIPT_VERSION = "STRUCTURED_SCRIPT_VERSION"
    ASSET_VERSION = "ASSET_VERSION"
    ASSET_VARIANT_VERSION = "ASSET_VARIANT_VERSION"
    CHARACTER_STATE_VERSION = "CHARACTER_STATE_VERSION"
    CHARACTER_OUTFIT_VERSION = "CHARACTER_OUTFIT_VERSION"
    SCENE_VERSION = "SCENE_VERSION"
    SHOT_VERSION = "SHOT_VERSION"
    STORYBOARD_VERSION = "STORYBOARD_VERSION"
    PROMPT = "PROMPT"
    PROMPT_VERSION = "PROMPT_VERSION"
    ARTIFACT = "ARTIFACT"
    PRODUCTION_ARTIFACT_VERSION = "PRODUCTION_ARTIFACT_VERSION"
    VERSION_LOCK = "VERSION_LOCK"


class AgentTaskRelation(StrEnum):
    CREATED = "CREATED"
    CONTROLS = "CONTROLS"
    REPORTED_BY = "REPORTED_BY"


TASK_TYPES = frozenset(
    {
        "GENERIC",
        "PROMPT_VALIDATE",
        "STALE_PROPAGATE",
        "ARTIFACT_RECURRENCY_CHECK",
        "GOVERNANCE_VALIDATE",
        "MEDIA_IMAGE_GENERATE",
        "MEDIA_VIDEO_GENERATE",
    }
)

PRODUCTION_EXECUTOR_TASK_TYPES = frozenset(
    {
        "PROMPT_VALIDATE",
        "STALE_PROPAGATE",
        "ARTIFACT_RECURRENCY_CHECK",
        "GOVERNANCE_VALIDATE",
        "MEDIA_IMAGE_GENERATE",
        "MEDIA_VIDEO_GENERATE",
    }
)

TASK_TRANSITIONS: dict[ProductionTaskStatus, frozenset[ProductionTaskStatus]] = {
    ProductionTaskStatus.CREATED: frozenset(
        {
            ProductionTaskStatus.QUEUED,
            ProductionTaskStatus.CANCELLED,
            ProductionTaskStatus.BLOCKED,
        }
    ),
    ProductionTaskStatus.QUEUED: frozenset(
        {
            ProductionTaskStatus.RUNNING,
            ProductionTaskStatus.FAILED,
            ProductionTaskStatus.CANCELLED,
            ProductionTaskStatus.BLOCKED,
        }
    ),
    ProductionTaskStatus.RUNNING: frozenset(
        {
            ProductionTaskStatus.WAITING_INPUT,
            ProductionTaskStatus.WAITING_APPROVAL,
            ProductionTaskStatus.QUEUED,
            ProductionTaskStatus.SUCCEEDED,
            ProductionTaskStatus.FAILED,
            ProductionTaskStatus.CANCELLED,
        }
    ),
    ProductionTaskStatus.WAITING_INPUT: frozenset(
        {
            ProductionTaskStatus.RUNNING,
            ProductionTaskStatus.FAILED,
            ProductionTaskStatus.CANCELLED,
        }
    ),
    ProductionTaskStatus.WAITING_APPROVAL: frozenset(
        {
            ProductionTaskStatus.RUNNING,
            ProductionTaskStatus.FAILED,
            ProductionTaskStatus.CANCELLED,
        }
    ),
    ProductionTaskStatus.FAILED: frozenset(
        {ProductionTaskStatus.QUEUED, ProductionTaskStatus.CANCELLED}
    ),
    ProductionTaskStatus.BLOCKED: frozenset(
        {
            ProductionTaskStatus.QUEUED,
            ProductionTaskStatus.FAILED,
            ProductionTaskStatus.CANCELLED,
        }
    ),
    ProductionTaskStatus.SUCCEEDED: frozenset(),
    ProductionTaskStatus.CANCELLED: frozenset(),
}

TERMINAL_TASK_STATUSES = frozenset({ProductionTaskStatus.SUCCEEDED, ProductionTaskStatus.CANCELLED})


def validate_task_transition(
    current: str | ProductionTaskStatus,
    target: str | ProductionTaskStatus,
) -> None:
    current_status = ProductionTaskStatus(current)
    target_status = ProductionTaskStatus(target)
    if target_status not in TASK_TRANSITIONS[current_status]:
        raise ValueError(
            f"Invalid task transition: {current_status.value} -> {target_status.value}"
        )
