# API 接口规范

## 1. 状态

- 状态：通用约定 + 第三、四、五、六阶段与画布 Agent V1 实际实现契约
- 更新日期：2026-12-02
- 协议风格：FastAPI `/api/v1` + OpenAPI；当前 293 paths / 416 operations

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

| 方法     | 路径                                               | 说明                        |
| -------- | -------------------------------------------------- | --------------------------- |
| GET/POST | `/projects/{id}/production-tasks`                  | 项目任务列表/创建           |
| GET      | `/production-tasks/{task_id}?project_id=`          | Task 详情与运行摘要         |
| POST     | `/production-tasks/{task_id}/cancel?project_id=`   | 取消 Task 和当前 Attempt    |
| POST     | `/production-tasks/{task_id}/retry?project_id=`    | FAILED Task 重新排队        |
| POST     | `/production-tasks/{task_id}/requeue?project_id=`  | 依赖满足后的 BLOCKED 重排队 |
| GET      | `/production-tasks/{task_id}/attempts?project_id=` | Attempt 历史                |
| GET      | `/production-tasks/{task_id}/events?project_id=`   | 增量 Event                  |
| GET      | `/production-tasks/{task_id}/checkpoints`          | Attempt checkpoint 摘要     |
| GET      | `/production-tasks/{task_id}/dependencies`         | 上游依赖                    |
| POST     | `/production-tasks/{task_id}/dependencies`         | 添加依赖并重新计算 blocker  |
| GET      | `/production-tasks/{task_id}/blockers`             | ACTIVE/RELEASED blocker     |
| POST     | `/production-task-blockers/{blocker_id}/release`   | 按真实依赖条件重新检查释放  |

Task 创建固定服务端来源 `USER + QUEUED`，并写入初始 Event。`Idempotency-Key` 在项目内唯一；同键不同规范化请求返回 409。`max_attempts` 和 `timeout_seconds` 未提供时使用服务端 Worker 配置。

非法状态转换返回 409 `TASK_INVALID_TRANSITION`。取消不会声称外部副作用已经停止；retry 只接受 FAILED；BLOCKED 使用 requeue 且仍有 ACTIVE blocker 时拒绝。

Attempt 公共 DTO 不返回内部 `lease_owner`。checkpoint 使用独立追加表，保存 phase、state、schema version 和 SHA-256。

### 16.2 SSE

| 方法 | 路径                                        | 说明                      |
| ---- | ------------------------------------------- | ------------------------- |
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

| 方法 | 路径                                                     | 说明                        |
| ---- | -------------------------------------------------------- | --------------------------- |
| GET  | `/workflows/{id}/production-task-projection?project_id=` | Task 节点只读状态与跳转摘要 |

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

| target_type                                   | 说明                         | 版本要求                                                         |
| --------------------------------------------- | ---------------------------- | ---------------------------------------------------------------- |
| SCRIPT / EPISODE / PRODUCTION_TASK / MEDIA    | 剧本、分集、任务、项目素材    | 不接受版本 ID；MEDIA 只接受当前项目 active 图片/视频/音频等素材       |
| SCENE / SHOT / STORYBOARD / PROMPT / ARTIFACT | 制作对象                     | 版本 ID 必须属于指定稳定对象；未提供时读 current                 |
| ASSET                                         | 角色/场景/道具资产           | 版本 ID 必须属于指定 Asset                                       |
| CANVAS                                        | 当前或同项目画布             | 不接受版本 ID；服务端验证 Workflow current revision               |
| CANVAS_NODE                                   | 同项目任意画布中的真实节点   | 不接受业务版本 ID；业务版本由 Run 快照 `selected_node_refs` 记录 |

所有目标在服务端强制同组织/项目查询；跨项目返回 404。Session 返回 `production_type`、`generation_route`、`capability_status` 和已解析上下文标签。

`POST /agent-sessions/{session_id}/messages` 的 `canvas_context` 同时保存每次 Run 的工作空间、当前集、画布、revision、选中节点 ID 和显式 `@` 引用。`CANVAS_NODE` 是节点身份，不是业务版本；其 shot/storyboard/asset 等业务版本由服务端在 `selected_node_refs` 中解析并固化。跨画布选区返回 `CANVAS_NODE_WORKFLOW_MISMATCH`，跨项目节点/媒体仍返回 404。

### 17.2 Run 业务链接

| 方法 | 路径                                              | 说明                                                                   |
| ---- | ------------------------------------------------- | ---------------------------------------------------------------------- |
| GET  | `/agent-runs/{run_id}/business-links?project_id=` | 返回当前项目 Run 中 Tool 实际创建/更新的业务对象、版本、动作和前端路由 |
| GET  | `/agent-runs/{run_id}/context-snapshot`           | 返回该 Run 不可变的画布、选区、业务版本与显式引用快照                 |

业务链接与 Tool 成功在 Worker 同一事务提交。`target_type` 白名单包括 Script/Episode/Scene/Shot/Storyboard/Asset/Prompt/Artifact/ProductionTask/Media/VersionLock/ReviewDecision/MotionPanel/MotionSequence/AnimeDesign/AnimeModelSheet/AnimeStyleBible/Canvas/CanvasNode。

画布只读 Tool `canvas.get_node_outputs` 按 `workflow_id + node_id + offset + limit` 分页读取节点真实输出。每个结果只返回输出类型、名称、媒体类型、摘要、版本、SHA/大小、内容路由或最长 1,200 字符的受控文本片段；不返回完整剧本、Prompt、Artifact payload、媒体字节或 Provider URL。跨项目、跨画布和失效节点均拒绝。

### 17.3 Profile 与生产 Tool

四个工作模式：

- `director`：统筹故事板、Prompt、Review/Lock、Artifact、Task 和 Canvas 引用。
- `writer`：故事结构、Scene/Event/Shot、Prompt；不能审核锁。
- `visual_director`：专业视觉设计、动态漫 Panel/Sequence、Prompt/Task/Canvas；不能改写审核决定范围。
- `reviewer`：读取真实上下文并审核锁；不能创建镜头、Prompt 或 Task。

