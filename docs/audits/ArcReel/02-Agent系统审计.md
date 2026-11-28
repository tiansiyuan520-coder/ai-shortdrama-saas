# ArcReel Agent 系统审计

## 结论

**代码确认**：ArcReel Agent 不只是文本生成层。它是生产流程的主编排入口，负责读取服务端 WorkflowPlan、选择下一动作、派发子智能体、调用 Tool/MCP、展示结果并等待用户确认。真正的业务副作用仍由服务端 Tool、领域服务、任务队列和版本提交层执行，Agent 不直接改项目 JSON。

Agent 的边界可以概括为：

```text
用户目标
  → 主 Agent
  → WorkflowPlan next_action
  → Skill / 子智能体
  → Tool / MCP
  → 领域服务
  → 任务或文件/Mainifest 事务
  → 产物与状态
```

## 运行时结构

### SessionActor

`server/agent_runtime/session_actor.py::SessionActor` 为每个会话创建独立 `asyncio.Task`，单任务独占一个 `ClaudeSDKClient`。`SessionCommand` 的 `query`、`interrupt`、`cancel`、`disconnect` 都经命令队列串行进入同一 Actor。

优点：

- 避免多个 HTTP 请求并发操作同一 SDK Client。
- 用户消息、消息流、后台自主轮次和中断共用同一个 async context。
- 会话 Actor 可正常退出或被淘汰，SDK 协议错误不会被跨会话污染。

问题：

- 单个会话是单进程内存 Actor；重启后只能通过数据库元数据、SDK session 和历史日志恢复，不会恢复原内存 Actor。

### SessionManager

`server/agent_runtime/session_manager.py::SessionManager` 管理：

- `ManagedSession`、消息队列、`pending_questions`、`sent_client_keys`。
- 新建和恢复会话。
- 空闲会话淘汰和并发会话容量。
- SSE、消息状态和中断。
- `AskUserQuestion` 等待 future。
- 服务重启后遗留 running 会话标为 interrupted。

### OptionsAssembler

`server/agent_runtime/options_assembler.py::OptionsAssembler` 组装 `ClaudeAgentOptions`：

- 项目绑定和系统提示。
- 用户/项目记忆索引。
- 内嵌 ArcReel MCP Server。
- 文件访问策略、JSON 校验、Bash 环境清理和子智能体工具名单 hook。
- SDK session store。

## Agent 完整执行流程

```mermaid
flowchart TD
  U[用户消息] --> API[Assistant API]
  API --> SM[SessionManager]
  SM --> A[SessionActor]
  A --> SDK[ClaudeSDKClient.query]
  SDK --> M[主 Agent模型循环]
  M --> S[选择 Skill/子智能体]
  S --> W[get_workflow_plan Tool]
  W --> P[WorkflowPlanner]
  P --> PM[(project.json/tasks/manifest)]
  W --> M
  M --> T[Tool/MCP 调用]
  T --> SV[领域 Service]
  SV --> Q[任务队列或原子文件提交]
  Q --> R[结果/缺口/阻断]
  R --> A
  A --> E[事件日志 + SSE]
  M --> ASK[AskUserQuestion]
  ASK --> A
  A --> U2[用户确认/回答]
```

代码位置：

- 入口和会话：`server/agent_runtime/service.py`、`session_manager.py`、`session_actor.py`。
- SDK 选项：`server/agent_runtime/options_assembler.py`。
- Tool 服务端：`server/agent_runtime/arcreel_mcp.py`、`server/agent_toolset/`、`server/tool_runtime.py`。
- 工作流：`server/tool_runtime.py::get_workflow_plan`、`server/services/project/workflow_planner.py`。
- Skill：`agent_runtime_profile/.claude/skills/`。

## 输入理解与多轮任务

**代码确认**：

- 上游消息进入 SDK，由模型选择 Skill/Tool。
- `video-workflow` Skill 明确主 Agent 是编排中枢，不直接读小说全文；它按 WorkflowPlan 派发子智能体。
- 分集、脚本规划、资产、分镜、视频和剪辑都有对应 Skill/Tool。
- 会话上下文由 Claude SDK session store、数据库事件日志和项目记忆共同支撑。
- 每次动作完成后，Skill 要求主 Agent 展示摘要并调用 `AskUserQuestion` 获得继续、重做或跳过决定。

**推断**：

Agent 对复杂生产的掌控体现为“选择和执行已授权的生产动作”，不是自由编写任意 SQL 或任意修改项目文件。这个边界对 SaaS 是正确的，但仍需要更严格的租户、角色、预算和审批策略。

## Tool 与 MCP

### 统一 Tool 声明

`server/agent_toolset/declaration.py` 用统一 `ToolDeclaration` 契约描述内嵌 SDK Tool 和远程 MCP Tool。实现分为：

- `embedded.py`：SDK 进程内工具。
- `remote.py`：FastMCP 工具。
- `toolset.py`：统一注册。

