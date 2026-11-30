# 第五阶段第六批：Prompt、审核与失效传播执行报告

## 1. 执行信息

- 日期：2026-11-30（Asia/Shanghai）
- 分支：`phase5/production-foundation`
- 本地 HEAD：`31ebeb3c3e574795961f1a7328e02a8348c6e5b0`
- Alembic head：`20261130_0016`
- 状态：实现、迁移、真实 PostgreSQL 测试、浏览器验收、资源关闭和总控独立复核全部通过
- 范围：PromptVersion、ReviewDecision、独立版本锁、ContinuityIssue、Artifact/Basis、两层以上 stale 传播
- 不在范围：Task Worker、Agent 生产 Tool、导出、真实生成、ComfyUI/GPU、FFmpeg、3D、计费

本批完整保留第二至第五批未提交修改；未 commit、push、创建 PR、合并 `main` 或进入第七批。

## 2. 数据模型与迁移

迁移：

- `backend/migrations/versions/20261130_0016_prompt_review_continuity_artifact.py`

新增 17 张表：

- Prompt：`prompts`、`prompt_versions`、`prompt_reference_slots`、`prompt_constraints`
- Review/Lock：`review_decisions`、`review_evidence_refs`、`production_version_locks`、`production_version_lock_events`
- Continuity：`continuity_issues`、`continuity_issue_evidence_refs`、`continuity_issue_events`
- Artifact：`production_artifacts`、`production_artifact_versions`、`artifact_inputs`、`artifact_media_refs`、`artifact_dependency_edges`、`artifact_stale_events`

同时为既有 `character_state_versions`、`character_outfit_versions` 增加非空 `basis_digest`，供统一审核与锁摘要契约使用；既有行以自身 `content_digest` 回填。

### 2.1 Prompt

- 稳定 Prompt 保存 project、purpose、target、current、revision、status。
- target 使用服务端白名单并校验同项目真实对象/版本。
- PromptVersion 保存 instruction、negative prompt、schema version、content/basis digest 和 created_by。
- reference slot、constraint 使用独立表；AssetVersion、Variant、State、Shot、StructuredScript、Media 等引用保存真实版本和摘要。
- Provider endpoint、模型、ComfyUI 节点和 GPU 参数不进入 PromptVersion。

### 2.2 ReviewDecision 与独立锁

- 创建审核时客户端不提交 digest；服务端从真实目标版本读取 content/basis digest。
- 后续审核以新行追加并用 `supersedes_review_id` 串联；只能 supersede 同目标、同版本。
- 已 supersede 的旧审核不能再创建锁。
- 采用独立锁表替代旧版本行内锁，原因和边界见 ADR-016。
- 数据库触发器校验锁绑定的审核为 APPROVED、目标版本和 content/basis digest 完全一致，并拒绝 supersede 审核、跨版本目标和伪造摘要。
- 同一目标版本只允许一个 ACTIVE 锁；释放写入追加式事件。
- 锁定后，StructuredScript、AssetVersion/Variant、CharacterState/Outfit、Scene/Shot/Storyboard、Prompt 和 Artifact 的 current 编辑/激活统一返回 `409 CONTENT_LOCKED`。

### 2.3 ContinuityIssue

- 问题绑定 Project，可关联 Episode、Scene、Shot、Asset 和真实业务版本。
- 证据使用独立引用表，数据库触发器验证 source 属于同项目且摘要匹配。
- 状态变化必须写入追加式 `continuity_issue_events`，保存 previous/new status、actor、note 和时间。
- RESOLVED/WAIVED 保存 resolution actor/note/time；重新打开时清理当前 resolution 展示字段，历史事件仍保留。

### 2.4 Artifact / Basis 与 stale

