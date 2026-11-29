# 第四阶段 Agent 智能系统执行报告

## 1. 报告状态

- 日期：2026-11-29（Asia/Shanghai）
- 分支：`phase4/agent-system`
- 基线：UI/UX PR #4 普通 merge commit `a9c3134595db7051fe3db32f111eaff210f9cdb0`
- **阶段状态：通过**
- 真实 Provider：`deepseek`
- 真实模型：`deepseek-flash`
- Base URL：`https://api.deepseek.com`
- 思考模式：`thinking=False`
- 密钥：仅保存在未跟踪的本机 `.env`；没有写入源码、文档、日志、API 响应、验收 JSON 或截图。
- Git：实现提交 `b4eb50a27dc4d6d655db41dace4deb33d7444349` 与文档收口提交 `7f7d6bd847678891b7d28fc24c64ee7807d88e60` 已推送；PR #5 经普通 merge commit `0e9a0c8301e784f1afaeec8ec5a555a4f7cd04b4` 合并到 `main`，PR CI 与合并后 `main` CI 均全绿。

本报告中的真实业务结果全部来自正式 `agent-worker` 和 DeepSeek 模型。测试专用 `ScriptedRuntime` 只用于回归自动化，没有参与本节真实端到端结果。

## 2. 前置条件

- `design/ui-foundation` 最新 push CI run `46229591111` 成功。
- PR #4 Frontend、Backend、Compose configuration 全部成功。
- PR #4 以普通 merge commit `a9c3134595db7051fe3db32f111eaff210f9cdb0` 合并到 `main`。
- 从合并后的 `main` 创建 `phase4/agent-system`。
- 开发前重新核对 README、路线图、第三阶段报告、UI/UX 报告、Agent/Tool/MCP、状态机、API、数据库和安全文档。

## 3. DeepSeek Provider 适配

### 3.1 配置

新增非敏感配置：

```text
AGENT_PROVIDER=deepseek
AGENT_MODEL=deepseek-flash
AGENT_BASE_URL=https://api.deepseek.com
AGENT_THINKING_ENABLED=false
AGENT_API_KEY=<未记录>
```

本机 `.env` 保留真实密钥；`.env.example` 只保留占位符。Docker Compose 将 Provider、模型、Base URL 和思考开关显式注入 backend 与 agent-worker。

### 3.2 Adapter 决策

- `Settings.normalized_agent_provider == "deepseek"` 时使用 `pydantic_ai.providers.deepseek.DeepSeekProvider`。
- OpenAI 和其他 OpenAI-compatible Provider 继续使用 `OpenAIProvider`。
- DeepSeek 结构化输出请求显式发送 `thinking=False`。
- 模型名、Base URL 和 API Key 继续从环境变量加载。
- 领域层仍只依赖 `AgentRuntimePort`，没有导入 PydanticAI 或 DeepSeek 类型。
- 新增单元测试验证 DeepSeek 选择、OpenAI-compatible 回退、`thinking=False` 和缺失凭据错误。

### 3.3 容器内真实连通性

- Run：`ea720ef1-a7ff-4be0-8336-fd5db94bddca`
- 结果：`completed`
- `kind=complete`
- 消息：`CONNECTIVITY_OK`
- 输入 Token：`2,944`
- 输出 Token：`82`
- 模型耗时：`884ms`
- Run 总耗时：`970ms`

正式 Worker 不再触发 `Thinking mode does not support this tool_choice`。

## 4. 真实业务端到端

### 4.1 项目与运行

- 项目：`第四阶段真实 Agent 端到端验收`
- Project ID：`4837c331-5d5f-4cba-91f7-5ee09b1f1b87`
- Workflow ID：`eee879d1-bdf4-4e68-8d2a-fe80cd957e96`
- Session ID：`e9581f85-8d9e-477a-b550-fc3d48ea71be`
- Primary Run：`c99a2dba-e675-40a2-a607-4d478d4076e2`
- 用户输入：`请基于当前项目，创建一个新剧本，规划 3 集内容，并提取主要角色。`
- Run 状态：`completed`
- Step：`17`
- Event：`102`
- 输入 Token：`51,990`
- 输出 Token：`4,198`
- 模型调用累计耗时：`29,763ms`
- Run 总耗时：`80,239ms`

