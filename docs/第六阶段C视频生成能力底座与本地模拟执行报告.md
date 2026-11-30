# 第六阶段 C：视频生成能力底座与本地模拟执行报告

## 1. 结论

- 执行日期：2026-12-01（Asia/Shanghai）
- 分支：`phase6/media-generation-foundation`
- HEAD：`699a24b60e0fc5772b37dc0240cb7be9b776403b`
- Alembic head：`20261201_0028`
- 结论：统一视频 Job/Attempt/Event/Output/Usage/Media/Artifact 底座、本地模拟 Provider、受控 API/UI、迁移和真实 Compose 持久化验收完成。
- 真实视频生成：**没有执行**。
- 真实视频费用：**没有产生**。
- 外部视频 Provider 网络请求：**0**；backend/production-worker 运行日志中的视频厂商域名命中为 0。
- 模拟视频不代表 Seedance、可灵、万相、Vidu、MiniMax、PixVerse 等任何真实模型能力、价格、速度或成功率。

## 2. 前置检查与保留

- 核实第六阶段 B 最终门禁、README、开发进度、工作日志、ADR-023、技术选型、数据库和 API 文档。
- 开始状态：分支 `phase6/media-generation-foundation`，HEAD `699a24b60e0fc5772b37dc0240cb7be9b776403b`，Alembic `20261130_0027`。
- 第六阶段 A/B 全部未提交成果保留；未 reset、checkout、rebase、stash pop 或删除用户文件。
- 开发库升级前备份 `.codex-local/phase6c-before-0028.dump`，7,104,248 bytes，SHA-256 `7f8b98a50ad92a8e73d9ed497e8264d786d463158f143eeb45d3ab566ede5316`。

## 3. 市场调研

官方来源、访问日期、候选评分和淘汰边界见 `docs/phase6c/视频模型市场调研.md`。本轮核验：

- 火山方舟 Seedance：官方“创建视频生成任务”文档，HTTP 200，确认文生/图生/首尾帧、duration/resolution/ratio/audio 等字段。
- 快手可灵：KlingAI 官方 Open Platform。
- 阿里 Wan / 通义万相：阿里云百炼 Model Studio 文生视频文档入口。
- Vidu：官方 API 文档。
- MiniMax / Hailuo：官方开放平台视频生成文档路由。
- PixVerse：Official API Platform。

真实视频候选全部保持：

- `enabled=false`
- `verification_status=UNVERIFIED`
- 没有真实模型调用、request id、视频结果、价格确认或 E2E。
- 但会作为只读目录出现在 `video-models` 和前端模型选择中，明确标记未开放/未验证/禁止外部调用。

## 4. 选型

### P0 未来候选

1. 火山方舟 Seedance 2.5：协议与本项目 Ark 任务/下载/错误分类边界最接近。
2. 快手可灵：国内短剧认知度高，正式开发者 API 存在。
3. 阿里 Wan 2.6：国内 Model Studio 入口和中文能力优先。

### P1 / 备用

- Vidu：首尾帧和参考主体专项。
- MiniMax / Hailuo：镜头动作与短片段。
- PixVerse：海外创意短片备用。

本阶段不启用任何真实候选。模拟模型为独立 Provider，不与真实厂商共用 provider_key。开启模拟时目录共 7 条，只有模拟项 `available=true`；关闭模拟时目录仍返回 6 条真实候选，`default_model_id=null`。

## 5. 数据与注册表

迁移 `20261201_0028`：

- `media_provider_models.media_type` 支持 `IMAGE / VIDEO`。
- 新增 `SIMULATED_ONLY` 验证状态与 `SIMULATED_NO_CHARGE` 价格状态。
- `media_project_image_models.media_type` 区分 IMAGE/VIDEO 项目默认。
- `media_generation_jobs` 增加 media type、generation mode、video count、duration、FPS、audio、首尾帧 Media。
- `media_generation_outputs` 增加 media type、duration、FPS、audio，并允许 `video/mp4 / video/webm`。
- `media_provider_usage` 增加 media type、generated_videos、duration、FPS、audio。
- 首尾帧 Media 使用同项目 Composite FK。

| Provider / Model | 类型 | 状态 | 价格 |
| --- | --- | --- | --- |
| `simulated_video / simulated-video-v1` | VIDEO | `SIMULATED_ONLY` | `SIMULATED_NO_CHARGE` |
| `ark / seedance-2.5` | VIDEO | DISABLED / UNVERIFIED | 未确认 |
| `kling / kling-video` | VIDEO | DISABLED / UNVERIFIED | 未确认 |
| `dashscope / wan2.6-video` | VIDEO | DISABLED / UNVERIFIED | 未确认 |
| `vidu / vidu-video` | VIDEO | DISABLED / UNVERIFIED | 未确认 |
| `minimax / minimax-hailuo-video` | VIDEO | DISABLED / UNVERIFIED | 未确认 |
| `pixverse / pixverse-video` | VIDEO | DISABLED / UNVERIFIED | 未确认 |

