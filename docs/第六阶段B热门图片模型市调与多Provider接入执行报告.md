# 第六阶段 B：热门图片模型市调与多 Provider 接入执行报告

## 1. 状态

- 执行日期：2026-12-01（Asia/Shanghai）
- 分支：`phase6/media-generation-foundation`
- HEAD：`699a24b60e0fc5772b37dc0240cb7be9b776403b`
- Alembic head：`20261130_0027`
- 业务范围：图片模型调研、服务端注册、项目选择、Provider Factory、真实调用、Media/Artifact 持久化、API/UI、迁移和恢复。
- 资金/生产边界：不实现视频、TTS、ComfyUI、GPU、FFmpeg、分镜生产、钱包、套餐、支付或积分。
- 交付结论：真实可用的三张 Seedream 图片、Compose 持久卷图片、模型切换及历史恢复能力已完成；最终质量门禁通过。

## 2. 前置检查与保留

- 完整读取 `AGENTS.md`、README、开发进度、工作日志、交接包 V1、ADR-022、数据库/API/技术选型及第六阶段 A 报告。
- 当前工作树包含第六阶段 A 全部未提交成果，全部保留；未 reset、checkout、rebase、stash pop 或删除。
- `git pull --ff-only` 因当前分支没有 upstream 安全退出，未覆盖工作树。
- Compose 初始检查时已有 frontend/backend/postgres/redis/agent-worker/production-worker 六服务。
- `.env` 仅检查存在性和非明文配置状态，未读取或输出 Key。

## 3. 市场调研与选型

官方来源、访问日期、候选评分、淘汰原因以及模型字段核对详见：

- `docs/phase6b/图片模型市场调研.md`
- `docs/phase6b/模型实测对比.json`

### 3.1 入选

**P0 主力**

1. Ark `doubao-seedream-5.5`：角色近景、电影氛围、参考图和文字能力最佳，真实验证通过。
2. Ark `doubao-seedream-5.0-pro`：广角场景空间完整，真实验证通过。
3. Ark `doubao-seedream-5.0-flash`：速度和成本占优，继续作为已验证基线。

**P1 专项**

1. Google `gemini-nano-banana-2.1`：最多 14 张参考图、多轮编辑、4K、文字和 SynthID；中国大陆可用性未确认。
2. Alibaba `qwen-image-2.0-pro`：国内正式 API、中文复杂文字和生成/编辑融合；当前无真实凭据验证。

**备用**

- Black Forest Labs FLUX.2 Pro：官方异步 API、签名结果 URL、Output 可商用。
- Stability Stable Image Ultra：官方同步 API、8 credits/图。
- 阿里万相 2.6 T2I、腾讯混元生图极速版：国内低成本备选。
- OpenAI GPT Image 当前官方 OpenAPI 模型：正式 API存在，但官方价格页被网络侧 403，价格和国内可用性未确认。

**淘汰**

- Google Imagen：官方声明关闭。
- DALL·E 2/3、GPT Image 1：官方契约声明退役/关闭。
- 旧 SeedEdit：当前官方模型列表不再列为可调用模型，编辑由 Seedream 5.x 承担。
- 无正式 API、授权不清、社交/网页逆向接口：不纳入。

## 4. 数据模型与 API

### 4.1 注册模型

| 表 | 作用 |
| --- | --- |
| `media_provider_models` | 服务端全站目录；Provider、实际模型/操作、平台模型键、启停、验证、能力、价格状态、验证时间 |
| `media_project_image_models` | 项目启用/禁用与唯一默认模型 |
| `media_generation_jobs.provider_model_id` | 稳定目录追踪引用；历史事实仍由冻结快照决定 |

禁止项：

- 注册表不存 Key、Base URL、Authorization 或 secret ref。
- 客户端不能声明能力或提交任意 Provider 模型名。
- 禁用、未验证、未知或跨项目模型在调用 Provider 前拒绝。
- 同幂等键的模型/内容变化触发 `IDEMPOTENCY_KEY_REUSED`。
- 不自动 fallback 到其他收费模型。

### 4.2 API

- `GET /projects/{project_id}/media/image-models`
- `GET /projects/{project_id}/media/image-provider`
- `POST /projects/{project_id}/media/image-jobs`
- 既有 Job/Attempt/Event/Output/Usage/cancel/retry/retry-download API 保持兼容。

创建 Job 可使用受控 `model_id`；缺省使用项目默认模型。尺寸和格式由 capability snapshot 校验，Job 冻结 Provider、模型、endpoint、能力、价格和 request digest。

## 5. Provider 实现

### 5.1 统一边界

- `ImageProviderRegistry`/Factory 根据服务端 `provider_key` 选择 Adapter。
- Ark Adapter 继续调用 Agent Plan `https://ark.cn-beijing.volces.com/api/plan/v3/images/generations`。
- DashScope Qwen Adapter 调用业务空间专属 HTTPS URL。
- BFL Adapter 提交后校验官方主机 polling URL，轮询 Ready 并使用签名结果 URL。
- 腾讯混元 Adapter 使用官方 API 3.0 `TextToImageLite`，以 Python 标准库实现 TC3-HMAC-SHA256。
- Google/OpenAI/Stability 暂无本批 Adapter，目录保持禁用，不会错误进入可选项。

