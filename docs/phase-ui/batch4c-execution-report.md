# Phase UI 第 4C 批执行与返工报告（对象上下文视频生成）

## 1. 基线、迁移前置条件与状态

- 分支：`phase-ui/creator-workspaces`
- 基线提交：`1d160de44b991662661a518a73339a13c8ea260d`
- 本次验收基线：已保留该提交之后负责人尚未提交的首页、导航、四站制作台、风格库和项目回收改动，只将 4C 代码接入最新主工作区；没有用旧隔离树覆盖最新 UI。
- 迁移前置条件（重要）：本交付包中的 `20261201_0034_video_candidate_adoptions.py` 声明 `down_revision = "20261201_0033"`，刻意不包含且不覆盖本机未提交的项目回收迁移 `20261201_0033`。**必须将本 ZIP 覆盖解压到已包含本机 `20261201_0033` 迁移文件的工作区后再执行 Alembic 迁移回放。**
- 当前状态：**总控在本机最新工作区完成代码、迁移、全量测试、真实 PostgreSQL/Valkey、服务重启和真实 Chrome 三档验收；第 4C 批技术验收通过。** 真实外部视频 Provider 仍未接入，本批只能验证对象上下文视频交互、任务状态机、候选边界和 `simulated_video` 禁止采用为正式成片。
- Git 状态：交互收口与第 4C 批已提交为 `855589f` 并推送 `origin/phase-ui/creator-workspaces`；未建 PR、未 merge。

## 2. 第二轮本机复核 7 项修复清单

1. **消除 `api.ts` 重复类型声明（TS2440）**：实际合入主工作区时仍复现了交接包未修净的重复声明；现已删除 `frontend/src/features/context-video-generation/api.ts` 中本地的 `TargetVideoBinding` 与 `TargetVideoBindingList`，统一只从 `./types` 导入，`vue-tsc --noEmit` 通过。
2. **对齐 `TargetVideoBinding` 前后端字段契约**：`frontend/src/features/context-video-generation/types.ts` 中的 `TargetVideoBinding` 与后端 `TargetVideoBindingRead` 逐字段对齐（`id`、`project_id`、`target_type`、`target_id`、`target_version_id`、`binding_role`、`adoption_id`、`job_id`、`output_id`、`media_id`、`artifact_id`、`artifact_version_id`、`is_active`、`bound_by`、`bound_at`、`content_url`、`created_at`、`updated_at`），移除与后端不一致的多余字段。
3. **清理文档中多余替换时间字段说法**：迁移 `20261201_0034` 与 `TargetVideoBinding` 仅采用 `is_active = False` 标记被替换的旧绑定，不新增额外时间戳列，已同步清理相关文档表述。
4. **修复 `test_context_video_generation.py` 失败任务约束违规**：在重试测试中将 `ProductionTask` 与 `MediaGenerationJob` 置为 `FAILED` 时，同步设置合法的 `error_code` 与 `error_summary`（以及 `job.error_class`），满足 `ck_production_tasks_failure_detail` 约束。
5. **修复 `routes/video_generation.py` Ruff import 排序**：将 `VideoCandidateAdoptionCreate`、`VideoCandidateRejectCreate` 调整至 `VideoCapabilitiesRead` 之前，并校验全部改动 Python 文件的 import 排序与行宽。
6. **修正前端格式门禁命令**：`frontend/package.json` 无 `format:check` 脚本，实际格式与规范门禁命令为 `pnpm run lint`（执行 `eslint . && prettier --check .`），已更新报告与 `test-results.json`。
7. **明确 `0034` 依赖本机未提交 `0033` 的使用要求**：在报告、验证记录与交付说明中明确要求将本 ZIP 覆盖到已有 `20261201_0033` 迁移的工作区执行迁移回放。

## 3. 数据库迁移（`20261201_0034`）

