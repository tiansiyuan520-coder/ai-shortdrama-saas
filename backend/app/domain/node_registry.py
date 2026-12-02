from typing import Any

from app.schemas.workflows import (
    BusinessRefKind,
    NodeCategoryRead,
    NodeDataType,
    NodeDefinitionRead,
    PortDefinitionRead,
    PortDirection,
)

EMPTY_OBJECT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {},
    "additionalProperties": False,
}

CATEGORIES = (
    NodeCategoryRead(id="project", name="项目", description="项目级业务对象"),
    NodeCategoryRead(id="script", name="剧本", description="剧本与创作文本"),
    NodeCategoryRead(id="episode", name="分集", description="分集与单集结构"),
    NodeCategoryRead(id="character", name="角色", description="角色档案与参考"),
    NodeCategoryRead(id="scene", name="场景", description="场景档案与参考"),
    NodeCategoryRead(id="prop", name="道具", description="道具档案与连续性"),
    NodeCategoryRead(id="storyboard", name="分镜", description="镜头与分镜结构"),
    NodeCategoryRead(id="task", name="制作任务", description="只读 Production Task 状态"),
    NodeCategoryRead(id="media", name="素材", description="图片、视频、音频和文档"),
    NodeCategoryRead(id="text", name="文本", description="节点自有文本数据"),
    NodeCategoryRead(id="io", name="输入输出", description="工作流输入与输出契约"),
    NodeCategoryRead(id="image_generation", name="图片生成", description="预留图片生成能力"),
    NodeCategoryRead(id="video_generation", name="视频生成", description="预留视频生成能力"),
    NodeCategoryRead(id="audio_generation", name="音频生成", description="预留音频生成能力"),
    NodeCategoryRead(id="agent", name="Agent", description="预留 Agent 智能能力"),
    NodeCategoryRead(id="tool", name="工具", description="预留 Tool 与 MCP 能力"),
    NodeCategoryRead(
        id="workflow_control",
        name="工作流控制",
        description="显式控制流，不执行实际任务",
    ),
    NodeCategoryRead(
        id="video_composition",
        name="视频合成",
        description="预留时间线与成片能力",
    ),
)

DATA_TYPE_COMPATIBILITY: dict[NodeDataType, frozenset[NodeDataType]] = {
    "string": frozenset({"string"}),
    "number": frozenset({"number"}),
    "boolean": frozenset({"boolean"}),
    "object": frozenset({"object"}),
    "array": frozenset({"array"}),
    "image": frozenset({"image", "file", "media"}),
    "video": frozenset({"video", "file", "media"}),
    "audio": frozenset({"audio", "file", "media"}),
    "file": frozenset({"file", "media", "image", "video", "audio"}),
    "media": frozenset({"media", "file", "image", "video", "audio"}),
    "project": frozenset({"project"}),
    "script": frozenset({"script"}),
    "episode": frozenset({"episode"}),
    "character": frozenset({"character"}),
    "scene": frozenset({"scene"}),
    "prop": frozenset({"prop"}),
    "shot": frozenset({"shot"}),
    "storyboard": frozenset({"storyboard"}),
    "task": frozenset({"task"}),
}


def _port(
    port_id: str,
    name: str,
    direction: PortDirection,
    data_type: NodeDataType,
    *,
    required: bool = False,
    multiple: bool = False,
    description: str = "",
) -> PortDefinitionRead:
    return PortDefinitionRead(
        id=port_id,
        name=name,
        direction=direction,
        data_type=data_type,
        required=required,
        multiple=multiple,
        default=None,
        description=description,
        schema={},
    )


BUSINESS_NODE_CONFIG: tuple[
    tuple[str, str, str, str, str, BusinessRefKind, NodeDataType],
    ...,
] = (
    ("business.project", "项目", "project", "项目引用", "project", "project", "project"),
    ("business.script", "剧本", "script", "剧本引用", "script", "script", "script"),
    ("business.episode", "分集", "episode", "分集引用", "episode", "episode", "episode"),
    (
        "business.character",
        "角色",
        "character",
        "角色引用",
        "character",
        "character",
        "character",
    ),
    ("business.scene", "场景", "scene", "场景引用", "scene", "scene", "scene"),
    ("business.prop", "道具", "prop", "道具引用", "prop", "prop", "prop"),
    ("business.shot", "镜头", "storyboard", "镜头引用", "shot", "shot", "shot"),
    (
        "business.storyboard",
        "分镜",
        "storyboard",
        "分镜引用",
        "storyboard",
        "storyboard",
        "storyboard",
    ),
    ("business.media", "素材", "media", "素材引用", "media", "media", "media"),
    ("business.task", "制作任务", "task", "任务引用", "task", "task", "task"),
)