## 6. 模拟执行

### 6.1 开关

- 默认 `ENABLE_DEV_SIMULATED_VIDEO=false`。
- 只有 `APP_ENV=development/test` 且显式开启时，项目 video-models 才返回模拟模型。
- `APP_ENV=production` 在 Provider 选择前无条件返回 `SIMULATED_VIDEO_PRODUCTION_BLOCKED`。
- 关闭开关返回 `MEDIA_SIMULATED_VIDEO_DISABLED`，不创建任务。

### 6.2 固定 fixture

- 文件：`backend/app/fixtures/mdn-cc0-flower.mp4`
- 来源：https://interactive-examples.mdn.mozilla.net/media/cc0-videos/flower.mp4
- 许可证：CC0
- 参数：960×540、5.055 秒、30 FPS、含音轨、1,128,375 bytes
- SHA-256：`0cd83d944a6ca7822b4a8306cecc60a36e859b041f6702c6a1ad9ead78924451`
- 模拟 Worker 只读取仓内文件；不重新联网下载、不调用厂商 API、不伪造外部 request id。

## 7. 最新 Compose 真实持久化验收

### 7.1 文生视频

- Job：`0c9d8934-2cb8-4480-a07e-34bcd243c684`
- ProductionTask：`e2a1a864-d63f-4f57-8597-7e6ebf037580`
- 状态：`SIMULATED_SUCCEEDED`
- Attempt：1，669 ms
- Event：4
- Media：`133bc871-f05a-4bb5-9e1a-8ebbd23a0f82`
- Artifact：`b39fb762-5046-4732-954b-0b86a2e71859`
- ArtifactVersion：`3a5d759f-8710-4683-b222-f1933b543468`
- MIME/format：`video/mp4 / mp4`
- 尺寸/时长/FPS/音频：960×540、5,055 ms、30 FPS、含音轨
- size/SHA：1,128,375 bytes / `0cd83d94...`
- Provider request id、HTTP、真实 Token、真实 Provider cost：均为 null / 未伪造

数据库、Content API、Compose `media_data` 持久卷和证据文件 SHA-256 完全一致。浏览器 `<video>` `readyState=4`，duration `5.055` 秒。

### 7.2 首尾帧

- Job：`26b14c16-5af3-40d1-972c-0ea4bec9a7d0`
- 状态：`SIMULATED_SUCCEEDED`
- 首帧 Media：`1affd62d-2c5a-4c3c-9036-d087c7d44565`
- 尾帧 Media：`d5e94f85-821c-4949-bca4-8032aeeb228b`
- Output Media：`b184e87f-0f35-4c7d-813f-e974c78f4b7a`
- ArtifactVersion：`1c60dec3-631c-4fa1-8dda-f451bc831922`
- input_images：2

### 7.3 重启

重启 backend 和 production-worker 后：

- 两个 Compose Job 均保持 `SIMULATED_SUCCEEDED`。
- Attempt 均保持 1。
- Content API 均 HTTP 200，SHA 未变化。
- 模拟开关在 backend/worker 中均为 `true`。

## 8. API 与前端

新增：

- `GET /projects/{project_id}/media/video-models`
- `GET /projects/{project_id}/media/video-capabilities`
- `POST /projects/{project_id}/media/video-jobs`
- 视频 Job 详情、Attempt、Event、Output、Usage、cancel、retry

`video-models` 是完整 VIDEO 目录：

- 模拟开启：7 条；`simulated-video-v1` 可用且默认，6 个真实候选只读。
- 模拟关闭：6 条真实候选；全部 `available=false`，默认模型为空。
- 每条均返回 capability snapshot、verification、pricing、`available`、`simulation_only` 和 `unavailable_reason`。

客户端只提交受控 model_id 和参数；endpoint/provider/key/任意 Provider 参数无法注入。Job 创建冻结 Provider、模型、endpoint、能力、价格、模式、尺寸、时长、FPS、音频、数量、seed 和首尾帧 Media。

前端“AI 生成”页增加图片/视频分区：