### 4.2 真实业务结果

剧本：

- 《回声档案》
- Script ID：`b1e82275-cc47-4bbf-aa34-17d6dafe039a`
- Revision：1
- 状态：`draft`

三集：

1. 第一集 卷宗里的名字 — `454a6a36-9c2b-48c0-a44d-1c3a308c2624`
2. 第二集 不在场的人 — `17c70ab9-5314-44f9-b4d9-506576058ace`
3. 第三集 谁写的证词 — `6e2eda45-56f3-4148-9263-5d2d10f56dab`

主要角色：

1. 林砚 — `419d0a11-9b42-4aee-92d6-240c77688061`
2. 陈默 — `21aea8c3-3741-486a-9e5c-b902cb00e2be`
3. 周启明 — `d26bf730-1c2c-44b8-89ba-23fe0e81d592`

以上数据均来自现有 Script/Episode/Asset Use Case 和业务 PostgreSQL，没有预置、Mock 或影子表。

### 4.3 审批与 Tool

Primary Run 产生 7 次写审批并全部持久化：

- 1 次 `script.create_draft`
- 3 次 `episode.create_draft`
- 3 次 `asset.create_character`

每次批准只继续当前 Run 已声明的单次调用。Tool 返回的真实 ID 被模型用于下一次调用，例如剧本 ID用于创建三集，角色证据来自已生成剧本和分集。

### 4.4 Canvas 衔接

额外真实 Run：

- 剧本节点 Run `f13f7208-3b95-4e5e-a085-6778156de5b3`
  - `workflow.get_state`
  - `canvas.create_reference_node`
  - Workflow revision `1 -> 2`
  - Node `c9b2d4b4-c002-4ccd-a977-1a3b379b42d0`
  - 引用：`script / b1e82275-cc47-4bbf-aa34-17d6dafe039a`
  - Token `12,770 / 824`，5 Steps
- 角色节点 Run `3b9226ad-869b-4e05-91c3-3dad4138e1ea`
  - 林砚节点 `2ac3902d-ce91-4d36-ac0c-e94968f6d795`
  - 陈默节点 `fd94da3a-a6ad-4322-8498-c0250b1af100`
  - Workflow 最终 revision `4`，3 个真实业务引用节点
  - Token `9,723 / 824`，5 Steps

Agent 没有直接写 Canvas JSON、节点表 SQL 或业务表 SQL。

## 5. 拒绝、取消与跨项目

### 5.1 审批拒绝

- Run：`d71329bf-982d-43b8-883d-f56f44e82677`
- Tool：`script.create_draft`
- 审批结果：`rejected`
- Run：`cancelled`
- Tool Step：`skipped`
- Error：`APPROVAL_REJECTED`
- 《绝不能写入的剧本》未写入；项目剧本总数保持 1。

### 5.2 取消 Run

- Run：`53069b59-57ef-481c-b2a5-ce58e2e083fc`
- 取消前：`waiting_approval`
- 取消后：`cancelled`
- 待执行 Tool Step：`cancelled`
- Error：`RUN_CANCELLED`
- 《应取消未写入》未写入。

### 5.3 跨项目 Tool 参数

- Run：`1ce54620-828e-40e7-8e36-1a603825f1fe`
- 模型真实请求 `canvas.create_reference_node`
- 审批通过后仍被 ToolContext 拒绝
- Error：`TOOL_PROJECT_SCOPE_DENIED`
- 目标项目 Workflow 节点数保持 0
- Run：`failed`

这一结果证明模型输出和人工批准均不能绕过服务端项目边界。

## 6. 恢复与持久化

Worker 重启前后：

