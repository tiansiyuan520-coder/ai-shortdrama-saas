# API 接口规范

## 1. 状态

- 状态：通用约定 + 第三、四、五阶段实际实现契约
- 更新日期：2026-11-30
- 协议风格：FastAPI `/api/v1` + OpenAPI；当前 225 paths / 339 operations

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

| 方法   | 路径                                      | 说明                                  |
| ------ | ----------------------------------------- | ------------------------------------- |
| GET    | `/api/v1/projects/{project_id}/workflows` | 查询项目工作流列表                    |
| POST   | `/api/v1/projects/{project_id}/workflows` | 创建项目工作流                        |
| GET    | `/api/v1/workflows/{workflow_id}`         | 查询工作流摘要                        |
| PATCH  | `/api/v1/workflows/{workflow_id}`         | 修改名称/说明                         |
| DELETE | `/api/v1/workflows/{workflow_id}`         | 软删除工作流及其布局/配置/连接        |
| POST   | `/api/v1/workflows/{workflow_id}/copy`    | 复制工作流并重新映射节点、配置和边 ID |

### 8.3 画布保存与读取

| 方法 | 路径                                       | 说明                                                 |
| ---- | ------------------------------------------ | ---------------------------------------------------- |
| GET  | `/api/v1/workflows/{workflow_id}/canvas`   | 分页读取画布；节点页大小最大 500，边页大小最大 1,000 |
| PUT  | `/api/v1/workflows/{workflow_id}/canvas`   | 乐观锁保存节点、配置、边和视口                       |
| GET  | `/api/v1/workflows/{workflow_id}/validate` | 后端结构、参数、端口、引用和循环校验                 |

保存请求必须同时包含：

- `base_revision`：服务端 revision 乐观锁。
- `client_sequence`：客户端单调递增保存序号。
- `idempotency_key`：单次保存幂等键。

服务端按规范化 JSON 计算 SHA-256 请求摘要，覆盖除 `idempotency_key` 外的 `base_revision`、`client_sequence`、viewport、节点、配置和边。相同键且摘要一致时返回幂等成功；相同键但摘要不同返回 `409 IDEMPOTENCY_KEY_REUSED`，不会静默返回旧成功结果。不同键再检查客户端序号和 revision。

### 8.4 节点类型与参数

| 方法 | 路径                                                             | 说明                             |
| ---- | ---------------------------------------------------------------- | -------------------------------- |
| GET  | `/api/v1/workflow-node-categories`                               | 查询 17 类节点分类               |
| GET  | `/api/v1/workflow-node-types`                                    | 查询节点定义，可按分类或搜索过滤 |
| GET  | `/api/v1/workflow-node-types/{node_type_id}`                     | 查询指定节点定义和版本           |
| POST | `/api/v1/workflow-node-types/{node_type_id}/validate-parameters` | 按参数 Schema 校验节点参数       |

节点定义和循环策略由后端注册表驱动。画布组件不拥有业务定义或最终连接合法性。

### 8.5 版本

| 方法 | 路径                                                            | 说明                         |
| ---- | --------------------------------------------------------------- | ---------------------------- |
| GET  | `/api/v1/workflows/{workflow_id}/versions`                      | 查询版本列表                 |
| POST | `/api/v1/workflows/{workflow_id}/versions`                      | 显式创建不可变快照           |
| GET  | `/api/v1/workflows/{workflow_id}/versions/{version_no}`         | 查询版本详情                 |
| POST | `/api/v1/workflows/{workflow_id}/versions/{version_no}/restore` | 恢复历史版本并生成新恢复记录 |

恢复请求包含 `base_revision` 和 `reason`。恢复不删除原版本。恢复使用专用校验模式：同项目内不存在或已删除的业务对象允许恢复并返回 `resolved=false` / `orphaned · 引用已失效`；跨项目引用仍返回 422，不能借恢复绕过项目边界。普通画布保存仍拒绝所有失效引用。

### 8.6 错误码

| 错误码                       | 说明                                                             |
| ---------------------------- | ---------------------------------------------------------------- |
| `WORKFLOW_NOT_FOUND`         | 工作流不存在/无权访问                                            |
| `WORKFLOW_REVISION_CONFLICT` | 服务端 revision 已变化                                           |
| `STALE_CLIENT_SEQUENCE`      | 较早客户端保存请求被拒绝                                         |
| `WORKFLOW_INVALID`           | 结构/参数/引用/端口/循环校验失败，`details.issues` 返回明细      |
| `IDEMPOTENCY_KEY_REUSED`     | 相同幂等键被不同保存内容复用，未覆盖也未丢弃，要求客户端使用新键 |
| `NODE_TYPE_NOT_FOUND`        | 节点类型或版本不存在                                             |

## 9. 路线图第四阶段 Agent 接口

### 9.1 Session 与 Message

| 方法 | 路径                                           | 说明                                            |
| ---- | ---------------------------------------------- | ----------------------------------------------- |
| GET  | `/api/v1/projects/{project_id}/agent-sessions` | 列出项目 Agent Session                          |
| POST | `/api/v1/projects/{project_id}/agent-sessions` | 创建 Session 并快照 Profile/Tool/Skill/模型策略 |
| GET  | `/api/v1/agent-sessions/{session_id}`          | 查询 Session                                    |
| GET  | `/api/v1/agent-sessions/{session_id}/messages` | 查询持久消息                                    |
| POST | `/api/v1/agent-sessions/{session_id}/messages` | 保存用户消息、创建 queued Run，返回 HTTP 202    |
| GET  | `/api/v1/agent-sessions/{session_id}/runs`     | 查询 Session 的 Run 历史                        |

消息 POST 不在普通 HTTP 请求内运行 Agent。它只创建持久 Run，后续由独立 `agent-worker` claim。

### 9.2 Run、Step、Event 与取消

| 方法 | 路径                                        | 说明                                                  |
| ---- | ------------------------------------------- | ----------------------------------------------------- |
| GET  | `/api/v1/agent-runs/{run_id}`               | 查询 Run 当前事实状态                                 |
| GET  | `/api/v1/agent-runs/{run_id}/steps`         | 查询模型、Tool 和失败 Step                            |
| GET  | `/api/v1/agent-runs/{run_id}/events`        | 按 seq 查询追加式事件                                 |
| GET  | `/api/v1/agent-runs/{run_id}/events/stream` | SSE；支持 `Last-Event-ID`，事件名与 `event_type` 一致 |
| POST | `/api/v1/agent-runs/{run_id}/cancel`        | 持久取消并停止后续 Step                               |

Run 状态限定为 `queued / planning / running / waiting_approval / waiting_user / completed / failed / cancelled`。服务端拒绝非法回退和终态重开。

### 9.3 Approval

| 方法 | 路径                                                 | 说明                             |
| ---- | ---------------------------------------------------- | -------------------------------- |
| GET  | `/api/v1/agent-approvals?status=pending&project_id=` | 查询审批；参数摘要与过期时间可见 |
| POST | `/api/v1/agent-approvals/{approval_id}/decide`       | 请求体 `{decision: approved      | rejected, note}` |

批准只恢复当前 Run 中的一条已声明 Tool 调用；拒绝或过期停止 Run。审批不扩大 Tool Scope。

### 9.4 Management 与 MCP

| 方法 | 路径                                        | 说明                                              |
| ---- | ------------------------------------------- | ------------------------------------------------- |
| GET  | `/api/v1/agent-profiles`                    | 返回四个 Profile、版本、Provider 配置状态和 Scope |
| GET  | `/api/v1/agent-tools`                       | 返回注册 Tool Manifest                            |
| GET  | `/api/v1/agent-skills`                      | 返回三个版本化 Skill 元数据                       |
| GET  | `/api/v1/agent-mcp-connections?project_id=` | 查询白名单 MCP 连接，不含密钥                     |
| POST | `/api/v1/agent-mcp-connections/{id}/test`   | 独立 Worker 执行 stdio 工具发现和一次白名单调用   |

