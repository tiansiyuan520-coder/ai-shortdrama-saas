# API 接口规范

## 1. 状态

- 状态：通用约定 + 路线图第三阶段实际实现契约
- 更新日期：2026-11-29
- 协议风格：FastAPI `/api/v1` + OpenAPI；工作流章节描述当前已实现接口

## 2. 通用原则

- 对外接口使用稳定资源语义，版本通过 URL 或经评审的版本策略明确暴露。
- 请求与响应使用可追踪的请求 ID；日志中不得记录授权凭据和敏感载荷。
- 写操作必须考虑幂等，尤其是任务创建、扣费、结果回调和资产归档。
- 错误响应不得泄露内部堆栈、密钥、SQL、实例地址或其他租户信息。
- 时间使用 ISO 8601 UTC；字段命名与枚举在正式 API 定稿时统一。
- 大体量输入输出优先使用受控对象存储和短期签名地址。

## 3. 建议错误结构

```json
{
  "error": {
    "code": "TASK_NOT_FOUND",
    "message": "任务不存在或无权访问",
    "request_id": "req-example",
    "details": {}
  }
}
```

`details` 只允许安全、可解释的字段，不得回显敏感输入。

## 4. 任务接口边界

正式接口前需先定义统一任务状态机，至少覆盖：

- 创建、排队、派发、运行、回传、校验、完成。
- 取消、超时、失败、重试、人工介入和补偿。
- 官方 ComfyUI 与用户 ComfyUI 的适配器状态映射。
- 幂等键、结果版本、回传签名和重复回调处理。

## 5. ComfyUI 连接接口边界

- 连接创建与验证遵循最小权限原则。
- 用户提供 URL 必须经过协议白名单、地址解析和 SSRF 防护。
- 能力探测记录工作流、节点、模型和版本兼容信息。
- 凭据只允许写入专用密钥存储，不通过查询接口返回明文。
- 连接健康状态与任务执行状态分离。

## 6. 计费接口边界

- 任务创建时可进行额度预占，完成或失败后执行确认、释放或补偿。
- 计费事件必须带租户、任务、用量来源和幂等键。
- 对外支付 Webhook 必须验证签名、时间戳并实现重放防护。
- 金额使用最小货币单位整数，避免浮点误差。

## 7. 正式定稿前置条件

- 完成系统架构与技术选型。
- 完成任务状态机、ComfyUI 双模式协议和计费规则评审。
- 形成 OpenAPI 或其他机器可读接口契约（若最终选型采用）。
- 完成后端自动化测试与权限矩阵验证方案。

## 8. 路线图第三阶段工作流接口

### 8.1 术语与边界

- `/workflows` 是唯一持久化资源；Canvas 只指前端编辑器视图。
- 节点布局使用 `workflow_nodes`，参数和端口配置使用 `workflow_node_configs`，连接使用 `workflow_edges`。
- API 返回的 `execution_status` 是只读投影。本阶段统一为 `not_executable`，不存在模拟运行接口。
- 业务引用只保存 `kind + id`；名称和状态从现有项目业务 API 读取。

### 8.2 工作流管理

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/projects/{project_id}/workflows` | 查询项目工作流列表 |
| POST | `/api/v1/projects/{project_id}/workflows` | 创建项目工作流 |
| GET | `/api/v1/workflows/{workflow_id}` | 查询工作流摘要 |
| PATCH | `/api/v1/workflows/{workflow_id}` | 修改名称/说明 |
| DELETE | `/api/v1/workflows/{workflow_id}` | 软删除工作流及其布局/配置/连接 |
| POST | `/api/v1/workflows/{workflow_id}/copy` | 复制工作流并重新映射节点、配置和边 ID |

### 8.3 画布保存与读取

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/workflows/{workflow_id}/canvas` | 分页读取画布；节点页大小最大 500，边页大小最大 1,000 |
| PUT | `/api/v1/workflows/{workflow_id}/canvas` | 乐观锁保存节点、配置、边和视口 |
| GET | `/api/v1/workflows/{workflow_id}/validate` | 后端结构、参数、端口、引用和循环校验 |

保存请求必须同时包含：

- `base_revision`：服务端 revision 乐观锁。
- `client_sequence`：客户端单调递增保存序号。
- `idempotency_key`：单次保存幂等键。

服务端按规范化 JSON 计算 SHA-256 请求摘要，覆盖除 `idempotency_key` 外的 `base_revision`、`client_sequence`、viewport、节点、配置和边。相同键且摘要一致时返回幂等成功；相同键但摘要不同返回 `409 IDEMPOTENCY_KEY_REUSED`，不会静默返回旧成功结果。不同键再检查客户端序号和 revision。