生产 Tool：

| Tool                                  | 类型  | 业务副作用                                                                            |
| ------------------------------------- | ----- | ------------------------------------------------------------------------------------- |
| `production.get_context`              | read  | 读取真实分集、资产版本、Scene/Shot/Storyboard/Prompt/Review/Artifact/Task/Workflow ID |
| `production.create_storyboard_bundle` | write | 创建 Scene/StoryEvent/Shot/Storyboard 稳定对象与版本                                  |
| `anime.create_character_design`       | write | 创建 ANIME_2D Style Bible、CharacterDesign、ModelSheet                                |
| `motion_comic.create_panel`           | write | 创建 MOTION_COMIC PanelVersion                                                        |
| `motion_comic.create_sequence`        | write | 引用真实 PanelVersion，创建 MotionComicSequenceVersion                                |
| `prompt.create_version`               | write | 创建 PromptVersion、真实引用槽位和约束                                                |
| `review.approve_and_lock`             | write | 服务端摘要审核并创建受控 VersionLock                                                  |
| `artifact.record_version`             | write | 创建 ArtifactVersion、Basis Inputs 与依赖                                             |
| `production.schedule_checks`          | write | 创建 Prompt/Governance/Artifact 三个 ProductionTask 与依赖                            |
| `production.get_task_status`          | read  | 只轮询当前项目 Task 真实终态                                                          |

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

| 方法     | 路径                                                              | 说明                                          |
| -------- | ----------------------------------------------------------------- | --------------------------------------------- |
| GET/POST | `/projects/{project_id}/exports`                                  | 项目导出列表/创建首个 Version                 |
| GET      | `/projects/{project_id}/export-sources`                           | 当前可导出的真实版本与活动素材，最多 1,000 项 |
| GET      | `/exports/{export_id}?project_id=`                                | 稳定 Export 与 current Version/Items          |
| GET/POST | `/exports/{export_id}/versions?project_id=`                       | 版本历史/追加不可变 Version                   |
| GET      | `/exports/{export_id}/versions/{version_id}?project_id=`          | 读取 Version 与 Items                         |
| POST     | `/exports/{export_id}/versions/{version_id}/activate?project_id=` | revision + expected current 激活              |

`POST` 需要 `Idempotency-Key`。项目级事务 advisory lock 串行化相同键；相同内容复用已有 Version，同键不同内容返回 409。创建/追加请求只接受真实 `source_type/source_id/source_version_id`，不接受相对路径、MIME、SHA、storage key 或 Provider 参数。

### 18.2 Manifest 与 ZIP

| 方法 | 路径                                                              | 说明                           |
| ---- | ----------------------------------------------------------------- | ------------------------------ |
| GET  | `/exports/{export_id}/versions/{version_id}/manifest?project_id=` | 从数据库重建规范 manifest JSON |
| GET  | `/exports/{export_id}/versions/{version_id}/package?project_id=`  | 下载真实 ZIP                   |
| GET  | `/exports/{export_id}/versions/{version_id}/verify?project_id=`   | 重新读取 ZIP 并返回完整性结果  |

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

| 方法     | 路径                                                                     | 说明                                                                              |
| -------- | ------------------------------------------------------------------------ | --------------------------------------------------------------------------------- |
| GET      | `/projects/{project_id}/production-type-conversion-preview?target_type=` | 统计资产/Scene/Shot/Prompt/Artifact/Task/Lock 并返回阻断项、警告和 preview digest |
| POST     | `/projects/{project_id}/production-type-conversion`                      | 显式确认转换；要求 profile revision、expected type、digest 和 Owner 角色          |
| GET/POST | `/projects/{project_id}/memberships`                                     | 当前项目成员列表/增加成员；写操作要求 Owner                                       |

转换在有正式资产、Scene、Shot、Prompt、Artifact 或 ACTIVE Lock 时返回 409，不自动重写旧专业资料。Project Membership 角色为 `OWNER / EDITOR / REVIEWER / VIEWER`。

### 19.2 剧本解析草稿

| 方法     | 路径                                                            | 说明                                                       |
| -------- | --------------------------------------------------------------- | ---------------------------------------------------------- |
| GET/POST | `/projects/{project_id}/script-parse-drafts`                    | 列出/创建结构草稿；POST 需要 Idempotency-Key               |
| POST     | `/projects/{project_id}/script-parse-drafts/generate`           | 通过真实 DeepSeek 生成结构草稿；授权检查先于 Provider 调用 |
| POST     | `/projects/{project_id}/script-parse-drafts/{draft_id}/confirm` | 人工确认后创建 StructuredScriptVersion                     |

草稿保存 Scene/Block/Line、候选 Asset、Source Excerpt、模型与 Token/耗时。显式 Asset ID 必须属于同项目；来源片段必须能在 ScriptRevision 定位；Draft 确认后才成为正式不可变剧本版本。

### 19.3 连续性扫描草稿

| 方法     | 路径                                                                 | 说明                                          |
| -------- | -------------------------------------------------------------------- | --------------------------------------------- |
| GET/POST | `/projects/{project_id}/continuity-scan-drafts`                      | 列出/创建扫描草稿                             |
| POST     | `/projects/{project_id}/continuity-scan-drafts/generate?episode_id=` | 通过真实 DeepSeek 扫描当前 Scene/Shot         |
| POST     | `/projects/{project_id}/continuity-scan-drafts/{draft_id}/confirm`   | 按选中索引创建真实 ContinuityIssue + Evidence |

确认时重新校验 selected index、Episode、Scene、Shot 和 evidence 同项目归属；重复/越界索引与跨项目证据返回 422。

### 19.4 PromptAdapter 与编辑增强

