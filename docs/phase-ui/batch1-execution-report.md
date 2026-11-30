# 交互改造第 1 批：创建入口与工作空间外壳执行报告

## 1. 报告状态

- 日期：2026-12-01（Asia/Shanghai）
- 分支：`phase-ui/creator-workspaces`
- 起始基线：`2f0f79dbb5ef167e85b3df4ad7043848cb52950d`
- 状态：总控阻断项已返工，迁移、自动化测试和真实 Compose 浏览器回归完成，等待总控复核
- Git：仅创建一个 Conventional Commit；不 push、不 PR、不 merge
- 范围：仅“创建入口与工作空间外壳”，未进入第 2 批

## 2. 完成结果

本批把首页从单一“新建项目”改为“开始创作”，让用户按当前拥有的材料选择起点，并同级展示四种作品类型。进入项目后，一级导航收敛为：

```text
[项目概览] [AI 导演] [标准制作台] [无限画布]
```

现有故事、剧本、分集、资产、分镜、生成、审核、任务、导出、AI 助手和画布页面全部保留。旧路由和深链没有删除；一级导航只调整入口分组、标签和面包屑。

项目概览新增“继续创作”入口，展示当前集、上次使用工作空间、真实待确认操作、失败任务和阻塞任务计数，并提供 AI 导演、标准制作台和无限画布入口。没有显示虚假完成度、随机进度或占位业务数据。

## 3. 创建入口

“开始创作”弹窗提供四个可执行起点：

| 起点                     | 创建后去向 |
| ------------------------ | ---------- |
| 我只有一句灵感           | AI 导演    |
| 我有剧本或小说           | 标准制作台 |
| 我有角色、场景或分镜素材 | 标准制作台 |
| 我想自己搭建             | 无限画布   |

“我有现成视频要重制”作为禁用边界保留，文案明确说明视频解析、转绘与重构尚未开放，不提供占位流程。

作品类型同级展示：

- AI 真人短剧
- 2D 动漫短剧
- 3D 动漫短剧
- 动态漫短剧

3D 动漫明确显示“结构可见，真实渲染未开放”。本批没有实现风格卡、参考图库、3D 渲染、认证、支付或真实媒体生成。

## 4. 工作空间与持久化

新增：

- `GET /api/v1/projects/{project_id}/workspace-state`
- `PATCH /api/v1/projects/{project_id}/workspace-state`

新增薄状态表 `project_workspace_states`，只保存：

- 当前工作空间模式
- 当前剧本 ID
- 当前分集 ID
- 当前资产 ID
- 当前分镜 ID
- 当前镜头 ID
- 当前画布 ID
- 用户引用和创建/更新时间

不复制 Project、Script、Asset、Storyboard、Shot、Workflow 正文。所有当前对象引用使用同组织/同项目复合外键；应用层再次校验业务链，跨项目或当前剧本/分集/分镜不一致返回 `409`。

概览路由只展示上次工作空间，不覆盖“最后使用的创作工作空间”。进入 AI 导演、标准制作台或无限画布时保存对应模式；刷新后可恢复当前分集、剧本和最后工作空间。

### 4.1 总控返工修复

- 选择分集时原子提交该集真实 `script_id` 与 `current_episode_id`，同时清空旧分镜和镜头。
- 选择剧本时，若当前集属于另一剧本，则在同一 PATCH 中清空当前集、分镜和镜头，不在 UI 制造非法组合。
- `WorkspaceLanding` 显示真实保存错误；失败时选择保持旧值，不再出现“位置已保存”。
- 服务端在分镜和镜头同时存在时，要求镜头通过分镜当前版本的 Panel 链路被引用。
- 首次状态写入改为 PostgreSQL 原子 upsert，再锁定唯一状态行，消除并发首次 PATCH 的唯一键竞态。

## 5. 导航与项目上下文

- 全局主按钮由“新建”改为“开始创作”。
- 业务顶栏移除“本地服务”开发入口；`/status` 仍只能通过直接开发 URL 访问。
- 资产、任务、审核和诊断不再与创作方式同级。
- 工作流用户文案统一为“无限画布”，底层 Workflow API 与数据模型保持不变。
- `ProjectContextRail` 只突出项目名、作品类型、状态、当前工作空间、当前阶段和当前分集。
- 角色/场景/道具数量、任务检查和诊断入口收进“更多项目信息”。
- AI 导演和无限画布模式使用更窄的 196px 项目上下文栏。
- 960px 以下隐藏项目上下文栏，保留主内容。

## 6. 数据库与迁移

迁移：`20261201_0029_project_workspace_state.py`

- 新增 `project_workspace_states`。
- `workspace_mode` 只允许 `OVERVIEW / AI_DIRECTOR / STANDARD_WORKBENCH / CANVAS`。
- `(organization_id, project_id, user_ref)` 唯一。
- 所有当前业务对象使用同组织/同项目复合外键。
- 为 `workflows` 增加 `(organization_id, project_id, id)` 唯一约束，供当前画布复合外键引用。
- 迁移已在开发库升级至 `20261201_0029 (head)`。
- 测试库完成 `0029 -> 0028 -> 0029` 和 `alembic check`。