- 迁移链：`... -> 20261201_0032 -> 20261201_0033（本机未提交项目回收迁移） -> 20261201_0034（4C）`
- 迁移文件：`backend/migrations/versions/20261201_0034_video_candidate_adoptions.py`
- 变更内容：
  - 扩展 `media_candidate_adoptions.ck_media_candidate_adoptions_role` 增加 `SHOT_VIDEO_CLIP` 与 `STORYBOARD_VIDEO_PREVIEW`；
  - 新建 `target_video_bindings` 表及唯一活跃部分索引 `uq_target_video_bindings_active_role`（新采用同对象+同角色候选时将旧绑定更新为 `is_active = False` 并写入新活跃绑定）；
  - `downgrade()` 删除 `target_video_bindings` 并回退 `ck_media_candidate_adoptions_role`。

## 4. 新增后端接口（8 条）

- `GET /api/v1/projects/{project_id}/media/context-video-generation/capability`
- `POST /api/v1/projects/{project_id}/media/context-video-generation/jobs`（需 `Idempotency-Key`）
- `GET /api/v1/projects/{project_id}/media/context-video-generation/jobs`（支持 `target_type`、`target_id`）
- `GET /api/v1/projects/{project_id}/media/context-video-generation/jobs/{job_id}`
- `POST /api/v1/projects/{project_id}/media/context-video-generation/jobs/{job_id}/outputs/{output_id}/adopt`（需 `Idempotency-Key`）
- `POST /api/v1/projects/{project_id}/media/context-video-generation/jobs/{job_id}/outputs/{output_id}/reject`（需 `Idempotency-Key`）
- `GET /api/v1/projects/{project_id}/media/context-video-generation/adoptions`
- `GET /api/v1/projects/{project_id}/media/context-video-generation/bindings`

## 5. 本机复核门禁命令

- 后端：`uv run ruff check .`、`uv run ruff format --check .`、`uv run alembic downgrade 20261201_0033 && uv run alembic upgrade head && uv run alembic check`、`uv run pytest -q tests/test_context_video_generation.py tests/test_video_generation.py`、`uv run pytest -q`
- 前端：`pnpm run lint`、`pnpm run typecheck`、`pnpm run test`、`pnpm run build`
- 编排与浏览器：`docker compose config`、Playwright/Chromium 端到端验收

## 6. fix-v5 本机复核与最终返工

- `video_generation.py` 将 PromptVersion current 校验限制在创建 Job 阶段；Worker 执行和
  retry 使用 Job 创建时冻结的不可变 PromptVersion。同一对象后续创建新 PromptVersion
  后，旧失败任务仍可按原快照重试。
- 视频集成测试不再直接构造缺少摘要和 ReviewDecision 的非法 `ProductionVersionLock`；
  改为通过 `/projects/{project_id}/reviews` 与 `/reviews/{review_id}/lock` Use Case 创建
  正式审核锁，并通过 `version-locks/{lock_id}/release` 解除。
- 本机门禁：Ruff check 通过，Ruff format `220 files already formatted`；目标视频测试
  `9 passed in 28.82s`；真实 PostgreSQL/Valkey 全量 `135 passed in 170.15s`。
- `0033 -> 0034 -> 0033 -> 0034` 迁移回放及 `alembic check` 通过；Compose config 通过；
  OpenAPI 为最新主工作区的 `291 paths / 414 operations`，其中 4C 为 7 个路径 / 8 个操作。
- 前端 lint、typecheck、`16 files / 62 tests`、230 modules build 全部通过。
- 真实 Chrome `158.0.8127.89` 使用最新主工作区三档验收：1440×900、768×1024、390×844
  均无横向溢出；页面成功提交模拟视频任务，Worker 完成后播放器、下载和安全提示可见；
  刷新、API/Worker 重启后 Job、Output、Usage 与下载 SHA 保持。
- 取消任务后 UI 显示“已取消不可重试”，重试按钮 0；取消任务调用重试 API 返回
  `409 MEDIA_VIDEO_RETRY_INVALID`。浏览器的 console error 日志为 0，API/Worker 日志的
  Traceback、ERROR 与 HTTP 5xx 扫描均为 0。
