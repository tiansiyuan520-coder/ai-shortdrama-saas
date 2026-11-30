import pytest

from app.domain.production import ProductionTaskStatus, validate_task_transition


def test_task_transition_policy_rejects_skips() -> None:
    with pytest.raises(ValueError):
        validate_task_transition(
            ProductionTaskStatus.CREATED,
            ProductionTaskStatus.SUCCEEDED,
        )
    with pytest.raises(ValueError):
        validate_task_transition(
            ProductionTaskStatus.SUCCEEDED,
            ProductionTaskStatus.QUEUED,
        )


def test_task_transition_policy_allows_documented_paths() -> None:
    validate_task_transition(ProductionTaskStatus.CREATED, ProductionTaskStatus.QUEUED)
    validate_task_transition(ProductionTaskStatus.QUEUED, ProductionTaskStatus.RUNNING)
    validate_task_transition(ProductionTaskStatus.RUNNING, ProductionTaskStatus.FAILED)
    validate_task_transition(ProductionTaskStatus.FAILED, ProductionTaskStatus.QUEUED)
    validate_task_transition(ProductionTaskStatus.RUNNING, ProductionTaskStatus.CANCELLED)
