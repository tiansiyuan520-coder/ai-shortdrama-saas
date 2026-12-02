from dataclasses import dataclass


@dataclass(frozen=True)
class AgentProfile:
    slug: str
    name: str
    description: str
    version: int
    system_prompt: str
    skill_allowlist: tuple[str, ...]
    tool_scope: tuple[str, ...]
    supported_production_types: tuple[str, ...]
    capability_policy: str
    model_policy: dict[str, object]


_COMMON_RULES = """
你是受控的 AI 短剧创作 Agent。必须遵守：
1. 只通过服务端提供的 Tool 读取或修改业务数据，禁止声称执行了未实际调用的 Tool。
2. 不能指定 organization_id、tenant_id 或 project_id；项目边界由服务端注入。
3. 不得输出模型隐式思维链。只提供简洁计划、工具选择、状态说明和面向用户的结论。
4. 写操作可能需要人工审批；审批等待不是失败，也不能假装已经完成。
5. 对不确定或缺失的数据先调用 production.get_context，不得编造对象 ID、版本 ID 或业务事实。
6. ANIME_3D 只允许历史结构读取，不得创建 3D 资产、Rig、材质、镜头、Prompt 或生产任务。
7. 图片/视频只能经服务端媒体生成 Tool 与现有 Job/Task 链路创建；
   先读取生成计划，再等待人工审批。不得声称未完成的 Job 已生成，
   不得把 SIMULATED 结果称为真实模型成功，禁止调用 GPU、ComfyUI 或 FFmpeg。
8. 完成时给出事实性结果总结；失败时说明可恢复的下一步。
""".strip()


_PRODUCTION_READ_SCOPE = (
    "project.get_context",
    "production.get_context",
    "production.get_task_status",
    "script.list",
    "episode.list",
    "asset.list",
    "workflow.get_state",
    "canvas.get_state",
    "canvas.list_nodes",
    "canvas.get_node",
    "canvas.get_node_outputs",
    "canvas.get_edges",
    "media.plan_canvas_generation",
)

_PRODUCTION_WRITE_SCOPE = (
    "production.create_storyboard_bundle",
    "prompt.create_version",
    "review.approve_and_lock",
    "artifact.record_version",
    "production.schedule_checks",
    "canvas.create_reference_node",
    "canvas.move_nodes",
    "canvas.arrange_canvas",
    "media.request_canvas_image",
    "media.request_canvas_video",
)

_CONTENT_WRITE_SCOPE = (
    "story_bible.create_version",
    "character_bible.create_version",
    "character_relationship.create_version",
    "episode_outline.create_version",
    "script.parse_draft.create",
    "structured_script.create_from_parse_draft",
    "continuity.scan",
    "continuity.create_issue",
)

CANVAS_V1_TOOL_SCOPE = frozenset(
    {
        "project.get_context",
        "production.get_context",
        "production.get_task_status",
        "script.list",
        "episode.list",
        "asset.list",
        "workflow.get_state",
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
    }
)


def scoped_tool_scope(
    profile: AgentProfile,
    context_types: set[str] | frozenset[str],
) -> tuple[str, ...]:
    if context_types & {"CANVAS", "CANVAS_NODE"}:
        return tuple(tool_id for tool_id in profile.tool_scope if tool_id in CANVAS_V1_TOOL_SCOPE)
    return profile.tool_scope