## 7. API 与错误边界

`GET` 在没有用户状态时返回默认 `STANDARD_WORKBENCH`，不强制插入空记录。

`PATCH`：

- 读取项目并要求真实项目访问权限。
- 修改状态要求 `EDITOR` 或更高项目角色。
- 任一业务对象不属于当前组织/项目时拒绝为 `409 WORKSPACE_REFERENCE_SCOPE_CONFLICT`。
- 当前剧本与当前分集不一致、当前分镜/镜头与当前集不一致时返回 `409 WORKSPACE_CONTEXT_CONFLICT`。
- 当前分镜与镜头同时存在时，镜头必须通过分镜当前版本的 Panel 链路引用，仅有同集关系不足。
- 首次写入使用 PostgreSQL 原子 upsert，再锁定唯一状态行；并发首次 PATCH 返回正常结果，不触发唯一键 500。
- 验证在 `no_autoflush` 中完成，避免数据库先于业务错误边界触发 500。

OpenAPI 实测为 264 paths / 384 operations，新增 workspace-state 路径 1 个。

## 8. 修改文件

### 后端新增

- `backend/app/application/project_workspaces.py`
- `backend/app/infrastructure/workspace_models.py`
- `backend/migrations/versions/20261201_0029_project_workspace_state.py`
- `backend/tests/test_project_workspace_integration.py`

### 后端修改

- `backend/app/api/v1/routes/projects.py`
- `backend/app/infrastructure/database_models.py`
- `backend/app/schemas/studio.py`

### 前端新增

- `frontend/src/features/studio/components/WorkspaceLanding.vue`
- `frontend/src/features/studio/projectWorkspace.ts`
- `frontend/src/features/studio/projectWorkspace.test.ts`
- `frontend/src/pages/DirectorWorkspacePage.vue`
- `frontend/src/pages/StandardWorkbenchPage.vue`
- `frontend/src/stores/projectWorkspace.ts`

### 前端修改

- `frontend/src/App.vue`
- `frontend/src/features/studio/api.ts`
- `frontend/src/features/agent/format.ts`
- `frontend/src/features/agent/format.test.ts`
- `frontend/src/features/exports/types.ts`
- `frontend/src/features/media-generation/types.ts`
- `frontend/src/features/tasks/types.ts`
- `frontend/src/features/studio/components/ProjectContextRail.vue`
- `frontend/src/features/studio/types.ts`
- `frontend/src/navigation/productNavigation.ts`
- `frontend/src/navigation/projectNavigation.ts`
- `frontend/src/navigation/projectNavigation.test.ts`
- `frontend/src/pages/ProjectDetailPage.vue`
- `frontend/src/pages/ProjectsPage.vue`
- `frontend/src/pages/AgentPage.vue`
- `frontend/src/pages/HomePage.vue`
- `frontend/src/pages/MediaGenerationPage.vue`
- `frontend/src/pages/ProductionReviewPage.vue`
- `frontend/src/pages/ProductionTasksPage.vue`
- `frontend/src/pages/StructuredScriptPage.vue`
- `frontend/src/pages/WorkflowEditorPage.vue`
- `frontend/src/pages/WorkflowsPage.vue`
- `frontend/src/router/index.ts`
- `frontend/src/styles/base.css`

### 文档与证据

- `docs/phase-ui/batch1-execution-report.md`
- `docs/verification/phase-ui/batch1/`
- `docs/开发决策记录.md`
- `docs/数据库设计.md`
- `docs/API接口规范.md`
- `docs/开发进度.md`
- `docs/工作日志.md`
- `docs/design-system/04-工作台布局.md`
- `README.md`

## 9. 自动化与运行验证

### 后端

```powershell
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
```

结果：

- Ruff/format 通过。
- 真实 PostgreSQL/Valkey 全量返工后 `113 passed in 262.15s`。
- 新增集成测试覆盖默认状态、工作区模式、当前剧本/分集/资产/画布持久化、跨项目拒绝和重新打开应用后的恢复。
- 新增负向测试覆盖：同集镜头未挂接当前分镜、分集切换残留旧分镜、并发首次 PATCH。

### 前端

```powershell
pnpm lint
pnpm typecheck
pnpm test
pnpm build
```

结果：

- ESLint 与 Prettier 通过。
- `vue-tsc --noEmit` 通过。
- Vitest `10` 个测试文件、`32` 项测试通过。
- Vite 生产构建成功，198 个模块完成转换。

### Compose

- backend 与 frontend 镜像真实重建成功。
- frontend、backend、postgres、redis、agent-worker、production-worker 六服务全部 healthy。
- `/api/v1/health/ready` 与 `/api/docs` 均 HTTP 200。
- 容器内 Alembic 为 `20261201_0029 (head)`，`alembic check` 无新操作。

## 10. 真实浏览器验收

使用真实 Chrome 访问 Compose `http://127.0.0.1:8080`，结果 `ok=true`，`consoleErrors=[]`，`pageErrors=[]`。