模型未配置时 Worker 立刻失败为 `MODEL_PROVIDER_NOT_CONFIGURED`；接口不会创建替代模型的成功结果。当前开发期没有正式认证/RBAC，不能视为多租户权限完成。

## 10. 第五阶段第二批 Profile 与 Production Task 接口

当前 OpenAPI 共 56 条路径，本批新增以下内部底座接口。

### 10.1 项目制作配置

| 方法  | 路径                                               | 说明                            |
| ----- | -------------------------------------------------- | ------------------------------- |
| GET   | `/api/v1/projects/{project_id}/production-profile` | 查询或自动创建项目 Profile      |
| PATCH | `/api/v1/projects/{project_id}/production-profile` | 以 `base_revision` 更新 Profile |

PATCH 的 revision 不匹配返回 `409 REVISION_CONFLICT`。Profile 枚举和组合非法时返回 422。除 `base_revision` 外，字段可省略以沿用现值，但一旦出现就不允许显式 `null`；显式 `null` 返回 `422 VALIDATION_ERROR`，不会写入数据库或产生 `INTERNAL_ERROR`。Profile 不包含 `content_mode`；Project create/update 的 `content_mode` 写入唯一物理列 `projects.project_type`。

### 10.2 Production Task

| 方法 | 路径                                                    | 说明                                         |
| ---- | ------------------------------------------------------- | -------------------------------------------- |
| POST | `/api/v1/projects/{project_id}/production-tasks`        | 创建 Task；必须提供 `Idempotency-Key` Header |
| GET  | `/api/v1/projects/{project_id}/production-tasks`        | 分页、状态和类型过滤                         |
| GET  | `/api/v1/production-tasks/{task_id}?project_id=`        | 查询 Task                                    |
| POST | `/api/v1/production-tasks/{task_id}/cancel?project_id=` | 取消 Task                                    |
| POST | `/api/v1/production-tasks/{task_id}/retry?project_id=`  | 将 FAILED/BLOCKED Task 重新入队              |
| GET  | `/api/v1/production-tasks/{task_id}/events?project_id=` | 查询追加式 Event                             |

公开创建请求不接受 `data_origin`、`initial_status`、`created_by` 或任何未声明字段；出现时返回 `422 VALIDATION_ERROR`。普通 HTTP API 固定由服务端写入 `data_origin=USER` 和 `status=QUEUED`，`created_by` 来自服务端可信上下文。未来 Agent Tool 或导入服务只能通过内部 Use Case 显式传入可信来源。

`task_type` 和 `target_type` 在摘要计算、冲突判断和持久化前统一转为大写。语义相同的 `project/generic` 与 `PROJECT/GENERIC` 使用同一摘要；同一幂等键对应不同业务内容时返回 `409 IDEMPOTENCY_KEY_REUSED`。

取消 RUNNING Task 时，当前活动 Attempt 同步变为 `CANCELLED`，设置取消请求和结束时间、清空 lease 有效期和 Task `current_attempt_id`，但保留 executor/owner 审计信息。Task Event 固定记录 `external_side_effect_cancelled=false`，不声称外部副作用已停止。已取消或已成功 Task 再次取消，以及 CANCELLED Task 重试，均返回 `409 TASK_INVALID_TRANSITION`。

Task API 不返回 lease owner、Attempt checkpoint 或 Attempt `updated_at`。Attempt `updated_at` 只作为内部可变审计字段维护。Task Event 只在 PostgreSQL；无 Outbox 或 Redis 任务队列。

### 10.3 Generic target

本批允许 `PROJECT / SCRIPT / EPISODE / ASSET / WORKFLOW`。目标必须属于当前项目；未知类型返回 `TARGET_TYPE_UNKNOWN`，跨项目返回 `TARGET_PROJECT_SCOPE_DENIED`，未注册的具体版本返回 `TARGET_VERSION_PARENT_MISMATCH`。

### 10.4 Approval 项目作用域

- `GET /api/v1/agent-approvals` 必须传 `project_id`，否则返回 `400 APPROVAL_PROJECT_REQUIRED`。
- `POST /api/v1/agent-approvals/{approval_id}/decide` 同样要求 `project_id`。
- 前端 Agent 页已传递当前项目 ID。

## 11. 第五阶段第三批故事、源文与结构化剧本接口

当前 OpenAPI 共 78 条路径。所有资源 ID 查询同时要求 `project_id`；跨项目统一 404。版本接口只追加，不提供版本正文 PATCH；激活必须提交 `base_revision` 和 `expected_current_version_id`。

所有 Story 域列表、对象、版本、Append 和 Activate 入口在读取资源前先校验 Project 可见性。项目软删除后统一返回 `404 PROJECT_NOT_FOUND`，不得继续读取、追加版本或激活旧版本。

### 11.1 SourceDocument / SourceVersion / SourceAnchor

| 方法 | 路径                                                 | 说明                                    |
| ---- | ---------------------------------------------------- | --------------------------------------- |
| POST | `/api/v1/projects/{project_id}/source-documents`     | 创建 SourceDocument、首版和段落 Anchors |
| GET  | `/api/v1/projects/{project_id}/source-documents`     | 列出项目源文                            |
| GET  | `/api/v1/source-documents/{id}?project_id=`          | 查询稳定源文容器                        |
| POST | `/api/v1/source-documents/{id}/versions?project_id=` | 创建不可变版本，可 `make_current`       |
| GET  | `/api/v1/source-documents/{id}/versions?project_id=` | 列出版本                                |
| GET  | `/api/v1/source-versions/{id}/anchors?project_id=`   | 列出段落 Anchor                         |

源文只接受 `IDEA / PLAIN_TEXT / MARKDOWN`。正文先执行 CRLF/CR -> LF 和 Unicode NFC，不 trim；digest 基于规范化 UTF-8。正文最大 10 MB。Anchor 使用 code point 半开区间并包含 snippet、anchor digest、prefix/suffix hash。

### 11.2 Story Bible

| 方法 | 路径                                                     | 说明                     |
| ---- | -------------------------------------------------------- | ------------------------ |
| GET  | `/api/v1/projects/{project_id}/story-bible`              | 查询或懒创建空容器       |
| POST | `/api/v1/projects/{project_id}/story-bible/versions`     | 创建内容版本和独立规则行 |
| GET  | `/api/v1/projects/{project_id}/story-bible/versions`     | 列出版本与规则           |
| POST | `/api/v1/story-bible-versions/{id}/activate?project_id=` | 激活当前版本             |

### 11.3 Character Bible / Relationship

| 方法 | 路径                                                                | 说明                       |
| ---- | ------------------------------------------------------------------- | -------------------------- |
| GET  | `/api/v1/projects/{project_id}/character-bibles`                    | 列出角色 Bible             |
| POST | `/api/v1/projects/{project_id}/character-bibles`                    | 绑定同项目 character Asset |
| GET  | `/api/v1/character-bibles/{id}?project_id=`                         | 查询稳定容器               |
| POST | `/api/v1/character-bibles/{id}/versions?project_id=`                | 创建不可变角色版本         |
| GET  | `/api/v1/character-bibles/{id}/versions?project_id=`                | 列出版本                   |
| POST | `/api/v1/character-bible-versions/{id}/activate?project_id=`        | 激活版本                   |
| GET  | `/api/v1/projects/{project_id}/character-relationships`             | 列出角色关系               |
| POST | `/api/v1/projects/{project_id}/character-relationships`             | 创建稳定关系对象           |
| GET  | `/api/v1/character-relationships/{id}?project_id=`                  | 查询关系                   |
| POST | `/api/v1/character-relationships/{id}/versions?project_id=`         | 创建关系版本               |
| GET  | `/api/v1/character-relationships/{id}/versions?project_id=`         | 列出关系版本               |
| POST | `/api/v1/character-relationship-versions/{id}/activate?project_id=` | 激活关系版本               |

### 11.4 Episode Outline

