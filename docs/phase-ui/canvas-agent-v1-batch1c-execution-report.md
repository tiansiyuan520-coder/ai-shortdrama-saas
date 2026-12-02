# 画布 + Agent V1 1C 执行报告

## 1. 基线与状态

- 日期：2026-12-02（Asia/Shanghai）
- 工作树：`C:\Users\Administrator\.codex\worktrees\canvas-agent-1a\AI短剧平台`
- 分支：`codex/canvas-agent-1a`
- 基线：`9c20846d52b91b72b138e8377bd386286b97cc16`
- 迁移：`20261202_0036 (head)`
- 状态：1C 实现、真实 DeepSeek、真实 Ark 单图、候选采用、自动化、迁移、三档 Chrome 和重启恢复完成；未 commit、push、PR 或 merge
- 远端同步：`git pull --ff-only` 因 GitHub 连接重置未完成；本地基线与任务指定值一致，未改变工作树

## 2. 完成内容

### 2.1 真实 Agent Runtime

- 继续复用现有 PydanticAI Adapter、Agent Worker、Session/Message/Run/Step/Event/Approval/Tool Invocation/Business Link。
- Agent 请求 schema 使用 `extra="forbid"`；客户端无法提交模型、Provider、Base URL、endpoint、密钥或价格。
- Session/Run 保存服务端模型策略快照；Runtime 执行前重新校验 Provider、模型与 thinking 配置，不一致 fail-closed 为 `AGENT_MODEL_SNAPSHOT_MISMATCH`。
- `AgentRuntimePayload` 增加只读项目/Run 上下文，真实模型可直接看到当前项目、分集、画布、选区和 Tool Scope。

### 2.2 不可变 Run 上下文

- 迁移 `20261202_0036` 新增 `agent_run_context_snapshots.context_manifest JSONB`，并用约束保证对象类型。
- 清单固化项目、分集、画布 revision、选中节点业务类型/current version/status、其他画布与项目媒体、Profile 版本、模型策略、Skill 与 Tool Scope。
- 选区变化创建新 Run；旧 Run 的 selected refs、显式引用和 manifest 不改写。
- 迁移同时修复已标记 `0035` 但数据库仍使用旧 `MEDIA` 检查词汇的存量库。

### 2.3 画布 Tool 与模型效率

- 画布会话 Tool Scope 从全量 Profile 收敛到 18 个项目的读取、画布和媒体生成 Tool。
- `canvas.get_node` 增加受大小限制的当前业务摘要：镜头动作/景别、分镜摘要、场景/资产/媒体/Task 状态。
- `canvas.create_reference_node` 对同画布同 `ref_kind/ref_id` 复用既有节点，避免模型多步调用重复创建。
- 只读 Tool 直接执行；写 Tool 保持 `approval_policy=always`、revision、幂等和审计。

### 2.4 真实模型任务

真实 DeepSeek `deepseek-flash` 在同一共享 Session 完成：

1. 读取当前镜头并总结：`canvas.get_state` + `canvas.get_node`，正确复述 `CLOSE_UP`、动作和 v1 版本。
2. 创建角色/场景引用节点：`陆川` 和 `码头仓库场景`，两次人工审批，画布 revision `4→6`、节点 `5→7`。
3. 自动整理：`canvas.arrange_canvas`，一次审批，revision `6→7`、7 个节点位置变化。

以上 Run 均写入真实 Step、Event、Invocation 和 Business Link；画布、Session、历史和审批持久化。

### 2.5 真实图片闭环

