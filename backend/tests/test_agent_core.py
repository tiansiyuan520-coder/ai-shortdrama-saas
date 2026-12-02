import asyncio
from typing import Any, cast

import pytest
from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.models.test import TestModel

import app.infrastructure.pydantic_ai_runtime as runtime_module
from app.application.agent_policy import PolicyGate
from app.application.agent_tools import (
    RegisteredTool,
    ToolContext,
    ToolExecutionError,
    ToolRegistry,
)
from app.core.config import Settings
from app.domain.agent_profiles import PROFILES, scoped_tool_scope
from app.domain.agent_runtime import InvalidStateTransition, validate_run_transition
from app.infrastructure.agent_mcp import mcp_test_worker
from app.infrastructure.agent_skills import SkillRegistry
from app.infrastructure.pydantic_ai_runtime import (
    AgentRuntimeError,
    AgentRuntimePayload,
    PydanticAIRuntimeAdapter,
)
from app.schemas.agent import AgentDecision, ToolManifestRead


def test_agent_run_state_machine_rejects_terminal_and_backward_transitions() -> None:
    validate_run_transition("queued", "planning")
    validate_run_transition("running", "waiting_approval")
    validate_run_transition("waiting_approval", "queued")
    with pytest.raises(InvalidStateTransition):
        validate_run_transition("completed", "running")
    with pytest.raises(InvalidStateTransition):
        validate_run_transition("planning", "queued")


def test_tool_manifests_and_argument_validation_are_server_owned() -> None:
    registry = ToolRegistry(Settings(environment="test"))
    manifests = registry.list_manifests()
    assert {item.tool_id for item in manifests} == {
        "project.get_context",
        "script.list",
        "episode.list",
        "asset.list",
        "workflow.get_state",
        "script.create_draft",
        "episode.create_draft",
        "asset.create_character",
        "canvas.get_state",
        "canvas.list_nodes",
        "canvas.get_node",
        "canvas.get_node_outputs",
        "canvas.get_edges",
        "canvas.create_reference_node",
        "canvas.move_nodes",
        "canvas.arrange_canvas",
        "media.plan_canvas_generation",
        "media.request_canvas_image",
        "media.request_canvas_video",
        "mcp.local.echo_project",
        "production.get_context",
        "production.create_storyboard_bundle",
        "anime.create_character_design",
        "motion_comic.create_panel",
        "motion_comic.create_sequence",
        "story_bible.create_version",
        "character_bible.create_version",
        "character_relationship.create_version",
        "episode_outline.create_version",
        "script.parse_draft.create",
        "structured_script.create_from_parse_draft",
        "continuity.scan",
        "continuity.create_issue",
        "professional_assets.live_action_character_profile",
        "professional_assets.anime_character_design",
        "professional_assets.motion_comic_panel",
        "prompt.create_version",
        "review.approve_and_lock",
        "artifact.record_version",
        "production.schedule_checks",
        "production.get_task_status",
    }
    write_manifest = next(item for item in manifests if item.tool_id == "script.create_draft")
    assert write_manifest.approval_policy == "always"
    assert write_manifest.idempotency == "required"
    for tool_id in ("media.request_canvas_image", "media.request_canvas_video"):
        media_manifest = next(item for item in manifests if item.tool_id == tool_id)
        assert media_manifest.approval_policy == "always"
        assert media_manifest.idempotency == "required"
        assert media_manifest.risk_level == "high"
        assert "provider_key" not in media_manifest.input_schema["properties"]
        assert "api_key" not in media_manifest.input_schema["properties"]

    with pytest.raises(ToolExecutionError) as unknown:
        registry.resolve("shell.execute", 1)
    assert unknown.value.code == "TOOL_NOT_REGISTERED"
    with pytest.raises(ToolExecutionError):
        registry.resolve("sql.query", 1)

    with pytest.raises(ToolExecutionError) as invalid:
        registry.validate_arguments(
            "script.create_draft",
            1,
            {"title": "", "project_id": "00000000-0000-0000-0000-000000000002"},
        )
    assert invalid.value.code == "TOOL_ARGUMENT_INVALID"


def test_profile_tool_scopes_enforce_production_boundaries() -> None:
    writer_scope = set(PROFILES["writer"].tool_scope)
    reviewer_scope = set(PROFILES["reviewer"].tool_scope)
    visual_scope = set(PROFILES["visual_director"].tool_scope)
    assert "review.approve_and_lock" not in writer_scope
    assert "prompt.create_version" not in reviewer_scope
    assert "production.create_storyboard_bundle" not in reviewer_scope
    assert "motion_comic.create_panel" in visual_scope
    assert "motion_comic.create_sequence" in visual_scope
    assert "ANIME_3D" not in PROFILES["visual_director"].supported_production_types
    canvas_scope = set(scoped_tool_scope(PROFILES["director"], {"CANVAS"}))
    assert "canvas.move_nodes" in canvas_scope
    assert "media.request_canvas_image" in canvas_scope
    assert "script.create_draft" not in canvas_scope
    assert "review.approve_and_lock" not in canvas_scope