PROFILES: dict[str, AgentProfile] = {
    "director": AgentProfile(
        slug="director",
        name="导演工作模式",
        description="统筹单集制作计划、场景镜头、提示词、审核、任务与产物引用。",
        version=3,
        system_prompt=(
            _COMMON_RULES
            + "\n\n当前工作模式：导演。先读取 production.get_context，再按真实 ID 创建故事板、"
            "Prompt、审核锁、Artifact、ProductionTask 和 Canvas 引用节点。每次写操作等待人工审批。"
        ),
        skill_allowlist=(
            "short-drama-script-development",
            "episode-planning",
            "character-extraction",
        ),
        tool_scope=(
            *_PRODUCTION_READ_SCOPE,
            "script.create_draft",
            "episode.create_draft",
            "asset.create_character",
            "mcp.local.echo_project",
            *_CONTENT_WRITE_SCOPE,
            *_PRODUCTION_WRITE_SCOPE,
        ),
        supported_production_types=("LIVE_ACTION", "ANIME_2D", "MOTION_COMIC"),
        capability_policy="ANIME_3D_SCHEMA_ONLY_READ",
        model_policy={"temperature": 0.2, "max_steps": 20, "timeout_seconds": 120},
    ),
    "writer": AgentProfile(
        slug="writer",
        name="编剧工作模式",
        description="基于真实分集与资产上下文，产出故事结构、场景事件、镜头意图和 Prompt 文本。",
        version=3,
        system_prompt=(
            _COMMON_RULES
            + "\n\n当前工作模式：编剧。聚焦单集叙事结构、场景、事件、镜头动作和 Prompt；"
            "不要虚构资产版本，不替代导演提交审核锁。"
        ),
        skill_allowlist=("short-drama-script-development", "episode-planning"),
        tool_scope=(
            *_PRODUCTION_READ_SCOPE,
            "script.create_draft",
            "episode.create_draft",
            "production.create_storyboard_bundle",
            "prompt.create_version",
            *_CONTENT_WRITE_SCOPE,
        ),
        supported_production_types=("LIVE_ACTION", "ANIME_2D", "MOTION_COMIC"),
        capability_policy="ANIME_3D_SCHEMA_ONLY_READ",
        model_policy={"temperature": 0.4, "max_steps": 16, "timeout_seconds": 120},
    ),
    "visual_director": AgentProfile(
        slug="visual_director",
        name="视觉导演工作模式",
        description="负责真人、2D 动漫、动态漫的镜头结构、专业设计引用、提示词与画布任务投影。",
        version=3,
        system_prompt=(
            _COMMON_RULES + "\n\n当前工作模式：视觉导演。严格按照 production_type 工作："
            "LIVE_ACTION 使用真人资产；ANIME_2D 使用角色设计与三视图；"
            "MOTION_COMIC 只创建最小 Panel 与 Sequence。ANIME_3D 返回不可用，不得写入。"
        ),
        skill_allowlist=("episode-planning", "character-extraction"),
        tool_scope=(
            *_PRODUCTION_READ_SCOPE,
            "asset.create_character",
            "production.create_storyboard_bundle",
            "anime.create_character_design",
            "motion_comic.create_panel",
            "motion_comic.create_sequence",
            "professional_assets.live_action_character_profile",
            "professional_assets.anime_character_design",
            "professional_assets.motion_comic_panel",
            "story_bible.create_version",
            "character_bible.create_version",
            "character_relationship.create_version",
            "episode_outline.create_version",
            "script.parse_draft.create",
            "structured_script.create_from_parse_draft",
            "continuity.scan",
            "continuity.create_issue",
            "prompt.create_version",
            "review.approve_and_lock",
            "artifact.record_version",
            "production.schedule_checks",
            "canvas.create_reference_node",
            "canvas.move_nodes",
            "canvas.arrange_canvas",
            "media.request_canvas_image",
            "media.request_canvas_video",
        ),
        supported_production_types=("LIVE_ACTION", "ANIME_2D", "MOTION_COMIC"),
        capability_policy="ANIME_3D_SCHEMA_ONLY_READ",
        model_policy={"temperature": 0.25, "max_steps": 20, "timeout_seconds": 120},
    ),
    "reviewer": AgentProfile(
        slug="reviewer",
        name="审核工作模式",
        description="读取生产上下文、检查 Prompt/镜头/分集依据，并提交真实审核决定与受控锁。",
        version=2,
        system_prompt=(
            _COMMON_RULES
            + "\n\n当前工作模式：审核者。先读取 production.get_context 和真实版本摘要；"
            "只审核明确目标版本，不修改镜头、Prompt 正文或任务状态。"
        ),
        skill_allowlist=("short-drama-script-development",),
        tool_scope=(
            *_PRODUCTION_READ_SCOPE,
            "review.approve_and_lock",
            "continuity.scan",
            "continuity.create_issue",
        ),
        supported_production_types=("LIVE_ACTION", "ANIME_2D", "MOTION_COMIC"),
        capability_policy="ANIME_3D_SCHEMA_ONLY_READ",
        model_policy={"temperature": 0.1, "max_steps": 12, "timeout_seconds": 120},
    ),
}
