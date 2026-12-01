# 交互改造第 3 批：标准制作台阶段式工作台执行报告

## 1. 报告状态

- 日期：2026-12-01（Asia/Shanghai）
- 分支：`phase-ui/creator-workspaces`
- 起始基线：`84f9ef2b20b37b6647c3065dfc2a978bc0326bd0`
- 范围：仅完成第 3 批“标准制作台阶段式工作台”
- Git：总控返工后 amend 当前提交，保持本批唯一 Conventional Commit；不 push、不建 PR、不合并
- 状态：总控两项阻断已返工；前后端门禁、真实 Compose、真实 Chrome 三档验收和临时项目清理完成，等待再次复核

## 2. 完成结果

标准制作台已从入口外壳升级为可连续制作的工作台：

```text
顶部：项目 / 当前集 / 当前阶段 / 下一安全动作
左侧：八阶段导航 + 当前项目真实分集
中央：当前阶段资料摘要、缺失项和安全继续入口
右侧：对象检查器 + 服务端 Scope AI 助手上下文
底部：真实 Task / Approval 状态与费用边界
```

八阶段固定为：

1. 故事与源文
2. 人物 / 场景 / 道具
3. 剧本
4. 分集
5. 分镜
6. 镜头生成
7. 审片
8. 合成与交付

所有阶段都可以直接进入；缺失资料只显示确定性的缺失项，不阻止用户查看。阶段和当前集通过 URL query 深链保存，刷新后可恢复。旧故事、资产、剧本、分集、分镜、镜头生成、审核和导出页面继续使用原路由。

## 3. 真实数据来源

工作台没有建立第二套业务事实源，也没有新增后端聚合 API。页面从现有 API 读取：

| 区域 | 真实来源 |
| --- | --- |
| 项目与当前对象 | `GET /projects/{project_id}`、`GET /projects/{project_id}/workspace-state` |
| 剧本与分集 | Scripts、Episodes 现有 API |
| 资产 | Character / Scene / Prop 现有 Assets API |
| 故事与源文 | SourceDocument、StoryBibleVersion API |
| 分集剧本 | EpisodeOutlineVersion、StructuredScriptVersion 与 StructuredScript 页面现有 API |
| 分镜 | Scene、Shot、Storyboard 与当前版本 API |
| 生成 | Image / Video Job 现有 API |
| 审核 | Prompt、ReviewDecision、ContinuityIssue、Artifact 现有 API |
| 交付 | ExportSource、ProductionExport 现有 API |
| 任务 | PostgreSQL `production_tasks` 的现有 API |
| 审批 | PostgreSQL `agent_approvals` 的现有 API |
| AI 上下文 | Agent Profile / Session API；创建 Session 时由服务端重新解析 Scope |

当前阶段的状态由 `frontend/src/features/workbench/model.ts` 集中派生。页面没有随机进度、假百分比、Mock 任务、占位成功结果或估算费用。

## 4. 阶段状态与下一动作规则

阶段状态只使用：

- `已有资料`
- `进行中`
- `缺失项`
- `有失败`
- `待处理`
- `待审批`

规则要点：

- 故事：有源文或剧本即可进入；缺故事圣经或剧本时显示进行中并列出缺失项。
- 资产：角色、场景、道具均有时为已有资料；部分存在时为进行中；全部缺失时为缺失项。道具缺失明确为按内容可选。
- 剧本：有剧本/分集/正文或结构化版本时可用；审核未通过或开放连续性问题时标为待处理。
- 分集：无分集为缺失；有正文缺失的分集时为进行中。
- 分镜：有故事板、当前版本、场景和镜头时已有资料；部分资料为进行中。
- 镜头生成：只由 Image/Video Job 与 `MEDIA_IMAGE_GENERATE / MEDIA_VIDEO_GENERATE` Task 驱动。媒体 Job/Task 失败显示失败，活动 Job/RUNNING 媒体 Task 显示进行中，媒体 Task 待审批显示待审批；没有媒体证据时为缺失项。
- 非媒体 Task（`PROMPT_VALIDATE / GOVERNANCE_VALIDATE / ARTIFACT_RECURRENCY_CHECK / STALE_PROPAGATE / GENERIC / 未知类型`）只进入全局底部信号，不污染任何具体阶段。
- 审片：只由正式 ReviewDecision、ContinuityIssue、Artifact currency 等审片证据驱动；ProductionTask/AgentApproval 待审批不改变审片阶段状态。
- 交付：当前 Export Version 为已有资料；只有可导出版本时为进行中；结果失效为待处理。

顶部“下一安全动作”优先级为真实失败任务、阻塞任务、ProductionTask `WAITING_APPROVAL`、pending AgentApproval、连续性问题、未通过审核，然后按故事、资产、分集、正文、分镜、镜头生成、审片、交付顺序计算安全继续入口。仅失败/阻塞/待审批这种跨阶段动作没有绑定具体制作阶段，避免默认落入“镜头生成”。

