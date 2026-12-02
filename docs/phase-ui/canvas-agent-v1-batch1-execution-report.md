# 画布 + Agent V1 第一批执行报告

## 1. 基线与范围

- **基线分支**：`phase-ui/creator-workspaces`
- **基线提交**：`9c20846d52b91b72b138e8377bd386286b97cc16`
- **输入源码包 SHA-256**：`53B6A1634DC41D04C64F5708D147274ABEBCB58527C0B16CA4FA1A7A65DB4E99`（已校验一致）
- **原 Alembic head**：`20261201_0034` → **本批新 head**：`20261202_0035`
- **4C 边界保持**：未修改 4C 对象上下文视频生成任务、媒体候选采用及 `target_video_bindings` 链路；未改 AI 导演与标准制作台四站流程。
- **状态**：1A 已通过总控复核。真实模型规划未在本轮浏览器门禁中调用；确定性 Runtime 仅用于验证 Tool/审批/持久化闭环，不作为生产模型完成证明。

## 2. 数据库与迁移变化

新增可逆迁移：`backend/migrations/versions/20261202_0035_canvas_agent_v1.py`（`down_revision = "20261201_0034"`）：

1. 扩展 `workflow_nodes.ck_workflow_nodes_ref_kind`，增加 `'shot'` 与 `'storyboard'`。
2. 扩展 `agent_session_contexts.ck_agent_session_contexts_type`，增加 `'MEDIA'`、`'CANVAS'` 与 `'CANVAS_NODE'`。
3. 扩展 `agent_invocation_business_links.ck_agent_invocation_business_links_type`，增加 `'MEDIA'` 与 `'CANVAS'`。
4. 新建不可变快照表 `agent_run_context_snapshots`（1:1 绑定 `agent_runs`，记录 `workspace_type`、`episode_id`、`workflow_id`、`canvas_revision`、`selected_node_ids`、`selected_node_refs`、`explicit_contexts`，仅保存业务引用与版本，不复制剧本/角色/镜头正文或媒体字节）。
5. `downgrade()` 在修改任何 DDL 前检查 Run 快照、shot/storyboard 节点和新增上下文类型。新事实非空时明确拒绝并保持 revision；新事实为空时才删除快照表并恢复 constraint。该迁移在“已使用 1A 数据”条件下不是自动可逆迁移。

## 3. API、Tool 与节点定义变化

### 3.1 服务端业务节点与只读投影
- 新增 `business.shot` 与 `business.storyboard` 节点定义（`backend/app/domain/node_registry.py`、`backend/app/schemas/workflows.py`）。
- 在 `GET /api/v1/workflows/{workflow_id}/canvas` 响应节点中新增只读派生字段 `business_projection`（`CanvasBusinessProjectionRead`），包含业务名称、业务类型中文标签、当前版本标签、状态、缩略图 URL、可用输出数、所属集标签及跳转路由；投影实时读取业务表，不写回 `workflow_nodes`。

### 3.2 Agent 上下文与 Run 快照
- `POST /api/v1/projects/{project_id}/agent-sessions` 的 `context` 支持 `CANVAS` 与 `CANVAS_NODE`，服务端严格校验项目归属、画布归属与节点底层业务引用归属，跨项目/越权返回 404/403。
- `POST /api/v1/agent-sessions/{session_id}/messages` 新增可选 `canvas_context` 字段，服务端校验 `workflow_id`、`episode_id`、`selected_node_ids`（拒绝跨画布 `400 CANVAS_NODE_WORKFLOW_MISMATCH` 与跨项目 404）及 `explicit_contexts`，并持久化为不可变 `AgentRunContextSnapshot`（后续选区变化绝不改写旧 Run 快照）。
- 新增 `GET /api/v1/agent-runs/{run_id}/context-snapshot`，并在 `AgentRunRead` 中附带 `context_snapshot`。
- Skill 校验复用现有 `AgentSession.skill_allowlist`，非法 Skill 返回 `400 AGENT_SKILL_NOT_ALLOWED`。

### 3.3 画布 Agent Tools（第一批）
新增模块 `backend/app/application/agent_canvas_tools.py`，通过 `ToolRegistry` 注册并加入 Profile `tool_scope`：
- **只读（分页/预算受控）**：`canvas.get_state`、`canvas.list_nodes`、`canvas.get_node`、`canvas.get_edges`、`canvas.get_node_outputs`。
- `canvas.get_node_outputs` 校验项目、画布和节点 Scope；分页读取媒体、Artifact 摘要、业务版本和内容路由，文本只返回最多 1,200 字符的受控片段，不返回完整业务正文或 Provider URL。
- **受控写（全量审批 `approval_policy="always"`、经 `workflow_service.save_canvas`、校验 Project Scope 与 `base_revision`、幂等键防重）**：
  - `canvas.create_reference_node`（支持 `shot`/`storyboard`，确定性 UUID5 幂等防重，返回 `workflow_id`/`workflow_revision`/`node_id`/`locate_node_id` 及 `?focusNodeId=` 业务链接）
  - `canvas.move_nodes`
  - `canvas.arrange_canvas`
- **明确未开放**：`canvas.delete_nodes`、`canvas.clear`、`canvas.run_all` 及任何图片/视频生成工具。

## 4. 前端模块化拆分与闭环实现