| 方法 | 路径                                                         | 说明                                 |
| ---- | ------------------------------------------------------------ | ------------------------------------ |
| GET  | `/api/v1/episodes/{id}/outline?project_id=`                  | 查询或懒创建分集大纲容器             |
| POST | `/api/v1/episodes/{id}/outline/versions?project_id=`         | 一次写入大纲、角色引用和 Source refs |
| GET  | `/api/v1/episodes/{id}/outline/versions?project_id=`         | 列出版本                             |
| POST | `/api/v1/episode-outline-versions/{id}/activate?project_id=` | 激活并复查跨集区间                   |

当前版本绑定同一 SourceVersion 的区间不能互相重叠；同项目其他 Episode 当前版本的源文区间也不能重叠。

Outline current 创建和 activation 在事务内对 Project 行加 `FOR UPDATE`，同一项目并发 overlap 检查串行执行。相同 SourceVersion/区间并发请求只允许一个成功，另一个返回 `409 OUTLINE_SOURCE_OVERLAP`。

### 11.5 Structured Script

| 方法 | 路径                                                           | 说明                                        |
| ---- | -------------------------------------------------------------- | ------------------------------------------- |
| GET  | `/api/v1/episodes/{id}/structured-script?project_id=`          | 查询或懒创建结构化剧本容器                  |
| POST | `/api/v1/episodes/{id}/structured-script/versions?project_id=` | 事务写入 PLAIN_TEXT 或完整 Scene/Block/Line |
| GET  | `/api/v1/episodes/{id}/structured-script/versions?project_id=` | 列出版本和结构                              |
| GET  | `/api/v1/structured-script-versions/{id}?project_id=`          | 查询完整版本                                |
| POST | `/api/v1/structured-script-versions/{id}/activate?project_id=` | 激活版本                                    |

PLAIN_TEXT 不允许 Scenes；STRUCTURED 至少一个 Scene。版本内 Scene/Block/Line key 和顺序唯一；Speaker 必须是同项目 character Asset。

Legacy Script 必须等于当前 Episode 的 `script_id`；PLAIN_TEXT 必须绑定 Legacy Script；Revision 必须存在。Outline Version 必须属于当前 Episode，但可以是历史版本。

### 11.6 稳定错误码

- `SOURCE_FORMAT_UNSUPPORTED`
- `SOURCE_ANCHOR_INVALID`
- `CONTENT_TOO_LARGE`
- `REVISION_CONFLICT`
- `CURRENT_VERSION_CONFLICT`
- `CHARACTER_BIBLE_ASSET_INVALID`
- `CHARACTER_RELATIONSHIP_INVALID`
- `OUTLINE_SOURCE_OVERLAP`
- `STRUCTURED_SCRIPT_INVALID`
- `STRUCTURED_SCRIPT_LEGACY_MISMATCH`
- `STRUCTURED_SCRIPT_OUTLINE_MISMATCH`
- `SCRIPT_SPEAKER_INVALID`
- `PROJECT_SCOPE_DENIED`

## 12. 第五阶段第四批 A 资产版本与连续性接口

第四批 A 完成时 OpenAPI 共 100 条路径。新增直接资源接口均强制 `project_id`；项目软删除后统一返回 `404 PROJECT_NOT_FOUND`。AssetVersion、VariantVersion、StateVersion 和 OutfitVersion 均只追加，不提供正文 PATCH；current 激活必须提交 `base_revision` 和 `expected_current_version_id`。

### 12.1 AssetVersion

| 方法 | 路径                                                       | 说明                         |
| ---- | ---------------------------------------------------------- | ---------------------------- |
| GET  | `/api/v1/assets/{asset_id}/versions?project_id=`           | 列出不可变资产版本           |
| POST | `/api/v1/assets/{asset_id}/versions?project_id=`           | 基于 current 创建新快照      |
| GET  | `/api/v1/asset-versions/{version_id}?project_id=`          | 查询版本、类型详情和媒体绑定 |
| POST | `/api/v1/asset-versions/{version_id}/activate?project_id=` | 激活历史版本                 |

旧 `PATCH /api/v1/assets/{asset_id}` 保留，但服务端创建并激活新 AssetVersion，不再原地覆盖 v1。

### 12.2 Alias / Media Binding

| 方法   | 路径                                                                 | 说明                         |
| ------ | -------------------------------------------------------------------- | ---------------------------- |
| GET    | `/api/v1/assets/{asset_id}/aliases/import-preview?project_id=`       | 旧 aliases 文本候选预览      |
| GET    | `/api/v1/assets/{asset_id}/aliases?project_id=`                      | 列出规范化别名               |
| POST   | `/api/v1/assets/{asset_id}/aliases?project_id=`                      | 创建别名                     |
| DELETE | `/api/v1/assets/{asset_id}/aliases/{alias_id}?project_id=`           | 删除别名                     |
| GET    | `/api/v1/asset-versions/{version_id}/media?project_id=`              | 列出版本媒体绑定             |
| POST   | `/api/v1/asset-versions/{version_id}/media?project_id=`              | 基于当前版本创建带媒体新快照 |
| DELETE | `/api/v1/asset-versions/{version_id}/media/{binding_id}?project_id=` | 基于当前版本创建去媒体新快照 |

历史版本媒体挂载或卸载返回 `409 ASSET_VERSION_IMMUTABLE`。媒体角色规范化大写，至少支持 `REFERENCE / MODEL_SHEET / MULTI_ANGLE / VOICE / GENERATED_LOOK`。

### 12.3 Variant

| 方法   | 路径                                                                         | 说明                                |
| ------ | ---------------------------------------------------------------------------- | ----------------------------------- |
| GET    | `/api/v1/assets/{asset_id}/variants?project_id=`                             | 列出稳定 Variant                    |
| POST   | `/api/v1/assets/{asset_id}/variants?project_id=`                             | 创建 Variant                        |
| GET    | `/api/v1/asset-variants/{variant_id}?project_id=`                            | 查询 Variant                        |
| GET    | `/api/v1/asset-variants/{variant_id}/versions?project_id=`                   | 列出 VariantVersion                 |
| POST   | `/api/v1/asset-variants/{variant_id}/versions?project_id=`                   | 创建 VariantVersion                 |
| POST   | `/api/v1/asset-variant-versions/{version_id}/activate?project_id=`           | 激活 VariantVersion                 |
| GET    | `/api/v1/asset-variant-versions/{version_id}/media?project_id=`              | 列出版本媒体绑定                    |
| POST   | `/api/v1/asset-variant-versions/{version_id}/media?project_id=`              | 创建带目标媒体的新 VariantVersion   |
| DELETE | `/api/v1/asset-variant-versions/{version_id}/media/{binding_id}?project_id=` | 创建去除目标媒体的新 VariantVersion |

Variant 扩展属性 JSONB 必须有 `attributes_schema_version`，数据库和应用均限制 16 KB。VariantVersion 的 `source_asset_version_id` 必须属于同一 Asset；未提供时使用 Asset current，缺失 current 返回 `409 ASSET_VERSION_REQUIRED`。content/basis digest 均包含来源 AssetVersion ID 和 content digest。

AssetVersion 与 VariantVersion 的 content digest 覆盖完整媒体集合，包括 `media_id / role / ordinal / sha256`。媒体变化必须创建并激活新版本，历史版本只读。

### 12.4 CharacterState / Outfit