## 5. 当前集与持久化

左侧列出当前项目真实分集。切换分集时调用既有 `PATCH /projects/{project_id}/workspace-state`：

```json
{
  "current_script_id": "<episode.script_id>",
  "current_episode_id": "<episode.id>",
  "current_storyboard_id": null,
  "current_shot_id": null
}
```

保存成功后重新读取该集的 Outline、Structured Script、Scene、Shot、Storyboard。保存失败时：

- 页面显示“创作位置未保存”；
- 列表继续显示服务端上次接受的分集/剧本；
- 提供“重试保存当前选择”；
- 重试成功后原子进入目标剧本与分集，并清空不兼容分镜/镜头。

右侧当前分镜、镜头、资产选择同样通过 workspace-state API 保存。镜头只会列出当前故事板当前版本 Panel 链路中真实存在的镜头。

## 6. 对象检查器与 AI 助手

右侧检查器显示：

- 项目、剧本、分集、分镜、镜头、资产的真实名称、状态和版本；
- 上游依据：项目制作类型/风格、剧本修订、分集正文、故事板版本、镜头版本、资产版本；
- 下游影响：分集数量、故事板/镜头数量、分格数量、媒体任务与制作任务数量、资产关联分集。

AI 助手显示服务端解析前的真实对象标签，并在创建会话时提交以下允许的 Scope：

- `SCRIPT`
- `EPISODE`
- `STORYBOARD`
- `SHOT`
- `ASSET`

业务 ID 只来自当前页面 API 结果与 workspace-state 响应。服务端 `resolve_context_selection` 再次校验组织、项目和版本链，前端不能伪造任意业务 ID。创建会话后进入现有 Agent 工作区，并支持 `?sessionId=` 恢复同一会话。没有新增全站悬浮聊天球。

## 7. 底部任务、审批与费用

底部持续显示项目真实 Task/Approval 信号，并拆开两类审批：

- 失败任务数；
- 阻塞任务数；
- 制作待审批：来自 ProductionTask `WAITING_APPROVAL`，链接到任务页并带首个真实 `taskId`；
- AI 待审批：来自 pending AgentApproval，链接到 Agent 工作区并带真实 `runId`；
- 运行中任务数；
- 读取时间与刷新入口。

失败/阻塞/运行中进入现有制作任务页；制作待审批进入任务详情，AI 待审批进入当前 Agent Run。二者不得合并计数，也不得混用入口。没有成本账本数据时显示“尚未产生生成费用”；已有媒体 Job 但无账本时显示“不显示估算金额”，不伪造币种或金额。

## 7.1 总控返工修复

### 阻断一：阶段证据隔离

- `PRODUCTION_TASK_STAGE_MAP` 集中定义 Task 类型到阶段的映射。
- 只有 `MEDIA_IMAGE_GENERATE / MEDIA_VIDEO_GENERATE` 映射到 `generation`。
- 其余已注册 Task 与未知 Task 均返回 `null`，只在底部全局任务条展示。
- 镜头生成状态同时检查媒体 Job、失败媒体 Task、运行媒体 Task和待审批媒体 Task。
- 审片状态不再读取任何 ProductionTask/AgentApproval 待审批计数。

### 阻断二：审批计数与入口

- `buildWorkbenchTaskSignals` 分开返回 `productionApprovalCount / agentApprovalCount`，并保留首个真实 Task/ Run ID。
- 底部显示“制作待审批”与“AI 待审批”两个独立信号。
- ProductionTask 等待审批进入 `project-production-tasks?taskId=`。
- AgentApproval 等待审批进入 `project-agent?runId=`。
- Agent 工作区支持通过现有 `runId` 查询恢复其真实 Session 和 Run，不需要模型重新解析。

## 8. 深链与旧页面兼容

- 当前阶段：`/projects/{project_id}/workbench?stage={stage}&episodeId={episode_id}`。
- `stage` 支持 `story / assets / script / episodes / storyboard / generation / review / delivery`。
- 刷新后从 URL 恢复阶段；当前对象从 workspace-state 和同项目真实 API 恢复。
- 标准制作台完整编辑入口继续指向：
  - `/story`
  - `/characters`、`/scenes`、`/props`
  - `/scripts`
  - `/episodes`
  - `/storyboard`
  - `/media-generation`
  - `/production-review`
  - `/exports`
  - `/professional-assets`

真实 Chrome 已验证上述旧路由返回 200 且标题正确。

## 9. 小屏与深色视觉

