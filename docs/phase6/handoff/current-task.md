# 第六阶段 A：媒体任务底座与火山方舟图片生成纵切

## 1. 定位与基线

第五阶段非媒体生产引擎已合并到远程 `main`：

- 合并提交：`2bdec57c7f477c3419aa8a61d8ad310e6a162f38`
- 本地新分支：`phase6/media-generation-foundation`
- 本地内容基线：`phase5/completeness-hardening` 提交 `699a24b`，Tree 与远程 `main` 一致
- Alembic 基线：`20261130_0023`
- 后端基线：89 passed
- 前端基线：27 tests / 183 modules
- OpenAPI 基线：242 paths / 359 operations

本批只完成“媒体任务底座 + 一个真实图片生成 Provider 纵切”，不得一次性实现完整视频和音频系统。

不得 reset、checkout、rebase、覆盖、commit、push、PR 或合并；由总控复核后发布。

## 2. 火山方舟 Provider

第一真实 Provider 固定为火山方舟 Ark API，ComfyUI 作为后续 Adapter 预留。

开始前必须：

1. 阅读火山方舟官方最新 API 文档，确认当前图片生成 endpoint、模型名、请求/响应结构和错误码。
2. 不复制 ArcReel、Toonflow 或其他仓库的 Provider 实现。
3. 不引入火山 SDK，除非官方 HTTP API 无法满足；优先使用现有 HTTP 客户端直接调用 API。
4. 不把真实 API Key 写入代码、测试、日志、数据库、截图、报告或 Git。

环境变量建议：

- `MEDIA_PROVIDER=ark`
- `ARK_API_BASE_URL=https://ark.cn-beijing.volces.com/api/v3`
- `ARK_API_KEY=`
- `ARK_IMAGE_MODEL=`
- `ARK_IMAGE_TIMEOUT_SECONDS=60`
- `ARK_IMAGE_MAX_OUTPUT_BYTES=...`

`.env.example` 只放占位值。本机 `.env` 由执行窗口检查是否已配置，只能验证是否存在，不能输出内容。

如果真实凭据缺失：

- 完成 Provider、任务、API、UI 和确定性测试。
- 真实 Ark E2E 状态必须标记 `BLOCKED_PROVIDER_CREDENTIALS`，不得伪造成功。
- 不得使用 `ALLOW_FAKE_COMFYUI` 或测试 Provider 冒充交付结果。

## 3. 数据模型

使用 PostgreSQL 作为唯一任务事实源，并复用现有 ProductionTask Worker 主干，不新增第二套队列。

建议新增：

- `media_generation_jobs`
- `media_generation_attempts`
- `media_generation_events`
- `media_provider_usage`
- `media_generation_outputs`

要求：

- Job 绑定 org/project、target type/id/version、PromptVersion、provider/model/capability snapshot。
- Job 保存 idempotency key、request digest、provider request id、状态和 revision。
- Attempt 保存提交时间、provider job/request id、HTTP 状态、错误分类、耗时、重试序号。
- Event 追加保存 queued/submitting/submitted/polling/downloading/committing/succeeded/failed/cancelled。
- Output 保存真实 Media ID、MIME、size、SHA-256、width/height、provider URL 元数据和 Artifact 关联。
- 关键关系使用独立表和同组织/同项目复合约束；不能把输入、输出、Prompt 或 Artifact 塞进大 JSON。
- 计费事实与业务任务关联，先记录用量/估算成本，不实现钱包或支付。

可复用现有：

- ProductionTask/Attempt/Event/lease
- PromptVersion/PromptAdapter
- MediaStoragePort
- ProductionArtifact/Version/Input
- production-worker

不得重复实现已有通用任务表。

## 4. Provider Port

新增统一 ImageProviderPort：

- `generate_image(command)` 返回规范化图片结果。
- Adapter import 阶段不读取 secrets。
- Client/SecretProvider 通过依赖注入。
- 请求超时、取消、错误分类和限流。
- 日志只记录 request id、模型、尺寸、耗时和状态，不打印完整 Prompt 或 Key。
- 结果 URL 必须来自 Provider 响应，不接受用户任意 URL。
- 下载 URL 和重定向需防止 SSRF、云元数据地址和非法 scheme。

Ark 错误至少分类：

- auth/quota/invalid_request/moderation/rate_limit
- connect_timeout 可重试
- 5xx 在“是否可能已提交”未知时不盲目重复生成
- 内容拒绝不原样重试
- 结果下载失败保留 provider 结果并允许仅重试下载

## 5. 图片生成任务

输入至少包括：