- **画布入口（`frontend/src/pages/WorkflowsPage.vue`）**：点击导航“画布”优先读取 `workspace-state.current_workflow_id` 直接进入画布；引用失效但已有画布时打开最近更新的一张；项目无画布时显示“创建项目画布”空状态，用户点击后再创建。保留旧路由与 `?view=list` 兼容。
- **模块化工作台组件（`frontend/src/features/canvas-workspace/`）**：
  - `useCanvasAgentSession.ts`：画布底部输入与悬浮窗共享的唯一 Agent Session 状态源（共享 Session ID、Run ID、消息、步骤、审批、业务链接、Skill 选择、`@` 引用与 SSE 监听；窗口位置/尺寸仅存 `localStorage` 本地偏好）。
  - `CanvasShell.vue`：顶部多画布切换器（切换/新建/编辑/复制/删除）、添加内容、自动整理、撤销/重做、保存状态、历史；底部缩放、小地图与快捷键提示。
  - `CanvasToolRail.vue`：左侧窄工具栏（添加内容、资产、角色场景、画布历史、专业节点库按需展开）。
  - `CanvasNodeCard.vue`：内容型业务节点卡片，默认隐藏 UUID、端口、Schema、配置 JSON 与“不可执行”术语，支持高亮脉冲与双击打开真实业务对象。
  - `CanvasEmptyStart.vue`：空画布真实起点引导，缺数据时禁用提示，不造假节点。
  - `CanvasInspectorHost.vue`：右侧检查器按需出现；窄屏为覆盖式抽屉，不参与画布壳层高度。折叠技术区恢复参数 Schema、输入/输出端口和端口配置 JSON；名称与文本编辑恢复 history。
  - `CanvasContextChips.vue`、`CanvasMentionPicker.vue`、`CanvasAgentComposer.vue`、`CanvasAgentFloatingWindow.vue`：双表面共享同一会话，底部输入发送自动激活悬浮窗，支持人工审批与“定位到节点”自动刷新、聚焦、选中、高亮。

## 5. 验证结果汇总

| 检查项 | 命令 / 方式 | 实际结果 |
| --- | --- | --- |
| 后端代码规范 | `uv run ruff check .` | 通过（0 errors） |
| 后端格式检查 | `uv run ruff format --check .` | 通过（223 files already formatted） |
| 数据库干净回退 | 独立 `_test` 库 `0034 -> 0035 -> 0034 -> 0035` | 通过 |
| 数据库有数据回退 | 独立库含 16 个 Run 快照、60 个 shot/storyboard 节点、20 个新上下文类型 | downgrade 明确拒绝，仍为 `20261202_0035`，无数据删除 |
| 后端专项集成测试 | `uv run pytest -q tests/test_canvas_agent_v1_integration.py tests/test_workflow_registry.py tests/test_agent_core.py` | 通过（19 passed） |
| 后端全量测试（真实 PostgreSQL + Valkey） | `uv run pytest -q` | 通过（139 passed） |
| 前端 Lint & Prettier | `pnpm --config.verifyDepsBeforeRun=false lint` | 通过（0 errors） |
| 前端类型检查 | `pnpm --config.verifyDepsBeforeRun=false typecheck` | 通过（`vue-tsc --noEmit` 0 errors） |
| 前端单元测试 | `pnpm --config.verifyDepsBeforeRun=false test` | 通过（17 files / 67 tests passed） |
| 前端生产构建 | `pnpm --config.verifyDepsBeforeRun=false build` | 通过（259 modules built） |
| Compose 配置校验 | `docker compose config --quiet` | 通过 |
| 真实 Chrome 三档 UI | 独立 PG + FastAPI 8001 + Vite 5175 + Chrome | 通过：`scrollHeight=clientHeight`、composer/发送/底部工具均在视口内、390 导航全部可访问、深色消息对比度 16.14:1 |
| 持久化选区刷新 | 无 `focusNodeId` 查询参数，存在 localStorage 选区后刷新 | 通过：镜头选区恢复、隐式上下文恢复；检查器不存在；主动点“检查器”后才出现；Agent 定位并关闭浮窗后仍保持关闭 |
| 真实 Chrome 业务闭环 | deterministic Tool runtime | 通过：当前镜头/分镜 `@`、跨画布节点与项目媒体、202 发送、审批→创建真实角色引用节点→自动定位、共享 Session、刷新恢复、拖动后立即切换保存 |
| 服务重启恢复 | 停止并重启 8001、5175、deterministic Agent worker | 通过：Session、完成 Run、Run 快照、Approved 审批、业务链接、4 个画布节点与当前 revision 均恢复 |

## 6. 未完成项与风险

1. **真实模型规划**：本轮 UI 与持久化门禁使用确定性测试 Runtime 验证受控 Tool/审批链路，未调用外部模型。真实 DeepSeek/OpenAI 规划仍需在 Provider 凭据、额度和输出稳定性复核后单独验收；不得将确定性 Runtime 结果表述为真实模型完成。
2. **旧截图不再作为证据**：上一版浅色候选截图已从最终交付包排除，最终证据为 `rework-*.png`，索引与指标见 `rework-browser-verification.json` 和 `restart-verification.json`。
3. **本批明确不做项（留待后续批次）**：Agent 触发图片/视频生成、模型自由切换、节点删除/清空画布/整图运行、多人协同与 CRDT。
4. **主库操作事故**：在“停止主库操作”指令到达前，曾对 `ai_shortdrama` 执行一次 `0035` upgrade，随后又执行一次到 `0034` 的 downgrade。该 downgrade 成功说明当时没有 1A blocker；指令到达后未再执行主库 upgrade/dowgrade/restore/drop。当前主库为 `20261201_0034`，负责人已只读核对确认。所有 1A 浏览器和服务重启证据均来自独立 `ai_shortdrama_canvas1a_verify`。
