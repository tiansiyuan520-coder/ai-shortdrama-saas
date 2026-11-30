# 第六阶段 A：媒体任务底座与 Ark 图片生成纵切执行报告

## 1. 状态

- 执行时间：2026-11-30
- 工作区：`D:\AI短剧平台`
- 阶段：第六阶段 A
- 业务范围：图片媒体任务底座 + 火山方舟 Ark/Agent Plan 真实图片 Provider
- 代码与确定性集成测试：完成
- 普通 Ark endpoint：三次模型未开通调用保留为历史证据
- Agent Plan 真实图片成功纵切：完成
- Git：未 commit、push、PR 或 merge

## 2. 官方 Ark 接口核对

2026-11-30 阅读火山方舟官方文档：

- 图片生成教程：<https://docs.volcengine.com/docs/82379/1824718>
- 图片生成 API：<https://docs.volcengine.com/docs/82379/1541523>
- 模型列表：<https://docs.volcengine.com/docs/82379/1330310>

确认：

- endpoint：`POST https://ark.cn-beijing.volces.com/api/v3/images/generations`
- 请求：`Authorization: Bearer <ARK_API_KEY>`，JSON body 使用 `model/prompt/size/response_format/output_format/watermark/seed`。
- 返回：`model/created/data[].url/data[].size/data[].output_format/usage`。
- usage：`generated_images/input_images/input_tokens/output_tokens/total_tokens`。
- 结果 URL 约 24 小时有效，服务端必须立即受控下载并持久化。

当前官方模型列表包含 `doubao-seedream-5-5-261028`、`doubao-seedream-5-0-pro-260628`、`doubao-seedream-5-0-flash-260915`、`doubao-seedream-4-0-260415` 等。源码不硬编码模型名；模型和 Base URL 分别由 `ARK_IMAGE_MODEL`、`ARK_API_BASE_URL` 注入。

Agent Plan 使用 `https://ark.cn-beijing.volces.com/api/plan/v3` 作为 Base URL；图片请求仍为 `POST {ARK_API_BASE_URL}/images/generations`，鉴权仍为 Bearer。Agent Plan 是多模型访问入口，不是具体模型 ID；本次使用环境配置的图片模型别名 `doubao-seedream-5.0-flash`，Provider 返回规范模型名 `doubao-seedream-5-0-flash`。

## 3. 已实现架构

### 3.1 统一任务事实源

- 新业务对象 `MediaGenerationJob` 与既有 `ProductionTask` 一对一绑定。
- 复用既有 PostgreSQL Task/Attempt/Event/lease/checkpoint/Worker，不创建第二套队列。
- Provider 图片 Attempt 与 ProductionTaskAttempt 一对一绑定。
- Job 保存 org/project、PromptVersion、target stable/version、provider/model/endpoint、capability snapshot、request digest、幂等键、状态和 revision。
- 事件、Output、Usage 使用独立表，不把输入、输出、Prompt、Media 或 Artifact 正文塞进大 JSON。

新增表：

| 表 | 作用 |
| --- | --- |
| `media_generation_jobs` | 图片生成业务 Job，与 ProductionTask 一对一 |
| `media_generation_attempts` | Ark 提交、HTTP、request id、错误分类、耗时、提交未知状态 |
| `media_generation_events` | queued/submitting/submitted/downloading/committing/succeeded/failed/cancelled 等追加事件 |
| `media_generation_outputs` | 真实 Media、ArtifactVersion、MIME、size、SHA-256、宽高、Provider URL |
| `media_provider_usage` | 图片数、Token、尺寸、耗时和 `UNPRICED` 成本状态 |

### 3.2 Provider Port

- 领域层新增 `ImageProviderPort`、`ImageDownloaderPort`、规范化 Result/Error。
- Ark Adapter 使用现有 HTTP 客户端 `httpx`，未引入火山 SDK。
- Adapter import 不读取 secrets；执行时通过注入的 SecretProvider 读取。
- 日志只输出 endpoint、HTTP 状态和 request id，不输出 Key 或完整 Prompt。
- 错误分类覆盖 auth/quota/invalid_request/moderation/rate_limit/connect timeout/5xx/response invalid/download failure。
- `ModelNotOpen` 识别为访问授权阻塞，不自动 Mock、不自动换模型。