- Agent 先调用只读 `media.plan_canvas_generation`，展示源镜头 v1、模型、Provider、1280×720 能力、`LEDGER_UNAVAILABLE` 和未锁定风险。
- 人工批准后才创建 ProductionTask 与 MediaGenerationJob；未发生审批前 Job 或画布任务副作用。
- Ark `doubao-seedream-5.0-flash` 真实完成：Job `b33806c7-3d46-4dbb-a902-8660009ac6e9`、Task `a6c7bf36-1e75-40c3-a901-8c8a3d273e1d`、Provider request `021796191949276463b2e7ab2e4caf441b2615bb02bf1584f815f`。
- 输出：1280×720 PNG，1,747,193 bytes，3,600 Token，Provider 耗时 13,096 ms，SHA-256 `a9154c0a5e39ea9938e0012506d09ccc95a7efeb2a42435b346b94db2e95692f`。
- 候选通过 Workflow Use Case 回流画布；真实图下载 SHA 与 Output 一致。
- 4B API 以 `SHOT_FIRST_FRAME` 正式采用 adoption `abe73981-2490-43e4-9e1c-b6964ecd16bb`，目标为镜头 v1；未修改锁定版本。

### 2.6 恢复与浏览器

- 关闭/重开 Agent 浮窗、页面刷新、backend/Agent/media Worker 重启后 Session、消息、Run、候选图、Output、Usage、Adoption 和 SHA 恢复。
- 待审批 Run 经 backend/Agent Worker 重启仍显示审批卡；通过 UI 拒绝后 Run 为 `cancelled`，目标引用节点未创建。
- 真实 Google Chrome `158.0.8127.89` 完成 1440×900、768×1024、390×844。
- 页面与检查器/Agent/生成面板内部横向溢出均为 0；关键顶栏、输入、发送和浮动 Agent 控件可访问。
- 0 page error、0 console error、0 HTTP failure、0 unexpected request failure。

## 3. 接口、Tool 与数据库变化

### API

- 不新增 REST 路径；OpenAPI 当前 `293 paths / 416 operations`。
- Agent 请求拒绝客户端模型/凭据字段；Run 快照响应增加 `context_manifest`。
- 候选成功输出增加前端“下载原图”入口，仍使用既有 `GET /media/{media_id}/content`。

### Tool

- `canvas.get_node`：返回受大小限制的当前业务版本摘要。
- `canvas.create_reference_node`：同业务引用复用既有节点并返回幂等标记。
- 现有 `canvas.get_state/list_nodes/get_edges/get_node_outputs/create_reference_node/move_nodes/arrange_canvas` 与 `media.plan_canvas_generation/request_canvas_image/request_canvas_video` 全部保留。

### 数据库

- 新迁移：`backend/migrations/versions/20261202_0036_agent_run_context_manifest.py`
- 新列：`agent_run_context_snapshots.context_manifest JSONB NOT NULL DEFAULT '{}'`
- 新约束：`ck_agent_run_context_snapshots_context_manifest_object`
- 修复存量：重新断言 `agent_session_contexts` 的 `CANVAS / CANVAS_NODE / MEDIA` 词汇
- 未新增 Agent、任务、媒体、计费或审批表。

## 4. 验证结果

- 后端 Ruff check：通过（226 files）
- 后端 Ruff format check：通过（226 files already formatted）
- 独立 PostgreSQL + Valkey 全量 pytest：`141 passed in 257.65s`
- 前端 ESLint：通过
- 前端 Prettier：通过
- 前端 typecheck：通过
- 前端 Vitest：`18 files / 72 tests passed`
- 前端生产构建：通过，262 modules
- Alembic：`20261202_0036 (head)`；`alembic check` 无漂移
- 独立迁移库：`head -> 0035 -> head` 通过
- `docker compose config --quiet`：通过
- Compose 当前六服务：backend / agent-worker / production-worker / frontend / postgres / redis 均 healthy
- Chrome 三档与重启恢复：通过，错误计数为 0

说明：本工作树的 `node_modules` 是跨工作树 junction，`pnpm` 默认依赖校验拒绝移除该目录；使用同一锁文件对应的本地 ESLint/Prettier/vue-tsc/Vitest/Vite 可执行文件完成等价门禁，没有修改依赖。

