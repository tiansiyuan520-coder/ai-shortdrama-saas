# 交互改造第 4A 批：任务型文本生成执行报告

## 1. 报告状态

- 日期：2026-12-01（Asia/Shanghai）
- 分支：`phase-ui/creator-workspaces`
- 起始基线：`bb753633e85c4ee8ce538fc3c0a6edffd7efd5ca`（第 3 批复核通过）
- 范围：仅完成第 4A 批“文本生成”；未进入第 4B/4C、AI 导演和画布批次
- Git：验证完成后只创建一个 Conventional Commit；不 push、不建 PR、不 merge
- 状态：前后端门禁、真实 PostgreSQL/Valkey、迁移回放、Compose 六服务、真实 Chrome 三档和真实 DeepSeek 闭环已完成

## 2. 完成结果

“文本生成”以任务型结构化草稿出现在标准制作台，而不是开放式聊天：

```text
当前阶段（故事 / 资产 / 剧本 / 分集 / 分镜）
  └─ 大输入区“这次希望达成什么”
     └─ 折叠参数摘要（任务类型 / FAST·DEEP / 服务端自动模型 / 目标对象）
        └─ 生成候选草稿（服务端模型调用，返回结构化 payload）
           └─ 候选预览 + 与上一真实版本的 diff + 下游影响 + 真实 Token/耗时
              └─ 局部修改 / 重新生成 / 接受为新业务版本 / 放弃候选
```

没有全站悬浮聊天球；没有 Mock 或固定文案冒充生成结果；模型名、Provider、Base URL 和密钥只由服务端解析。

## 3. 现有能力复用

审计结论：本批没有另造第二套模型调用体系，而是复用既有链路。

| 能力                        | 复用方式                                                                                                                              |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| PydanticAI Runtime          | 继续使用 `PydanticAIRuntimeAdapter` / `StructuredExtractionAdapter`；文本生成只调用 `structured_extraction.run(...)` 并做输出模型校验 |
| DeepSeek Provider           | 沿用服务端 `AGENT_PROVIDER / AGENT_MODEL / AGENT_BASE_URL / AGENT_API_KEY`，客户端不接触任何凭据                                      |
| Completeness 局部重写       | 复用“模型只生成 Draft、用户确认后经 Use Case 写不可变版本、锁定/幂等/Scope 拒绝”的模式                                                |
| StoryBible 版本             | 接受故事方向卡时调用既有 `create_story_version(...)`                                                                                  |
| CharacterBible 版本         | 接受角色卡时调用既有 `create_character_bible(...)` + `create_character_bible_version(...)`                                            |
| EpisodeOutline 版本         | 接受分集大纲时调用既有 `create_outline_version(...)`                                                                                  |
| Script 版本                 | 接受剧本草稿时调用既有 `save_script_content(...)`，产生新的 `ScriptRevision`                                                          |
| 下游影响                    | 复用结构化剧本影响查询、媒体 Job/Task、Prompt/Artifact 的真实关系，不在前端伪造传播                                                   |
| Start Session / Agent Scope | 第 3 批的服务器 Scope AI 助手保持不变                                                                                                 |

没有新增与 Agent 冲突的模型调用栈；`app.codex-local` 之外的改动全部位于既有边界。

## 4. 数据模型与迁移

迁移：`20261201_0031_text_generation.py`（Revises `20261201_0030`）

| 表                                | 关键字段                                                                                                                                                                                                                                                  | 约束                                                                                                     |
| --------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
| `text_generation_drafts`          | task_type、target_type、target_id、status、current_revision_no、accept_mode、accepted_version_id/type、idempotency_key、request_digest、created_by                                                                                                        | 项目 Scope 复合外键；`(project_id, idempotency_key)` 唯一；status ∈ DRAFT/ACCEPTED/REJECTED              |
| `text_generation_draft_revisions` | revision_no、origin(MODEL/USER_EDIT)、task_profile(FAST/DEEP)、input_summary、context_refs、source_version_id、structured_payload、diff_vs_previous、model_name、provider、input/output_tokens、duration_ms、request_id、status、error_code/error_summary | 草稿 Scope 复合外键；`(draft_id, revision_no)` 唯一；**PostgreSQL 触发器阻止 UPDATE/DELETE**，修订不可变 |

候选正文独立可查询，不塞进单个项目 JSON。`DOWNGRADE` 为 `0031 -> 0030`，并已执行 `upgrade -> downgrade -> upgrade`。

## 5. API