### 5.2 结果安全与恢复

- 结果 URL 只能来自 Provider 响应；HTTPS、公网 DNS、443/默认端口、逐跳重定向、MIME、size、图片头、宽高和 SHA-256 继续校验。
- 5xx/超时可能已提交时禁止盲目重提。
- Provider 已有 URL、但最终 Media/Artifact 提交失败时，只允许复用 URL 恢复下载和提交。
- Provider Result URL、request id、HTTP、耗时、错误、Usage、成本状态均持久化。
- `httpx` INFO 日志关闭，避免签名 URL 进入运行日志。

## 6. 真实模型调用

统一 Prompt、seed `20261201`、2048×2048；每模型 1 图。

| 模型 | Job | 成功 request id | HTTP | Provider 耗时 | Token | PNG 字节 | SHA-256 |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| Seedream 5.5 | `edde13cd-7e14-4c07-a4aa-539582b8e361` | `0217960560192857ff1d47f6d01f5c641c440c63128335fdea478` | 200 | 12,097 ms | 16,384 | 5,385,256 | `6e6b5de7880b8bad020a20cb299e52c3edfb8e43a266f8a16996328b0bb7a320` |
| Seedream 5.0 Pro | `98c6dea9-9ef6-4739-951f-34944d1ddad3` | `0217960562098900730b6660d857180baac0c56a1cd64487cd598` | 200 | 28,449 ms | 16,384 | 7,183,915 | `ec7981d7862915cf0311eae53579c2d401b4cabae4bda669fee070b97fc54fca` |
| Seedream 5.0 Flash | `ed573ad3-9fe1-44c4-bacf-eccca20e78d8` | `021796056239804ca1998c53fd4b023b15de25487e65f3294de25` | 200 | 16,681 ms | 16,384 | 6,634,036 | `2ff11809594f1141c02a5ce6847cece4babfbeb3e3e5e35e841d097886892f0d` |

所有 Usage 成本状态均为 `UNPRICED`。Content API 下载的三张 PNG 文件哈希均与 PostgreSQL/Output 一致。数据库实测事件数分别为：5.5 `13`、5.0 Pro `6`、5.0 Flash `6`；各 Job 均有 `1 Output / 1 Usage`。

持久化：

| 模型 | Media | ArtifactVersion |
| --- | --- | --- |
| 5.5 | `86a3cd9d-f907-40b6-9d85-ccc5d26ebd62` | `1c031822-33cd-402f-9d51-6c52633fcc97` |
| 5.0 Pro | `c7e0dccb-2d6c-4746-8845-03437dbe7fde` | `960e45b8-a4b6-49d8-940b-ae50abcb2694` |
| 5.0 Flash | `a896af3f-348c-42f7-a450-45acac3a9fe8` | `83668bf9-1c0a-4826-859d-fc31abb33e89` |
| Compose 持久新图 5.5 | `d5e94f85-821c-4949-bca4-8032aeeb228b` | `5110e574-8a78-41ae-b1b7-0987c8aa3f0b` |
| Compose Pro 中英文文字专项 | `1affd62d-2c5a-4c3c-9036-d087c7d44565` | `2b448d64-3c0f-448b-bc2d-de286e257dad` |

三模型共享稳定 Artifact `bd189998-b773-4e6e-ba05-abcb71c556a7` 的不同不可变版本，验证了 Artifact 复用修复。
- 最新 Compose backend + production-worker 新 Job `d29855ce-5437-4a67-b973-ea8cbc699ff0` 成功生成 5.5 PNG；文件写入 `/app/data/media/project/.../d5e94f85-...png`，Content API 与卷文件 SHA-256 均为 `65353c02...`，backend/worker 重启后仍可读。
- 三张历史 Media 的真实 PNG 从本机真实字节恢复至 Compose 持久卷；恢复后三张 Content API 均 200，SHA-256 与数据库一致。
- 为核实 Seedream 5.0 Pro 官方“原生多语种生成”能力，另做一次最小单图专项：Job `64948c96-2d40-4f19-8558-ca6e3e7a7943`，HTTP 200、52,558 ms、16,384 Token，生成 2048×2048 PNG，7,021,190 bytes，SHA-256 `8c8684d9bcc35eee10bf8379f21c94c4acf3d6d10ddd8cef26412b0e53d4023e`。图中“雨夜档案室”和“ARCHIVE 07”两行中英文清晰、笔画完整；数据库、Content API 和 Compose 持久卷摘要一致，重启后仍可读且 Attempt 仍为 1。

### 6.1 真实失败与恢复保留