- Run：`completed -> completed`
- Step：`17 -> 17`
- Event：`102 -> 102`
- Token：`51,990 / 4,198 -> 51,990 / 4,198`
- 已成功 Step 未重复执行

浏览器刷新后重新选择主 Session 和 Primary Run，页面仍显示：

- 完整用户消息和助手结果
- 17 个 Step
- 7 个批准审批
- `approval.approved`
- `run.completed`
- 剧本、三集和三名角色的真实 ID

## 7. API、SSE 与 MCP

- `/api/v1/health/ready`：HTTP 200，Database/Cache up。
- 主 Run SSE：102 个事件帧、37,542 bytes；包含 `approval.approved` 与 `run.completed`，终态后关闭。
- MCP SDK：`2.3.0`
- stdio 独立 Worker：真实连接
- 工具发现：`echo_project`、`server_info`
- 真实调用：`echo_project`
- 最终回归调用耗时：`4,343ms`
- 浏览器 AI 运行中心：显示“MCP 连接通过”

Nginx `/api` 代理补充 Docker DNS 动态解析。实际重建 backend 后不重启 frontend，`/api/v1/health/ready` 仍返回 200，消除了此前 backend IP 变化导致的 502。

## 8. 浏览器与截图

浏览器：ChatGPT in-app browser。

- 页面控制台错误：`[]`
- 页面异常：`[]`

IAB 截图本身不包含浏览器外框，因此源图尺寸会小于 DOM 视口。导出文件使用页面背景补齐到任务要求尺寸，没有裁掉右侧内容或关键状态。

| 状态/尺寸 | DOM innerWidth × innerHeight | DOM scrollWidth × scrollHeight | 源截图 | 最终 PNG |
| --- | --- | --- | --- | --- |
| 审批等待 1440×900 | 1440×900 | 1425×2850 | 1425×891 | 1440×900 |
| 批准后继续 1440×900 | 1440×900 | 1425×2920 | 1425×891 | 1440×900 |
| 完成结果 1440×900 | 1440×900 | 1425×7538 | 1425×891 | 1440×900 |
| 平板审批 768×1024 | 768×1024 | 753×4807 | 753×1004 | 768×1024 |
| 手机审批 390×844 | 390×844 | 375×5521 | 375×812 | 390×844 |
| MCP 管理 1440×900 | 1440×900 | 1425×952 | 1425×891 | 1440×900 |

截图：

- `docs/verification/phase4-agent-workspace.png`
- `docs/verification/phase4-agent-workspace-768x1024.png`
- `docs/verification/phase4-agent-workspace-390x844.png`
- `docs/verification/phase4-agent-approval-waiting.png`
- `docs/verification/phase4-agent-approved-continuing.png`
- `docs/verification/phase4-agent-e2e-completed.png`
- `docs/verification/phase4-agent-admin-mcp.png`

## 9. 自动化与运行回归

| 门禁 | 结果 |
| --- | --- |
| 后端 Ruff / format | 通过 |
| 后端全量 pytest（真实 PostgreSQL/Valkey） | `34 passed` |
| Agent 专项 pytest | `15 passed` |
| 测试隔离专项 | `6 passed` |
| 前端 lint / typecheck | 通过 |
| 前端测试 | 6 个文件、19 项通过 |
| 前端生产构建 | 通过，140 modules transformed |
| Alembic `upgrade -> downgrade -> upgrade` | 通过，最终 `20261130_0005 (head)` |
| Compose config / backend/worker/frontend rebuild | 通过 |
| Compose 运行 | frontend/backend/postgres/redis healthy，agent-worker running |
| Nginx backend 重建后 API | HTTP 200 |
| SSE | 通过 |
| 本地 MCP | 通过 |
| `git diff --check` | 通过 |
| 密钥扫描 | 通过：源码/跟踪文件/日志/API 响应均无真实密钥或密钥哈希 |

### 9.1 测试隔离修复

共享开发数据库导致失败的真实原因：

