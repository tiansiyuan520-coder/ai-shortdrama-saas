# 交互改造第 4B 批：对象上下文真实图片生成执行报告

## 1. 报告状态与封板结论

- 日期：2026-12-01（Asia/Shanghai）
- 分支：`phase-ui/creator-workspaces`
- 起始基线：`1e8fd7f212985a418b6fefa2b4963235a569f7d4`（含 `b878af4` 第 4A 批业务成果与 `1e8fd7f` 文档一致性修正）
- 批次范围：完整第 4B 批“对象上下文真实图片生成”（服务端上下文契约 + 候选图片采用/放弃链路 + 标准制作台完整图片生成工作台 + 双向迁移 `20261201_0032` + 前后端测试）
- 越界核查：未引入第 4C（视频）、TTS、3D、ComfyUI、GPU、AI 导演、无限画布能力；未修改第 4A 批文本生成正式行为，未混入第 4A `PREVIEW_ONLY` 文本接受链路；未 push、未建 PR、未 merge
- **当前封板状态**：**实现、迁移、自动化、Compose、真实 Chrome、真实 Provider 新生成闭环和 GitHub Actions CI 均通过，4B 技术验收完成**

## 2. 完成的 4B 功能

1. **标准制作台对象上下文图片生成入口**：
   - 角色资产：角色定妆图（`CHARACTER_CONCEPT`）、角色三视图（`CHARACTER_TURNAROUND`）、表情参考（`CHARACTER_EXPRESSION`）、服装/造型参考（`CHARACTER_COSTUME`）
   - 场景资产 / 戏剧场景：场景概念图（`SCENE_CONCEPT`）、场景气氛图（`SCENE_ATMOSPHERE`）、场景构图参考（`SCENE_COMPOSITION`）
   - 道具资产：道具图（`PROP_CONCEPT`）、材质与外观参考（`PROP_MATERIAL`）
   - 分镜：分镜静帧（`STORYBOARD_STILL`）
   - 镜头：镜头首帧（`SHOT_FIRST_FRAME`）、镜头尾帧（`SHOT_LAST_FRAME`）
   - 参考素材用途强制枚举：`CHARACTER`（人物）、`STYLE`（画风）、`SCENE`（场景）、`COMPOSITION`（构图）、`ACTION`（动作）、`CAMERA`（镜头）
2. **服务端受控生成契约**：
   - 复用 `image_models` / `media_provider_models`、`ImageProviderPort`、`MediaGenerationJob/Attempt/Event/Output/Usage`、`ProductionTask`、`Prompt/PromptVersion/PromptReferenceSlot` 与 `media_generation.create_image_job`
   - 强制 `EDITOR` 权限、项目归属、目标归属、`target_version_id == current_version_id`、参考素材归属与 `active` 图片校验、图片模型可用性校验（显式拒绝视频/禁用/未验证模型）
   - 请求 Schema 启用 `extra="forbid"`，禁止客户端传入 `provider_key`、`base_url`、`api_key`、`endpoint_url`
   - 前置 `pg_advisory_xact_lock` 防并发首次创建与幂等重复；`Prompt` + `PromptVersion` + `PromptReferenceSlot` + `create_image_job` 在同一 savepoint 事务中原子提交，失败零孤立记录
3. **候选图片正式采用与放弃链路**：
   - 候选结果不自动覆盖已审核正式版本
   - 新增独立可查询关系表 `media_candidate_adoptions`（迁移 `20261201_0032`）记录采用/放弃人、时间、来源 `Job/Output/Artifact/Media`、用途角色与幂等键
   - 采用前强制校验：Job 必须为真实 `SUCCEEDED`（禁止非真实/模拟结果标为正式资产图）、行锁校验 `expected_target_version_id == current_version_id`（`409 TARGET_VERSION_CONFLICT`）、调用 `enforce_current_unlocked` 阻止覆盖已锁定审核版本（`409 CONTENT_LOCKED`）
   - 采用到 `ASSET` 对象时同步在当前未锁定 `AssetVersion` 写入 `AssetMediaBinding`；重复采用幂等
4. **前端标准制作台图片生成工作台**：
   - 接入 `StandardWorkbenchPage.vue` 的资产、分镜、镜头上下文（无全站悬浮球、未新增“图片”一级导航）
   - 真实状态轮询（仅在存在执行中任务时每 4 秒同步，无假进度百分比）、取消、重试、下载重试、候选大图预览弹窗、完整元数据（尺寸/格式/大小/SHA/模型/Token/耗时/费用状态）、采用/放弃与采用后业务对象真实跳转

## 3. 新增与修改文件清单

完整文件列表与 unified diff 见压缩包根目录及 `docs/verification/phase-ui/batch4b/` 下的 `changed-files.txt` 与 `implementation.patch`。主要代码文件：