- 1240px 以下右侧检查器变为抽屉。
- 880px 以下左侧阶段栏变为抽屉。
- 390px 下两个面板都可按需打开，默认保持折叠，正文单列堆叠。
- 阶段导航、当前集、下一动作、底部状态条在小屏均可读。
- 三档覆盖 `innerWidth = clientWidth = scrollWidth`，横向溢出 0。
- 继续使用第 1/2 批深色创作软件 Token、琥珀主操作与状态语义。

## 10. 新增/修改文件

前端新增：

- `frontend/src/features/workbench/model.ts`
- `frontend/src/features/workbench/model.test.ts`
- `frontend/src/features/workbench/components/WorkbenchStagePanel.vue`
- `frontend/src/features/workbench/components/WorkbenchInspector.vue`
- `frontend/src/features/workbench/components/WorkbenchStatusBar.vue`

前端修改：

- `frontend/src/pages/StandardWorkbenchPage.vue`
- `frontend/src/pages/AgentPage.vue`
- `frontend/src/App.vue`

文档与证据新增/更新：

- `docs/phase-ui/batch3-execution-report.md`
- `docs/verification/phase-ui/batch3/`
- `docs/开发决策记录.md`
- `docs/开发进度.md`
- `docs/工作日志.md`
- `docs/design-system/04-工作台布局.md`
- `docs/API接口规范.md`
- `docs/数据库设计.md`
- `README.md`

## 11. 数据库与 API

- 本批没有数据库迁移。
- `20261201_0030` 继续为 head。
- `alembic check` 无新升级操作。
- 没有新增 API、移除 API 或修改状态机。
- OpenAPI 继续为 267 paths / 388 operations。
- 阶段和状态规则是前端派生且集中单测，不构成业务事实源。
- workspace-state 继续只保存引用，不复制剧本、分镜、镜头正文。

## 12. 自动化验证

后端：

```text
uv run ruff check .                 All checks passed
uv run ruff format --check .        206 files already formatted
uv run pytest -q                    117 passed in 139.07s
uv run alembic check                No new upgrade operations detected
uv run alembic current               20261201_0030 (head)
```

前端：

```text
pnpm lint                           通过
pnpm typecheck                      通过
pnpm test                           12 files / 45 tests passed
pnpm build                          214 modules，生产构建成功
```

运行：

- frontend / backend / postgres / redis / agent-worker / production-worker 六服务 healthy。
- `/api/v1/health/ready` HTTP 200，Database/Cache 均 up。
- `/api/openapi.json` HTTP 200。

## 13. 真实 Chrome 验收

浏览器：真实 Chrome `C:\Program Files\Google\Chrome\Application\chrome.exe`。

验证项目为临时项目 `Batch3 标准制作台验收 20261201`，包含：

- 2 个剧本；
- 4 个分集，覆盖 A1/A2/B1/B2；
- 角色、场景、道具各 1；
- SourceDocument、StoryBible；
- EpisodeOutline、StructuredScript；
- Scene、Shot、Storyboard；
- 2 个真实 `PROMPT_VALIDATE` ProductionTask，分别处于 `FAILED` 和 `WAITING_APPROVAL`；
- 1 个服务端 Scope Agent Session；
- 1 个独立 AI-only 临时项目、真实 waiting_approval AgentRun 和 pending AgentApproval。

真实完成：

1. 八阶段逐一打开，中央标题与 URL `stage` 一致。
2. 左侧真实显示 4 个分集。
3. A1 切换 B1 时通过受控 503 验证保存失败；UI 与服务端均保留 A1/A 旧选择。
4. 点击重试后成功保存 B1/B，并清空旧分镜/镜头。
5. 切回 A1 后刷新 `?stage=script&episodeId=`，阶段和当前集恢复。
6. 分镜、镜头、资产选择写回服务端并刷新恢复。
7. 镜头列表只出现当前故事板当前版本 Panel 链路中的镜头。
8. 检查器显示上游依据和下游影响；真实显示 1 个分格、0 个媒体 Job、0 个关联任务。
9. 创建 Agent Session 后，服务端返回 `SCRIPT / EPISODE / STORYBOARD / SHOT / ASSET` 五类上下文及真实版本。
10. 阶段缺失提示显示“当前项目尚未建立镜头生成任务”。
11. 非媒体 `PROMPT_VALIDATE` 失败 Task 存在时，镜头生成保持“缺失项”，底部失败显示 1。
12. ProductionTask 待审批只进入任务页并带 `taskId`；AI-only 项目只显示 AI 待审批并进入 Agent 工作区真实 `runId`。
13. 任务条与 `production_tasks`、`agent_approvals` API 计数一致；失败链接进入现有任务页。
14. 旧故事、专业资产、剧本、分集、分镜、生成、审核和导出路由全部 200。

浏览器结果：