| 方法   | 路径                                                                          | 说明               |
| ------ | ----------------------------------------------------------------------------- | ------------------ |
| GET    | `/api/v1/assets/{character_asset_id}/states?project_id=`                      | 列出角色状态       |
| POST   | `/api/v1/assets/{character_asset_id}/states?project_id=`                      | 创建状态容器       |
| GET    | `/api/v1/character-states/{state_id}/versions?project_id=`                    | 列出状态版本       |
| POST   | `/api/v1/character-states/{state_id}/versions?project_id=`                    | 创建状态版本       |
| POST   | `/api/v1/character-state-versions/{version_id}/activate?project_id=`          | 激活状态版本       |
| GET    | `/api/v1/assets/{character_asset_id}/outfits?project_id=`                     | 列出服装           |
| POST   | `/api/v1/assets/{character_asset_id}/outfits?project_id=`                     | 创建服装容器       |
| GET    | `/api/v1/character-outfits/{outfit_id}/versions?project_id=`                  | 列出服装版本       |
| POST   | `/api/v1/character-outfits/{outfit_id}/versions?project_id=`                  | 创建服装版本       |
| POST   | `/api/v1/character-outfit-versions/{version_id}/activate?project_id=`         | 激活服装版本       |
| GET    | `/api/v1/character-state-versions/{version_id}/outfits?project_id=`           | 列出状态/服装关联  |
| POST   | `/api/v1/character-state-versions/{version_id}/outfits?project_id=`           | 关联同角色服装版本 |
| DELETE | `/api/v1/character-state-versions/{version_id}/outfits/{link_id}?project_id=` | 删除关联           |

State/Outfit 必须绑定同项目 character Asset；State 版本分集必须同项目，起止分集顺序由应用层校验。

### 12.5 稳定错误码

- `ASSET_VERSION_NOT_FOUND`
- `ASSET_VERSION_REQUIRED`
- `ASSET_VERSION_IMMUTABLE`
- `ASSET_ALIAS_CONFLICT`
- `ASSET_MEDIA_BINDING_CONFLICT`
- `ASSET_VARIANT_ATTRIBUTES_TOO_LARGE`
- `ASSET_VARIANT_SOURCE_MISMATCH`
- `CHARACTER_ASSET_INVALID`
- `CHARACTER_STATE_EPISODE_RANGE_INVALID`
- `CHARACTER_OUTFIT_VARIANT_MISMATCH`
- `CHARACTER_STATE_OUTFIT_MISMATCH`
- `MEDIA_IN_USE`

## 14. 第五阶段第五批场景、事件、镜头和分镜接口

当前 OpenAPI 共 185 paths / 290 operations。所有资源以
`/api/v1/projects/{project_id}` 为项目作用域；列表接口要求 `episode_id`。

### 14.1 Scene

| 方法       | 路径                                                              | 说明                                |
| ---------- | ----------------------------------------------------------------- | ----------------------------------- |
| GET/POST   | `/projects/{id}/scenes`                                           | 按 Episode 列出/创建 Scene          |
| GET/DELETE | `/projects/{id}/scenes/{scene_id}`                                | 读取/归档 Scene                     |
| GET/POST   | `/projects/{id}/scenes/{scene_id}/versions`                       | 版本历史/创建完整版本               |
| POST       | `/projects/{id}/scenes/{scene_id}/versions/{version_id}/activate` | current 激活                        |
| POST       | `/projects/{id}/episodes/{episode_id}/scenes/reorder`             | 提交 Episode 完整 Scene ID 集合排序 |

SceneVersion 请求可含 `scene_assets / characters / props / script_scenes`。所有引用必须同项目；ScriptScene 必须属于当前 Episode 的 StructuredScriptVersion。

### 14.2 StoryEvent

| 方法       | 路径                                                                    | 说明          |
| ---------- | ----------------------------------------------------------------------- | ------------- |
| GET/POST   | `/projects/{id}/story-events`                                           | 列出/创建事件 |
| GET/DELETE | `/projects/{id}/story-events/{event_id}`                                | 读取/归档事件 |
| GET/POST   | `/projects/{id}/story-events/{event_id}/versions`                       | 版本历史/创建 |
| POST       | `/projects/{id}/story-events/{event_id}/versions/{version_id}/activate` | current 激活  |
| POST       | `/projects/{id}/episodes/{episode_id}/story-events/reorder`             | 完整事件排序  |

版本请求含 `participants / script_lines`。Participant 保存角色、状态版本、知情前后、决策与道具状态；线引用保存 StructuredScriptVersion + ScriptLine。

### 14.3 Shot

| 方法       | 路径                                                            | 说明                                  |
| ---------- | --------------------------------------------------------------- | ------------------------------------- |
| GET/POST   | `/projects/{id}/shots`                                          | 列出/创建 Shot                        |
| GET/DELETE | `/projects/{id}/shots/{shot_id}`                                | 读取/归档；被 Storyboard 引用返回 409 |
| GET/POST   | `/projects/{id}/shots/{shot_id}/versions`                       | 版本历史/创建                         |
| POST       | `/projects/{id}/shots/{shot_id}/versions/{version_id}/activate` | current 激活                          |
| POST       | `/projects/{id}/episodes/{episode_id}/shots/reorder`            | 完整 Shot 排序                        |

ShotVersion 请求含 `asset_refs / script_lines / continuity_refs`。至少提供 ScriptLine 或 `action_source_note`；production_type/generation_route 由服务端项目 Profile 快照。

### 14.4 Storyboard

| 方法       | 路径                                                                        | 说明          |
| ---------- | --------------------------------------------------------------------------- | ------------- |
| GET/POST   | `/projects/{id}/storyboards`                                                | 列出/创建     |
| GET/DELETE | `/projects/{id}/storyboards/{storyboard_id}`                                | 读取/归档     |
| GET/POST   | `/projects/{id}/storyboards/{storyboard_id}/versions`                       | 版本历史/创建 |
| POST       | `/projects/{id}/storyboards/{storyboard_id}/versions/{version_id}/activate` | current 激活  |

StoryboardVersion 请求 `panels`，每 Panel 可关联同 Episode ShotVersion，并以 `media` 输入 Media ID/role/ordinal。读取返回媒体 SHA-256。

### 14.5 Motion Comic Sequence

| 方法       | 路径                                                                                 | 说明                       |
| ---------- | ------------------------------------------------------------------------------------ | -------------------------- |
| GET/POST   | `/projects/{id}/motion-comic-sequences`                                              | 仅 MOTION_COMIC；列出/创建 |
| GET/DELETE | `/projects/{id}/motion-comic-sequences/{sequence_id}`                                | 读取/归档                  |
| GET/POST   | `/projects/{id}/motion-comic-sequences/{sequence_id}/versions`                       | 版本历史/创建              |
| POST       | `/projects/{id}/motion-comic-sequences/{sequence_id}/versions/{version_id}/activate` | current 激活               |

SequenceVersion 的 `panels` 引用既有 MotionComicPanel + MotionComicPanelVersion，panel_order 和 panel_id 在版本内唯一，可附同集 ShotVersion。

### 14.6 稳定错误码

- `PRODUCTION_TYPE_MISMATCH`
- `PRODUCTION_CAPABILITY_NOT_READY`
- `GENERATION_ROUTE_REQUIRED`
- `ORDER_SET_MISMATCH`
- `SCRIPT_SCENE_MISMATCH`
- `SCRIPT_LINE_MISMATCH`
- `STRUCTURED_SCRIPT_EPISODE_MISMATCH`
- `SHOT_CONTINUITY_SELF_REFERENCE`
- `SHOT_CONTINUITY_EPISODE_MISMATCH`
- `SCENE_IN_USE`
- `SHOT_IN_USE`
- `MEDIA_IN_USE`

带不可变 AssetVersion 或 VariantVersion 引用的媒体删除返回 `409 MEDIA_IN_USE`；必须保留历史引用。

## 13. 第五阶段第四批 B 真人/2D 动漫专业资料接口

当前 OpenAPI 共 162 条路径、252 个操作。所有接口均以
`/api/v1/projects/{project_id}/professional` 为前缀，先校验项目可见性和制作类型：

- LIVE_ACTION 仅允许真人专业接口。
- ANIME_2D 仅允许 2D 动漫专业接口。
- MOTION_COMIC 仅允许动态漫 Panel 接口。
- 其他类型返回 `409 PRODUCTION_TYPE_MISMATCH`，不猜测制作类型。

### 13.1 真人专业资料