def test_policy_denies_identity_override_and_dangerous_categories() -> None:
    registry = ToolRegistry(Settings(environment="test"))
    policy = PolicyGate()
    context = ToolContext(
        session=cast(Any, None),
        settings=Settings(environment="test"),
        organization_id=cast(Any, "org"),
        project_id=cast(Any, "project"),
        run_id=cast(Any, "run"),
        session_id=cast(Any, "session"),
        user_ref="test-user",
        profile_slug="director",
    )
    read_tool = registry.resolve("project.get_context", 1)
    write_tool = registry.resolve("script.create_draft", 1)
    assert policy.authorize(read_tool, context, {}).outcome == "allow"
    assert policy.authorize(write_tool, context, {"title": "测试"}).outcome == "approval"
    denied = policy.authorize(write_tool, context, {"project_id": "other"})
    assert denied.outcome == "deny"
    denied_path = policy.authorize(write_tool, context, {"path": "../../etc/passwd"})
    assert denied_path.outcome == "deny"
    domain_secret = policy.authorize(
        write_tool,
        context,
        {"version": {"secret": "角色尚未公开的剧情秘密"}},
    )
    assert domain_secret.outcome == "approval"


def test_skill_registry_loads_three_immutable_packages_on_demand() -> None:
    registry = SkillRegistry()
    catalog = {item.skill_id: item for item in registry.list_catalog()}
    assert set(catalog) == {
        "short-drama-script-development",
        "episode-planning",
        "character-extraction",
    }
    loaded = registry.load("character-extraction")
    assert "最小证据" in loaded.references["references/evidence.md"]
    assert len(loaded.content_digest) == 64
    assert len(catalog["character-extraction"].content_digest) == 64


def test_pydantic_ai_structured_output_poc_and_missing_provider_error() -> None:
    class Output(BaseModel):
        answer: str

    result = Agent(
        TestModel(custom_output_args={"answer": "poc-ok"}),
        output_type=Output,
    ).run_sync("poc")
    assert result.output.answer == "poc-ok"
    assert result.usage.input_tokens > 0

    adapter = PydanticAIRuntimeAdapter(
        Settings(environment="test", agent_model="", agent_api_key="")
    )
    with pytest.raises(AgentRuntimeError) as missing:
        asyncio.run(
            adapter.decide(
                request=AgentRuntimePayload(
                    goal="test",
                    system_prompt="test",
                    profile_slug="director",
                    project_context={},
                    selected_skills=[],
                    available_tools=[],
                    conversation=[],
                    prior_results=[],
                    model_policy={"timeout_seconds": 1},
                    remaining_budget_tokens=100,
                ),
                cancellation=cast(
                    Any,
                    type("Signal", (), {"is_cancelled": lambda _self: False})(),
                ),
            )
        )
    assert missing.value.code == "MODEL_PROVIDER_NOT_CONFIGURED"


def test_secret_configuration_is_masked() -> None:
    sentinel = "never-print-this-secret"
    settings = Settings(environment="test", agent_model="test-model", agent_api_key=sentinel)
    assert sentinel not in repr(settings)
    assert settings.agent_provider_configured is True


def test_deepseek_provider_selection_and_structured_output_thinking_flag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    selected: dict[str, object] = {}

    class FakeDeepSeekProvider:
        def __init__(self, *, api_key: str, base_url: str | None) -> None:
            selected["provider"] = "deepseek"
            selected["api_key_present"] = bool(api_key)
            selected["base_url"] = base_url

    class FakeOpenAIProvider:
        def __init__(self, *, api_key: str, base_url: str | None) -> None:
            selected["provider"] = "openai"

    class FakeModel:
        def __init__(self, model_name: str, *, provider: object) -> None:
            selected["model_name"] = model_name
            selected["model_provider"] = provider

    monkeypatch.setattr(runtime_module, "DeepSeekProvider", FakeDeepSeekProvider)
    monkeypatch.setattr(runtime_module, "OpenAIProvider", FakeOpenAIProvider)
    monkeypatch.setattr(runtime_module, "OpenAIChatModel", FakeModel)

    adapter = PydanticAIRuntimeAdapter(
        Settings(
            environment="test",
            agent_provider="deepseek",
            agent_model="deepseek-flash",
            agent_base_url="https://api.deepseek.com",
            agent_api_key="unit-test-secret",
            agent_thinking_enabled=False,
        )
    )
    adapter._build_model()
    assert selected["provider"] == "deepseek"
    assert selected["api_key_present"] is True
    assert selected["base_url"] == "https://api.deepseek.com"
    assert selected["model_name"] == "deepseek-flash"
    request = AgentRuntimePayload(
        goal="connectivity",
        system_prompt="test",
        profile_slug="director",
        project_context={},
        selected_skills=[],
        available_tools=[],
        conversation=[],
        prior_results=[],
        model_policy={"temperature": 0.2},
        remaining_budget_tokens=100,
    )
    assert adapter._runtime_model_settings(request)["thinking"] is False