- 图片区保持真实 Provider 语义。
- 视频区固定显示 `SIMULATED / 模拟任务 / 未调用真实视频 Provider / 不产生真实费用`。
- 页面顶部标题、浏览器 document title 均为“AI 图片与视频生成”。
- 页面展示 7 条视频目录，其中模拟项明确可用，Seedance 2.5、可灵、Wan 2.6、Vidu、MiniMax/Hailuo、PixVerse 全部以 `DISABLED / UNVERIFIED` 只读展示。
- 模型下拉包含 6 个禁用真实选项，标记“未开放/未验证/不可提交”；不可选择、不可提交。
- 速度优先/质量优先/手动模型入口保留未来扩展；当前单一模拟模型明确说明不会改变 fixture 或触发真实模型。
- 尺寸、时长、FPS、音频、数量、格式、seed 和首尾帧能力随模型快照联动。
- Job 详情显示真实 MP4、size、SHA、Media、Artifact、duration、FPS、音轨、Attempt、Usage、Event。
- 不显示随机进度、模拟 Token、虚构 request id 或占位成功视频。

## 9. 负向与恢复测试

视频专项 5 tests 覆盖：

- 文生视频成功、真实文件 bytes、Content API、Usage 和 Artifact。
- Worker 重启不重复 Attempt。
- 图生视频和首尾帧能力及 frame 校验。
- 模拟开启目录 7 条：模拟 available=true、6 个真实候选 available=false。
- 模拟关闭目录 6 条真实候选：全部只读，默认模型为空。
- 关闭 `ENABLE_DEV_SIMULATED_VIDEO` 后 fail-closed。
- `APP_ENV=production` 拒绝。
- unknown / disabled / unverified 真实视频模型拒绝。
- 伪造 endpoint/provider 返回 422。
- 尺寸、时长、FPS、音轨、数量、seed、格式越界拒绝。
- 同幂等键不同请求返回 409。
- 取消不产生 Output。
- fixture 参数不一致失败不产生 Output。
- 超时状态 `TIMED_OUT`，不转成功。
- 显式 retry 只在 `FAILED/TIMED_OUT` 可用。
- 模拟代码无 `httpx`，外部视频网络调用 0。

## 10. 迁移与质量门禁

- `0028 -> 0027 -> 0028`：通过。
- 独立空库 `upgrade head -> downgrade base -> upgrade head`：通过。
- `alembic check`：无新操作。
- 后端 Ruff check/format：通过。
- 视频专项：`5 passed`。
- 媒体专项：`21 passed`（图片 + 视频）。
- 后端全量：`110 passed in 133.38s`。
- 前端 lint、typecheck、27 tests、188 modules production build：通过；真实候选目录与禁用下拉已完成三档浏览器复验。
- OpenAPI：263 paths / 382 operations，video-models/video-jobs 均存在。
- Compose 六服务 healthy，`/api/v1/health/ready` 200。
- 浏览器 1440×900、768×1024、390×844：无横向溢出；console error 0；刷新恢复。
- 敏感信息扫描和 `git diff --check` 在最终门禁 JSON 中记录。

## 11. 已知问题与未完成项

1. 没有真实视频生成、厂商 request id、真实视频权限、价格和 E2E。
2. 真实 Seedance、可灵、Wan、Vidu、MiniMax、PixVerse Adapter 均未实现。
3. 模拟 fixture 固定为 960×540、5 秒、30 FPS、含音轨；这些不是业务可配置的通用视频能力。
4. 0028 downgrade 在存在 VIDEO Job 时主动拒绝，要求先备份并显式清理开发/测试视频证据；这是防止静默删除事实的限制，不是静态迁移缺陷。
5. 当前仍没有 ComfyUI、GPU、FFmpeg、TTS、自动剪辑、成片合成或计费。
6. 当前 Project Membership 仍是开发期边界，不是完整 RBAC/RLS。

## 12. 完成边界

本阶段完成的是“视频能力底座 + 明确标识的本地模拟验收”，不是真实视频商业化接入。真实视频下一阶段必须另行确认官方 API、许可证、账户权限、价格、内容政策、并发与真实 E2E。

未 commit、push、PR 或 merge，不进入第七阶段。

## 13. 证据索引

- `docs/phase6c/视频模型市场调研.md`
- `docs/verification/phase6c/compose-simulated-video-evidence.json`
- `docs/verification/phase6c/database-evidence.json`
- `docs/verification/phase6c/migration-verification.json`
- `docs/verification/phase6c/video-test-results.json`
- `docs/verification/phase6c/browser-verification.json`
- `docs/verification/phase6c/external-network-evidence.json`
- `docs/verification/phase6c/final-gates.json`
- `docs/verification/phase6c/video-models-*.png`
- `docs/verification/phase6c/video-catalog-*.png`
- `docs/verification/phase6c/video-detail-*.png`
- `docs/verification/phase6c/simulated-video-text.mp4`