### 3.3 下载与产物安全

- Provider URL 只接受响应返回的 HTTPS URL。
- 拒绝 userinfo、非 443 端口、私网/loopback/link-local/云元数据地址和非公网 DNS。
- 手工处理最多 3 次重定向并逐跳重新校验。
- 流式下载，执行 Content-Type、Content-Length、字节上限、空文件和超时限制。
- 用真实文件头验证 PNG/JPEG/WebP，不信任扩展名或 Provider 声明。
- 读取并验证宽高；计算服务端 SHA-256；写入 `MediaStoragePort` 后比较 size/hash。
- 只有 Provider 已返回结果 URL 时允许 `retry-download`，不会重复发起已成功的图片生成。

### 3.4 原子提交

图片生成成功时，在同一最终事务中：

1. 创建 `MediaAsset`。
2. 创建稳定 `ProductionArtifact` 和不可变 `ArtifactVersion`。
3. 写入 Artifact Input（PROMPT_VERSION）和 Artifact Media Ref。
4. 写入 Output 与 Provider Usage。
5. 完成 ProductionTask/Attempt 和 Job 状态。

失败发生在已写出 staging 文件后时，回滚数据库并归档该 staging 文件。Provider 请求已发出但响应未知的 Attempt 持久化 `submission_possible=true`，重启不得盲目重提。

## 4. API

新增：

- `GET /projects/{project_id}/media/image-provider`
- `POST /projects/{project_id}/media/image-jobs`
- `GET /projects/{project_id}/media/image-jobs`
- `GET /media/image-jobs/{job_id}`
- `GET /media/image-jobs/{job_id}/attempts`
- `GET /media/image-jobs/{job_id}/events`
- `GET /media/image-jobs/{job_id}/outputs`
- `GET /media/image-jobs/{job_id}/usage`
- `POST /media/image-jobs/{job_id}/cancel`
- `POST /media/image-jobs/{job_id}/retry`
- `POST /media/image-jobs/{job_id}/retry-download`

创建 Job 要求 `Idempotency-Key`。服务端校验：

- Organization/Project Membership 和 EDITOR 角色；
- PromptVersion 必须为 current + ACTIVE；
- Prompt Adapter 必须注册、制作类型和目标用途匹配；
- Prompt stable target 必须与 Job target 一致；
- target version 必须属于同项目 stable target；
- 项目并发和单日上限；
- Ark Key/model 配置存在；
- 图片总像素 921600..8294400、宽高比 1/16..16、单次只生成 1 图。

## 5. 前端

新增项目“创作 → AI 生成”工作台：

- Provider/model/endpoint、配置状态、项目并发、日上限、输出上限和 `UNPRICED`。
- 当前 Prompt 与版本、Prompt Adapter、解析后的真实 target current version。
- 方形/横屏/竖屏和可选 seed。
- 真实 Job 列表、Attempt、HTTP 状态、错误分类、Event 时间线、Usage。
- 未配置、加载、失败、无输出和长字符串响应式状态。
- 成功后真实图片、尺寸、SHA-256、Media/Artifact ID 和下载入口。
- `DOWNLOAD_FAILED` 只提供“仅重试下载”；失败任务要求用户确认未收单后才可重试。
- 不显示随机进度、模拟生成或占位成功图。

## 6. 测试与迁移

### 6.1 确定性测试

- Ark 请求字段映射。
- Response URL/size/usage/request id 解析。
- 401/402/429/400 moderation/5xx/timeout/响应结构错误分类。
- 非法尺寸 schema。
- HTTPS、私网地址、重定向到非法 scheme 拒绝。
- size/MIME/图片头/SHA-256 校验。
- Job 幂等、Worker 提交、Media/Artifact/Usage 持久化。
- 下载失败后只重试下载，Provider 调用次数保持 1。
- 生成 Media 被 Artifact/Output 引用时删除返回 `409 MEDIA_IN_USE`。