- 后端新增：`backend/app/application/context_image_generation.py`、`backend/migrations/versions/20261201_0032_media_candidate_adoptions.py`、`backend/tests/test_context_image_generation.py`
- 后端修改：`backend/app/infrastructure/media_generation_models.py`、`backend/app/schemas/media_generation.py`、`backend/app/application/image_models.py`、`backend/app/application/media_generation.py`、`backend/app/api/v1/routes/media_generation.py`
- 验收附带修复：`backend/app/application/story_bibles.py` 增加项目级事务锁，解决并发首次读取 Story Bible 时触发 `uq_story_bibles_project` 的真实 500；`backend/tests/test_story_content_integration.py` 增加 20 路并发回归
- 前端新增：`frontend/src/features/context-image-generation/{types.ts,api.ts,model.ts,model.test.ts}`、`frontend/src/features/context-image-generation/components/ContextImageGenerationPanel.vue`
- 前端修改：`frontend/src/pages/StandardWorkbenchPage.vue`

## 4. 数据模型与 API

- **Alembic 迁移**：新增 `20261201_0032_media_candidate_adoptions.py`（`down_revision = "20261201_0031"`，双向 `upgrade/downgrade`），新增独立可查询表 `media_candidate_adoptions`，包含组织/项目/Job/Output/Media/Artifact/ArtifactVersion 复合外键、`(project_id, idempotency_key)` 唯一约束、`(project_id, output_id, adoption_role)` 唯一约束与目标查询索引；参考素材用途继续复用 `prompt_reference_slots` 独立关系表。
- **新增 7 个操作**（挂载在 `backend/app/api/v1/routes/media_generation.py`，其中 jobs 列表与创建复用同一路径；本机 OpenAPI 实际为 `281 paths / 403 operations`）：
  - `GET /api/v1/projects/{project_id}/media/context-image-generation/capability`
  - `POST /api/v1/projects/{project_id}/media/context-image-generation/jobs`
  - `GET /api/v1/projects/{project_id}/media/context-image-generation/jobs`
  - `GET /api/v1/projects/{project_id}/media/context-image-generation/jobs/{job_id}`
  - `POST /api/v1/projects/{project_id}/media/context-image-generation/jobs/{job_id}/outputs/{output_id}/adopt`
  - `POST /api/v1/projects/{project_id}/media/context-image-generation/jobs/{job_id}/outputs/{output_id}/reject`
  - `GET /api/v1/projects/{project_id}/media/context-image-generation/adoptions`

## 5. 模型目录、费用状态与真实/模拟边界

- 图片模型选择器仅展示服务端注册的 `media_type='IMAGE'` 模型，默认模型严格为 `available && enabled`，未配置/禁用/未验证模型明确 `disabled` 并展示真实 `unavailable_reason`；视频模型禁止出现在图片目录且服务端返回 `409 MEDIA_MODEL_NOT_IMAGE`。
- 费用账本未接入，前端与接口统一返回 `LEDGER_UNAVAILABLE` 及说明文案，不显示估算金额；预计时间统一显示 `由 Provider 决定`。
- `backend/tests/test_context_image_generation.py` 中的 `StandInImageProvider` 仅用于自动化测试，未暴露到任何生产 API。
- 首次 Compose 新任务曾返回 `MEDIA_PROVIDER_AUTH_FAILED`。定位发现宿主机进程环境中的旧 `ARK_API_KEY` 覆盖了 `.env` 内另一份凭据；移除宿主机覆盖并重建 backend/production-worker 后，实际使用 `.env` 凭据。
- `docker-compose.yml` 已让 backend/production-worker 通过可选 `env_file: .env` 直接读取本地 Key，不再把 `ARK_API_KEY` 放进 Compose 插值环境，避免宿主机同名旧变量在后续重建时再次覆盖有效凭据；该文件不存在时 Compose 配置仍可使用默认环境。`docker compose config --quiet` 通过；在宿主机旧 Key 仍存在时重建容器，worker 实际凭据与 `.env` 一致。
- 修复后真实调用 Ark Agent Plan `Seedream 5.0 Flash` 成功：Job `57147202-6302-4ece-a035-5da99271f49e`、Provider request id `021796131331235ff4e6631276eb0e4ed070b37c590bdcdc24d92`、1 张 1280×720 PNG、1,574,596 bytes、SHA-256 `db684274c3522d095d3a7b86372228541724f6a9f600578c5bb957993f536d44`、3,600 Token。
- 新图已完成 Content API 下载、`SCENE_REFERENCE` 采用、backend/production-worker 重启及再次下载；Job、Output、Usage、采用关系和 SHA 均保持。未记录任何 Key 内容。

## 6. 云端语法预检与本机完整验证