## 5. 真实证据（脱敏）

- 模型：DeepSeek `deepseek-flash`；未记录 API Key、Base URL 或鉴权 Header。
- 图片 Provider：Ark Agent Plan `doubao-seedream-5.0-flash`；仅记录真实 request id、Model、Token、耗时、字节、尺寸与 SHA。
- 真实图片：`docs/verification/canvas-agent-v1-batch1c/real-ark-seedream-1280x720.png`
- 真实任务/审批/采用/重启证据：`docs/verification/canvas-agent-v1-batch1c/` 下对应 JSON。
- 截图与 SHA-256：`screenshot-sha256.json`

## 6. 修改文件

主要产品源码：

- `backend/app/domain/agent_runtime.py`
- `backend/app/domain/agent_profiles.py`
- `backend/app/infrastructure/pydantic_ai_runtime.py`
- `backend/app/infrastructure/database_models.py`
- `backend/app/application/agent_service.py`
- `backend/app/application/agent_worker.py`
- `backend/app/application/agent_business_links.py`
- `backend/app/application/agent_canvas_tools.py`
- `backend/app/schemas/agent.py`
- `backend/migrations/versions/20261202_0036_agent_run_context_manifest.py`
- `backend/tests/test_agent_core.py`
- `backend/tests/test_canvas_agent_v1_integration.py`
- `frontend/src/features/agent/types.ts`
- `frontend/src/features/context-image-generation/components/ContextImageGenerationPanel.vue`

完整列表见交付 `changed-files.txt`。

## 7. 未完成项与风险

- 负责人尚未审阅 1A/1B/1C 全部未提交差异。
- 真实视频 Provider 未接入；Seedance、可灵、Wan、Vidu、MiniMax、PixVerse 继续灰色 fail-closed。
- `simulated_video` 只允许显式 development/test，状态为 `SIMULATED_SUCCEEDED / SIMULATED_NO_CHARGE`，不得作为正式成片。
- 费用账本仍未接入，图片只显示 `LEDGER_UNAVAILABLE`，不伪造金额。
- 本轮只执行一次最小真实图片请求；未做批量生成、TTS、3D、FFmpeg、整画布运行、节点删除/清空、GPU/ComfyUI 或第三方源码复制。
- 远端拉取受网络阻断；交付基于指定本地基线和未提交 1A/1B 修改。

## 8. 交付状态

- commit：无
- push：无
- PR/merge：无
- 下一步：总控复核；如需修正，继续在同一工作树完成

## 9. 精简交付包

- `changed-files.txt` 只包含 1A/1B/1C 产品源码、迁移、测试、文档、JSON 证据、当前 1C 截图和真实 Ark 图片。
- `implementation.patch` 排除 `browser-media/`、所有旧批次 `implementation.patch`、1A/1B 历史截图、旧 1A `e2e-*` 截图和无关历史验证媒体；header 数与 changed-files 行数必须一致。
- `patch-validation.json` 记录生成命令、校验命令、退出码、header/清单数、禁止模式计数和排除项。
- 精简源码 ZIP 保留完整 tracked 源码/文档/迁移/测试、当前 1C 截图与真实图片/JSON 证据；排除 `.git`、`.codex-agent-1a`、真实 `.env`、`.venv`、`node_modules`、`dist`、缓存、`browser-media`、旧 patch 和 `docs/verification/` 下不属于 1C 的历史图片/视频。
- 当前 1C 二进制证据固定为 8 张 Chrome 截图和 1 张真实 Ark 图片；历史 1A/1B 截图、39 个 `browser-media` 测试文件、旧 patch 与 `docs/verification/` 下非 1C 历史媒体不进入更新包。
- 根目录和前端 `.env.example` 共 2 个，允许保留；真实 `.env` 必须为 0。
- 最终 ZIP 字节、SHA-256、entry 数和审计计数以 `source-zip.json` 为准。
