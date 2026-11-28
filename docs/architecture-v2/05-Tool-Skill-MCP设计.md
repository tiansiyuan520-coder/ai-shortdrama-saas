# Tool、Skill 与 MCP 设计

## Tool Manifest

每个 Tool 使用版本化 Manifest：

| 字段 | 说明 |
| --- | --- |
| `tool_id` | 稳定 ID |
| `version` | 语义版本 |
| `name/description` | 模型可见摘要 |
| `input_schema` | JSON Schema/Pydantic |
| `output_schema` | 强类型回执 |
| `scopes` | 所需资源与权限 |
| `risk_level` | read/write/costly/destructive/external |
| `approval_policy` | never/user/role/threshold |
| `cost_policy` | 免费/预估/预占/上限 |
| `idempotency` | required/optional/none |
| `timeout` | 执行上限 |
| `execution_mode` | in_process/isolated_worker/external_mcp |
| `tenant_scope` | org/project/resource |
| `audit_level` | basic/full |

## Tool 分类

| 类型 | 示例 | 执行位置 | 审批 |
| --- | --- | --- | --- |
| Read | 读剧本、查任务、查资产 | API/Domain 进程 | 通常无需 |
| Write | 更新分镜、创建项目对象 | Use Case | 按 Scope |
| Costly | 视频生成、TTS 批量 | Media Worker | 需预算确认 |
| Destructive | 删除资产、覆盖正式脚本 | Use Case + Trash | 强制二次确认 |
| External | MCP/HTTP/文件导入 | 隔离 Worker | 域名/Scope/审批 |
| Compute | Comfy、GPU 实例启停 | Compute Worker | 强制预算/管理员 |

## 执行边界

```mermaid
flowchart TD
  T[Tool Call] --> R[Registry + Schema]
  R --> P[Policy Engine]
  P -->|deny| D[Denied]
  P -->|read/write safe| A[In-process Use Case]
  P -->|costly/compute| C[Approval + Budget Reserve]
  C --> W[Isolated Worker]
  P -->|external/mcp| X[Sandboxed External Worker]
  W --> R2[Task / Provider]
  X --> R2
  A --> E[Audit Event]
  W --> E
  X --> E
```

第三方 Tool 不在 API 主进程动态 import。

## Tool Gateway

统一接口：

```text
registerTool(manifest, handler)
resolveTools(context)
invoke(toolId, version, args, context)
authorize(...)
createApproval(...)
emitAudit(...)
```

`ToolContext` 由服务端构造：

```text
actor_id
organization_id
project_id
resource_scopes
budget
trace_id
idempotency_key
deadline
```

模型不能提供这些字段作为可信值。

## Approval Gate

审批对象记录：

- 请求人；
- Tool/版本；
- 参数摘要；
- 成本预估；
- 风险说明；
- 审批角色；
- 决策、时间、理由；
- 过期和重放保护。

审批类型：

- 用户即时确认；
- 项目管理员；
- 组织财务；
- 平台运营；
- 双人审批。

## Skill Registry

### Skill 包

```text
skill-name/
├── SKILL.md
├── references/
├── templates/
└── manifest.yaml
```

`manifest.yaml`：

- `skill_id`、`version`；
- required Tool versions；
- supported content/generation modes；
- risk notes；
- approval checkpoints；
- source/license；
- compatible model capabilities；
- eval dataset version。

### 加载

1. 只索引名称/描述/适用范围。
2. Agent 选中后读取内容。
3. Context Provider 展开必要 references。
4. Workflow/Policy 验证步骤和 Tool 权限。
5. Skill 不能自行执行代码。

Skill 版本必须不可变。项目可锁定版本，升级需要 compare 和审批。

## MCP 入站

对外 MCP Server：

- `/mcp` 使用 MCP 官方 Python SDK；
- OAuth 2.1 或短期租户 Token；
- Tool 名映射固定；
- 每个工具返回结构化结果；
- scope 由 Token + 项目绑定共同决定；
- 支持 resources 读取项目摘要/只读文件；
- 不支持任意项目路径。

## MCP 出站

连接模型：

```text
McpConnection
  - id, org_id, project_scope
  - transport: stdio/http/sse
  - endpoint/command_ref
  - auth_secret_ref
  - network_profile
  - allowed_tools
  - risk_level
  - health/status
```

规则：

- stdio 只在独立 Worker；
- 连接配置审批；
- 网络目标 allowlist；
- Tool 结果设大小上限；
- 外部文本视为不可信内容；
- 不允许 MCP 返回动态执行代码；
- 每个调用有 trace 和额度。

## 与画布

画布节点可以暴露有限的 Node Tools：

- 查询节点；
- 查询可用输入；
- 创建引用节点；
- 更新布局；
- 创建业务 Task。

Node Tool 是 Tool Gateway 的视图，不是浏览器内任意函数执行。

## 与工作流

Skill 与 Workflow 分工：

- Workflow：状态、前置条件、准入、next_action。
- Skill：如何完成某一类创作步骤。
- Tool：执行具体副作用。
- Agent：选择与协调。

四者不能互相替代。

## 审计事件

每个 Tool 调用至少记录：

```text
actor, org, project, tool_id/version, args_digest,
decision, approval_id, task_id, duration,
cost_estimate, actual_cost, result_digest, error_code
```

## 禁止

- 动态 import 用户 Tool 到 API 主进程；
- Prompt 文案作为唯一审批；
- 共享全局 MCP Token；
- Skill 自我修改后立即生效；
- 让 MCP 直接读系统密钥；
- Node Tool 直接执行业务写入。