详细机器证据见 `docs/verification/phase-ui/batch4b/test-results.json`、`docs/verification/phase-ui/batch4b/live-ark-close-verification.json`、`docs/verification/phase-ui/batch4b/cloud-env-and-logs.txt` 与 `docs/verification/phase-ui/batch4b/browser-verification.json`。

- **云端环境**：离线 Linux 容器；`Python 3.11.2`、`Node v18.20.4`、`npm`；**缺失**：`Python 3.12`、`uv`、`ruff`、`pytest`、`pnpm`、`PostgreSQL`、`Valkey/Redis`、`Docker/Compose`、`Chrome/Chromium/Playwright`；网络处于关闭状态。
- **云端实际执行**：
  - `python3 -m py_compile` 全部 8 个新增/修改后端 Python 文件（含迁移与测试）：退出码 0。
  - AST 解析、UTF-8 编码、Vue SFC 结构与敏感信息静态扫描（高置信度密钥匹配 = 0）。
- **本机实现门禁**：
  1. 后端 Ruff/format：通过，216 files formatted。
  2. `test_context_image_generation.py`：`5 passed`，覆盖资产、场景、分镜、镜头采用关系、用途不匹配拒绝、版本锁、幂等和事务回滚。
  3. 后端真实 PostgreSQL/Valkey 全量 pytest：`131 passed in 158.59s`，退出码 0。
  4. 前端 lint/typecheck：通过；Vitest `14 files / 57 tests`；生产构建 `226 modules`。
  5. Alembic：开发库 `0031 -> 0032 -> 0031 -> 0032` 通过，`alembic check` 无新操作；隔离测试库为 `20261201_0032`。
  6. Compose 四应用镜像重建，frontend/backend/postgres/redis/agent-worker/production-worker 六服务 healthy；`/api/v1/health/ready` HTTP 200；OpenAPI `281 paths / 403 operations`。
  7. 真实 Chrome 三档完成资产/场景/道具、镜头/分镜/场景目标切换、排队、失败、重试、取消、真实历史成功候选采用/放弃、刷新和 backend/production-worker 重启恢复。三档均无横向溢出，浏览器 error 日志为 0。
  8. 运行日志中的并发 Story Bible 500 已修复；本机对同一新项目发起 20 路并发 GET，`http_200=20`、`unique_story_bible_ids=1`，自动化并发回归通过；修复后 5 分钟服务日志无 Traceback/ERROR。
  9. 测量值：1440×900 `innerWidth=1440, clientWidth=1425, scrollWidth=1425`；768×1024 `innerWidth=768, scrollWidth=753`；390×844 `innerWidth=390, scrollWidth=375`。均无横向溢出；修复前 390 档曾测得 `scrollWidth=481`，已通过窄屏关闭态抽屉不占布局修复。
  10. `docs/verification/phase-ui/batch4b/` 共 14 张 PNG，实际像素尺寸和 SHA-256 全部唯一。
- **Provider 门禁**：通过。定位并绕开宿主机旧环境变量覆盖后，`doubao-seedream-5.0-flash` 完成本轮新生成，Provider HTTP 调用成功并产生真实 request id、Output 与 Usage。
- **候选采用与恢复门禁**：通过。新图完成 `SCENE_REFERENCE` 采用；backend/production-worker 重启后 Job 仍为 `SUCCEEDED`，1 个 Output、1 条 Usage、1 条采用关系均存在，Content API 再次返回 200 且 SHA 不变。Compose 持久化修复后第二次重建仍保持相同结果。

## 7. 已知问题、未完成内容与第 4C 批边界

- **真实闭环结果**：本轮已完成“新发起真实 Ark 图片任务 → 成功后下载 → 采用 → backend/production-worker 重启恢复”；详情见 `docs/verification/phase-ui/batch4b/live-ark-close-verification.json` 与本地真实图片证据 `docs/verification/phase-ui/batch4b/context-image-live-close-1280x720.png`。
- **Git 状态**：实现提交 `f76aeb3`（`feat(media): complete batch 4b context image generation`）与 CI 触发修复提交 `167816d` 已推送 `origin/phase-ui/creator-workspaces`；Actions run `46662190319` 的 Frontend、Backend、Compose configuration 三个 job 均成功。未建 PR 或 merge。
- **已知注意点**：`media_generation_jobs` 既有数据库约束 `ck_media_generation_jobs_dimensions_count` 限定单次 `IMAGE` 任务 `image_count = 1`，本批保持单张提交以不破坏既有约束；若后续需单次多张候选，可作为后续增量调整。
- **第 4C 批边界**：视频生成（文生视频、图生视频、首尾帧视频）、TTS、3D 渲染、AI 导演状态机与无限画布提升均不在本批范围，需在第 4B 批本机验收通过并获负责人授权后再启动。