### 6.2 门禁

- 后端：`101 passed in 97.95s`。
- Ruff/format：184 files 通过。
- 前端：lint、typecheck、27 tests、188 modules build 通过。
- OpenAPI：252 paths / 370 operations。
- Alembic：`20261130_0025 (head)`。
- `0025 -> 0024 -> 0025` 通过，`alembic check` 无待生成操作。
- 开发库备份 `.codex-local/phase6a-before-0024.dump`，7,017,813 bytes；补齐 Scope FK 前备份 `.codex-local/phase6a-before-0025.dump`，7,060,127 bytes。
- 备份回放库升级后，164 张既有表、52,710 行，表数/行数摘要一致，mismatch 0。
- SQLAlchemy metadata：169 张表；PostgreSQL public schema 含 `alembic_version` 共 170 张。

## 7. 真实 Ark 调用结果

### 7.1 普通 Ark endpoint 历史失败

本机存在 `ARK_API_KEY`，但项目 `.env` 未保存模型名。执行时通过进程环境变量配置模型，未记录或输出 Key。

真实调用均到达官方 endpoint：

| 模型 | Job | Request ID | 结果 |
| --- | --- | --- | --- |
| `doubao-seedream-5-5-261028` | `96a72df9-b19d-47c0-b1da-2ac66c16ff8e` | `02179604980804800056b3041b0d991ed41cbed734fffb86ee872` | HTTP 404 `ModelNotOpen`，416 ms |
| `doubao-seedream-4-0-260415` | `d0fb8e29-b809-4592-9b61-de2d554574c2` | `021796049855520c1c101af9eebb417c253ad03e8acb94174d407` | HTTP 404 `ModelNotOpen`，379 ms |
| `doubao-seedream-5-0-flash-260915` | `dadff60d-368d-4d5e-b04e-2e91eb483f30` | `021796049923010f2aa58d54c9d99740e93421e20223e30c80d3e` | HTTP 404 模型未开通，397 ms |

历史状态：`BLOCKED_PROVIDER_MODEL_ACCESS`。该记录保留，用于说明普通 Ark endpoint 下测试账号当时未开通这三个模型。

结论：

- API Key 可以被 Ark 识别，调用已真实到达 Provider；
- 当前账号未开通已尝试的图片模型；
- Provider 未返回图片、usage 或 Media；
- 系统如实写入 FAILED Job/Attempt/Event，未伪造成功；
- 后续通过 Agent Plan 与已可用图片模型别名完成真实成功纵切，见 7.2。

### 7.2 Agent Plan 真实成功纵切

配置：

- Provider：`ark`
- Base URL：`https://ark.cn-beijing.volces.com/api/plan/v3`
- 模型：`doubao-seedream-5.0-flash`
- Provider 返回模型：`doubao-seedream-5-0-flash`
- 凭据只存在于本机 `.env`/进程注入，报告、OpenAPI 和源码均不保存。

协议探针返回 HTTP 200：真实 1024×1024 PNG、`output_tokens=4096`、`request_id=021796053073880cafd1d1e2b0a8ea0ea33d0d64e27c082aeb493`，耗时 11,160 ms。

正式系统纵切：

| 项目 | 结果 |
| --- | --- |
| Project | `1e519aee-e034-4784-88a3-3b2fcf9967c5` |
| Media Job | `81c5a243-61de-4bec-8966-f516bfa934cf` |
| ProductionTask | `2f15d2a6-3119-4294-9008-7e065ced7729` |
| Job 状态 | `SUCCEEDED` |
| Provider request id | `0217960532520696f6053399c9cd9a88fffa867c82088331dc339` |
| Attempt | `919370fd-a8b0-498a-8386-8f023d2bfdea`，HTTP 200，11,692 ms |
| Event | 6 条，连续序号 `1..6` |
| Output | 1 张真实 1280×720 PNG，1,710,025 bytes |
| SHA-256 | `87cb4fb92a664ab2fac4328fb0b04e2517e5bc4a234bc01e5c612403b522fb22` |
| Media | `c8420dd0-9fca-47c7-a297-a72b1a44251a` |
| Artifact / Version | `bd189998-b773-4e6e-ba05-abcb71c556a7` / `9a7016f5-7772-4a20-a80a-3e26401a04db` |
| Usage | 1 图、3,600 output tokens、3,600 total tokens、`UNPRICED` |

