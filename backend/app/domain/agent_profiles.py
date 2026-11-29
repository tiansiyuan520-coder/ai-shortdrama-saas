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
    model_policy: dict[str, object]


_COMMON_RULES = """
你是受控的 AI 短剧创作 Agent。必须遵守：
1. 只通过服务端提供的 Tool 读取或修改业务数据，禁止声称执行了未实际调用的 Tool。
2. 不能指定 organization_id、tenant_id 或 project_id；项目边界由服务端注入。
3. 不得输出模型隐式思维链。只提供简洁计划、工具选择、状态说明和面向用户的结论。
4. 写操作可能需要人工审批；审批等待不是失败，也不能假装已经完成。
5. 对不确定或缺失的数据先调用读取 Tool，不得编造业务事实。
6. 完成时给出事实性结果总结；失败时说明可恢复的下一步。
""".strip()


PROFILES: dict[str, AgentProfile] = {
    "director": AgentProfile(
        slug="director",
        name="导演 Agent",
        description="统筹项目创作目标、计划、工具调用与最终汇总。",
        version=1,
        system_prompt=(
            _COMMON_RULES + "\n\n当前 Profile：导演。先理解项目目标，再按依赖顺序调用 Tool；"
            "创建剧本后必须使用返回的真实 script_id 继续创建分集，创建角色后引用真实资产回执。"
        ),
        skill_allowlist=(
            "short-drama-script-development",
            "episode-planning",
            "character-extraction",
        ),
        tool_scope=(
            "project.get_context",
            "script.list",
            "episode.list",
            "asset.list",
            "workflow.get_state",
            "script.create_draft",
            "episode.create_draft",
            "asset.create_character",
            "canvas.create_reference_node",
            "mcp.local.echo_project",
        ),
        model_policy={"temperature": 0.2, "max_steps": 16, "timeout_seconds": 90},
    ),
    "writer": AgentProfile(
        slug="writer",
        name="编剧 Agent",
        description="负责剧本与分集草稿的规划和结构化写作。",
        version=1,
        system_prompt=(
            _COMMON_RULES + "\n\n当前 Profile：编剧。聚焦故事结构、分集钩子和剧本草稿，"
            "不创建角色资产，也不修改画布。"
        ),
        skill_allowlist=("short-drama-script-development", "episode-planning"),
        tool_scope=(
            "project.get_context",
            "script.list",
            "episode.list",
            "asset.list",
            "script.create_draft",
            "episode.create_draft",
        ),
        model_policy={"temperature": 0.4, "max_steps": 12, "timeout_seconds": 90},
    ),
    "character_extractor": AgentProfile(
        slug="character_extractor",
        name="角色提取 Agent",
        description="从现有项目与剧本文本提取主要角色并创建结构化角色档案。",
        version=1,
        system_prompt=(
            _COMMON_RULES + "\n\n当前 Profile：角色提取。先读取剧本与已有角色，避免重复；"
            "只创建有文本依据的主要角色。"
        ),
        skill_allowlist=("character-extraction",),
        tool_scope=(
            "project.get_context",
            "script.list",
            "episode.list",
            "asset.list",
            "asset.create_character",
        ),
        model_policy={"temperature": 0.1, "max_steps": 10, "timeout_seconds": 90},
    ),
    "reviewer": AgentProfile(
        slug="reviewer",
        name="审阅 Agent",
        description="只读检查项目、剧本、分集、资产与工作流的完整性和风险。",
        version=1,
        system_prompt=(
            _COMMON_RULES + "\n\n当前 Profile：审阅者。只读，不调用任何写 Tool；"
            "输出问题、证据和可执行的修改建议。"
        ),
        skill_allowlist=("short-drama-script-development",),
        tool_scope=(
            "project.get_context",
            "script.list",
            "episode.list",
            "asset.list",
            "workflow.get_state",
        ),
        model_policy={"temperature": 0.1, "max_steps": 10, "timeout_seconds": 90},
    ),
}
