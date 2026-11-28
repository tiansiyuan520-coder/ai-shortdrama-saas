# Agent 系统设计

## Agent 定位

Agent 是受控创作编排层，不是业务数据库的隐式管理员。

职责：

- 理解用户创作目标；
- 读取项目上下文和当前 WorkflowPlan；
- 生成计划、建议和结构化内容；
- 选择已授权 Tool/Skill/MCP；
- 协调子 Agent；
- 发起任务前做成本和权限预检；
- 等待用户确认；
- 汇总结果、失败和下一步。

不负责：

- 直接写 SQL；
- 直接持有 Provider 密钥；
- 直接写 Canvas JSON；
- 直接执行用户上传代码；
- 绕过业务 Use Case 修改资产、剧本或账单。

## Runtime 边界

```mermaid
flowchart TD
  U[用户] --> API[Agent API]
  API --> Session[Agent Session Service]
  Session --> DB[(Agent Session/Run DB)]
  Session --> Runtime[Agent Runtime Adapter]
  Runtime --> Model[Text Model Gateway]
  Runtime --> Tools[Tool Registry]
  Tools --> Policy[Authorization + Risk Policy]
  Policy --> Approval[Approval Gate]
  Policy --> UseCase[Use Case]
  Approval --> Wait[Durable Wait]
  Wait --> U
  UseCase --> Data[(Business DB)]
  UseCase --> Task[Task Runtime]
  Task --> Media[Media/Comfy/Render]
  Task --> Event[Events]
  Event --> Runtime
  Runtime --> Session
```

建议首版用 PydanticAI 作为内部 Agent Runtime Adapter 的实现，隔离在 `infrastructure/agent`，领域层只暴露 `AgentRuntimePort`。

## 生命周期

### Agent Session

```text
CREATED → ACTIVE → IDLE → CLOSED
                └→ ARCHIVED
```

Session 保存：

- org/project/user；
- 模型策略；
- 消息和事件；
- 长期记忆引用；
- Skill 版本；
- Tool scope 快照；
- 预算上限。

### Agent Run

```text
QUEUED
  → RUNNING
  → WAITING_USER
  → WAITING_APPROVAL
  → PAUSED
  → COMPLETED
  → FAILED
  → CANCELLED
```

状态转换必须持久化；`WAITING_*` 通过 durable notification 恢复。

### Agent Step

每次模型调用、Tool 调用或子 Agent 委派是一条 Step：

```text
MODEL_CALL / TOOL_CALL / AGENT_DELEGATION / APPROVAL / HANDOFF
```

每条 Step 记录：

- 输入摘要；
- 输出摘要；
- Tool/Skill 版本；
- 模型与用量；
- 审批人；
- 错误和重试；
- 关联业务 Task。

## 上下文装配

Agent 上下文分为：

| 层 | 内容 | 存储 |
| --- | --- | --- |
| 系统策略 | 语言、安全、工具边界、输出约束 | 版本化系统 Prompt |
| 组织/项目上下文 | 项目概述、模式、风格、权限 | 数据库投影 |
| 当前工作流 | WorkflowPlan、缺口、准入 | Workflow Service |
| 选中业务对象 | 场景/角色/分镜/任务摘要 | 只读 Context Provider |
| Skill | 按需加载的 SOP | Skill Registry |
| 长期记忆 | 用户偏好/项目决策 | Memory Service，需可删除 |
| 工具目录 | 当前允许的 Tool 摘要 | Tool Registry |

禁止：

- 把整个项目全部序列化送模型；
- 把 Provider 密钥放入上下文；
- 由模型生成 tenant/org/project scope；
- 把 MCP 结果全文无上限注入。

## Tool 调用流程

```mermaid
sequenceDiagram
  participant A as Agent Runtime
  participant R as Tool Registry
  participant P as Policy Engine
  participant G as Approval Gate
  participant U as Use Case
  participant T as Task Engine
  participant E as Event Store

  A->>R: resolve(tool_id, version)
  R-->>A: schema + risk + scopes
  A->>P: authorize(actor, org, project, tool, args)
  P-->>A: allow / deny / need_approval
  alt approval required
    A->>G: create approval request
    G-->>A: paused
  end
  A->>U: invoke validated command
  U->>T: enqueue durable task
  U->>E: append audit/event
  T-->>A: task reference
  A-->>A: continue or wait
```

Tool 参数必须二次校验，不能信任模型生成结构。

## Skill

Skill 是创作 SOP 和知识上下文，不是执行引擎。

加载策略：

- 只把 name/description/version 放入基础目录；
- 选中后读取正文和必要 references；
- 每个 Skill 声明依赖的 Tool/最低版本；
- Skill 不能直接修改 DB；
- Skill 输出的步骤建议由 Workflow Engine/Use Case 校验。

## MCP

MCP 用于连接外部数据与工具，分入站和出站：

- 入站：外部 Agent 经租户短期 Token 调用平台 Tool。
- 出站：我们的 Agent 连接已审批 MCP Server。

安全要求：

- 每连接 tenant/org/project scope；
- allowlist、OAuth/Token、TLS、网络出口策略；
- 每个 MCP Tool 映射为独立 Tool Manifest；
- 结果大小、文件类型和 prompt injection 处理；
- 外部进程独立 Worker，不在 API 主进程。

## 长任务

Agent 不直接在一个 HTTP 请求中等待 30 分钟媒体生成。

流程：

1. Tool 预检能力/预算；
2. 用户确认成本；
3. 创建业务 Task；
4. Agent 返回 Task ID 和状态流；
5. Agent Run 可 `WAITING_TASK` 或在后台继续；
6. Task Event 唤醒 Agent；
7. Agent 汇总产物、失败项和下一动作。

## 多 Agent

建议角色：

- Director Agent：全局目标与计划。
- Script Agent：故事、分集、剧本。
- Asset Agent：角色、场景、道具一致性。
- Storyboard Agent：分镜与镜头语言。
- Media Agent：生成任务、审片、重试。
- Review Agent：内容/视觉/合规检查。

协作要求：

- 子 Agent 只拿任务所需上下文；
- 每个子 Agent 有独立 Tool Scope 和预算；
- 子 Agent 不得自行扩张 Scope；
- 委派链和成本计入父 Run；
- 共享状态通过数据库/WorkflowPlan，不靠自由文本传递唯一事实。

## 失败和重试

| 错误 | 处理 |
| --- | --- |
| 模型瞬时失败 | 限次指数退避，记录重试 |
| Tool 输入非法 | 返回结构化修复提示，不自动重复付费 |
| 权限拒绝 | 终止 Tool，向用户说明 |
| 审批超时 | 保持 paused 或按策略取消，不自动批准 |
| Provider 已收单未知 | 查询 checkpoint，禁止重提交 |
| Agent 崩溃 | 从 settled Step 恢复，不重复已提交副作用 |
| 预算超限 | 阻断并请求新授权 |

## 数据表

- `agent_sessions`
- `agent_runs`
- `agent_steps`
- `agent_messages`
- `agent_tool_invocations`
- `agent_skill_versions`
- `agent_mcp_connections`
- `agent_approvals`
- `agent_memories`
- `agent_run_events`

## 核心原则

1. Prompt 不是授权边界。
2. Tool Registry 必须有服务端 Policy。
3. 所有业务副作用有 Use Case。
4. 长任务有持久 Task。
5. 人工审批是数据对象，不是聊天文案。
6. Agent 对画布的操作必须经 CanvasCommandService。
7. Agent 运行可暂停、恢复、取消和审计。