| 方法            | 路径族                                                         | 说明                         |
| --------------- | -------------------------------------------------------------- | ---------------------------- |
| GET/POST/DELETE | `/live/character-profiles`                                     | 角色表演稳定容器、列表和归档 |
| GET/POST        | `/live/character-profiles/{id}/versions`                       | 表演版本历史与新版本         |
| POST            | `/live/character-profiles/{id}/versions/{version_id}/activate` | current 激活                 |
| GET/POST/DELETE | `/live/wardrobes`                                              | 服装造型稳定容器、列表和归档 |
| GET/POST        | `/live/wardrobes/{id}/versions`                                | 造型版本历史与新版本         |
| POST            | `/live/wardrobes/{id}/versions/{version_id}/activate`          | current 激活                 |
| GET/POST/DELETE | `/live/scene-profiles`                                         | 场景制作稳定容器、列表和归档 |
| GET/POST        | `/live/scene-profiles/{id}/versions`                           | 场景制作版本历史与新版本     |
| POST            | `/live/scene-profiles/{id}/versions/{version_id}/activate`     | current 激活                 |
| GET/POST/DELETE | `/live/camera-setups`                                          | 机位稳定容器、列表和归档     |
| GET/POST        | `/live/camera-setups/{id}/versions`                            | 机位版本历史与新版本         |
| POST            | `/live/camera-setups/{id}/versions/{version_id}/activate`      | current 激活                 |
| GET/POST/DELETE | `/live/performance-notes`                                      | 表演笔记稳定容器、列表和归档 |
| GET/POST        | `/live/performance-notes/{id}/versions`                        | 笔记版本历史与新版本         |
| POST            | `/live/performance-notes/{id}/versions/{version_id}/activate`  | current 激活                 |

角色、场景、AssetVersion、VariantVersion、OutfitVersion、CharacterStateVersion 和分集均必须同项目；跨角色或跨项目引用拒绝。专业媒体输入保存 `media_id / role / ordinal`，服务端写入媒体 SHA-256。

### 13.2 Anime Style / Character

| 方法            | 路径族                                                          | 说明                                                   |
| --------------- | --------------------------------------------------------------- | ------------------------------------------------------ |
| GET/POST        | `/anime/style-bible`                                            | 查询或初始化项目 Style Bible；不存在时 GET 返回 `null` |
| GET/POST        | `/anime/style-bible/versions`                                   | Style Bible 版本历史与新版本                           |
| POST            | `/anime/style-bible/versions/{version_id}/activate`             | current 激活                                           |
| GET/POST/DELETE | `/anime/character-designs`                                      | CharacterDesign 稳定容器                               |
| GET/POST        | `/anime/character-designs/{id}/versions`                        | 角色设计版本                                           |
| POST            | `/anime/character-designs/{id}/versions/{version_id}/activate`  | current 激活                                           |
| POST            | `/anime/model-sheets`                                           | 创建不可变三视图版本                                   |
| GET             | `/anime/character-design-versions/{id}/model-sheets`            | 列出设计版本的三视图                                   |
| GET             | `/anime/model-sheets/{version_id}`                              | 查询三视图、View 和媒体                                |
| GET/POST/DELETE | `/anime/expressions`                                            | 表情稳定容器                                           |
| GET/POST        | `/anime/expressions/{id}/versions`、`.../{version_id}/activate` | 表情版本与激活                                         |
| GET/POST/DELETE | `/anime/poses`                                                  | 姿势稳定容器                                           |
| GET/POST        | `/anime/poses/{id}/versions`、`.../{version_id}/activate`       | 姿势版本与激活                                         |
| GET/POST/DELETE | `/anime/actions`                                                | 动作稳定容器                                           |
| GET/POST        | `/anime/actions/{id}/versions`、`.../{version_id}/activate`     | 动作版本、关键帧与激活                                 |

ModelSheet 的 `view_type / ordinal` 在版本内唯一。Expression、Pose 和 Action 绑定 CharacterDesignVersion；Action keyframe 的 pose/expression 引用还必须属于同一角色。

### 13.3 Anime Costume / Scene / Prop / Timeline

| 方法            | 路径族                                                              | 说明                            |
| --------------- | ------------------------------------------------------------------- | ------------------------------- |
| GET/POST/DELETE | `/anime/costume-designs`                                            | CostumeDesign 稳定容器          |
| GET/POST        | `/anime/costume-designs/{id}/versions`、`.../{version_id}/activate` | 服装设计版本与激活              |
| GET/POST/DELETE | `/anime/scene-designs`                                              | SceneDesign 稳定容器            |
| GET/POST        | `/anime/scene-designs/{id}/versions`、`.../{version_id}/activate`   | 场景设计版本、Layer 与激活      |
| GET/POST/DELETE | `/anime/prop-designs`                                               | PropDesign 稳定容器             |
| GET/POST        | `/anime/prop-designs/{id}/versions`、`.../{version_id}/activate`    | 道具设计版本与激活              |
| GET/POST/DELETE | `/anime/timelines`                                                  | AnimationTimeline 稳定容器      |
| GET/POST        | `/anime/timelines/{id}/versions`、`.../{version_id}/activate`       | Timeline/Track/Event 版本与激活 |

Timeline 的 Episode/CharacterDesign 必须与稳定容器一致；Track ordinal 和 Event ordinal 在父对象内唯一，事件结束不得超出 duration。事件动作、表情、姿势引用必须同项目，并在时间线限定角色时同角色。

### 13.4 Motion Comic Panel

| 方法            | 路径                                                       | 说明                       |
| --------------- | ---------------------------------------------------------- | -------------------------- |
| GET/POST/DELETE | `/motion-comic/panels`                                     | Panel 稳定容器、列表和归档 |
| GET             | `/motion-comic/panels/{id}`                                | 查询 Panel                 |
| GET/POST        | `/motion-comic/panels/{id}/versions`                       | Panel 版本历史与新版本     |
| POST            | `/motion-comic/panels/{id}/versions/{version_id}/activate` | current 激活               |

Panel 的角色、场景、道具设计版本引用使用独立关系表；本批不创建正式 Shot/Storyboard，不执行媒体生成或视频合成。

### 13.5 稳定错误码

- `PRODUCTION_TYPE_MISMATCH`
- `ASSET_TYPE_MISMATCH`
- `ASSET_VERSION_REQUIRED`
- `ASSET_VERSION_MISMATCH`
- `ASSET_VARIANT_VERSION_MISMATCH`
- `CHARACTER_OUTFIT_VERSION_MISMATCH`
- `CHARACTER_STATE_VERSION_MISMATCH`
- `ANIME_DESIGN_CHARACTER_MISMATCH`
- `ANIME_KEYFRAME_REFERENCE_MISMATCH`
- `ANIMATION_EVENT_REFERENCE_MISMATCH`
- `ANIMATION_TIMELINE_SCOPE_MISMATCH`
- `PROFESSIONAL_MEDIA_CONFLICT`
- `MEDIA_IN_USE`

## 15. 第五阶段第六批 Prompt、审核与失效传播接口

当前 OpenAPI 共 207 条路径、318 个操作。新增接口均为项目作用域；单资源路径通过 `project_id` 查询参数校验可见项目。

### 15.1 Prompt

| 方法     | 路径                                                  | 说明             |
| -------- | ----------------------------------------------------- | ---------------- |
| GET/POST | `/projects/{id}/prompts`                              | Prompt 列表/创建 |
| GET      | `/prompts/{prompt_id}?project_id=`                    | 读取稳定 Prompt  |
| GET/POST | `/prompts/{prompt_id}/versions?project_id=`           | 版本历史/创建    |
| POST     | `/prompts/{prompt_id}/versions/{version_id}/activate` | revision 激活    |

PromptVersion 请求包含 instruction、negative prompt、reference slots 和 constraints。reference slot 的 source type 使用服务端白名单，绑定真实版本稳定 ID/version ID 和摘要；不接收 Provider、ComfyUI 节点或 GPU 参数。

