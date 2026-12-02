from collections.abc import Awaitable, Callable
from typing import Any, Protocol

from app.schemas.agent import AgentRuntimeResult


class AgentRuntimePort(Protocol):
    async def decide(
        self,
        request: "AgentRuntimeRequest",
        *,
        cancellation: "CancellationSignal",
        event_handler: Callable[[str, dict[str, Any]], Awaitable[None]] | None = None,
    ) -> AgentRuntimeResult: ...


class CancellationSignal(Protocol):
    def is_cancelled(self) -> bool: ...


class AgentRuntimeRequest(Protocol):
    goal: str
    system_prompt: str
    profile_slug: str
    project_context: dict[str, Any]
    selected_skills: list[dict[str, Any]]
    available_tools: list[dict[str, Any]]
    conversation: list[dict[str, Any]]
    prior_results: list[dict[str, Any]]
    model_policy: dict[str, Any]
    remaining_budget_tokens: int


RUN_TRANSITIONS: dict[str, frozenset[str]] = {
    "queued": frozenset({"planning", "running", "failed", "cancelled"}),
    "planning": frozenset({"running", "failed", "cancelled"}),
    "running": frozenset(
        {"queued", "waiting_approval", "waiting_user", "completed", "failed", "cancelled"}
    ),
    "waiting_approval": frozenset({"queued", "failed", "cancelled"}),
    "waiting_user": frozenset({"queued", "failed", "cancelled"}),
    "completed": frozenset(),
    "failed": frozenset(),
    "cancelled": frozenset(),
}

STEP_TRANSITIONS: dict[str, frozenset[str]] = {
    "pending": frozenset({"running", "failed", "skipped", "cancelled"}),
    "running": frozenset({"succeeded", "failed", "cancelled"}),
    "succeeded": frozenset(),
    "failed": frozenset(),
    "skipped": frozenset(),
    "cancelled": frozenset(),
}


class InvalidStateTransition(ValueError):
    def __init__(self, entity: str, current: str, target: str) -> None:
        super().__init__(f"invalid {entity} transition: {current} -> {target}")
        self.entity = entity
        self.current = current
        self.target = target


def validate_run_transition(current: str, target: str) -> None:
    if target not in RUN_TRANSITIONS.get(current, frozenset()):
        raise InvalidStateTransition("agent run", current, target)


def validate_step_transition(current: str, target: str) -> None:
    if target not in STEP_TRANSITIONS.get(current, frozenset()):
        raise InvalidStateTransition("agent step", current, target)