- 测试曾通过 `TEST_DATABASE_URL` 指向开发库 `ai_shortdrama`。
- 真实 `agent-worker` 同步 claim 了测试创建的 queued Run。
- 失败 Run `47ef02ce-973c-4129-893e-d08346b2593c` 调用了真实 DeepSeek，产生输入/输出 Token `4,874/321`。
- 该 Run 已 `cancelled`；临时项目 `d1711eb1-b906-41c6-8794-2117254df59c` 已软删除但保留审计记录。
- 另发现 11 个开发库中的历史测试项目，已通过项目软删除 API 清理；没有删除真实验收项目或审计记录。

新的隔离机制：

- 独立测试库：`ai_shortdrama_test`；业务库：`ai_shortdrama`。
- `.env.example` 增加明确的 `TEST_DATABASE_URL` 和 `TEST_REDIS_URL`。
- pytest 启动时读取并校验两个数据库 URL；数据库名相同、端点相同或测试库名不包含 `_test` 时立即退出。
- 共享库保护实测退出码为 `4`，在 collection 和任何迁移前拒绝。
- 测试启动自动连接测试库确认 `current_database()`，随后执行 Alembic `upgrade head`。
- 测试进程强制设置 `APP_ENV=test`、`DATABASE_URL=TEST_DATABASE_URL`、`REDIS_URL=TEST_REDIS_URL`。
- 测试进程清空 `AGENT_MODEL`、`AGENT_API_KEY`、`OPENAI_API_KEY`、`DEEPSEEK_API_KEY`；不会意外调用真实模型。
- `environment=test` 的 Agent Worker 只允许名称包含 `_test` 的 PostgreSQL 数据库。
- session 启动和结束均清理测试库：取消活动 Run、取消 pending Approval/Tool/Step、撤销 lease、关闭 Session、软删除测试项目，并断言不存在可领取的 Run。

真实并行验证：

- 五服务保持运行，`agent-worker` 状态始终为 `running`。
- 未停止、暂停或重启真实 Worker。
- 回归命令使用独立库配置后执行 `uv run pytest -q`。
- 结果：`34 passed in 19.32s`。
- 开发库测试前后：Run 数 `32 -> 32`，输入 Token `110,216 -> 110,216`，输出 Token `9,125 -> 9,125`。
- 测试库结束后：活动 Run `0`，活动项目 `0`。
- 测试没有新增开发库 `agent_runs`、`agent_approvals` 或真实工作流记录。
- 失败清理探针：故意失败的测试创建 queued Run `4341d16f-4d18-45c1-9963-3a5c2c82f058` 和项目 `4221c5d2-7e8a-471c-94e4-b43ef93c0f2d`，pytest 退出码 `1` 后 session cleanup 将 Run 置为 `cancelled`、Token 保持 `0/0`、lease 清空、项目软删除；活动探针 Run 为 `0`。
- 该失败探针期间开发库 Run 数与 Token 仍未变化。

## 10. 安全与已知限制

- `AGENT_API_KEY` 只存在本机未跟踪 `.env`，未进入 Git、报告、JSON、截图、日志或 API 响应。
- Pydantic `SecretStr` 负责运行时掩码。
- 开发期 Policy Gate 已生效，但仍不是正式多租户 RBAC/RLS。
- Provider 成本、用户用量、钱包和账本分账仍未实现；本阶段只持久化 Agent Token 用量。
- SSE 展示可观察的模型生命周期、计划、Step、Tool、审批和结果，不展示模型隐式思维链。
- IAB 原始截图与导出尺寸差异已在报告和验收 JSON 中如实记录。
- Inbound MCP、长期记忆、向量检索、工作流 DAG 和媒体生成不在本阶段。

## 11. 完成条件