远端 `/mcp` 由 `server/remote_mcp.py::build_remote_mcp_server()` 构建；Bearer API Key 经 `ArcApiKeyVerifier` 转成 MCP `AccessToken`，scope 固定为 `arcreel`。

### 副作用边界

Tool Handler 接收：

- `ProjectScope(project_name, data_root)`
- `CallerContext(user_id, source)`
- `Services(projects, queue, capabilities, ...)`

长任务根据 `source=embedded|mcp|webui` 选择阻塞等待或即返批次。业务写入经 `ProjectManager`、Task Queue、Script Editor、Artifact Commit 等 Service。

### 权限与失败

- `can_use_tool` 默认拒绝，只有显式允许的工具可执行。
- 子智能体有独立工具名单 hook。
- Bash 在关闭沙箱时走命令白名单。
- Tool 对覆盖、重规划和迁移失败返回结构化 `ToolProblem`，而不是静默继续。
- 对脚本字段修改，`patch_episode_script` 禁止直接写 `generated_assets`、`end_frame_image` 和身份字段；这些必须走独立动作。

## 会话与上下文持久化

**代码确认**：

- `agent_sessions` 保存会话、SDK session、项目、状态、fork 信息。
- `agent_session_event_log` 保存 append-only 事件日志，含单调 `seq`、`client_key` 和 payload。
- `agent_session_user_message_links` 保持用户消息与 SDK 消息身份。
- 新会话和消息使用 `client_key` 幂等，重试可找到已接收的条目。
- 服务重启后：遗留 `running` Agent Session 标为 `interrupted`；非运行会话可被淘汰并按数据库/SDK store 重建。
- API 使用 SSE 从历史事件续传，带 draft 快照、队列和 pending question。

优点：

- 客户端重试不会重复创建会话或重复提交同一条用户消息。
- 历史与实时事件分离，重连可追赶 `after_seq`。

问题：

- SDK 会话仍和 Claude/Anthropic 运行语义耦合；Web 端可恢复的只是 ArcReel 侧记录和 SDK resume 能力。
- Agent 事件日志可能含提示词、回答和业务上下文，SaaS 必须按租户隔离、加密和设定保留期。

## 中断、取消与重试

- 用户可中断当前 Agent 轮次；SessionManager 取消 pending questions 并更新状态。
- 队列消息支持撤回、编辑、删除、重新发送和立即发送。
- 对业务生成任务，Agent Tool 本身可以取消批次中的 queued 项；running 任务通常继续到终态。
- Text/脚本失败可以以任务失败或 ToolProblem 回到 Agent，由主 Agent 决定重试或补输入。
- 由于 Agent 是单会话 Actor，中断不会直接杀死生成 Worker；生产任务恢复由 Task Queue 独立管理。

## 人工审核和人工干预

**代码确认**：

- `confirm_script_review` 是显式内容闸门；正式脚本已存在时覆盖需要 `overwrite_revision`。
- 提示词重写需要 `prompt_overwrite.revision`。
- 分集重规划和重置已消费集有确认步骤。
- 视频批量需经过生成准入；确认时长/费用后提交。
- 图片/分镜/成片有审图或审片子智能体审核点。
- 用户可以修改单个分镜、显式重生成单个 ID 或复用一个批次。

**推断**：

ArcReel 的人工审核是真实存在的领域控制点，但不能等同于企业级审批：没有 Organization、项目成员角色、预算阈值或审批人身份模型。

## 对无限画布的操作

**未找到实现**：本快照没有统一无限画布引擎，也没有 Canvas Node 写入协议。Agent 通过 Tools 修改剧本、资产、分镜、时间线和任务；前端 `components/canvas` 是业务视图命名，不是无限画布。

因此，不能从 ArcReel 得到“Agent 如何安全修改无限画布节点”的直接设计。需要由本项目独立定义：

- Canvas Node 只存业务对象 ID、坐标、尺寸与视图状态。
- Agent 通过 `update_canvas_layout` 或业务 Tool 修改引用。
- 任何业务内容变更仍写数据库和领域 Service。
- Agent 对画布的改动必须有操作日志、撤销计划和权限范围。

## 让我们项目借鉴的设计

| 设计 | 等级 | 说明 |
| --- | --- | --- |
| 服务端 WorkflowPlan 作为单一下一步来源 | A | 独立实现状态机与计划模型 |
| Agent 只经 Tool/Use Case 产生副作用 | A | 与本项目 AGENTS.md 一致 |
| 单会话单 Actor 串行 SDK 客户端 | B | 可借鉴，但需多租户会话配额和跨节点路由 |
| 事件日志 append-only + seq + client_key 幂等 | A | 适合 Agent 审计和断线恢复 |
| AskUserQuestion 作为阻塞式人工输入 | B | 需要项目成员、审批人、超时和权限 |
| 子智能体只读/工具白名单 | A | 需再加组织级 Scope 和成本上限 |
| 默认拒绝 `can_use_tool` | A | SaaS 应默认拒绝并逐项授权 |
| 远程 MCP | B | 需租户级 OAuth、工具 Scope、速率和隔离 Worker |