- 29 项检查通过；
- 17 张截图 SHA-256 全部唯一；
- 意外 console error 0；
- page error 0；
- 意外 request failure 0；3 个由页面切换主动中止的 SSE/workspace PATCH 记入 `expectedNavigationAborts`；
- 受控 503 和对应 3 条预期浏览器资源错误单独记录。

三档视口：

| 视口 | `innerWidth` | `clientWidth` | `scrollWidth` | 截图实际宽×高 |
| --- | --- | --- | --- | --- |
| 1440×900 | 1440 | 1440 | 1440 | 1440×900 |
| 768×1024 | 768 | 768 | 768 | 768×1024 |
| 390×844 | 390 | 390 | 390 | 390×844 |

证据：

- `docs/verification/phase-ui/batch3/browser-verification.json`
- `docs/verification/phase-ui/batch3/screenshot-pixel-verification.json`
- `docs/verification/phase-ui/batch3/api-data-evidence.json`
- `docs/verification/phase-ui/batch3/test-results.json`
- `docs/verification/phase-ui/batch3/openapi-summary.json`
- `docs/verification/phase-ui/batch3/cleanup-verification.json`
- 制作台全景：[1440×900](../verification/phase-ui/batch3/workbench-overview-1440x900.png)、[768×1024](../verification/phase-ui/batch3/workbench-overview-768x1024.png)、[390×844](../verification/phase-ui/batch3/workbench-overview-390x844.png)
- 阶段与当前集：[1440×900](../verification/phase-ui/batch3/stage-current-episode-1440x900.png)、[768×1024](../verification/phase-ui/batch3/stage-current-episode-768x1024.png)、[390×844](../verification/phase-ui/batch3/stage-current-episode-390x844.png)
- 分集保存失败：[1440×900](../verification/phase-ui/batch3/episode-save-error-1440x900.png)、[768×1024](../verification/phase-ui/batch3/episode-save-error-768x1024.png)、[390×844](../verification/phase-ui/batch3/episode-save-error-390x844.png)
- 阶段 Task 隔离：[1440×900](../verification/phase-ui/batch3/generation-task-isolation-1440x900.png)、[768×1024](../verification/phase-ui/batch3/generation-task-isolation-768x1024.png)、[390×844](../verification/phase-ui/batch3/generation-task-isolation-390x844.png)
- 移动端折叠：[768×1024](../verification/phase-ui/batch3/mobile-collapsed-768x1024.png)、[390×844](../verification/phase-ui/batch3/mobile-collapsed-390x844.png)
- 制作待审批入口：[1440×900](../verification/phase-ui/batch3/production-approval-link-1440x900.png)
- AI 待审批入口：[制作台](../verification/phase-ui/batch3/agent-approval-only-1440x900.png)、[Agent 工作区](../verification/phase-ui/batch3/agent-approval-workspace-1440x900.png)

## 14. 清理与安全

- 临时项目已通过真实 DELETE API 删除，单资源读取返回 404。
- Playwright 与验收用真实 Chrome 已关闭；Chrome/Chromium/Edge 进程为 0。
- 自动化标签页已关闭。
- `5174 / 8001 / 9222` 无测试监听。
- 本批没有调用图片、视频或 3D 模型，真实生成费用 0。
- 没有写入任何 Provider Key、Token、真实 `.env` 或用户个人数据。
- 敏感信息扫描、`git diff --check` 和最终工作区核查在提交前执行。

## 15. 已知问题与边界

1. 阶段状态当前由前端基于真实 API 确定性派生，尚无服务端统一 Stage Contract；后续 AI 导演状态机需要另行建立服务端状态和允许动作。
2. 中央阶段是真实摘要与完整编辑入口，不把现有复杂编辑器嵌入同一页面，避免在页面内复制第二套业务状态。
3. 当前分集切换后按规定清空当前分镜/镜头；用户需要重新选择具体故事板版本链路中的镜头。
4. 旧分镜工作台仍自行选择第一集，尚未统一消费 workspace-state 当前集；本批没有改写其业务编辑器。
5. 交付阶段只显示可导出版本和已有交付包，不实现时间线、正式合成、字幕或音频生产。
6. 制作待审批与 AI 待审批都可以为 0；条带按真实 PostgreSQL/API 结果渲染，没有注入假审批。
7. AI 助手创建会话只做服务端上下文装配，不自动运行模型，也不产生审批或业务写入。
8. 成本账本仍未接入；工作台不显示金额。

## 16. 下一批建议

1. 等待总控独立复核第 3 批并确认阶段映射和检查器信息密度。
2. 后续可把阶段规则抽成服务端只读 Stage Contract，统一 AI 导演、制作台和画布的允许动作。
3. 统一旧分镜/生成页面消费 workspace-state 的当前集、分镜和镜头。
4. 在引入成本账本后再显示真实费用，不在前端估算。
5. 第 4A/4B/4C 和 AI 导演批次必须另行下发，不在本批启动。