| 方法 | 路径                                                                           | 说明                                                                 |
| ---- | ------------------------------------------------------------------------------ | -------------------------------------------------------------------- |
| GET  | `/prompt-adapters`                                                             | 已注册 Adapter、版本、制作类型、用途和 capability snapshot           |
| POST | `/shots/{shot_id}/copy?project_id=`                                            | 创建新稳定 Shot 与不可变版本                                         |
| POST | `/shots/{shot_id}/split?project_id=`                                           | 在指定毫秒拆分并创建后半 Shot/Version                                |
| POST | `/shots/{shot_id}/merge?project_id=`                                           | 合并同场景 Shot，创建新稳定对象/Version                              |
| GET  | `/structured-script-versions/diff?project_id=&from_version_id=&to_version_id=` | 返回统一文本差异、增删行数和真实受影响 Shot/Prompt/Artifact/下游数量 |
| GET  | `/projects/{project_id}/structured-script-rewrite-drafts?episode_id=`          | 列出分集局部重写草稿                                                 |
| POST | `/projects/{project_id}/structured-script-rewrite-drafts/generate`             | 通过真实模型生成指定 Scene/角色/对白重写草稿；要求 `Idempotency-Key` |
| POST | `/projects/{project_id}/structured-script-rewrite-drafts/{draft_id}/confirm`   | 人工确认后创建新不可变 StructuredScriptVersion                       |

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

## 20. 第六阶段 B：图片模型注册与多 Provider 媒体生成

`20261130_0026` 后，图片模型选择以服务端目录和项目绑定为事实源。Ark、DashScope、BFL、Tencent 通过统一 Provider Port；Google、OpenAI、Stability 等到后续 Adapter，目录中保持禁用。

### 20.1 项目模型目录

`GET /projects/{project_id}/media/image-models`

仅返回项目绑定启用、全局启用且 `verification_status=VERIFIED` 的 IMAGE 模型。每项包含稳定 `model_key`、Provider 实际 `provider_model_key`、显示名、服务端派生的公开 `endpoint_url`、`provider_configured`、能力快照、`pricing_status` 和项目 `default`。`endpoint_url` 仅用于展示所选模型实际请求地址，不包含密钥、Authorization、签名参数或服务端私有 Base URL 配置。

### 20.2 Provider capability

`GET /projects/{project_id}/media/image-provider`

返回 Provider、当前 `ARK_IMAGE_MODEL`、配置状态、endpoint、capability、项目并发/日上限、输出字节上限和 `UNPRICED` 成本状态。不返回 Key、secret ref 或环境变量值。未配置时 `credential_status=BLOCKED_PROVIDER_CREDENTIALS`；Key 存在但模型未开通只能在真实调用时识别。

### 20.3 图片 Job

| 方法 | 路径                                                    | 说明                                     |
| ---- | ------------------------------------------------------- | ---------------------------------------- |
| POST | `/projects/{project_id}/media/image-jobs`               | 创建真实图片任务；要求 `Idempotency-Key` |
| GET  | `/projects/{project_id}/media/image-jobs`               | 项目 Job 列表                            |
| GET  | `/media/image-jobs/{job_id}?project_id=`                | Job 详情                                 |
| GET  | `/media/image-jobs/{job_id}/attempts?project_id=`       | Provider 提交/下载尝试                   |
| GET  | `/media/image-jobs/{job_id}/events?project_id=`         | 追加事件                                 |
| GET  | `/media/image-jobs/{job_id}/outputs?project_id=`        | 真实 Media/Artifact Output               |
| GET  | `/media/image-jobs/{job_id}/usage?project_id=`          | Provider usage 与成本状态                |
| POST | `/media/image-jobs/{job_id}/cancel?project_id=`         | 取消业务任务；不伪装 Provider 已收单回滚 |
| POST | `/media/image-jobs/{job_id}/retry?project_id=`          | 仅在未发现可能提交时重新排队             |
| POST | `/media/image-jobs/{job_id}/retry-download?project_id=` | 仅使用已保存 Provider URL 重试下载       |

### 20.4 图片 Job 创建与边界

创建请求：

```json
{
  "prompt_version_id": "uuid",
  "target_type": "SCENE",
  "target_id": "uuid",
  "target_version_id": "uuid",
  "model_id": "uuid-or-null",
  "width": 1280,
  "height": 720,
  "seed": 20261201,
  "output_format": "png"
}
```

服务端边界：

- `target_type` 仅允许 ASSET / SCENE / SHOT / STORYBOARD。
- PromptVersion 必须 current + ACTIVE，Adapter 已注册且制作类型/用途匹配。
- Prompt stable target 必须与 Job target 一致；target version 必须同项目。
- `model_id` 只能引用当前项目已启用且已验证的服务端模型；省略时使用项目唯一默认模型。
- width/height/output_format 必须匹配冻结的 capability snapshot；单次固定 1 图。
- client 不能指定 Provider 任意模型名、endpoint、secret、Base URL 或 result URL。
- 项目并发和每日上限返回 429；Provider 未配置返回 503 `MEDIA_PROVIDER_NOT_CONFIGURED`。
- 未注册、未验证、禁用或不属于当前项目的模型返回 409 `MEDIA_MODEL_NOT_AVAILABLE`。
- 同幂等键不同模型/内容返回 409 `IDEMPOTENCY_KEY_REUSED`。

### 20.5 状态与错误

Job 状态：

`QUEUED → SUBMITTING → SUBMITTED → DOWNLOADING → COMMITTING → SUCCEEDED`

失败分支：

- `FAILED`
- `DOWNLOAD_FAILED`
- `CANCELLED`

稳定错误：