| 方法 | 路径                                                       | 说明                                                                               |
| ---- | ---------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| GET  | `/projects/{project_id}/text-generation/capability`        | 服务端可用性、FAST/DEEP、真实费用状态（无账本时 `LEDGER_UNAVAILABLE`，不伪造金额） |
| GET  | `/projects/{project_id}/text-generation/drafts`            | 列出草稿（可选 `task_type`、`target_id`）                                          |
| POST | `/projects/{project_id}/text-generation/drafts/generate`   | 提交任务类型、真实业务上下文 ID、生成目标、可选参数；必须带 `Idempotency-Key`      |
| GET  | `/projects/{project_id}/text-generation/drafts/{draft_id}` | 读取草稿与全部不可变修订                                                           |
| POST | `.../{draft_id}/regenerate`                                | 重新生成为新的候选修订（新增 revision_no，不覆盖历史）                             |
| POST | `.../{draft_id}/revise`                                    | 人工局部修改，Pydantic 重新校验后保存为新修订                                      |
| POST | `.../{draft_id}/accept`                                    | 经现有 Use Case 接受为正式业务版本；重复接受返回 `already_applied=true`            |
| POST | `.../{draft_id}/reject`                                    | 放弃候选，不写正式业务                                                             |

请求体只包含任务类型、上下文 ID、目标与参数；模型名/Base URL/密钥由服务端解析，客户端不可能传入。

稳定错误码：`TEXT_GENERATION_MODEL_UNAVAILABLE`（503）、`TEXT_GENERATION_TARGET_SCOPE_CONFLICT`（409）、`TEXT_GENERATION_TARGET_KIND_MISMATCH`（422）、`TEXT_GENERATION_TASK_TARGET_MISMATCH`（422）、`TEXT_GENERATION_DRAFT_NOT_FOUND`（404）、`TEXT_GENERATION_REVISION_STALE`（409）、`TEXT_GENERATION_DRAFT_REJECTED`（409）、`TEXT_GENERATION_ACCEPT_NOT_SUPPORTED`（409）、`TEXT_GENERATION_OUTPUT_INVALID`/`OUTPUT_EMPTY`（502）、`IDEMPOTENCY_KEY_REUSED`（409）。`MODEL_TIMEOUT / MODEL_CANCELLED / MODEL_PROVIDER_ERROR` 由既有 Runtime 转为 503。

## 6. 生成结果类型与接受方式

| 任务类型     | 上下文                  | 接受模式                | 写库 Use Case                    |
| ------------ | ----------------------- | ----------------------- | -------------------------------- |
| 故事方向卡   | PROJECT                 | STORY_BIBLE_VERSION     | `create_story_version`           |
| 人物角色卡   | ASSET（character）      | CHARACTER_BIBLE_VERSION | `create_character_bible_version` |
| 分集大纲     | EPISODE                 | EPISODE_OUTLINE_VERSION | `create_outline_version`         |
| 剧本草稿     | EPISODE / SCRIPT        | SCRIPT_REVISION         | `save_script_content`            |
| 分镜拆解     | EPISODE                 | PREVIEW_ONLY            | 不写库；接受入口关闭             |
| 连贯性检查   | EPISODE                 | PREVIEW_ONLY            | 不写库；接受入口关闭             |
| 局部改写建议 | EPISODE / SCRIPT / SHOT | PREVIEW_ONLY            | 不写库；接受入口关闭             |

服务端在生成与接受时都重新校验项目、分集、剧本、资产、分镜、镜头 Scope 与版本链；跨项目 ID 被拒绝。剧本草稿正文若模型返回结构对象，会渲染为可编辑的纯文本镜头剧本。

## 7. 模型配置与脱敏证据

- 默认自动选择当前已配置的服务端文本模型（测试环境为 `deepseek-flash`），页面只显示“快速草稿 / 深度创作”，不硬编码内部模型名。
- 未配置时 `available=false`，生成返回 503，不提供假结果。
- 每次模型调用记录真实 `model_name`、`provider`、input/output tokens、`duration_ms`、`request_id`（有则）与错误摘要，不记录密钥。
- 证据：[real-model-evidence.json](../verification/phase-ui/batch4a/real-model-evidence.json)、[negative-and-openapi-evidence.json](../verification/phase-ui/batch4a/negative-and-openapi-evidence.json)。

真实闭环（临时项目 `5c065cb3-1865-4d5b-883b-ca1eaaaa43c3`）：