### 8.4 节点类型与参数

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/workflow-node-categories` | 查询 17 类节点分类 |
| GET | `/api/v1/workflow-node-types` | 查询节点定义，可按分类或搜索过滤 |
| GET | `/api/v1/workflow-node-types/{node_type_id}` | 查询指定节点定义和版本 |
| POST | `/api/v1/workflow-node-types/{node_type_id}/validate-parameters` | 按参数 Schema 校验节点参数 |

节点定义和循环策略由后端注册表驱动。画布组件不拥有业务定义或最终连接合法性。

### 8.5 版本

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/workflows/{workflow_id}/versions` | 查询版本列表 |
| POST | `/api/v1/workflows/{workflow_id}/versions` | 显式创建不可变快照 |
| GET | `/api/v1/workflows/{workflow_id}/versions/{version_no}` | 查询版本详情 |
| POST | `/api/v1/workflows/{workflow_id}/versions/{version_no}/restore` | 恢复历史版本并生成新恢复记录 |

恢复请求包含 `base_revision` 和 `reason`。恢复不删除原版本。恢复使用专用校验模式：同项目内不存在或已删除的业务对象允许恢复并返回 `resolved=false` / `orphaned · 引用已失效`；跨项目引用仍返回 422，不能借恢复绕过项目边界。普通画布保存仍拒绝所有失效引用。

### 8.6 错误码

| 错误码 | 说明 |
| --- | --- |
| `WORKFLOW_NOT_FOUND` | 工作流不存在/无权访问 |
| `WORKFLOW_REVISION_CONFLICT` | 服务端 revision 已变化 |
| `STALE_CLIENT_SEQUENCE` | 较早客户端保存请求被拒绝 |
| `WORKFLOW_INVALID` | 结构/参数/引用/端口/循环校验失败，`details.issues` 返回明细 |
| `IDEMPOTENCY_KEY_REUSED` | 相同幂等键被不同保存内容复用，未覆盖也未丢弃，要求客户端使用新键 |
| `NODE_TYPE_NOT_FOUND` | 节点类型或版本不存在 |

## 9. 路线图第四阶段 Agent 接口

### 9.1 Session 与 Message

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/projects/{project_id}/agent-sessions` | 列出项目 Agent Session |
| POST | `/api/v1/projects/{project_id}/agent-sessions` | 创建 Session 并快照 Profile/Tool/Skill/模型策略 |
| GET | `/api/v1/agent-sessions/{session_id}` | 查询 Session |
| GET | `/api/v1/agent-sessions/{session_id}/messages` | 查询持久消息 |
| POST | `/api/v1/agent-sessions/{session_id}/messages` | 保存用户消息、创建 queued Run，返回 HTTP 202 |
| GET | `/api/v1/agent-sessions/{session_id}/runs` | 查询 Session 的 Run 历史 |

消息 POST 不在普通 HTTP 请求内运行 Agent。它只创建持久 Run，后续由独立 `agent-worker` claim。

### 9.2 Run、Step、Event 与取消

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/agent-runs/{run_id}` | 查询 Run 当前事实状态 |
| GET | `/api/v1/agent-runs/{run_id}/steps` | 查询模型、Tool 和失败 Step |
| GET | `/api/v1/agent-runs/{run_id}/events` | 按 seq 查询追加式事件 |
| GET | `/api/v1/agent-runs/{run_id}/events/stream` | SSE；支持 `Last-Event-ID`，事件名与 `event_type` 一致 |
| POST | `/api/v1/agent-runs/{run_id}/cancel` | 持久取消并停止后续 Step |

Run 状态限定为 `queued / planning / running / waiting_approval / waiting_user / completed / failed / cancelled`。服务端拒绝非法回退和终态重开。

### 9.3 Approval

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/agent-approvals?status=pending&project_id=` | 查询审批；参数摘要与过期时间可见 |
| POST | `/api/v1/agent-approvals/{approval_id}/decide` | 请求体 `{decision: approved|rejected, note}` |

批准只恢复当前 Run 中的一条已声明 Tool 调用；拒绝或过期停止 Run。审批不扩大 Tool Scope。

### 9.4 Management 与 MCP

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/agent-profiles` | 返回四个 Profile、版本、Provider 配置状态和 Scope |
| GET | `/api/v1/agent-tools` | 返回注册 Tool Manifest |
| GET | `/api/v1/agent-skills` | 返回三个版本化 Skill 元数据 |
| GET | `/api/v1/agent-mcp-connections?project_id=` | 查询白名单 MCP 连接，不含密钥 |
| POST | `/api/v1/agent-mcp-connections/{id}/test` | 独立 Worker 执行 stdio 工具发现和一次白名单调用 |

模型未配置时 Worker 立刻失败为 `MODEL_PROVIDER_NOT_CONFIGURED`；接口不会创建替代模型的成功结果。当前开发期没有正式认证/RBAC，不能视为多租户权限完成。
