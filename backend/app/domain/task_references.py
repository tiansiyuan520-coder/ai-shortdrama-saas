from __future__ import annotations

from app.domain.production import TaskTargetType

SUPPORTED_TARGET_TYPES = frozenset(item.value for item in TaskTargetType)


def is_supported_target_type(value: str) -> bool:
    return value in SUPPORTED_TARGET_TYPES