Content API 重新下载的字节数与 SHA-256 均与 PostgreSQL/Output 记录一致。真实图片证据保存在 `docs/verification/phase6a/ark-agent-plan-success.png`。

重启 `production-worker` 后，Job 仍为 `SUCCEEDED`，Attempt 仍为 1，Output 仍为 1，Provider request id 未变化，没有重复提交。

配置注意：Windows 当前进程中的同名 `ARK_API_KEY` 会覆盖 Compose `.env` 文件值。重建 backend/production-worker 时必须确保两者注入的是同一 Agent Plan 凭据；本次先比较非明文密钥指纹，再重建并验证正式 Worker。

## 8. 浏览器验收

真实浏览器三档：

- 1440x900
- 768x1024
- 390x844

验证内容：

- 读取 Agent Plan 成功 Job/Attempt/Event/request id、真实图片、SHA-256、Media/Artifact 与 Usage；
- 刷新后仍显示同一真实失败状态；
- 无随机进度条；
- 无成功占位图；
- 三档截图尺寸准确；
- 移动端长模型名、UUID、request id 和 Provider 错误均正确换行；
- 无横向溢出、console error、page exception 或 network failure。

状态：`PASS_REAL_SUCCESS_STATE`。桌面、平板和移动端均显示同一个真实成功任务，并完成刷新持久化验证。

浏览器结束：

- Chrome/Chromium/Edge 进程 0；
- 未使用 Playwright；
- `5174`、`8001`、`9222` 无监听；
- 未启动临时 Vite 或临时后端。

## 9. 明确未做

- 视频、TTS、音频、FFmpeg。
- ComfyUI 真实连接、GPU 调度和 BYOC。
- 钱包、套餐、支付、客户计费。
- 模型自动 fallback。
- 图片编辑、参考图输入、组图、透镜拆分。
- Agent 自动批量消耗真实 Ark 额度。

## 10. 已知问题与风险

1. 普通 Ark endpoint 下早期尝试的模型未开通；Agent Plan 与 `doubao-seedream-5.0-flash` 已完成真实图片成功纵切。后续切换模型仍需确认模型在当前访问入口可用。
2. 本机 `ARK_API_KEY` 与 Agent Plan Base URL/模型由本机 `.env` 注入；Windows 进程同名变量可能覆盖 Compose `.env`，重建服务时需检查非明文配置指纹。
3. SSRF 防护会在下载前解析 DNS 并拒绝非公网地址；生产对象存储/CDN 接入仍需复核 DNS rebinding、代理和地域策略。
4. 当前应用层 Project Membership Scope 不是正式 RBAC/RLS。
5. 本任务开始时 Git 显示 `phase6/media-generation-foundation`；完成时再次读取显示 `phase5/completeness-hardening`。按任务约束未执行 checkout/rebase/reset，需由总控确认工作树分支归属。

## 11. 证据

目录：`docs/verification/phase6a/`

- `test-results.json`
- `migration-verification.json`
- `openapi-summary.json`
- `compose-verification.json`
- `resource-cleanup.json`
- `ark-provider-calls.json`
- `ark-e2e-seedream-5.5-model-not-open.json`
- `ark-e2e-seedream-4.0-model-not-open.json`
- `ark-e2e-seedream-5.0-flash-model-not-open.json`
- `ark-agent-plan-success-verification.json`
- `ark-agent-plan-success.png`
- `browser-verification.json`
- 三档 PNG 截图
