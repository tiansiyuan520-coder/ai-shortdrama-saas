# Toonflow Agent 系统审计

## 入口

### 代码确认

- 对外 Agent 入口：`apps/server/src/routes/agent.ts`
- 任务执行函数：`apps/server/src/agent/runtime/index.ts` 的 `run()`
- 模型装配：`apps/server/src/agent/runtime/model.ts`
- 会话持久化：`apps/server/src/agent/runtime/sessions.ts`
- 上下文与 Prompt：`apps/server/src/agent/runtime/resources.ts`、`prompt.ts`
- 队列与 steer：`delivery.ts`、`sessions.ts`
- 子 Agent：`agent/tools/subAgent.ts`、`runtime/delegation.ts`
- Canvas 桥：`agent/bridge/canvas.ts`
- 提问桥：`agent/bridge/question.ts`

`POST /api/agent` 接收 prompt、directory、provider/model、会话文件、附件、mention、画布上下文和运行 ID。响应类型为 `application/x-ndjson`。

## 完整执行流程

```mermaid
flowchart TD
  A[POST /api/agent] --> B[routes/agent.ts 创建 AbortController 和 run]
  B --> C[runtime/index.ts validatePromptAttachmentMention]
  C --> D[解析工作区 .agent/sessions]
  D --> E{已有活动会话?}
  E -- 是 --> F[排队 / steer / follow-up / 拒绝]
  E -- 否 --> G[创建或打开 SessionManager JSONL]
  G --> H[createAgentModel -> Pi ModelRuntime]
  H --> I[createAgentTools]
  I --> J[内置工具 + Node server tools + 插件 Tool + MCP Client]
  J --> K[createAgentResources]
  K --> L[工作区 AGENTS.md + 全局 AGENTS / memory + Skill catalog + 动态 System Prompt]
  L --> M[createAgentSession]
  M --> N[session.prompt]
  N --> O[Pi Agent loop / model call / tool execution]
  O --> P[CanvasContext.call -> NDJSON canvasCall -> 浏览器 Vue Flow]
  O --> Q[QuestionContext.ask -> 前端 askUser]
  O --> R[Tool result -> Pi session]
  R --> N
  O --> S[取消 / 重试 / steer / follow-up]
  S --> O
  O --> T[响应结束、工具和排队消息归档]
  T --> U[Session JSONL + 自定义 plan/goal/attachment/summary 记录]
```

## Runtime 实现

### 输入与会话

- 附件最多 20 个，文件必须位于工作区；单个文件不超过 100 MB，纯文本正文最多 100,000 字符。
- Mention 先做 snapshot，引用内容以文件或画布引用进入上下文。
- 会话路径固定在工作区 `.agent/sessions`，文件名为 `*.jsonl`。
- 会话可分支、重发、删除消息、压缩上下文、修改模型、计划模式和目标模式。
- 同一进程同一会话文件只允许一个活动运行；使用 `activeSessions` Map。

### Context Builder

`createAgentResources()` 组合：

- 工作区根 `AGENTS.md`；
- 全局 `data/agents.md` 一类文档；
- 全局长期 memory（可按功能关闭）；
- 当前工作区 `skill/` 与全局 `data/skills/`；
- 当前实际加载 Tool 的 prompt/promptGuidelines；
- 默认 System Prompt 和运行环境。

工作区 Agent 指令通过 `agentsFilesOverride` 只加载根文件；SDK 父目录扫描被关闭。

### Prompt 策略

`defaultSystemPrompt` 很长，包含创作流程、工具使用、用户语言、生成前确认、失败退还、项目边界等规则。它主要依赖模型服从提示词，而不是 Runtime 的服务端审批状态机。

### 模型

- 使用 `@earendil-works/pi-ai` 和 `@earendil-works/pi-coding-agent`。
- 文本协议支持 `openai-completions`、`openai-responses`、`anthropic-messages`。
- 多租户时公开 Provider 固定为 `multiTenant`，模型路由快照由 Gateway 解密和恢复。
- System Prompt、Tool Schema、Skill catalog 和 Context Files 都由宿主装配。