### 15.2 Review 与版本锁

| 方法     | 路径                                           | 说明                     |
| -------- | ---------------------------------------------- | ------------------------ |
| GET/POST | `/projects/{id}/reviews`                       | 审核历史/创建            |
| GET      | `/reviews/{review_id}?project_id=`             | 读取审核                 |
| POST     | `/reviews/{review_id}/lock?project_id=`        | 基于 APPROVED 审核创建锁 |
| GET      | `/projects/{id}/version-locks`                 | ACTIVE 锁列表            |
| POST     | `/version-locks/{lock_id}/release?project_id=` | 受控解锁并追加事件       |

ReviewDecisionCreate 不接收客户端 content/basis digest。服务端按 target type + stable target ID + target version ID 读取真实版本摘要并写入；版本父对象不匹配、supersede 跨版本或摘要无法核对时拒绝。

### 15.3 ContinuityIssue

| 方法     | 路径                                               | 说明           |
| -------- | -------------------------------------------------- | -------------- |
| GET/POST | `/projects/{id}/continuity-issues`                 | 列表/创建      |
| GET      | `/continuity-issues/{issue_id}?project_id=`        | 读取问题与证据 |
| GET      | `/continuity-issues/{issue_id}/events?project_id=` | 追加式状态事件 |
| POST     | `/continuity-issues/{issue_id}/status?project_id=` | 状态变化/解决  |

Issue evidence 使用独立引用，数据库校验真实同项目 source 和摘要。状态变化记录 previous/new status、actor、note 和时间。

### 15.4 Artifact / Basis / stale

| 方法     | 路径                                                      | 说明                    |
| -------- | --------------------------------------------------------- | ----------------------- |
| GET/POST | `/projects/{id}/artifacts`                                | 稳定 Artifact 列表/创建 |
| GET      | `/artifacts/{artifact_id}?project_id=`                    | 读取稳定 Artifact       |
| GET/POST | `/artifacts/{artifact_id}/versions?project_id=`           | 版本历史/创建           |
| POST     | `/artifacts/{artifact_id}/versions/{version_id}/activate` | 激活历史版本            |
| GET      | `/artifact-versions/{version_id}?project_id=`             | 读取版本与 Inputs/Media |
| GET      | `/artifact-versions/{version_id}/dependencies`            | 读取显式依赖            |
| POST     | `/projects/{id}/artifact-dependency-edges`                | 追加依赖边              |
| POST     | `/projects/{id}/stale-propagation`                        | 幂等触发 stale          |
| POST     | `/artifacts/{artifact_id}/recalculate`                    | 受控 CURRENT 重算       |

StaleTrigger 由服务端从 source version 读取稳定 source ID，不接受客户端指定传播起点 stable ID。传播沿真实依赖边递归；`currency_status` 只位于稳定 Artifact，版本正文不改写。

### 15.5 稳定错误码

- `PROMPT_TARGET_TYPE_UNSUPPORTED`
- `PROMPT_TARGET_NOT_FOUND`
- `REFERENCE_VERSION_REQUIRED`
- `REFERENCE_PARENT_MISMATCH`
- `REVIEW_TARGET_MISMATCH`
- `REVIEW_SUPERSEDE_MISMATCH`
- `REVIEW_ALREADY_SUPERSEDED`
- `REVIEW_SUPERSEDED`
- `REVIEW_NOT_APPROVED`
- `REVIEW_DIGEST_MISMATCH`
- `TARGET_ALREADY_LOCKED`
- `CONTENT_LOCKED`
- `CONTINUITY_SCOPE_MISMATCH`
- `ARTIFACT_DEPENDENCY_CYCLE`
- `STALE_DEPTH_EXCEEDED`
- `ARTIFACT_BASIS_STALE`

## 16. 第五阶段第七批 Production Task Worker 与任务工作台

当前 OpenAPI 共 215 条路径、327 个操作。所有任务列表、单资源读取和操作均要求 `project_id` 作用域；项目软删除后直接入口返回 404。

### 16.1 Task 列表、详情与控制

| 方法     | 路径                                               | 说明                         |
| -------- | -------------------------------------------------- | ---------------------------- |
| GET/POST | `/projects/{id}/production-tasks`                 | 项目任务列表/创建            |
| GET      | `/production-tasks/{task_id}?project_id=`          | Task 详情与运行摘要          |
| POST     | `/production-tasks/{task_id}/cancel?project_id=`   | 取消 Task 和当前 Attempt     |
| POST     | `/production-tasks/{task_id}/retry?project_id=`    | FAILED Task 重新排队         |
| POST     | `/production-tasks/{task_id}/requeue?project_id=`  | 依赖满足后的 BLOCKED 重排队  |
| GET      | `/production-tasks/{task_id}/attempts?project_id=` | Attempt 历史                 |
| GET      | `/production-tasks/{task_id}/events?project_id=`   | 增量 Event                   |
| GET      | `/production-tasks/{task_id}/checkpoints`          | Attempt checkpoint 摘要      |
| GET      | `/production-tasks/{task_id}/dependencies`         | 上游依赖                     |
| POST     | `/production-tasks/{task_id}/dependencies`         | 添加依赖并重新计算 blocker   |
| GET      | `/production-tasks/{task_id}/blockers`             | ACTIVE/RELEASED blocker      |
| POST     | `/production-task-blockers/{blocker_id}/release`   | 按真实依赖条件重新检查释放   |

Task 创建固定服务端来源 `USER + QUEUED`，并写入初始 Event。`Idempotency-Key` 在项目内唯一；同键不同规范化请求返回 409。`max_attempts` 和 `timeout_seconds` 未提供时使用服务端 Worker 配置。

非法状态转换返回 409 `TASK_INVALID_TRANSITION`。取消不会声称外部副作用已经停止；retry 只接受 FAILED；BLOCKED 使用 requeue 且仍有 ACTIVE blocker 时拒绝。

Attempt 公共 DTO 不返回内部 `lease_owner`。checkpoint 使用独立追加表，保存 phase、state、schema version 和 SHA-256。

### 16.2 SSE

| 方法 | 路径                                      | 说明                     |
| ---- | ----------------------------------------- | ------------------------ |
| GET  | `/production-tasks/{task_id}/events/stream` | 可恢复增量 Task Event SSE |

支持 `Last-Event-ID` Header 或 `after_seq` Query。SSE `id` 等于 Event `seq`，`event` 等于 `event_type`；断线重连从最后序号继续。终态事件发送完成后关闭连接。

### 16.3 Executor

本批只允许注册的服务端 Executor：

- `PROMPT_VALIDATE` → `PROMPT_VERSION`
- `STALE_PROPAGATE` → 服务端白名单业务/Artifact 版本
- `ARTIFACT_RECURRENCY_CHECK` → `ARTIFACT`
- `GOVERNANCE_VALIDATE` → `VERSION_LOCK`

未知类型明确失败，不回退 Mock。执行输入来自 Task target/version/digest，不接受客户端任意命令、Provider 参数或密钥。

### 16.4 Canvas read-only projection

| 方法 | 路径                                               | 说明                                |
| ---- | -------------------------------------------------- | ----------------------------------- |
| GET  | `/workflows/{id}/production-task-projection?project_id=` | Task 节点只读状态与跳转摘要    |

Canvas `business.task` 节点只保存 `ref_type='task'`、`ref_id`、坐标、尺寸和视图配置。读取时可附加 Task 状态、最近 Event seq/type 和项目任务路由，不返回完整 Task 业务对象，也不把 Task 状态写入节点表或节点配置。

### 16.5 稳定错误码