1. 基于项目/源文生成故事方向卡（`deepseek-flash`），人工修改后接受为新的 `StoryBibleVersion`；2026-12-01 10:47 一次生成：输入 1401 Token、输出 1058 Token、耗时 6.7 秒、diff 非空。
2. 生成第一集大纲并接受为 `EpisodeOutlineVersion`；随后生成第二版并接受，库里保留 v1（90s）与 v2（150s）两个不可变版本，diff 展示新增的旧巷封条结尾。
3. 生成/局部改写剧本草稿，接受为新的 `ScriptRevision`；当前剧本修订 2，正文含真实对白与场景。
4. 放弃一份连贯性检查候选，确认不产生正式版本。
5. 受控模型不可用：独立进程清空模型凭据后 `available=false`、生成 503 `TEXT_GENERATION_MODEL_UNAVAILABLE`，无业务写入。
6. 刷新页面后 Draft、版本、diff、Token/耗时和接受状态仍在；重启后端后草稿集合与接受状态不变。
7. 跨项目业务 ID 被服务端拒绝（生成 409、接受 404）。

## 8. 前端接入

标准制作台中央阶段面板下方自然接入“AI 生成”面板，覆盖故事、资产、剧本、分集、分镜五个真实上下文入口：

- 故事 → 项目故事方向卡（PROJECT）
- 资产 → 当前角色资产卡（ASSET）
- 剧本 → 当前分集剧本草稿 / 局部改写（EPISODE）
- 分集 → 当前分集大纲（EPISODE）
- 分镜 → 当前故事板或分集的分镜拆解 / 连贯性检查（STORYBOARD / EPISODE）

大输入区 + 折叠参数；生成按钮附近显示真实费用状态与预计时间（无账本显示“不显示估算金额”）；加载、错误、超时由 `ApiError` 透出；候选预览、与上一真实版本 diff、下游影响、局部修改、重新生成、接受、放弃均可用。

前端模型：[model.ts](../../frontend/src/features/text-generation/model.ts)；面板：[TextGenerationPanel.vue](../../frontend/src/features/text-generation/components/TextGenerationPanel.vue)。

## 9. 下游影响

接受前由服务端返回真实计数：分集、场景、镜头、故事板、Prompt、Artifact，并说明统计来自当前项目真实业务对象。剧本影响继续使用 `structured_script_impact` 的链路关系，不在生成面板中自行编造传播。

## 10. 自动化与真实门禁

| 检查                         | 结果                                                                               |
| ---------------------------- | ---------------------------------------------------------------------------------- |
| 后端 `ruff check .`          | 通过                                                                               |
| 后端 `ruff format --check .` | 通过（213 files formatted）                                                        |
| 后端 `pytest -q`             | 122 passed（真实 PostgreSQL `ai_shortdrama_test`、真实 Valkey、模型凭据清空）      |
| 迁移                         | `0031 -> 0030 -> 0031` 通过；`alembic check` 无新增操作                            |
| Compose                      | 六个服务 healthy（postgres/redis/backend/agent-worker/production-worker/frontend） |
| `/api/v1/health/ready`       | healthy，database/cache up                                                         |
| OpenAPI                      | 275 paths / 396 operations；新增 8 个 text-generation 路径                         |
| 前端 `pnpm lint`             | 通过（eslint + prettier）                                                          |
| 前端 `pnpm typecheck`        | 通过                                                                               |
| 前端 `pnpm test`             | 13 files / 52 tests passed                                                         |
| 前端 `pnpm build`            | 成功                                                                               |

新增测试：`backend/tests/test_text_generation_integration.py`（3 integration tests）与 `backend/tests/test_text_generation_domain.py`，前端 `features/text-generation/model.test.ts`（7 tests）。

## 11. 真实 Chrome 三档验收

证据：[browser-verification.json](../verification/phase-ui/batch4a/browser-verification.json)、[finalize-evidence.json](../verification/phase-ui/batch4a/finalize-evidence.json)。

| 视口     | 结果                                                                                                                           |
| -------- | ------------------------------------------------------------------------------------------------------------------------------ |
| 1440×900 | 生成面板、加载、候选预览、diff、局部修改、接受、放弃、受控错误、刷新恢复截图通过；11 张 PNG 实际尺寸等于视口，SHA-256 全部唯一 |
| 768×1024 | 无横向溢出，草稿列表和详情单列堆叠正常                                                                                         |
| 390×844  | 无横向溢出，面板与操作按钮可读                                                                                                 |

console/page/request 意外错误 = 0；受控 503 演示单独记录（`controlled_console_errors=1`）。后端重启后草稿 `24 -> 24`、ID 集合完全一致，接受状态保持。