- Artifact stable 保存 current、revision、status 和 `currency_status`。
- ArtifactVersion 保存受控 payload、schema version、媒体引用、content/basis digest。
- `artifact_inputs` 记录可解释的冻结 Basis；`artifact_dependency_edges` 记录 ArtifactVersion 或真实业务版本上游。
- 依赖边禁止自环、跨项目和已知环；API 与数据库触发器双重拒绝环。
- 上游业务版本更新/激活或 ArtifactVersion 替换时，按稳定对象身份匹配历史依赖边并从当前下游递归传播。
- 实测传播深度为 1/2/3/4，覆盖四层 Artifact；传播只修改稳定 Artifact 的 currency，不改写版本。
- CURRENT 变为 STALE；STALE 幂等保持；BLOCKED/MISSING 不被降级，仍继续传递下游。
- 每次状态变化追加 `artifact_stale_events`；传播键使用 SHA-256，保证重复触发不重复追加。
- CURRENT 重算同时核对 Artifact inputs 与显式依赖边，只有依据完全恢复当前才可回 CURRENT。

### 2.5 数据库不可变与完整性

安装 UPDATE/DELETE 拒绝触发器的表：

- PromptVersion、reference slot、constraint
- ReviewDecision、review evidence
- Continuity evidence
- ArtifactVersion、inputs、media refs、dependency edge
- Continuity event、stale event、lock event

密码级负向测试已验证：

- PromptVersion 直接 UPDATE 被数据库拒绝。
- 伪造 content digest 的 VersionLock INSERT 被拒绝。
- 锁目标 ID 与真实版本父对象不一致的 INSERT 被拒绝。
- 上述规则不只依赖路由或 Application Use Case。

## 3. API

OpenAPI 从 185 paths / 290 operations 增至 207 paths / 318 operations。

新增项目作用域 API：

- Prompt 列表、创建、读取、版本历史、创建、激活。
- Review 列表、创建、读取、锁创建、有效锁列表、受控解锁。
- ContinuityIssue 列表、创建、读取、状态事件、状态变化。
- Artifact 列表、创建、读取、版本历史、创建、激活。
- Artifact Inputs、Media、Dependency Edge 和下游依赖读取。
- Stale 传播触发与受控 CURRENT 重算。

所有直接入口先校验项目未删除；跨项目引用、跨父版本、伪造字段和非法锁由服务端白名单、复合约束或数据库触发器拒绝。业务逻辑位于 Application Use Case，路由只负责事务边界和 DTO。

## 4. 前端

新增：

- 路由：`/projects/:projectId/production-review`
- 页面：`frontend/src/pages/ProductionReviewPage.vue`
- API/Types：`frontend/src/features/governance/`
- 高级导航子项：`制作审核`

真实工作台包含三组：

- Prompt 与审核：稳定 Prompt、版本历史、reference slots、constraints、审核历史、锁/解锁。
- 连续性问题：范围、证据、严重度、OPEN/ACKNOWLEDGED/RESOLVED/WAIVED、状态事件和解决备注。
- Artifact 与失效：Artifact、Version、Inputs、依赖边、STALE/CURRENT 展示、stale 触发和受控重算。

前端未展示 AI 生成、GPU/ComfyUI、任务进度或导出假入口。

## 5. 自动化测试

### 5.1 后端

- 从 `backend` 根目录执行全仓 `ruff check .`：通过。
- 从 `backend` 根目录执行全仓 `ruff format --check .`：`145 files already formatted`。
- 真实 PostgreSQL/Valkey 全量 pytest：`70 passed in 56.32s`。
- 测试库：`ai_shortdrama_batch6_test`。
- 模型凭据：清空，未调用真实模型。

专项覆盖：

- Prompt 引用真实 StructuredScriptVersion 摘要，constraints 和 slots 独立读取。
- 客户端提交伪造 digest 被 Pydantic 额外字段拒绝。
- 审核摘要与真实目标版本一致；supersede 后旧审核不能新建锁。
- 锁定后编辑返回 `CONTENT_LOCKED`；受控释放后可创建新版本。
- ContinuityIssue evidence、OPEN→RESOLVED 事件和 resolution actor 持久化。
- Artifact input、业务依赖、四层 Artifact 依赖、循环拒绝。
- 上游新版本触发 1/2/3/4 层传播；重复触发不改状态、不新增事件。
- 恢复旧依据后逐层受控重算回 CURRENT。
- 项目软删除后直接资源入口 404。
- 数据库不可变、伪造锁和跨版本锁负向测试。