- `MEDIA_PROVIDER_NOT_CONFIGURED`
- `MEDIA_PROVIDER_AUTH_FAILED`
- `MEDIA_PROVIDER_MODEL_NOT_ACTIVATED`
- `MEDIA_PROVIDER_QUOTA_EXCEEDED`
- `MEDIA_PROVIDER_RATE_LIMITED`
- `MEDIA_PROVIDER_CONTENT_REJECTED`
- `MEDIA_PROVIDER_CONNECT_FAILED`
- `MEDIA_PROVIDER_UNAVAILABLE`
- `MEDIA_PROVIDER_RESPONSE_INVALID`
- `MEDIA_PROVIDER_SUBMISSION_UNKNOWN`
- `MEDIA_DOWNLOAD_SCHEME_REJECTED`
- `MEDIA_DOWNLOAD_PRIVATE_ADDRESS`
- `MEDIA_DOWNLOAD_REDIRECT_LIMIT`
- `MEDIA_DOWNLOAD_MIME_REJECTED`
- `MEDIA_DOWNLOAD_TOO_LARGE`
- `MEDIA_IMAGE_HEADER_INVALID`
- `MEDIA_IMAGE_MIME_MISMATCH`
- `MEDIA_IMAGE_SIZE_MISMATCH`
- `MEDIA_PROVIDER_USAGE_MISSING`
- `MEDIA_TARGET_SCOPE_DENIED`
- `PROMPT_VERSION_NOT_CURRENT`
- `PROMPT_TARGET_MISMATCH`
- `MEDIA_PROJECT_CONCURRENCY_LIMIT`
- `MEDIA_PROJECT_DAILY_LIMIT`
- `MEDIA_MODEL_NOT_AVAILABLE`
- `MEDIA_DEFAULT_MODEL_MISSING`
- `MEDIA_MODEL_SIZE_UNSUPPORTED`
- `MEDIA_MODEL_OUTPUT_FORMAT_UNSUPPORTED`
- `MEDIA_PROVIDER_ADAPTER_UNAVAILABLE`

Output 返回真实 `media_id/artifact_id/artifact_version_id/mime_type/size_bytes/sha256/width/height/content_url`。Usage 返回图片数、Token、尺寸、执行耗时和 `cost_status`；未知成本不得返回 0。

## 21. 第六阶段 C：视频模型与本地模拟任务

### 21.1 模型与能力

| 方法 | 路径                                              | 说明                                                                                        |
| ---- | ------------------------------------------------- | ------------------------------------------------------------------------------------------- |
| GET  | `/projects/{project_id}/media/video-models`       | 返回当前项目可用的视频模型；默认关闭时为空                                                  |
| GET  | `/projects/{project_id}/media/video-capabilities` | 返回模拟开关、环境、明确禁止外部视频调用，以及真实视频 Provider 的 DISABLED/UNVERIFIED 状态 |

`video-models` 返回完整 VIDEO 目录。开发模拟开启时共 7 条：`simulated-video-v1` 为唯一 `available=true` 的默认项；Seedance 2.5、可灵、Wan 2.6、Vidu、MiniMax/Hailuo、PixVerse 共 6 条以 `available=false` 只读展示。模拟关闭时仍返回这 6 条真实候选，全部 `available=false` 且 `default_model_id=null`。每项返回 `enabled / project_enabled / provider_configured / available`、能力摘要、验证/价格状态与 `unavailable_reason`。前端只有在 `available && enabled && project_enabled && provider_configured` 且验证状态为 `VERIFIED` 时显示绿色并允许提交；其余全部灰色只读，因此正常种子的 `SIMULATED_ONLY` 不会因 `available=true` 被误当成可用。模拟项公开 endpoint 固定 `local://simulated-video/no-network`；不返回 Key、私有 URL 或客户端可覆盖 endpoint。

### 21.2 Job API

| 方法 | 路径                                              | 说明                                        |
| ---- | ------------------------------------------------- | ------------------------------------------- |
| POST | `/projects/{project_id}/media/video-jobs`         | 创建模拟视频 Job；要求 `Idempotency-Key`    |
| GET  | `/projects/{project_id}/media/video-jobs`         | 项目视频 Job 列表                           |
| GET  | `/media/video-jobs/{job_id}?project_id=`          | Job 详情                                    |
| GET  | `/media/video-jobs/{job_id}/attempts?project_id=` | 模拟 Attempt                                |
| GET  | `/media/video-jobs/{job_id}/events?project_id=`   | 追加式模拟事件                              |
| GET  | `/media/video-jobs/{job_id}/outputs?project_id=`  | 真实视频文件 Media/Artifact                 |
| GET  | `/media/video-jobs/{job_id}/usage?project_id=`    | generated_videos、时长、FPS、音轨和成本状态 |
| POST | `/media/video-jobs/{job_id}/cancel?project_id=`   | 取消模拟任务                                |
| POST | `/media/video-jobs/{job_id}/retry?project_id=`    | 仅 FAILED/TIMED_OUT 显式重试                |

创建请求：

```json
{
  "prompt_version_id": "uuid",
  "target_type": "SCENE",
  "target_id": "uuid",
  "target_version_id": "uuid",
  "model_id": "uuid-or-null",
  "generation_mode": "TEXT_TO_VIDEO",
  "first_frame_media_id": "uuid-or-null",
  "last_frame_media_id": "uuid-or-null",
  "width": 960,
  "height": 540,
  "duration_seconds": 5,
  "fps": 30,
  "audio_enabled": true,
  "video_count": 1,
  "seed": null,
  "output_format": "mp4"
}
```

服务端边界：

- `generation_mode` 只允许 `TEXT_TO_VIDEO / IMAGE_TO_VIDEO / FIRST_LAST_FRAME`，并校验对应 frame 输入。
- 参数必须命中冻结的 capability snapshot；模拟模型只支持 960×540、5 秒、30 FPS、含音轨、1 个视频、MP4。
- 客户端提交 `endpoint_url`、`provider_key`、Key、Authorization 或任意 Provider 参数返回 422。
- `APP_ENV=production` 无条件返回 `SIMULATED_VIDEO_PRODUCTION_BLOCKED`。
- 关闭开关返回 `MEDIA_SIMULATED_VIDEO_DISABLED`；真实/未知/禁用/未验证模型返回 `MEDIA_MODEL_NOT_AVAILABLE`。

### 21.3 状态与输出

视频状态：

- `QUEUED`
- `SIMULATING`
- `COMMITTING`
- `SIMULATED_SUCCEEDED`
- `FAILED`
- `TIMED_OUT`
- `CANCELLED`

模拟事件固定包含 `simulated=true`、`real_provider_called=false`；成功事件为 `simulated_succeeded`。Output 返回真实文件 bytes 的 `mime_type/output_format/size_bytes/sha256/width/height/duration_ms/fps/audio_enabled` 和 Content API URL。Usage 使用 `SIMULATED_NO_CHARGE`，不得伪造真实 Provider 费用。