def test_openai_compatible_provider_selection(monkeypatch: pytest.MonkeyPatch) -> None:
    selected: dict[str, object] = {}

    class FakeOpenAIProvider:
        def __init__(self, *, api_key: str, base_url: str | None) -> None:
            selected["provider"] = "openai"
            selected["base_url"] = base_url

    class FakeModel:
        def __init__(self, model_name: str, *, provider: object) -> None:
            selected["model_name"] = model_name
            selected["model_provider"] = provider

    monkeypatch.setattr(runtime_module, "OpenAIProvider", FakeOpenAIProvider)
    monkeypatch.setattr(runtime_module, "OpenAIChatModel", FakeModel)
    adapter = PydanticAIRuntimeAdapter(
        Settings(
            environment="test",
            agent_provider="openai-compatible",
            agent_model="compatible-model",
            agent_base_url="https://compatible.example/v1",
            agent_api_key="unit-test-secret",
        )
    )
    adapter._build_model()
    assert selected["provider"] == "openai"
    assert selected["base_url"] == "https://compatible.example/v1"
    request = AgentRuntimePayload(
        goal="connectivity",
        system_prompt="test",
        profile_slug="director",
        project_context={},
        selected_skills=[],
        available_tools=[],
        conversation=[],
        prior_results=[],
        model_policy={},
        remaining_budget_tokens=100,
    )
    assert "thinking" not in adapter._runtime_model_settings(request)


def test_runtime_revalidates_immutable_model_snapshot_before_provider_call() -> None:
    adapter = PydanticAIRuntimeAdapter(
        Settings(
            environment="test",
            agent_provider="deepseek",
            agent_model="deepseek-flash",
            agent_api_key="unit-test-secret",
            agent_thinking_enabled=True,
        )
    )
    request = AgentRuntimePayload(
        goal="读取当前镜头",
        system_prompt="test",
        profile_slug="director",
        project_context={"canvas": {"id": "canvas-1", "revision": 3}},
        selected_skills=[],
        available_tools=[],
        conversation=[],
        prior_results=[],
        model_policy={
            "provider": "deepseek",
            "model": "old-disabled-model",
            "thinking_enabled": True,
        },
        remaining_budget_tokens=100,
    )
    with pytest.raises(AgentRuntimeError) as mismatch:
        asyncio.run(
            adapter.decide(
                request=request,
                cancellation=cast(
                    Any,
                    type("Signal", (), {"is_cancelled": lambda _self: False})(),
                ),
            )
        )
    assert mismatch.value.code == "AGENT_MODEL_SNAPSHOT_MISMATCH"
    assert "canvas-1" in adapter._prompt(request)


async def test_real_local_mcp_discovery_and_call_through_isolated_worker() -> None:
    result = await mcp_test_worker(
        server_ref="app.agent.mcp_test_server",
        allowed_tools=["echo_project"],
        timeout_seconds=20,
        call_tool="echo_project",
        call_arguments={"project_name": "mcp-worker-test"},
    )
    assert result.connected is True
    assert "echo_project" in result.tools
    assert "mcp-worker-test" in str(result.call_result)


def test_agent_decision_cannot_be_empty_completion() -> None:
    with pytest.raises(ValueError):
        AgentDecision(kind="complete", message="")


async def test_tool_timeout_and_failure_mapping() -> None:
    class SlowInput(BaseModel):
        pass

    registry = ToolRegistry(Settings(environment="test"))

    async def timeout_handler(_context: ToolContext, _payload: BaseModel) -> dict[str, Any]:
        await asyncio.sleep(0.1)
        return {}

    async def failure_handler(_context: ToolContext, _payload: BaseModel) -> dict[str, Any]:
        raise ValueError("boom")

    for tool_id, handler in (("test.timeout", timeout_handler), ("test.failure", failure_handler)):
        registry._tools[tool_id] = RegisteredTool(
            manifest=ToolManifestRead(
                tool_id=tool_id,
                version=1,
                name=tool_id,
                description=tool_id,
                category="read",
                input_schema=SlowInput.model_json_schema(),
                output_schema={"type": "object"},
                required_scopes=["test:read"],
                risk_level="low",
                approval_policy="never",
                timeout_seconds=0.02,
                retry_policy={"max_retries": 0},
                idempotency="none",
                execution_mode="in_process",
                audit_level="basic",
                enabled=True,
            ),
            input_model=SlowInput,
            handler=handler,
        )

    context = cast(
        ToolContext,
        type(
            "Context",
            (),
            {"settings": Settings(environment="test"), "session": None},
        )(),
    )
    with pytest.raises(ToolExecutionError) as timeout:
        await registry.invoke("test.timeout", 1, {}, context)
    assert timeout.value.code == "TOOL_TIMEOUT"
    with pytest.raises(ToolExecutionError) as failure:
        await registry.invoke("test.failure", 1, {}, context)
    assert failure.value.code == "TOOL_EXECUTION_FAILED"