- project_id
- prompt_version_id
- target_type/target_id/target_version_id
- 当前项目 Asset/Shot 引用
- width/height 或 aspect ratio
- seed、数量（首批建议固定 1）
- provider/model
- 幂等键

流程：

1. 校验项目、组织/项目成员和 PromptVersion。
2. 校验 PromptVersion current/锁定/Adapter/目标 Scope。
3. 构造 capability snapshot、request digest 和成本估算。
4. 同一事务创建 MediaGenerationJob、Attempt、Event 和 ProductionTask。
5. production-worker 提交 Ark。
6. 立即保存 Provider 请求/任务 ID；重启优先恢复，不盲目重复提交。
7. 下载结果到 staging，验证 MIME、size、图片尺寸、SHA-256。
8. 原子提交 MediaAsset、Output、ArtifactVersion、ArtifactInput 和 Usage。
9. 业务 Task 成功；失败/取消/重试写真实事件。

## 6. API 与前端

API：

- 从 PromptVersion/Shot 发起图片生成。
- Job 列表、详情、Attempt、Event、Output。
- cancel、retry-download、retry（仅在确认 Provider 未收费或明确允许时）。
- Provider capability 和配置状态。
- Artifact/Media 结果读取。

前端：

- 项目级“AI 生成”入口，或在 Prompt/Shot 页面提供生成入口。
- 加载、错误、空状态、未配置 Provider 状态。
- 真实任务状态和 Attempt，不展示随机进度。
- 生成结果预览、尺寸、SHA-256、耗时、Provider、模型。
- 下载、关联到 Shot/Asset 和设为 Artifact current。
- 刷新和 Worker 重启后仍可读取。

## 7. 安全与成本

- 生产环境继续失败关闭，不接受客户端伪造身份。
- Provider 密钥不能进入数据库 JSON、Task payload 或前端。
- Prompt 可记录脱敏摘要；完整 Prompt 只通过受控业务表读取。
- 单项目并发生成上限、单日上限和单次最大输出大小配置化。
- Usage 至少记录图片数量、输入/输出 token（如 Provider 返回）、尺寸和执行耗时。
- Provider 成本未知时记录 `UNPRICED`，不得静默记 0。
- 下载响应限制字节、MIME、重定向和超时。

## 8. 测试

确定性测试：

- Provider 请求映射和响应解析。
- 401/402/403/429/5xx/timeout/内容拒绝分类。
- 幂等与并发，保证一次请求只创建一个业务 Job。
- 重启恢复、取消、超时、下载重试。
- 跨项目、锁定 Prompt、错误 Adapter、超限尺寸、超限输出拒绝。
- MIME/图片头验证和 SHA-256。
- Artifact Basis 与真实 Prompt/Shot/AssetVersion 关联。

真实 Ark E2E（凭据存在时必须执行）：

- 使用 `deepseek` 不能代替图片模型。
- 调用真实 Ark 图片模型，保存 request id、非密钥响应摘要、真实耗时和 usage。
- 下载并保存真实图片。
- 验证图片可打开、尺寸正确、SHA-256、Media/Output/Artifact 持久化。
- Worker 重启后结果仍可恢复。
- 失败/拒绝路径不能伪造图片。

前后端门禁：

- backend 根目录全仓 Ruff/format。
- 真实 PostgreSQL/Valkey 全量 pytest，模型凭据清空（真实 Ark E2E 单独执行）。
- 前端 lint/typecheck/test/build。
- 迁移回滚、数据保留、OpenAPI、Compose 六服务。
- 真实 Chrome 三档 1440x900、768x1024、390x844。
- 浏览器结束关闭 Chrome/Playwright、临时 Vite/后端，确认 `5174/8001` 无监听。

## 9. 明确不做

- 完整视频生成、视频轮询/续传（第六阶段 B）
- TTS、声音克隆、音效（第六阶段 C）
- ComfyUI 实际连接与 GPU 调度（后续批次）
- FFmpeg、时间线、字幕和成片合成
- Agent 自动批量消耗真实额度
- 订阅、积分、支付和钱包

## 10. 文档与完成边界

新增执行报告和 `docs/verification/phase6a/`，更新：

- README
- 开发进度
- 工作日志
- 开发决策记录
- 数据库设计
- API 规范
- 技术选型/组件清单
- 配置和本地开发指南

完成后停止，报告：

- 真实 Ark endpoint/model（不含 Key）
- 是否真实调用成功
- request id、usage、耗时
- 图片文件 hash/尺寸
- Job/Artifact/Media ID
- 迁移 head
- 测试与浏览器结果
- 资源关闭状态
- Git 状态

不得 commit、push、PR、合并或进入第六阶段 B；由总控独立复核。
