from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.production import (
    CapabilityStatus,
    DataOrigin,
    GenerationRoute,
    ProductionAttemptStatus,
    ProductionProfileStatus,
    ProductionTaskStatus,
    ProductionType,
    TaskBlockerStatus,
    TaskDependencyType,
    TaskTargetType,
)
from app.domain.version_contract import canonical_json

NON_NULL_PROFILE_PATCH_FIELDS = (
    "production_type",
    "generation_route",
    "capability_status",
    "target_platform",
    "aspect_ratio",
    "default_language",
    "delivery_config",
    "production_spec_version",
    "status",
)


class ProductionModel(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )


class ProductionProfileUpdate(ProductionModel):
    base_revision: int = Field(ge=1)
    production_type: ProductionType | None = None
    generation_route: GenerationRoute | None = None
    capability_status: CapabilityStatus | None = None
    target_platform: str | None = Field(default=None, max_length=120)
    aspect_ratio: str | None = Field(default=None, min_length=1, max_length=20)
    default_language: str | None = Field(default=None, min_length=2, max_length=20)
    delivery_config: dict[str, Any] | None = None
    production_spec_version: int | None = Field(default=None, ge=1)
    status: ProductionProfileStatus | None = None

    @field_validator("delivery_config")
    @classmethod
    def validate_delivery_config(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        if value is None:
            return value
        schema_version = value.get("schema_version")
        if not isinstance(schema_version, int) or isinstance(schema_version, bool):
            raise ValueError("delivery_config.schema_version 必须为正整数")
        if schema_version < 1:
            raise ValueError("delivery_config.schema_version 必须为正整数")
        if len(canonical_json(value).encode("utf-8")) > 16_384:
            raise ValueError("delivery_config 超过 16384 字节上限")
        return value

    @model_validator(mode="after")
    def reject_explicit_nulls(self) -> ProductionProfileUpdate:
        explicit_nulls = [
            field
            for field in NON_NULL_PROFILE_PATCH_FIELDS
            if field in self.model_fields_set and getattr(self, field) is None
        ]
        if explicit_nulls:
            raise ValueError(f"以下字段不能显式传 null：{', '.join(explicit_nulls)}")
        return self

    @classmethod
    def __get_pydantic_json_schema__(
        cls,
        core_schema: Any,
        handler: Any,
    ) -> dict[str, Any]:
        schema = handler(core_schema)
        properties = schema.get("properties", {})
        for field in NON_NULL_PROFILE_PATCH_FIELDS:
            field_schema = properties.get(field)
            if not isinstance(field_schema, dict):
                continue
            alternatives = field_schema.get("anyOf")
            if not isinstance(alternatives, list):
                continue
            non_null = [
                alternative
                for alternative in alternatives
                if not (isinstance(alternative, dict) and alternative.get("type") == "null")
            ]
            if len(non_null) == 1:
                field_schema.pop("anyOf", None)
                field_schema.update(non_null[0])
            else:
                field_schema["anyOf"] = non_null
        return schema


class ProductionProfileRead(ProductionModel):
    id: UUID
    project_id: UUID
    production_type: ProductionType
    generation_route: GenerationRoute
    capability_status: CapabilityStatus
    target_platform: str
    aspect_ratio: str
    default_language: str
    delivery_config: dict[str, Any]
    production_spec_version: int
    revision: int
    status: ProductionProfileStatus
    created_at: datetime
    updated_at: datetime


class ProductionTaskCreate(ProductionModel):
    task_type: str = Field(default="GENERIC", min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=20_000)
    target_type: str = Field(min_length=1, max_length=40)
    target_id: UUID
    target_version_id: UUID | None = None
    priority: int = Field(default=50, ge=0, le=100)
    budget_limit_tokens: int = Field(default=0, ge=0, le=10_000_000)
    max_attempts: int | None = Field(default=None, ge=1, le=10)
    timeout_seconds: int | None = Field(default=None, ge=1, le=3600)
    available_at: datetime | None = None
    deadline_at: datetime | None = None


class ProductionTaskRead(ProductionModel):
    id: UUID
    project_id: UUID
    task_type: str
    title: str
    description: str
    target_type: TaskTargetType
    target_id: UUID
    target_version_id: UUID | None
    status: ProductionTaskStatus
    priority: int
    idempotency_key: str
    request_digest: str
    input_digest: str | None
    current_attempt_id: UUID | None
    budget_limit_tokens: int
    input_tokens: int
    output_tokens: int
    output_digest: str | None
    max_attempts: int
    timeout_seconds: int
    error_code: str | None
    error_summary: str | None
    blocked_reason: str | None
    cancel_requested_at: datetime | None
    data_origin: DataOrigin
    created_by: str
    available_at: datetime
    deadline_at: datetime | None
    started_at: datetime | None
    finished_at: datetime | None
    revision: int
    created_at: datetime
    updated_at: datetime


class ProductionTaskListRead(ProductionModel):
    items: list[ProductionTaskRead]
    total: int


class ProductionTaskEventRead(ProductionModel):
    id: UUID
    task_id: UUID
    seq: int
    event_type: str
    payload: dict[str, Any]
    actor_ref: str
    created_at: datetime


class TaskDependencyCreate(ProductionModel):
    depends_on_task_id: UUID
    dependency_type: TaskDependencyType = TaskDependencyType.FINISH_TO_START
    required: bool = True


class TaskRetryRequest(ProductionModel):
    deadline_at: datetime | None = None


class TaskRequeueRequest(ProductionModel):
    actor_ref: str = Field(default="development-user", min_length=1, max_length=120)
    reason: str = Field(min_length=1, max_length=500)


class TaskBlockerReleaseRequest(TaskRequeueRequest):
    pass


class ProductionTaskAttemptRead(ProductionModel):
    id: UUID
    task_id: UUID
    attempt_no: int
    status: ProductionAttemptStatus
    executor_key: str
    executor_version: int
    lease_expires_at: datetime | None
    heartbeat_at: datetime | None
    checkpoint_schema_version: int
    input_digest: str | None
    output_digest: str | None
    input_tokens: int
    output_tokens: int
    error_code: str | None
    error_summary: str | None
    cancel_requested_at: datetime | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ProductionTaskCheckpointRead(ProductionModel):
    id: UUID
    task_id: UUID
    attempt_id: UUID
    seq: int
    phase: str
    state: dict[str, Any]
    checkpoint_schema_version: int
    state_digest: str
    created_at: datetime


class ProductionTaskDependencyRead(ProductionModel):
    id: UUID
    project_id: UUID
    task_id: UUID
    depends_on_task_id: UUID
    dependency_type: TaskDependencyType
    required: bool
    created_at: datetime


class ProductionTaskBlockerRead(ProductionModel):
    id: UUID
    project_id: UUID
    task_id: UUID
    dependency_id: UUID
    blocker_type: TaskDependencyType
    blocked_by_task_id: UUID | None
    source_type: str | None
    source_id: UUID | None
    source_version_id: UUID | None
    reason: str
    status: TaskBlockerStatus
    computed_at: datetime
    released_at: datetime | None


class CanvasTaskProjectionRead(ProductionModel):
    node_id: UUID
    task_id: UUID
    task_type: str
    title: str
    status: ProductionTaskStatus
    latest_event_seq: int | None
    latest_event_type: str | None
    updated_at: datetime
    route: str


class CanvasTaskProjectionListRead(ProductionModel):
    items: list[CanvasTaskProjectionRead]
    total: int