## 22. 交互改造第 1 批：项目创作位置

| 方法  | 路径                                            | 说明                                                           |
| ----- | ----------------------------------------------- | -------------------------------------------------------------- |
| GET   | `/api/v1/projects/{project_id}/workspace-state` | 读取当前用户在该项目的创作位置；无记录返回默认标准制作台       |
| PATCH | `/api/v1/projects/{project_id}/workspace-state` | 更新工作空间模式与当前业务对象引用；要求 EDITOR 或更高项目角色 |

响应：

```json
{
  "project_id": "uuid",
  "workspace_mode": "AI_DIRECTOR",
  "current_script_id": "uuid-or-null",
  "current_episode_id": "uuid-or-null",
  "current_asset_id": "uuid-or-null",
  "current_storyboard_id": "uuid-or-null",
  "current_shot_id": "uuid-or-null",
  "current_workflow_id": "uuid-or-null",
  "updated_at": "timestamp-or-null"
}
```

边界：

- `workspace_mode` 只允许 `OVERVIEW / AI_DIRECTOR / STANDARD_WORKBENCH / CANVAS`。
- 当前业务对象必须同组织、同项目且可用；违反返回 `409 WORKSPACE_REFERENCE_SCOPE_CONFLICT`。
- 当前剧本与当前分集不匹配、分镜/镜头与当前集不匹配返回 `409 WORKSPACE_CONTEXT_CONFLICT`。
- 当前分镜与当前镜头同时存在时，镜头必须通过该分镜当前版本的 Panel 链路被引用；仅有同项目/同分集关系不足。
- 当前分集切换时，旧分镜或旧镜头不会自动迁移；请求若同时残留不兼容引用，整体返回 409，不部分写入。
- 首次创建状态使用 PostgreSQL `INSERT ... ON CONFLICT DO NOTHING`，随后对唯一状态行 `FOR UPDATE`；并发首次 PATCH 不会因唯一键竞态返回 500。
- 请求不接受业务正文、名称快照、Provider 参数、画布 JSON 或客户端自造资源。
- 该 API 只保存恢复位置；所有创作内容仍通过各自业务 API 读写。

## 23. 交互改造第 2 批：视觉风格目录与项目选择

当前 OpenAPI 共 267 paths / 388 operations，本批新增 3 条路径、4 个操作。

### 23.1 风格目录

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/style-catalog` | 查询当前服务端风格版本目录 |
| GET | `/api/v1/style-catalog/{style_id}` | 查询单个当前风格与完整样例元数据 |

查询参数：

| 参数 | 说明 |
| --- | --- |
| `production_type` | `LIVE_ACTION / ANIME_2D / ANIME_3D / MOTION_COMIC`；未知值返回 422 |
| `genre` | 稳定题材 key，如 `MYSTERY / XIANXIA / FAMILY` |
| `tag` | 稳定风格特征 key，如 `COLD_BLUE / VOLUMETRIC_CLOUD` |
| `q` | 可选名称/一句说明搜索 |

返回项包含稳定 `style_id`、稳定 `version_id`、版本号、制作类型、结构化色彩/光线/材质/人物比例/镜头语言/渲染特征、固定推荐布尔值、题材列表、风格标签列表、封面、3 张参考图、样例状态和商业授权状态。

边界：

- 只显示 `ACTIVE` 且有 current version 的风格。
- 视觉风格目录是服务端目录，不由前端硬编码唯一事实源。
- `ai_recommended / beginner_friendly / popular` 来自服务端固定字段，不接受随机生成。
- 3D/动态漫样例的真实能力边界由 `sample_status`、`sample_verification_note` 和制作类型共同表达，不能仅凭卡片名称推断成片能力。
- 媒体返回 `rights_status / source_reference / source_sha256 / usage_note`；当前全部为开发期原型且商业授权待复核。

### 23.2 项目选择

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/projects/{project_id}/style-selection` | 查询当前项目选择；无选择返回 `null` |
| PUT | `/api/v1/projects/{project_id}/style-selection` | 创建或替换项目选择；要求 EDITOR 或更高 |

PUT 请求：

```json
{
  "style_id": "uuid",
  "genre_key": "XIANXIA"
}
```

返回 `production_type / genre / style / selected_by / updated_at`。`style` 使用当前稳定版本完整 DTO。

创建项目时可在 `POST /api/v1/projects` 中同时提交 `style_id` 和 `genre_key`；两项必须同时存在，并与项目、制作类型和 Profile 同事务校验。创建成功后项目 `genre/style` 兼容显示字段会从 catalog 同步。

错误：

| 状态 | Code | 条件 |
| --- | --- | --- |
| 409 | `STYLE_NOT_AVAILABLE` | 风格不存在、归档或没有 current version |
| 409 | `STYLE_PRODUCTION_TYPE_MISMATCH` | 风格制作类型与项目 Profile 不一致 |
| 409 | `STYLE_GENRE_MISMATCH` | 所选版本不支持该题材 |
| 409 | `STYLE_PRODUCTION_TYPE_REQUIRED` | 项目仍为 UNSPECIFIED |
| 404 | `PROJECT_NOT_FOUND` | 项目不存在、软删除或无权访问 |
| 422 | `VALIDATION_ERROR` | `style_id` 与 `genre_key` 未同时提供或输入格式错误 |

事务：

- 更新时先锁 Project 行，再锁唯一 selection 行。
- selection 每组织/项目唯一，并发首次写入不会产生唯一键 500。
- `(style_id, style_version_id)`、`(style_version_id, genre_key)` 和项目 Scope 均由数据库复合约束兜底。
- 保存失败不部分更新；客户端保留旧选择并显示统一错误。
- Project 已有 style selection 时，制作类型转换把 `style_selections` 计入 blocker，避免类型与风格静默失配。

## 24. 交互改造第 3 批：标准制作台阶段式工作台

## 25. 交互改造第 4A 批：任务型文本生成