- 5.5 第一次 Attempt 因本机进程旧 `ARK_API_KEY` 覆盖 `.env` 返回 HTTP 401；失败 request id 和耗时保留。清空进程覆盖后同一 Job 经明确人工重试成功。
- Pro 第一个 Job `f81ec40b-f9fb-42c5-ba2f-31d35b7eb974` 被残留旧 Compose Worker 按 flash 环境参数领取；虽 Provider 返回 200，但真实模型不符合 Pro 验收。该记录保留，另建 `98c6dea9...` 完成真实 Pro 调用。
- 首次最终提交还暴露稳定 Artifact 名称冲突 `uq_production_artifacts_target_name`；已改为按项目/类型/目标/名称复用 Artifact，再追加版本。

### 6.2 质量观察

- 5.5：近景皮肤、湿衣、灯光明暗和雨夜电影氛围最佳；推荐角色与主视觉。
- 5.0 Pro：广角构图、空间层次和道具陈列更好；推荐场景确立与宽景。
- 5.0 Flash：响应和价格更低，画面明显较暗；推荐草稿和成本敏感批量。

默认模型仍由项目绑定决定，当前配置保持 `doubao-seedream-5.0-flash`；不因调研推荐自动切到收费更高的模型。

## 7. 前端与浏览器

- 项目“AI 生成”页新增服务端模型列表、Provider、验证/价格、参考图/文字/透明能力。
- 切换 5.5 后画幅动态变为方形 2K、16:9、9:16。
- Job 列表与详情显示冻结的 Provider、模型、尺寸、Attempt、Usage、Event。
- 真实 PNG、SHA、Media、Artifact 和下载入口可读。
- 无随机进度、假 Token、占位成功图或自动 fallback。

浏览器验证：

| Viewport | client width | scroll width | 结果 |
| --- | ---: | ---: | --- |
| 1440×900 | 1425 | 1425 | 无横向溢出 |
| 768×1024 | 753 | 753 | 无横向溢出 |
| 390×844 | 375 | 375 | 无横向溢出 |

Compose `http://127.0.0.1:8080` 刷新后同一 9 个 Job、Pro 中英文真实图、SHA/Media/Artifact 仍可见；Provider-neutral 文案和 `selectedModel.endpoint_url` 均正确显示。console error 0，测试标签已关闭，用户原有浏览器保留。最新三档截图位于 `docs/verification/phase6b/`，文件名带 `-latest`。

## 8. 测试、迁移与运行

- 媒体专项：`16 passed in 10.79s`。
- 全量 pytest 最终复跑：`105 passed in 134.04s`。此前一轮曾为 `104 passed, 1 failed in 220.72s`；唯一失败是既有 1,000 项导出性能门禁曾耗时 38.04/60.02 秒超过原 30 秒阈值，保留该时间线，未修改阈值。
- Ruff check/format：通过。
- 前端 lint、typecheck、27 tests、188 modules production build：通过。
- `0027 -> 0026 -> 0027`、`0026 -> 0025 -> 0027`、空库全链迁移、`alembic check`：通过；0026 downgrade 使用 provider-neutral 约束。
- Compose `config --quiet`：通过。
- Compose 前端、后端、Production Worker 最新源码镜像构建成功；六服务 healthy，就绪接口和 OpenAPI HTTP 200。
- 真实调用使用最新 Compose backend + production-worker 和 `ai-shortdrama-saas_media_data` 持久卷；浏览器使用 Compose `8080`。
- 后端镜像固定安装 PyPI `uv==0.13.10`，移除构建阶段对 GHCR uv 镜像层的依赖；未改变 uv 版本。
- 最后一次重启 backend 与 production-worker 后，就绪接口 HTTP 200，Pro 文字专项 Job 保持 `SUCCEEDED`、Attempt 仍为 1，Content API 仍返回同 SHA。

## 9. 已知问题与未完成项

1. Google/OpenAI/Stability 未完成真实凭据验证，因此不得在 UI 启用；Google/OpenAI/Stability Adapter 尚未实现，目录保持 fail-closed。
2. 当前仍是开发期 Project Membership 边界，不是正式 RBAC/RLS。
3. Provider 价格和实际结算仍为 `UNPRICED`，未实现钱包、套餐、积分或账单。

## 10. 完成条件判断

- 市场调研、明确短名单、ADR、模型注册、项目选择、Provider Factory、真实三模型调用、Media/Artifact、负向测试、刷新恢复：完成。
- 全量测试、代码、真实 Provider、迁移、Compose 持久卷与浏览器门禁完成；历史失败保留。
- 不自动 commit、push、PR、merge，不进入第七阶段。

## 11. 证据索引

- `docs/phase6b/图片模型市场调研.md`
- `docs/phase6b/模型实测对比.json`
- `docs/verification/phase6b/model-evidence.json`
- `docs/verification/phase6b/database-evidence.json`
- `docs/verification/phase6b/compose-persistent-image-evidence.json`
- `docs/verification/phase6b/test-results.json`
- `docs/verification/phase6b/migration-verification.json`
- `docs/verification/phase6b/final-gates.json`
- `docs/verification/phase6b/browser-verification.json`
- `docs/verification/phase6b/image-models-*-latest.png`
- `docs/verification/phase6b/image-model-detail-*-latest.png`
- `docs/verification/phase6b/seedream-5-*.png`
- `docs/verification/phase6b/seedream-5-0-pro-text-rendering-2048.png`