清理说明：临时项目已删除（GET 404），自动化 Playwright Chrome 已关闭，`5174/8001/9222` 无监听；用户原有的交互 Chrome（09:30 启动、liapi.com 标签页）保留未动。

## 12. 已知问题

1. 分镜拆解、连贯性检查、局部改写建议当前为 `PREVIEW_ONLY`，接受入口关闭；其正式接受链路归属第 4A 残留补强，不占用第 4B（第 4B 批正式范围为对象上下文图片生成）。
2. 费用账本尚未接入，页面只显示 `LEDGER_UNAVAILABLE`，不显示估算金额。
3. 真实模型偶发返回结构对象作为剧本正文，已在服务端渲染为纯文本；建议后续在 Prompt 与 Schema 上进一步收敛。
4. 文本生成的 DEEP 任务只在真实 `deepseek-flash` 上做过快速验证，尚未做独立质量评测或更大预算对比。

## 13. 下一批建议

- 4A 残留补强（不占用第 4B）：分镜拆解、连贯性检查、局部改写建议的正式接受 Use Case 与下游审核对接；第 4B 批正式范围为对象上下文图片生成。
- 把文本生成与媒体生成统一进同一任务/审批视图，并把费用账本接入生成前预估。
- 为 DEEP 任务单独评测真实模型质量与 Token 上限。

## 14. 总控返工复核

总控在首次提交 `aefc797` 上发现并修复以下问题：

1. 所有草稿读取和写操作补齐项目授权；读取至少 `VIEWER`，生成/重新生成/修改/接受/放弃至少 `EDITOR`。
2. 客户端 `source_version_id` 必须属于当前组织和项目；模型上下文与正式 StoryBibleVersion 只使用已验证版本。
3. 首次生成、重新生成和人工修改统一经过 Pydantic 校验与剧本纯文本归一化。
4. 剧本草稿使用专用“标题 / 摘要 / 正文”编辑器，正文接收真实换行、中文冒号和空行；其他任务继续使用 JSON 高级编辑。
5. FAST / DEEP 参数由路由显式传给结构化模型适配器，NORMAL 不再固定使用同一温度：
   - FAST：`temperature=0.35, max_tokens=3000`
   - DEEP：`temperature=0.15, max_tokens=6000`
6. 模型返回字面量 `\\n` 或 JSON 字符串剧本正文时，服务端归一化为真实纯文本换行。

返工后验证：

| 检查                               | 结果                                                                      |
| ---------------------------------- | ------------------------------------------------------------------------- |
| 后端 Ruff/format                   | 通过，180 files formatted（返工后的最终格式化数量；第 10 节 213 files 为首次统计） |
| 真实 PostgreSQL/Valkey 全量 pytest | `125 passed in 145.45s`                                                   |
| 前端 lint/typecheck/test/build     | 通过；13 files / 52 tests；220 modules                                    |
| Alembic                            | `20261201_0031 (head)`，`alembic check` 无新操作                          |
| Compose                            | 六服务 healthy；ready 200；OpenAPI 275 paths / 396 operations             |
| 未授权负向                         | 草稿读取与接受均返回 `403 PROJECT_ACCESS_DENIED`                          |
| 跨项目源文                         | 返回 `409 TEXT_GENERATION_SOURCE_VERSION_SCOPE_CONFLICT`                  |
| 真实 DEEP                          | `deepseek-flash`，622 input / 637 output Token，约 6.55 秒                |
| 真实多行剧本                       | 局部修改后接受为 ScriptRevision，正文无 JSON 包装、换行完整               |
| 真实 Chrome                        | 1440×900 / 768×1024 / 390×844，无横向溢出，2 次真实模型调用，5 张截图唯一 |
| 意外错误                           | console 0 / page 0 / request failure 0                                    |
| 清理                               | 临时项目删除后 GET 404                                                    |

证据：

- [返工验收 JSON](../verification/phase-ui/batch4a/revalidation/revalidation-evidence.json)
- [返工测试结果](../verification/phase-ui/batch4a/revalidation/test-results.json)
- `docs/verification/phase-ui/batch4a/revalidation/multiline-editor-open-1440x900.png`
- `docs/verification/phase-ui/batch4a/revalidation/multiline-edit-1440x900.png`
- `docs/verification/phase-ui/batch4a/revalidation/multiline-accepted-1440x900.png`
- `docs/verification/phase-ui/batch4a/revalidation/multiline-editor-768x1024.png`
- `docs/verification/phase-ui/batch4a/revalidation/multiline-editor-390x844.png`