### 5.2 前端

- lint：通过
- typecheck：通过
- Vitest：9 个文件、27 项测试通过
- production build：通过，169 modules

### 5.3 OpenAPI / Compose

- OpenAPI：207 paths / 318 operations。
- Compose：frontend/backend/postgres/redis healthy，agent-worker running。
- 重新构建 frontend 镜像；backend 强制重载当前源码后 OpenAPI 与页面路由可访问。

## 6. 迁移验证

- 独立库完成 `0015 -> 0016 -> 0015 -> 0016`。
- `alembic check`：`No new upgrade operations detected`。
- 开发库升级前备份：`.codex-local/phase5-batch6-dev-before-0016.dump`，6,247,857 bytes。
- 备份 SHA-256：`3B694C823501267C08CCB2D4035E1CC966BCBC98BC8B784B0614031133F922A3`。
- 备份恢复到独立回放库并只升级到 0016：
  - 既有 131 张表行数和 `to_jsonb - basis_digest` 摘要 mismatch：0
  - 新增表：17
  - 升级后总表：148
- 证据：`docs/verification/phase5-batch6/migration-data-invariance.json`。

## 7. 浏览器验收

真实 Chrome + 一次性 Playwright，使用当前源码、临时后端 `8001`、临时 Vite `5174` 和开发 PostgreSQL：

1. 创建临时项目、Episode、StructuredScript、Asset 和制作 Profile。
2. 在 UI 创建 Prompt、reference slot、两个 constraints，并激活 PromptVersion。
3. 在 UI 创建 APPROVED Review，服务端摘要与真实 PromptVersion 一致；创建锁。
4. 通过 API追加锁定后草稿，再在 UI 点击激活；验证真实 `409 CONTENT_LOCKED`。
5. UI 受控释放锁，创建 ContinuityIssue，推进 RESOLVED 并读取 OPEN→RESOLVED 事件。
6. UI 创建四个 Artifact 和 ArtifactVersion，创建业务上游边及三层 ArtifactVersion 边。
7. 创建 StructuredScriptVersion v2 current，验证四层 Artifact STALE；UI触发重复 stale 传播保持幂等。
8. 恢复旧 StructuredScriptVersion，并逐层在 UI受控重算，四个 Artifact 全部回 CURRENT。
9. 重新创建 Prompt APPROVED Review 和最终锁，保留锁定状态。
10. 刷新、临时后端停止/重启后重新读取锁、RESOLVED issue 和 CURRENT artifacts。
11. 临时项目通过业务 API 软删除。

结果：

- 15 张截图，覆盖 Prompt/Review、最终锁、Continuity、Artifact STALE、Artifact CURRENT；三档视口尺寸精确。
- SHA-256 全部唯一。
- 横向溢出、progressbar、page error、request failure、意外 console error均为 0。
- 唯一 HTTP/console 409 是刻意锁定编辑冲突，已单独记录为 expected failure。
- Chrome/Playwright、临时 Vite、临时后端全部关闭；`5174`、`8001` 无监听，Chrome/Chromium/Edge 进程数为 0。

截图 SHA-256：