- `PRODUCTION_TASK_NOT_FOUND`
- `TASK_TYPE_UNKNOWN`
- `TASK_TARGET_TYPE_INVALID`
- `TASK_INVALID_TRANSITION`
- `TASK_LEASE_LOST`
- `TASK_TIMEOUT`
- `TASK_MAX_ATTEMPTS_EXCEEDED`
- `TASK_BLOCKER_UNMET`
- `TASK_BLOCKER_NOT_FOUND`
- `TASK_DEPENDENCY_CYCLE`
- `TASK_CHECKPOINT_INVALID`
- `UNKNOWN_EXECUTOR`
- `VERSION_LOCK_NOT_FOUND`
- `VERSION_LOCK_REVIEW_INVALID`
- `VERSION_LOCK_DIGEST_MISMATCH`

## 17. 第五阶段第八批 Agent 生产 Tool、上下文与业务链接

当前 OpenAPI 共 216 paths / 328 operations。生产 Tool 不是公网任意 Tool 代理；它们由 Agent Runtime 按 Profile Tool Scope 选择、由 Worker 执行，并复用既有业务 API 的 Application Use Case。

### 17.1 Agent Session 上下文

`POST /projects/{project_id}/agent-sessions` 的 `context` 数组只接受顶层 `target_type`、`target_id`、可选 `target_version_id` 和 `role`：

| target_type | 说明 | 版本要求 |
| --- | --- | --- |
| SCRIPT / EPISODE / PRODUCTION_TASK | 剧本、分集、任务引用 | 不接受版本 ID |
| SCENE / SHOT / STORYBOARD / PROMPT / ARTIFACT | 制作对象 | 版本 ID 必须属于指定稳定对象；未提供时读 current |
| ASSET | 角色/场景/道具资产 | 版本 ID 必须属于指定 Asset |

所有目标在服务端强制同组织/项目查询；跨项目返回 404。Session 返回 `production_type`、`generation_route`、`capability_status` 和已解析上下文标签。

### 17.2 Run 业务链接

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/agent-runs/{run_id}/business-links?project_id=` | 返回当前项目 Run 中 Tool 实际创建/更新的业务对象、版本、动作和前端路由 |

业务链接与 Tool 成功在 Worker 同一事务提交。`target_type` 白名单包括 Script/Episode/Scene/Shot/Storyboard/Asset/Prompt/Artifact/ProductionTask/VersionLock/ReviewDecision/MotionPanel/MotionSequence/AnimeDesign/AnimeModelSheet/AnimeStyleBible/CanvasNode。

### 17.3 Profile 与生产 Tool

四个工作模式：

- `director`：统筹故事板、Prompt、Review/Lock、Artifact、Task 和 Canvas 引用。
- `writer`：故事结构、Scene/Event/Shot、Prompt；不能审核锁。
- `visual_director`：专业视觉设计、动态漫 Panel/Sequence、Prompt/Task/Canvas；不能改写审核决定范围。
- `reviewer`：读取真实上下文并审核锁；不能创建镜头、Prompt 或 Task。

生产 Tool：

| Tool | 类型 | 业务副作用 |
| --- | --- | --- |
| `production.get_context` | read | 读取真实分集、资产版本、Scene/Shot/Storyboard/Prompt/Review/Artifact/Task/Workflow ID |
| `production.create_storyboard_bundle` | write | 创建 Scene/StoryEvent/Shot/Storyboard 稳定对象与版本 |
| `anime.create_character_design` | write | 创建 ANIME_2D Style Bible、CharacterDesign、ModelSheet |
| `motion_comic.create_panel` | write | 创建 MOTION_COMIC PanelVersion |
| `motion_comic.create_sequence` | write | 引用真实 PanelVersion，创建 MotionComicSequenceVersion |
| `prompt.create_version` | write | 创建 PromptVersion、真实引用槽位和约束 |
| `review.approve_and_lock` | write | 服务端摘要审核并创建受控 VersionLock |
| `artifact.record_version` | write | 创建 ArtifactVersion、Basis Inputs 与依赖 |
| `production.schedule_checks` | write | 创建 Prompt/Governance/Artifact 三个 ProductionTask 与依赖 |
| `production.get_task_status` | read | 只轮询当前项目 Task 真实终态 |

所有写 Tool 强制 `approval_policy=always`、`idempotency=required`，输入使用 `extra=forbid`。拒绝 identity、URL、SQL、文件路径、Provider 参数和跨项目 ID。

### 17.4 Capability 门禁

- `ANIME_3D` 只允许历史结构读取，写 Tool 返回 `CAPABILITY_UNAVAILABLE`。
- `capability_status != READY` 返回 `PRODUCTION_CAPABILITY_NOT_READY`。
- `generation_route` 未明确返回 `GENERATION_ROUTE_REQUIRED`。
- 非目标 Production Type 返回 `PRODUCTION_TYPE_MISMATCH`。

### 17.5 稳定错误码

- `CAPABILITY_UNAVAILABLE`
- `PRODUCTION_CAPABILITY_NOT_READY`
- `PRODUCTION_TYPE_MISMATCH`
- `GENERATION_ROUTE_REQUIRED`
- `TOOL_PROJECT_SCOPE_DENIED`
- `TOOL_SCOPE_DENIED`
- `TOOL_ARGUMENT_INVALID`
- `MOTION_SEQUENCE_NOT_FOUND`
- `PRODUCTION_TASK_NOT_FOUND`
- `TOOL_EXECUTION_FAILED`
- `AGENT_CONTEXT_TYPE_INVALID`
- `AGENT_CONTEXT_NOT_FOUND`
- `AGENT_CONTEXT_VERSION_INVALID`
- `AGENT_CONTEXT_VERSION_MISMATCH`
- `APPROVAL_REJECTED`
- `APPROVAL_EXPIRED`
- `IDEMPOTENCY_KEY_REUSED`

## 18. 第五阶段第九批 项目导出、Manifest 与 ZIP

当前 OpenAPI 共 225 paths / 339 operations。所有 Export、Version 和下载接口必须校验项目 Scope；项目软删除后返回 404。

### 18.1 Export 与版本

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET/POST | `/projects/{project_id}/exports` | 项目导出列表/创建首个 Version |
| GET | `/projects/{project_id}/export-sources` | 当前可导出的真实版本与活动素材，最多 1,000 项 |
| GET | `/exports/{export_id}?project_id=` | 稳定 Export 与 current Version/Items |
| GET/POST | `/exports/{export_id}/versions?project_id=` | 版本历史/追加不可变 Version |
| GET | `/exports/{export_id}/versions/{version_id}?project_id=` | 读取 Version 与 Items |
| POST | `/exports/{export_id}/versions/{version_id}/activate?project_id=` | revision + expected current 激活 |

`POST` 需要 `Idempotency-Key`。项目级事务 advisory lock 串行化相同键；相同内容复用已有 Version，同键不同内容返回 409。创建/追加请求只接受真实 `source_type/source_id/source_version_id`，不接受相对路径、MIME、SHA、storage key 或 Provider 参数。

### 18.2 Manifest 与 ZIP

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/exports/{export_id}/versions/{version_id}/manifest?project_id=` | 从数据库重建规范 manifest JSON |
| GET | `/exports/{export_id}/versions/{version_id}/package?project_id=` | 下载真实 ZIP |
| GET | `/exports/{export_id}/versions/{version_id}/verify?project_id=` | 重新读取 ZIP 并返回完整性结果 |

Manifest 响应：

- `Content-Type: application/json`
- `Content-Disposition: attachment`
- `X-Export-SHA256`：对应 Version 的 ZIP SHA-256
- `X-Manifest-SHA256`：当前下载 manifest 的 SHA-256

ZIP 响应：

- `Content-Type: application/zip`
- `X-Export-SHA256`、`X-Media-SHA256`
- `ETag` 与 ZIP SHA-256 一致
- `X-Content-Type-Options: nosniff`

Verify 返回 `valid`、export/manifest/zip 摘要、item/entry count、total bytes、控制项和错误列表。控制项包括 ZIP readable、CRC、entry count、path safe/unique、manifest exact、hash/size match、size limit、compression ratio 和 database digest。

### 18.3 Manifest Schema v1

规范 manifest 包含：