_NODE_DEFINITIONS: dict[str, NodeDefinitionRead] = {
    node_id: NodeDefinitionRead(
        id=node_id,
        name=name,
        category_id=category_id,
        description=description,
        icon=icon,
        version=1,
        inputs=[],
        outputs=[
            _port(
                "out",
                name,
                "output",
                data_type,
                description="引用现有业务实体，不复制业务正文",
            )
        ],
        parameter_schema=EMPTY_OBJECT_SCHEMA,
        default_parameters={},
        display_config={"badge": "业务引用", "accent": "business"},
        business_ref_kind=ref_kind,
        reference_required=True,
        cycle_policy="forbid",
        max_config_bytes=65_536,
    )
    for node_id, name, category_id, description, icon, ref_kind, data_type in BUSINESS_NODE_CONFIG
}

_NODE_DEFINITIONS.update(
    {
        "data.text": NodeDefinitionRead(
            id="data.text",
            name="文本",
            category_id="text",
            description="编辑一段节点自有文本",
            icon="text",
            version=1,
            inputs=[
                _port("text", "文本", "input", "string", description="可选上游文本"),
                _port("context", "上下文", "input", "string", description="可选上下文"),
            ],
            outputs=[
                _port("text", "文本", "output", "string", description="UTF-8 文本"),
                _port("context", "上下文", "output", "string", description="可选上下文透传"),
            ],
            parameter_schema=EMPTY_OBJECT_SCHEMA,
            default_parameters={},
            display_config={"badge": "文本", "accent": "text"},
            business_ref_kind=None,
            reference_required=False,
            cycle_policy="forbid",
            max_config_bytes=65_536,
        ),
        "data.input": NodeDefinitionRead(
            id="data.input",
            name="输入",
            category_id="io",
            description="声明工作流输入参数",
            icon="input",
            version=1,
            inputs=[],
            outputs=[_port("value", "参数集合", "output", "object", description="输入参数字典")],
            parameter_schema={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "minLength": 1, "maxLength": 80},
                    "fields": {
                        "type": "array",
                        "maxItems": 50,
                        "items": {"type": "object"},
                        "default": [],
                    },
                },
                "required": ["name"],
                "additionalProperties": False,
            },
            default_parameters={"name": "工作流输入", "fields": []},
            display_config={"badge": "输入", "accent": "io"},
            business_ref_kind=None,
            reference_required=False,
            cycle_policy="forbid",
            max_config_bytes=16_384,
        ),
        "data.output": NodeDefinitionRead(
            id="data.output",
            name="输出",
            category_id="io",
            description="声明工作流输出数据结构",
            icon="output",
            version=1,
            inputs=[
                _port("value", "数据", "input", "object", required=True, description="待输出对象")
            ],
            outputs=[],
            parameter_schema={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "minLength": 1, "maxLength": 80},
                    "fields": {
                        "type": "array",
                        "maxItems": 50,
                        "items": {"type": "object"},
                        "default": [],
                    },
                },
                "required": ["name"],
                "additionalProperties": False,
            },
            default_parameters={"name": "工作流输出", "fields": []},
            display_config={"badge": "输出", "accent": "io"},
            business_ref_kind=None,
            reference_required=False,
            cycle_policy="forbid",
            max_config_bytes=16_384,
        ),
        "control.start": NodeDefinitionRead(
            id="control.start",
            name="控制起点",
            category_id="workflow_control",
            description="显式控制流起点，本阶段不执行",
            icon="play",
            version=1,
            inputs=[],
            outputs=[_port("next", "下一步", "output", "object")],
            parameter_schema=EMPTY_OBJECT_SCHEMA,
            default_parameters={},
            display_config={"badge": "控制", "accent": "control"},
            business_ref_kind=None,
            reference_required=False,
            cycle_policy="allow_future",
            max_config_bytes=4_096,
        ),
        "control.loop": NodeDefinitionRead(
            id="control.loop",
            name="循环控制",
            category_id="workflow_control",
            description="仅声明受控循环；必须与控制节点组成循环",
            icon="repeat",
            version=1,
            inputs=[_port("body", "循环体", "input", "object")],
            outputs=[_port("next", "下一轮", "output", "object")],
            parameter_schema={
                "type": "object",
                "properties": {
                    "max_iterations": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 1000,
                        "default": 10,
                    }
                },
                "additionalProperties": False,
            },
            default_parameters={"max_iterations": 10},
            display_config={"badge": "循环", "accent": "control"},
            business_ref_kind=None,
            reference_required=False,
            cycle_policy="allow_future",
            max_config_bytes=4_096,
        ),
    }
)