实际完成：

1. 首页显示“开始创作”，业务顶栏不显示“本地服务”；`/status` 直接 URL 可访问。
2. 弹窗显示 4 个可执行起点、1 个视频重制禁用边界和 4 个同级作品类型。
3. 从“我有剧本或小说”创建真实 2D 动漫项目并进入标准制作台。
4. 项目一级导航严格为 `项目概览 / AI 导演 / 标准制作台 / 无限画布`。
5. 创建 2 个剧本和 4 个分集，覆盖 A1、A2、B1、B2 两个剧本各两个分集。
6. 选择 A1 后当前剧本原子同步为 A；改选剧本 B 时不兼容的当前集、分镜和镜头被明确清空。
7. 选择 B1 后刷新仍保持剧本 B / 分集 B1；选择 A2 后剧本原子切回 A，刷新仍保持 A2。
8. 受控注入一次服务端保存失败：页面显示“创作位置未保存”，保留 A2 旧选择，且不显示已保存；解除失败后重试 B2 成功。
9. 切换标准制作台和无限画布，状态分别持久化为 `STANDARD_WORKBENCH / CANVAS`。
10. 返回项目概览后仍显示“上次使用 无限画布”，没有把概览覆盖成上次工作空间。
11. 在 AI 导演页面未发现 `Session / Run / Tool / Prompt / Artifact / Stale` 技术词。
12. 临时项目验收后通过真实删除 API 删除。

三档尺寸均为 `innerWidth === clientWidth === scrollWidth`，无横向溢出。

| 状态     | 1440×900 | 768×1024 | 390×844 |
| -------- | -------- | -------- | ------- |
| 开始创作 | 通过     | 通过     | 通过    |
| AI 导演  | 通过     | 通过     | 通过    |
| 保存失败 | 通过     | 不适用   | 不适用  |
| 项目概览 | 通过     | 通过     | 通过    |

证据：

- `docs/verification/phase-ui/batch1/start-entry-1440x900.png`
- `docs/verification/phase-ui/batch1/start-entry-768x1024.png`
- `docs/verification/phase-ui/batch1/start-entry-390x844.png`
- `docs/verification/phase-ui/batch1/director-workspace-1440x900.png`
- `docs/verification/phase-ui/batch1/director-workspace-768x1024.png`
- `docs/verification/phase-ui/batch1/director-workspace-390x844.png`
- `docs/verification/phase-ui/batch1/workspace-save-error-1440x900.png`
- `docs/verification/phase-ui/batch1/overview-continue-1440x900.png`
- `docs/verification/phase-ui/batch1/overview-continue-768x1024.png`
- `docs/verification/phase-ui/batch1/overview-continue-390x844.png`
- `docs/verification/phase-ui/batch1/browser-verification.json`

共 10 张截图，哈希全部唯一。受控失败测试中的单个预期 409 console 记录单独写入 `expectedControlledErrors`，未混入意外 `consoleErrors`。测试浏览器已关闭；`5174 / 8001 / 9222` 无监听。

## 11. 开源组件与许可证

本批没有新增运行时第三方依赖。继续使用已有：

- Vue 3.5.46 / MIT
- Vue Router 5.5.3 / MIT
- Pinia 4.1.0 / MIT
- TypeScript 6.0.3 / Apache-2.0
- Vite 8.4.0 / MIT

浏览器验收使用工作区外已有的 `playwright-core`，未加入项目依赖。

## 12. 已知问题与边界

1. AI 导演当前是可恢复的工作空间外壳，不包含真实步骤状态机和自动带路；这是本批明确边界。
2. 标准制作台当前提供连续入口和真实下一动作，但完整阶段导航重构属于第 3 批。
3. 无限画布当前进入现有 Workflow 列表与编辑器，未实现模板、单节点运行或未在工作流内重做功能。
4. 当前用户状态以 development/test actor 为作用域；正式认证、RBAC、RLS 和跨设备账户切换仍未实现。
5. 当前状态表只引用业务对象 ID，不保存正文；如果对象被软删除，界面仍应以现有业务 API 的真实可见性为准。
6. 3D 动漫仅作为同级作品类型入口可见，真实 3D 渲染保持未开放。
7. 本批未实现风格卡、参考图库、成本确认、真实媒体生成或审片台。

## 13. 下一批建议

1. 按总控顺序进入第 2 批“视觉风格库与题材选择”，建立风格 Token、参考素材来源/授权、作品类型与题材选择交互。
2. 第 3 批再进入“标准制作台阶段式工作台”，映射故事、资产、剧本、分集、分镜、生成、审核和交付页面。
3. 标准制作台阶段化时持续显示当前集、阶段、下一动作、失败、待确认和阻塞。
4. 将 AI 助手上下文绑定到当前集、剧本、分镜或资产，并继续使用服务端 Scope，不接受模型伪造业务 ID。
5. 在对应批次完成前不新增另一套并列功能页，不进入 AI 导演真实状态机或无限画布重做。