| 条件 | 结果 |
| --- | --- |
| 真实模型 Run | 通过 |
| 真实读写 Tool | 通过 |
| 持久审批有效 | 通过 |
| Run/Step/Tool/Approval/Event 持久化 | 通过 |
| Worker 重启和刷新恢复 | 通过 |
| 超时、取消、拒绝、跨项目 | 通过 |
| Skill 与真实本地 MCP | 通过 |
| Agent 通过 Canvas Use Case 创建节点 | 通过 |
| 1 个剧本、3 集、主要角色真实入库 | 通过 |
| 无影子数据 | 通过 |
| 深色前端、SSE、截图和控制台 | 通过 |
| 自动化、Compose、浏览器验收 | 通过 |
| 测试数据库隔离与真实 Worker 并行执行 | 通过 |

第四阶段达到完成条件。项目负责人已确认功能、真实模型和运行验收通过；审计数据、真实临时项目、剧本、三集、角色资产和 Workflow 节点均保留。

## 12. 提交、推送与 CI 收口

- 实现提交：`b4eb50a27dc4d6d655db41dace4deb33d7444349`
- 提交信息：`feat: add controlled agent runtime`
- 分支：`phase4/agent-system`
- 父提交：`a9c3134595db7051fe3db32f111eaff210f9cdb0`（最新已合并 `main`）
- 提交规模：80 个文件，10,235 行新增、35 行删除
- 独立测试库：`ai_shortdrama_test`
- 测试结果：后端 `34 passed`、Agent 专项 `15 passed`、测试隔离专项 `6 passed`、前端 6 个文件 19 项测试通过
- 测试数据隔离：开发库 Run 数与 Token 前后不变；测试库活动 Run `0`、活动项目 `0`；测试进程无真实模型凭据
- 迁移：最终 `20261130_0005 (head)`
- GitHub Actions：run `46256425536`
- CI URL：https://github.com/tiansiyuan520-coder/ai-shortdrama-saas/actions/runs/46256425536
- Job：Frontend `success`、Backend `success`、Compose configuration `success`
- Backend CI：使用独立 PostgreSQL `ai_shortdrama_test`，先 `upgrade -> downgrade -> upgrade`，执行 Ruff、格式检查与全量 pytest；未配置真实模型 Key，未调用真实 DeepSeek
- 远端状态：`origin/phase4/agent-system` 保留；PR #5 已合并，`main` 为 `0e9a0c8301e784f1afaeec8ec5a555a4f7cd04b4`
- 推送通道：标准 Git HTTPS 两次因网络连接重置失败；随后通过 GitHub Git Database API 上传完全相同的 tree/父提交/提交元数据，创建同一 SHA 的阶段分支引用，未 force push，未修改 `main`
- 文档收口：`7f7d6bd847678891b7d28fc24c64ee7807d88e60`（`docs: record phase 4 delivery and CI`），run `46256784686` 三项成功
- 边界：未进入第五阶段，未开始 V1 工作区信息架构调整，未删除历史分支

### 12.1 PR 与 main 合并

- PR：[#5](https://github.com/tiansiyuan520-coder/ai-shortdrama-saas/pull/5)
- head：`phase4/agent-system`
- base：`main`
- 合并前 base：`a9c3134595db7051fe3db32f111eaff210f9cdb0`
- PR diff：80 个文件，10,309 行新增、35 行删除
- PR 状态：`MERGEABLE` / `CLEAN`，无冲突
- PR CI run：`46257276039`
- PR CI URL：https://github.com/tiansiyuan520-coder/ai-shortdrama-saas/actions/runs/46257276039
- PR Job：Frontend `success`、Backend `success`、Compose configuration `success`
- 合并方式：普通 merge commit，未 squash，未 force push
- Merge commit：`0e9a0c8301e784f1afaeec8ec5a555a4f7cd04b4`
- 合并后 `main` CI run：`46257413290`
- `main` CI URL：https://github.com/tiansiyuan520-coder/ai-shortdrama-saas/actions/runs/46257413290
- `main` Job：Frontend `success`、Backend `success`、Compose configuration `success`
- 本地与远端：`main` 均为 `0e9a0c8301e784f1afaeec8ec5a555a4f7cd04b4`，工作区干净
- 运行：frontend/backend/postgres/redis healthy，agent-worker running；Alembic `20261130_0005 (head)`
- **第四阶段已封板。**