标准制作台在故事/资产/剧本/分集/分镜上下文自然接入“AI 生成”，请求体只包含任务类型、上下文 ID、目标与可选参数；模型与凭据只由服务端解析。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/projects/{project_id}/text-generation/capability` | 可用性、FAST/DEEP 任务档、真实费用状态（无账本 `LEDGER_UNAVAILABLE`） |
| GET | `/api/v1/projects/{project_id}/text-generation/drafts` | 列出草稿，可按 `task_type`、`target_id` 过滤 |
| POST | `/api/v1/projects/{project_id}/text-generation/drafts/generate` | 生成候选草稿；必须带 `Idempotency-Key` |
| GET | `/api/v1/projects/{project_id}/text-generation/drafts/{draft_id}` | 读取草稿与全部不可变修订 |
| POST | `.../{draft_id}/regenerate` | 重新生成为新修订 |
| POST | `.../{draft_id}/revise` | 人工局部修改，Pydantic 重新校验 |
| POST | `.../{draft_id}/accept` | 经现状 Use Case 接受为正式版本；重复接受 `already_applied=true` |
| POST | `.../{draft_id}/reject` | 放弃候选，不写正式业务 |

错误码：`TEXT_GENERATION_MODEL_UNAVAILABLE`、`TEXT_GENERATION_TARGET_SCOPE_CONFLICT`、`TEXT_GENERATION_TARGET_KIND_MISMATCH`、`TEXT_GENERATION_TASK_TARGET_MISMATCH`、`TEXT_GENERATION_DRAFT_NOT_FOUND`、`TEXT_GENERATION_REVISION_STALE`、`TEXT_GENERATION_DRAFT_REJECTED`、`TEXT_GENERATION_ACCEPT_NOT_SUPPORTED`、`TEXT_GENERATION_OUTPUT_INVALID`、`IDEMPOTENCY_KEY_REUSED`；模型超时/取消/不可用继续映射为 503。

接受模式：故事方向卡 → STORY_BIBLE_VERSION；角色卡 → CHARACTER_BIBLE_VERSION；分集大纲 → EPISODE_OUTLINE_VERSION；剧本草稿 → SCRIPT_REVISION；分镜拆解/连贯性检查/局部改写建议 → PREVIEW_ONLY。

本批没有修改后端 API 契约。OpenAPI 仍为 267 paths / 388 operations。

标准制作台复用：

- `GET /projects/{project_id}`；
- `GET/PATCH /projects/{project_id}/workspace-state`；
- Script / Episode / Asset / SourceDocument / StoryBible / Outline / StructuredScript 现有 API；
- Scene / Shot / Storyboard 现有 API；
- Prompt / Review / ContinuityIssue / Artifact 现有 API；
- Image / Video Job 与 Export 现有 API；
- ProductionTask 与 Agent Approval 现有 API；
- Agent Profile / Session 现有 API。

前端边界：

- `stage` 和 `episodeId` 是页面深链参数，不是服务端新增字段；阶段状态由真实数据确定性派生。
- 分集切换继续以单次 workspace-state PATCH 同步 `current_script_id`、`current_episode_id` 并清空不兼容分镜/镜头。
- 检查器只展示从现有 API 和 workspace-state 读取的真实 ID/版本。
- AI 助手创建 Session 时发送 SCRIPT、EPISODE、STORYBOARD、SHOT、ASSET 等真实上下文；服务端 `resolve_context_selection` 继续校验项目 Scope、稳定对象和版本链。
- 前端没有新增任意业务 ID 入口，也没有新增 Provider、Task 或 Approval 写接口。
- ProductionTask 阶段影响使用集中白名单映射：只有 `MEDIA_IMAGE_GENERATE / MEDIA_VIDEO_GENERATE` 进入镜头生成；非媒体与未知 Task 只进入全局底部状态。
- 制作待审批来自 `WAITING_APPROVAL` ProductionTask，进入现有任务页并携带 `taskId`。
- AI 待审批来自 pending AgentApproval，进入现有 Agent 工作区并携带真实 `runId`。
- Agent 工作区新增对现有路由非敏感 query `sessionId / runId` 的前端选择恢复，不改变 Session/Run API。

## 26. 交互改造第 4B 批：对象上下文真实图片生成与候选采用

面向标准制作台角色/场景/道具/分镜/镜头对象上下文的受控图片生成与候选采用接口（复用 `media_provider_models`、`prompts`/`prompt_reference_slots`、`ProductionTask`、`MediaGenerationJob` 与新增 `media_candidate_adoptions`）：

| 方法 | 路径 | 最低角色 | 说明 |
| --- | --- | --- | --- |
| GET | `/api/v1/projects/{project_id}/media/context-image-generation/capability` | VIEWER | 返回项目全部 `IMAGE` 模型目录（含 `enabled / project_enabled / provider_configured / available / unavailable_reason`，不含视频模型）、默认可用模型 ID、`cost_status=LEDGER_UNAVAILABLE`、`estimated_time_note=由 Provider 决定` 及支持的用途与参考类型 |
| POST | `/api/v1/projects/{project_id}/media/context-image-generation/jobs` | EDITOR | 必传 `Idempotency-Key`；`extra="forbid"` 禁止传 Provider/Base URL/密钥/endpoint；校验目标、当前版本、参考素材与图片模型后，同事务创建 `PromptVersion`（含 `PromptReferenceSlot`）与 `QUEUED` `MediaGenerationJob` |
| GET | `/api/v1/projects/{project_id}/media/context-image-generation/jobs` | VIEWER | 列出持久化 `IMAGE` 任务（支持 `target_type`、`target_id` 过滤），回填参考素材、outputs、usage 与 adoptions |
| GET | `/api/v1/projects/{project_id}/media/context-image-generation/jobs/{job_id}` | VIEWER | 查询单个上下文图片任务完整详情（含 outputs、usage、adoptions） |
| POST | `/api/v1/projects/{project_id}/media/context-image-generation/jobs/{job_id}/outputs/{output_id}/adopt` | EDITOR | 必传 `Idempotency-Key`、`adoption_role`、`expected_target_version_id`；仅允许真实 `SUCCEEDED` 输出；校验版本冲突与版本锁（`CONTENT_LOCKED`）；幂等写入 `media_candidate_adoptions` 并在 `ASSET` 目标同步写入 `AssetMediaBinding` |
| POST | `/api/v1/projects/{project_id}/media/context-image-generation/jobs/{job_id}/outputs/{output_id}/reject` | EDITOR | 必传 `Idempotency-Key`、`adoption_role`；与采用使用同一目标类型/资产子类型用途校验，幂等标记放弃候选，不修改正式业务版本 |
| GET | `/api/v1/projects/{project_id}/media/context-image-generation/adoptions` | VIEWER | 查询项目级候选采用/放弃关系（支持 `target_type`、`target_id`、`job_id`、`status` 过滤） |

## 27. 交互体验收口：项目回收与批量移除

| 方法 | 路径 | 最低角色 | 说明 |
| --- | --- | --- | --- |
| GET | `/api/v1/projects/recycle-bin` | VIEWER | 列出当前可恢复的已删除项目，支持 `limit/offset`；默认最多 100 项，同时返回总数 |
| POST | `/api/v1/projects/{project_id}/restore` | OWNER | 将回收箱中的项目及其同批软删除资料恢复，重新出现在活动项目列表 |
| POST | `/api/v1/projects/recycle-bin/purge` | OWNER | 批量从回收箱移除，请求 `{"project_ids":["uuid", ...]}`，返回 `purged_count` |

回收边界：

- 普通删除写入 `projects.deleted_at`，并同步软删除当次仍活动的脚本、分集、资产、工作流与媒体；已单独删除的历史记录不会被错误恢复。
- 恢复只接受仍然存在于回收箱、未执行“彻底删除”的同组织/同项目项目。
- 批量移除只写 `projects.recycle_purged_at`，不再出现在任何项目或回收箱列表，也不能恢复；底层业务记录继续按审计与数据保留策略留存，不执行高风险物理级联删除。
- 项目不可见、跨组织、缺少成员权限、重复移除和未删除项目均 fail-closed。

## 28. 交互改造第 4C 批：对象上下文视频生成与候选采用

面向标准制作台镜头/分镜上下文的对象视频接口（7 个路径 / 8 个操作；复用既有 Video Job、PromptVersion、ProductionTask、MediaCandidateAdoption，并新增 TargetVideoBinding）：

| 方法 | 路径 | 最低角色 | 说明 |
| --- | --- | --- | --- |
| GET | `/api/v1/projects/{project_id}/media/context-video-generation/capability` | VIEWER | 返回服务端视频模型目录、五项模型状态字段、默认模型、模拟/生产边界、费用与预计时间说明及支持的生成模式/参数；不返回凭据 |
| POST | `/api/v1/projects/{project_id}/media/context-video-generation/jobs` | EDITOR | 必传 `Idempotency-Key`；`extra="forbid"`；仅支持 `SHOT / STORYBOARD` 当前版本，校验用途、首尾帧素材、视频模型和项目 Scope，同 savepoint 创建 PromptVersion 与 `QUEUED` Job |
| GET | `/api/v1/projects/{project_id}/media/context-video-generation/jobs` | VIEWER | 列出持久化 VIDEO 任务，支持 `target_type / target_id`，回填 outputs、usage、adoptions 和冻结 Prompt 摘要 |
| GET | `/api/v1/projects/{project_id}/media/context-video-generation/jobs/{job_id}` | VIEWER | 查询单个对象上下文视频任务及完整输出/用量/采用记录 |
| POST | `/api/v1/projects/{project_id}/media/context-video-generation/jobs/{job_id}/outputs/{output_id}/adopt` | EDITOR | 必传 `Idempotency-Key`、`adoption_role`、`expected_target_version_id`；仅允许真实 `SUCCEEDED` 且非模拟输出；校验当前目标版本与 `CONTENT_LOCKED`；写入 adoption 和唯一活跃 TargetVideoBinding |
| POST | `/api/v1/projects/{project_id}/media/context-video-generation/jobs/{job_id}/outputs/{output_id}/reject` | EDITOR | 必传 `Idempotency-Key`、`adoption_role`；幂等标记放弃，不修改正式业务版本 |
| GET | `/api/v1/projects/{project_id}/media/context-video-generation/adoptions` | VIEWER | 列出视频采用/放弃关系，支持 `target_type / target_id / job_id / status` |
| GET | `/api/v1/projects/{project_id}/media/context-video-generation/bindings` | VIEWER | 查询 Shot/Storyboard 正式视频绑定，支持 `target_type / target_id / active_only`；采用新候选时旧活跃绑定变为非活跃 |

边界：

- 请求不能传 Provider、模型 endpoint、Base URL、API Key、成本或账本字段；这些只由服务端模型目录和 Provider Adapter 解析。
- 创建 Job 要求目标 current version 与 ACTIVE current PromptVersion；Worker 执行和重试使用 Job 冻结的不可变 PromptVersion。
- `CANCELLED` 为终态，重试返回 `409 MEDIA_VIDEO_RETRY_INVALID`；仅 `FAILED / TIMED_OUT` 可重试。
- `simulated_video` 输出固定 `SIMULATED_SUCCEEDED / SIMULATED_NO_CHARGE`，无外部 Provider request id；采用返回 `409 SIMULATED_VIDEO_ADOPTION_FORBIDDEN`。
- Seedance、可灵、Wan、Vidu、MiniMax、PixVerse 仍为禁用/未验证候选，不形成真实视频调用或采用闭环。

## 29. 画布 + Agent V1 1B：节点生成与候选回流

画布节点图片/视频生成继续复用 `context-image-generation` 与 `context-video-generation`，不新增媒体任务、Attempt、Output、Usage、Adoption 或计费事实源。新增一个只负责 Canvas 引用适配的同步接口：

| 方法 | 路径 | 最低角色 | 说明 |
| --- | --- | --- | --- |
| POST | `/api/v1/projects/{project_id}/workflows/{workflow_id}/generation-references/sync` | EDITOR | 必传 `Idempotency-Key`；请求 `source_node_id`、`job_ids`、可选 `base_revision`。服务端按源节点 `business_projection` 校验 Project Scope、业务目标与 Job 关系，再经 Workflow Use Case 幂等写入 `business.task` / `business.media` 引用节点。 |

同步规则：

- 请求不接受 Provider、Base URL、模型 endpoint、API Key、费用或账本字段。
- 源节点必须存在、业务引用未失效、`business_projection.version_id` 非空，且属于 `ASSET / SCENE / SHOT / STORYBOARD`。
- `job_ids` 必须属于当前项目和同一业务目标；Output/Media/Artifact 关系来自既有媒体表。
- Task 节点保存 `production_task_id`；候选 Media 节点保存真实 `media_id`。节点仅保存 Job/Output/Task/Media 引用、位置、尺寸和视图配置，不复制业务正文或媒体字节。
- `WorkflowNodeRead.generation_source` 从持久化配置派生源节点身份与版本标签；Task/Media 卡片和检查器显示明确来源关系。
- 再次同步同一 Job/Output 返回 `changed=false`、`idempotent_replay=true`，不创建重复节点。
- 候选采用/放弃继续调用 4B/4C 正式接口；Canvas 只读取 `MediaCandidateAdoption` 和 `TargetVideoBinding` 状态。

新增受控 Agent Tool：

| Tool | 类型 / 审批 | 说明 |
| --- | --- | --- |
| `media.plan_canvas_generation` | read / never | 只读解析 `workflow_id + node_id`、current version、服务端图片/视频模型目录、参数范围、费用和能力状态；不创建 Job。 |
| `media.request_canvas_image` | write / always | 高影响写。服务端从画布节点解析 `target_type / target_id / version_id`，复用 `create_context_image_job`，并同步画布 Task 引用。 |
| `media.request_canvas_video` | write / always | 高影响写。服务端从画布节点解析真实镜头/分镜和目标版本，复用 `create_context_video_job`，并同步画布 Task 引用。 |

写 Tool 的输入只允许 `workflow_id + node_id` 和模型目录中的 `model_id`、生成参数；客户端不得传稳定业务 ID、Provider 凭据、endpoint、Base URL、价格或账本字段。审批产生前服务端重新校验 Provider、模型项目绑定、当前版本和审核锁，失败时不创建审批或 Job。批准执行后才创建 `ProductionTask / MediaGenerationJob`，返回真实 Job/Task ID、状态、费用状态和可定位画布节点路由。

图片审批摘要包含质量档位和 PNG/JPEG/WebP，视频摘要包含 MP4/WebM。SIMULATED 输出在确认区显示“确认创建模拟任务”，只有普通可用真实模型显示“确认创建真实任务”。

## 30. 画布 + Agent V1 1C：真实 Agent 上下文与图片下载

本批不新增 REST 路径，OpenAPI 当前为 `293 paths / 416 operations`。现有 Agent 接口的契约和结果语义扩展如下。

### 30.1 Session、Message 与 Run 快照

- `POST /projects/{project_id}/agent-sessions` 与 `POST /agent-sessions/{session_id}/messages` 使用 `extra="forbid"`；客户端提交 `agent_model`、`provider_api_key`、Base URL、endpoint 或价格字段返回 422，不静默忽略。
- Session 的 `model_policy` 来自服务端 Settings；Run 保存同一模型策略快照。真实 Runtime 执行前校验 Provider、模型和 thinking 设置，不一致返回 `AGENT_MODEL_SNAPSHOT_MISMATCH`。
- `canvas_context` 仍按消息创建新 Run 快照；`GET /agent-runs/{run_id}/context-snapshot` 新增 `context_manifest`：

```json
{
  "schema_version": 1,
  "project": {"id": "uuid", "name": "项目", "project_type": "drama", "status": "planning"},
  "episode": {"id": "uuid", "label": "EP01 雨夜失踪", "status": "draft"},
  "canvas": {"id": "uuid", "name": "主创作画布", "revision": 9},
  "selected_nodes": [
    {
      "node_id": "uuid",
      "target_type": "SHOT",
      "business_type_label": "镜头",
      "target_version_id": "uuid",
      "version_label": "v1",
      "business_status": "ACTIVE"
    }
  ],
  "other_canvases": [],
  "other_canvas_references": [],
  "project_media": [],
  "profile": {"slug": "director", "version": 3, "definition_version_id": "uuid"},
  "model_policy": {"provider": "deepseek", "model": "deepseek-flash"},
  "selected_skill_ids": [],
  "skill_allowlist": ["episode-planning"],
  "tool_scope_snapshot": ["canvas.get_state", "canvas.get_node", "..."]
}
```

- 清单只保存引用、状态与版本，不复制业务正文或媒体字节；旧 Run 不随后续选区、画布或模型变化改写。
- 画布上下文创建的新 Session 使用收敛 Tool Scope；模型读取用 `canvas.get_node` 返回受字符上限约束的当前版本业务摘要。
- 相同画布与 `ref_kind/ref_id` 的 `canvas.create_reference_node` 复用既有节点，返回 `idempotent_replay=true` 和 `existing_business_reference=true`。

### 30.2 图片候选下载

- 既有 `GET /media/{media_id}/content` 继续是唯一图片内容路由。
- 4B 生成详情中的真实 `SUCCEEDED` Output 在前端候选卡提供“下载原图”链接，使用该 Output 的 `content_url` 和稳定文件名；不新增第二套下载或媒体 API。
- 下载不改变 Job、Output、Media、Adoption 或版本锁定状态；正式采用仍走 `context-image-generation/.../adopt` 的 `expected_target_version_id` 与 `CONTENT_LOCKED` 校验。

### 30.3 Worker 与重试语义

- Agent Worker 的模型快照校验发生在 Provider 调用前；Tool 超时、失败、审批拒绝、取消和 Run 重试继续写入既有 Step/Event 状态机。
- 待审批 Run 在 backend/Agent Worker 重启后仍为 `waiting_approval`；批准继续执行，拒绝进入 `cancelled`，不产生未批准副作用。
- SSE 断线时前端继续轮询同一 Run、Step、Event、Approval 和 Business Link 事实源，不另建客户端消息状态。