### 工具

`createAgentTools(cwd, canvas, question)` 创建：

- 内置 Plugin Market、Node server tools、Tool 插件；
- MCP Client tools；
- memory、report、automation、subAgent、Agent team；
- plan/goal 工具；
- workspace、canvas、askUser、web、browser、sandbox、media、ffmpeg 等宿主工具。

工具按运行加载，不在 Agent 启动时固定一个全量注册表。

### 画布操作

服务端不直接操作前端 Vue Flow 实例，而是：

1. `agent/bridge/canvas.ts` 生成 `CanvasContext`。
2. `call()` 给 request 分配 `callId`，发 NDJSON `canvasCall`。
3. 前端 `useCanvasTools.execute()` 执行节点/边/视口操作。
4. 前端调用 `/api/agent/canvasResult` 回传。
5. 服务端用 `finishCanvasCall()` resolve Promise。

普通画布调用超时 120 秒，开发插件 360 秒。超时、断开和取消都会拒绝调用。

### 失败、取消、重试

- 取消：AbortController → Pi session abort；运行 ID 登记在 `activeRuns`，停止接口按目录和 runId 取消。
- 模型重试：Pi SDK 自动重试，`configureAgentRequests` 记录 retry，并对图片/请求字节超限执行上下文卸载和重建。
- 工具失败：SDK 将错误作为 Tool Result 返回模型；可在下一轮修正。
- 子 Agent 状态：running/completed/error/limited/cancelled/inputRequired。
- 自动化任务状态：running/completed/failed/interrupted/cancelled。
- 运行状态不写数据库；进程退出后不能在服务启动时恢复 Agent Run。

## 审批与权限

### 代码确认

- ToolDefinition 使用 Pi SDK 结构，主要字段为 name、description、parameters、execute、promptGuidelines。
- 未看到通用 `risk_level`、`required_scopes`、`requires_approval`、`idempotency_key` 或权限描述字段。
- `askUser` 只负责向用户提问并等待回答。
- 图片/视频生成前询问、删除前确认、低成本/高成本分类等主要写在 System Prompt 和 Skill 文本。
- 画布 `deleteNodes`、`moveNodes` 等 Agent 工具执行前不检查通用审批 Gate。
- 只有节点媒体工具权限设置 `agentNodeTools` 和文件工具 `readOnly` 等局部控制。

### 风险

模型可以不询问就调用服务端文件操作或画布删除工具，除非具体 Tool/Skill 自己实现问题。提示词不是强制授权边界，不能替代 SaaS 审批。

## 多进程与分布式

- `activeSessions`、`activeRuns`、canvas pending calls、question pending calls 都保存在进程内 Map。
- Agent Run 无持久状态机、租约、心跳或 Worker 抢占。
- 会话 JSONL 有文件锁，但锁也是进程内 Set。
- 多进程/多副本部署会失去会话所有权和取消一致性。

## 借鉴等级

| 设计 | 等级 | 理由 |
| --- | --- | --- |
| 运行入口 + 流式事件协议 | A | 可直接借鉴服务端 NDJSON/SSE 事件模型 |
| 会话 JSONL 与分支 | B | 适合作为草稿，但商业 SaaS 应保存到数据库并附审计 |
| 每轮动态加载 Tool | A | 有利于 Tool Scope、权限和上下文控制 |
| Canvas 前后端桥接 | B | 可借鉴 request/response/cancel，但需更强资源 Scope |
| 子 Agent 与 Team | B | 适合参考，需加入组织级并发、预算和审批 |
| 仅靠 System Prompt 审批 | D | 不满足我们的强制成本/权限边界 |
| 单进程 active run map | D | 不满足持久 Worker、重试和灾备要求 |

## 结论

Toonflow 的 Agent Runtime 是可用的单机创作 Agent 调度层，设计重点在体验和上下文控制，不在商业 SaaS 的强授权、强审计、分布式执行。

我们应借鉴其事件结构和动态 Tool Scope，重新实现服务端 Tool Registry、Approval Gate、Run/Step 状态机、持久 Event Store 和独立 Worker。