| 产品/状态        | 视口     | SHA-256                                                            |
| ---------------- | -------- | ------------------------------------------------------------------ |
| Prompt/Review    | 1440x900 | `FE8A171937A5AC0D2046533FDDDB9D16BF68A6B0AF4A311AF5FE7457394A9402` |
| Prompt/Review    | 768x1024 | `185388D025EC017B06E9F19022812EE64B4752D2A7A32AC1A01C8645F8128762` |
| Prompt/Review    | 390x844  | `D09EB9C98104B62A2BD2CBDCF80886A9A9E36F35921B075FFE3FAA44FB32B2BE` |
| Prompt 最终锁    | 1440x900 | `C86CF48C5F785C03294DF32C1301F04C03F766DCF1E589D5013B4D29955C4E9A` |
| Prompt 最终锁    | 768x1024 | `12394F4E6C9E8CBD90803DEF4C7E18E2DA72C8FAFF4A096794FDAA948436F058` |
| Prompt 最终锁    | 390x844  | `560730E271D400FEC5B2B1C0BDBCDC69A3B0C68458B065CE84896FD03ADBEBA0` |
| Continuity       | 1440x900 | `E0A5277289F1F0076C33F2334150A4D00D463150CA9EC8E5ED78816CB77364BD` |
| Continuity       | 768x1024 | `0B68AEF63992695C2EE306713212DFFF9C59969AD300C2F8609DF16F9BC6CF19` |
| Continuity       | 390x844  | `EAA072F6B91D957D8B782661C91B415D5096B1BC05FE94F7F97F23174AF48FEB` |
| Artifact STALE   | 1440x900 | `1CB77052DE849EAB906DC08761592BBE781AB5585BB530FFCABFDA93F65D981B` |
| Artifact STALE   | 768x1024 | `2D838678A8600F97654A31F136E1DD3BEEBF50EC0FBEB22F967C837A6BBD2D36` |
| Artifact STALE   | 390x844  | `DFE1C1D07CB6163F69A68C2DBA294BEBD086A613A1AE4728BA3DE120E2B3E820` |
| Artifact CURRENT | 1440x900 | `EC3ED328266D7932940EF6C1589B4DD59AAD83CFF96AA4BF94890411E2DF4FA4` |
| Artifact CURRENT | 768x1024 | `4A46527BE9CE02F9D81DD49A2A2338F30BC87179A84FCC5343D1923574ADE662` |
| Artifact CURRENT | 390x844  | `BB15C385AD6046E54D64850E5D313E1B99E3FC6AC5D62A856B480850FDEF59A0` |

证据：

- `docs/verification/phase5-batch6/browser-verification.json`
- `docs/verification/phase5-batch6/test-results.json`
- `docs/verification/phase5-batch6/migration-data-invariance.json`
- `docs/verification/phase5-batch6/cleanup-evidence.json`
- `docs/verification/phase5-batch6/*.png`

## 8. 已知边界

- 当前无正式认证、RBAC 或 RLS；项目作用域仍为应用层校验加数据库复合约束。
- reference slots、inputs、evidence 和依赖关系在页面中使用结构化 JSON 编辑，服务端再校验并落独立表；尚未实现专用 picker/拖拽图。
- stale 传播目前由 current version 更新/激活和显式受控入口触发；后续 Worker/Agent 产生新版本时必须调用同一 Use Case。
- 未实现真实媒体生成、任务 Worker、Agent 生产 Tool、导出、ComfyUI/GPU、3D 或计费。

## 9. Git 状态与完成边界

- 保持 `phase5/production-foundation`，HEAD `31ebeb3`。
- 第二至第六批未提交修改完整保留。
- 未 commit。
- 未 push。
- 未创建 PR。
- 未合并 `main`。
- 未进入第七批。

## 10. 独立复核结论

- 独立后端全量 pytest：`70 passed in 138.37s`。
- 前端 lint、typecheck、9 文件 27 项测试和 169 modules build 均通过。
- 全仓 `ruff check .` 与 `ruff format --check .` 通过，145 个文件格式正确。
- 独立执行 `alembic check` 无待生成操作；`0016 -> downgrade 0015 -> upgrade 0016` 成功，最终 head `20261130_0016`。
- OpenAPI 重算为 207 paths / 318 operations。
- 15 张截图 SHA-256 与证据一致且全部唯一；已人工检查 Prompt/Review、Artifact STALE 桌面画面和 Artifact CURRENT 移动端画面。
- Compose 五服务健康；Chrome/Chromium/Edge 进程数 0，`5174`、`8001` 均无监听。

第六批状态更新为通过，自动进入第七批“Task Worker 与任务工作台”。继续不 commit、不 push、不创建 PR、不合并 `main`。