- schema/application/content schema version。
- Project ID/name/content mode。
- Export ID/name/version ID/version number。
- generated_at。
- basis digest 与真实来源 type/id/version/source digest/ordinal。
- files 的 relative_path、SHA-256、MIME、size、ordinal、source IDs 和 media ID。

ZIP 固定包含 `manifest.json` 与全部 Items；条目时间、权限和排序固定，避免无关时间戳漂移。

### 18.4 稳定错误码

- `PRODUCTION_EXPORT_NOT_FOUND`
- `PRODUCTION_EXPORT_VERSION_NOT_FOUND`
- `EXPORT_IDEMPOTENCY_CONFLICT`
- `EXPORT_CURRENT_CONFLICT`
- `EXPORT_REVISION_CONFLICT`
- `EXPORT_SOURCE_PARENT_MISMATCH`
- `EXPORT_MEDIA_VERSION_MISMATCH`
- `EXPORT_MEDIA_NOT_FOUND`
- `EXPORT_MEDIA_FILE_MISSING`
- `EXPORT_MEDIA_HASH_MISMATCH`
- `EXPORT_ITEM_TOO_LARGE`
- `EXPORT_TOTAL_TOO_LARGE`
- `EXPORT_ITEM_LIMIT_EXCEEDED`
- `EXPORT_VERIFICATION_FAILED`
- `EXPORT_STORAGE_MISMATCH`
- `EXPORT_PACKAGE_MISSING`
- `MEDIA_IN_USE`

## 19. 第五阶段补充完善：制作类型、解析、连续性与编辑增强

当前 OpenAPI 共 239 paths / 356 operations。所有项目内接口统一经过 Project Membership Scope；Production 环境在可信认证 Adapter 缺失时无条件返回 401。

### 19.1 项目制作类型与成员

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/projects/{project_id}/production-type-conversion-preview?target_type=` | 统计资产/Scene/Shot/Prompt/Artifact/Task/Lock 并返回阻断项、警告和 preview digest |
| POST | `/projects/{project_id}/production-type-conversion` | 显式确认转换；要求 profile revision、expected type、digest 和 Owner 角色 |
| GET/POST | `/projects/{project_id}/memberships` | 当前项目成员列表/增加成员；写操作要求 Owner |

转换在有正式资产、Scene、Shot、Prompt、Artifact 或 ACTIVE Lock 时返回 409，不自动重写旧专业资料。Project Membership 角色为 `OWNER / EDITOR / REVIEWER / VIEWER`。

### 19.2 剧本解析草稿

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET/POST | `/projects/{project_id}/script-parse-drafts` | 列出/创建结构草稿；POST 需要 Idempotency-Key |
| POST | `/projects/{project_id}/script-parse-drafts/generate` | 通过真实 DeepSeek 生成结构草稿；授权检查先于 Provider 调用 |
| POST | `/projects/{project_id}/script-parse-drafts/{draft_id}/confirm` | 人工确认后创建 StructuredScriptVersion |

草稿保存 Scene/Block/Line、候选 Asset、Source Excerpt、模型与 Token/耗时。显式 Asset ID 必须属于同项目；来源片段必须能在 ScriptRevision 定位；Draft 确认后才成为正式不可变剧本版本。

### 19.3 连续性扫描草稿

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET/POST | `/projects/{project_id}/continuity-scan-drafts` | 列出/创建扫描草稿 |
| POST | `/projects/{project_id}/continuity-scan-drafts/generate?episode_id=` | 通过真实 DeepSeek 扫描当前 Scene/Shot |
| POST | `/projects/{project_id}/continuity-scan-drafts/{draft_id}/confirm` | 按选中索引创建真实 ContinuityIssue + Evidence |

确认时重新校验 selected index、Episode、Scene、Shot 和 evidence 同项目归属；重复/越界索引与跨项目证据返回 422。

### 19.4 PromptAdapter 与编辑增强

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/prompt-adapters` | 已注册 Adapter、版本、制作类型、用途和 capability snapshot |
| POST | `/shots/{shot_id}/copy?project_id=` | 创建新稳定 Shot 与不可变版本 |
| POST | `/shots/{shot_id}/split?project_id=` | 在指定毫秒拆分并创建后半 Shot/Version |
| POST | `/shots/{shot_id}/merge?project_id=` | 合并同场景 Shot，创建新稳定对象/Version |
| GET | `/structured-script-versions/diff?project_id=&from_version_id=&to_version_id=` | 返回统一文本差异、增删行数和真实受影响 Shot/Prompt/Artifact/下游数量 |
| GET | `/projects/{project_id}/structured-script-rewrite-drafts?episode_id=` | 列出分集局部重写草稿 |
| POST | `/projects/{project_id}/structured-script-rewrite-drafts/generate` | 通过真实模型生成指定 Scene/角色/对白重写草稿；要求 `Idempotency-Key` |
| POST | `/projects/{project_id}/structured-script-rewrite-drafts/{draft_id}/confirm` | 人工确认后创建新不可变 StructuredScriptVersion |

Shot 编辑保留 ScriptLine、Asset、Continuity 引用；写操作使用 revision + expected current，拆分点越界或 revision 过期返回 409/422。

局部重写请求接受 `source_version_id`、`target_type`、`target_id` 和 `instruction`。源必须为当前 STRUCTURED 版本且未锁定；模型返回的 `target_line_id` 必须来自服务端提供的目标 Line 白名单，角色/对白目标不得改 Scene 标题。确认时不接受模型自由正文，只校验保存的 patch 原文、current revision/version、内容锁后复用既有版本 Use Case。

### 19.5 动态漫独立结构

MotionComicPanelVersion API 现返回并保存：

- 裁切 `crop_x/y/width/height`。
- 转场和阅读节奏。
- 独立 `dialogues` 气泡。
- 独立 `layers` 角色/背景/前景/特效层。
- 独立 `motions` 平移、推拉、局部动作、表情及时间范围。

所有子行按 PanelVersion + ordinal 唯一，并受同项目复合 Scope 约束。

### 19.6 稳定错误码

- `AUTHENTICATION_REQUIRED`
- `PROJECT_ACCESS_DENIED`
- `PROJECT_ROLE_INSUFFICIENT`
- `PROJECT_MEMBERSHIP_EXISTS`
- `PRODUCTION_TYPE_INVALID`
- `PRODUCTION_TYPE_CONFLICT`
- `PRODUCTION_TYPE_CONVERSION_BLOCKED`
- `CONVERSION_PREVIEW_STALE`
- `PARSE_DRAFT_NOT_FOUND`
- `PARSE_DRAFT_NOT_EDITABLE`
- `PARSE_DRAFT_ASSET_SCOPE_INVALID`
- `PARSE_DRAFT_SOURCE_NOT_TRACEABLE`
- `PARSE_DRAFT_UNRESOLVED_SPEAKER`
- `CONTINUITY_SCAN_DRAFT_NOT_FOUND`
- `CONTINUITY_SCAN_DRAFT_NOT_EDITABLE`
- `CONTINUITY_EVIDENCE_INVALID`
- `CONTINUITY_SELECTION_INVALID`
- `SHOT_SPLIT_POINT_INVALID`
- `SHOT_MERGE_INVALID`
- `PROMPT_ADAPTER_TYPE_MISMATCH`
- `ORGANIZATION_ACCESS_DENIED`
- `ORGANIZATION_MEMBERSHIP_DISABLED`
- `PROJECT_MEMBERSHIP_DISABLED`
- `REWRITE_SOURCE_NOT_CURRENT`
- `REWRITE_SOURCE_STALE`
- `REWRITE_TARGET_INVALID`
- `REWRITE_TARGET_EMPTY`
- `REWRITE_TARGET_SCOPE_TOO_BROAD`
- `REWRITE_TARGET_OUT_OF_SCOPE`
- `REWRITE_PATCH_STALE`
- `STRUCTURED_SCRIPT_REWRITE_DRAFT_NOT_EDITABLE`