def list_categories() -> list[NodeCategoryRead]:
    return list(CATEGORIES)


def list_node_definitions(
    *, category_id: str | None = None, search: str | None = None
) -> list[NodeDefinitionRead]:
    items = list(_NODE_DEFINITIONS.values())
    if category_id is not None:
        items = [item for item in items if item.category_id == category_id]
    if search:
        needle = search.casefold().strip()
        items = [
            item
            for item in items
            if needle in item.name.casefold()
            or needle in item.id.casefold()
            or needle in item.description.casefold()
        ]
    return sorted(items, key=lambda item: (item.category_id, item.name, item.id))


def get_node_definition(node_type_id: str, version: int | None = None) -> NodeDefinitionRead | None:
    definition = _NODE_DEFINITIONS.get(node_type_id)
    if definition is None:
        return None
    if version is not None and definition.version != version:
        return None
    return definition


def is_type_compatible(source: NodeDataType, target: NodeDataType) -> bool:
    return target in DATA_TYPE_COMPATIBILITY[source]


def cycle_allowed(definition: NodeDefinitionRead) -> bool:
    return definition.cycle_policy == "allow_future"


def validate_parameters(
    definition: NodeDefinitionRead, parameters: dict[str, Any]
) -> list[tuple[str, str]]:
    """Validate the deliberately small JSON Schema subset used by node definitions."""
    issues: list[tuple[str, str]] = []
    _validate_schema_value(definition.parameter_schema, parameters, "$", issues)
    return issues


def _validate_schema_value(
    schema: dict[str, Any],
    value: Any,
    path: str,
    issues: list[tuple[str, str]],
) -> None:
    expected = schema.get("type")
    if expected is not None and not _matches_json_type(value, expected):
        issues.append((path, f"应为 {expected} 类型"))
        return
    if "enum" in schema and value not in schema["enum"]:
        issues.append((path, "值不在允许枚举内"))
    if "const" in schema and value != schema["const"]:
        issues.append((path, "值必须等于固定值"))
    if isinstance(value, str):
        if "minLength" in schema and len(value) < int(schema["minLength"]):
            issues.append((path, f"长度不能少于 {schema['minLength']}"))
        if "maxLength" in schema and len(value) > int(schema["maxLength"]):
            issues.append((path, f"长度不能超过 {schema['maxLength']}"))
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            issues.append((path, f"不能小于 {schema['minimum']}"))
        if "maximum" in schema and value > schema["maximum"]:
            issues.append((path, f"不能大于 {schema['maximum']}"))
    if isinstance(value, list):
        if "minItems" in schema and len(value) < int(schema["minItems"]):
            issues.append((path, f"条目不能少于 {schema['minItems']}"))
        if "maxItems" in schema and len(value) > int(schema["maxItems"]):
            issues.append((path, f"条目不能超过 {schema['maxItems']}"))
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(value):
                _validate_schema_value(item_schema, item, f"{path}[{index}]", issues)
    if isinstance(value, dict):
        properties = schema.get("properties")
        if isinstance(properties, dict):
            for key in schema.get("required", []):
                if key not in value:
                    issues.append((f"{path}.{key}", "缺少必填参数"))
            for key, item in value.items():
                if key in properties and isinstance(properties[key], dict):
                    _validate_schema_value(properties[key], item, f"{path}.{key}", issues)
                elif schema.get("additionalProperties") is False:
                    issues.append((f"{path}.{key}", "不允许额外参数"))


def _matches_json_type(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "null":
        return value is None
    return True
