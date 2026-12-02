# AI 短剧创作 SaaS 平台

面向商业化运营的 AI 短剧创作平台。路线图第一至第三阶段、深色 UI/UX 基础与第四阶段 Agent 智能系统已合并 `main`。Agent 的 Session、Run、Step、Tool Invocation、Approval、Skill 版本和追加式 Event 以 PostgreSQL 为事实源，Model、Tool 与 MCP 均通过服务端边界接入。DeepSeek 真实模型端到端验收已完成并在本机保留真实审计记录；PR #5 已通过普通 merge commit 合并，PR CI 与合并后 `main` CI 均全绿。1C 已在隔离工作树把画布升级为真实 Agent 可读写、可审批的工作区，并保持 Workflow 与业务对象引用为底层事实源。

当前工作分支为 `phase-ui/creator-workspaces`（第 4B 批实现与 CI 触发修复提交 `167816d` 已推送，Actions run `46662190319` 全绿）：多入口创作与三工作空间交互改造第 1、2、3、4A 批已通过总控复核；第 4B 批实现、迁移、自动化、Compose、真实 Chrome 与真实 Ark 新生成→下载→采用→重启恢复闭环均已验证，技术验收完成。第 4C 批已接入负责人最新的四站制作台 UI，并在本机通过真实 PostgreSQL/Valkey、迁移回放、全量测试、前端构建和真实 Chrome 三档验收；真实外部视频 Provider 仍未开放。历史第六阶段发布分支 `phase6/media-generation-foundation-final` 已通过总控审核并推送；Production 在没有可信认证 Adapter 前失败关闭，该能力不是完整登录/RBAC/RLS。

第六阶段 A 已完成图片媒体任务底座、火山方舟 Ark/Agent Plan 图片 Provider、ProductionTask/Worker 纵切、受控下载、Media/Artifact/Usage 持久化 API 与“AI 生成”前端。Agent Plan 下的 `doubao-seedream-5.0-flash` 已完成真实成功纵切：HTTP 200、3,600 Token、11,692 ms Provider 耗时、真实 1280×720 PNG、Media/Artifact 原子提交、Worker 重启后无重复提交。早期普通 Ark endpoint 三个模型未开通的失败记录保留，系统仍未使用 Mock、DeepSeek 或占位图冒充结果。

第六阶段 B 已把单环境变量模型升级为服务端 `media_provider_models` 目录与项目级可用性绑定，并新增 Provider Registry/Factory、受控模型选择、禁用/未验证/跨项目 fail-closed 和 Job 能力快照。Agent Plan 的 Seedream 5.5、5.0 Pro、5.0 Flash 已完成真实成功对比；最新 Compose 持久卷和 Pro 中英文文字专项也已验证。

第六阶段 C 在不调用真实视频模型的前提下，把统一媒体 Job/Attempt/Event/Output/Usage 扩展到 `media_type=VIDEO`，支持文生视频、图生视频、首尾帧、画幅、时长、FPS、音轨、数量和 seed 能力字段。唯一可执行 Provider 为默认关闭的 `simulated_video`：只在开发/测试环境显式开启时读取仓内 CC0 MP4 fixture，状态固定为 `SIMULATED_SUCCEEDED / SIMULATED_NO_CHARGE`，不伪造外部 request id 或厂商结果。`APP_ENV=production` 无条件拒绝；Seedance、可灵、Wan、Vidu、MiniMax、PixVerse 等真实视频候选作为只读目录可见但全部 `available=false / DISABLED / UNVERIFIED`，不可提交。第六阶段已通过总控审核，实现提交 `2bc0c79` 已推送至 `phase6/media-generation-foundation-final`。

多入口创作第 1 批已在 `phase-ui/creator-workspaces` 完成：首页以“开始创作”按现有材料选择 AI 导演、标准制作台或无限画布，四种作品类型同级展示；项目一级导航收敛为“项目概览 / AI 导演 / 标准制作台 / 无限画布”。新增 `project_workspace_states` 薄状态表与 workspace-state API，只保存当前工作空间和真实业务对象引用，不复制任何业务正文。执行结果与浏览器证据见 `docs/phase-ui/batch1-execution-report.md`。

多入口创作第 2 批已完成视觉风格库与题材选择：四制作类型各 4 个可视化风格，题材、视觉特征和风格版本分层；风格卡包含 Web 压缩封面、完整预览和角色/场景/氛围参考，项目选择使用独立 `project_style_selections` 关系。3D 卡使用经人工分类核验的用户提供 3D 视觉样例，但不代表真实 3D 渲染已开放；全部样例仍标记 `USER_PROVIDED_PROTOTYPE_COMMERCIAL_CLEARANCE_PENDING`。当前迁移 `20261201_0030`、OpenAPI 267 paths / 388 operations，真实后端 `117 passed`、前端 11 文件 / 34 tests 和真实 Chrome 三档验收均通过。执行结果与素材授权边界见 `docs/phase-ui/batch2-execution-report.md` 和 `docs/phase-ui/style-assets-inventory.md`。

多入口创作第 3 批已完成标准制作台阶段式工作台：顶部持续显示项目、当前集、当前阶段和确定性下一动作；左侧提供八阶段导航与真实分集列表；中央显示当前阶段真实资料摘要、缺失项和下阶段入口；右侧绑定真实项目/剧本/分集/分镜/镜头/资产检查器与服务端 Scope AI 助手；底部读取真实 Task/Approval 信号。阶段使用 URL 深链和 workspace-state 刷新恢复，分集切换继续原子同步剧本并清理不兼容分镜/镜头。总控返工已将 Task 到阶段的影响收敛为媒体生成白名单，并把“制作待审批”和“AI 待审批”拆为独立入口。OpenAPI 仍为 267 paths / 388 operations；真实后端 `117 passed`、前端 12 文件 / 45 tests、真实 Chrome 29 项检查通过。执行结果和截图见 `docs/phase-ui/batch3-execution-report.md` 与 `docs/verification/phase-ui/batch3/`。

多入口创作第 4A 批已完成标准制作台任务型文本生成并通过总控返工复核：覆盖故事、资产、剧本、分集、分镜五个真实上下文入口，复用服务端 PydanticAI / `StructuredExtractionAdapter` 链路与既有版本 Use Case，新增 `text_generation_drafts` 与受 PostgreSQL 不可变触发器保护的 `text_generation_draft_revisions`（迁移 `20261201_0031`）。该批验收基线为 OpenAPI 275 paths / 396 operations、后端 `125 passed`、前端 13 文件 / 52 tests（220 modules build）、Compose 六服务 healthy 及真实 DeepSeek / Chrome 三档验收通过。执行报告与返工复核证据见 `docs/phase-ui/batch4a-execution-report.md` 与 `docs/verification/phase-ui/batch4a/revalidation/revalidation-evidence.json`。

多入口创作第 4B 批已完成对象上下文图片生成、候选采用/放弃链路与标准制作台完整图片生成工作台（新增双向迁移 `20261201_0032` 与 `media_candidate_adoptions` 表，参考用途复用 `prompt_reference_slots`，采用资产时同步写入未锁定 `AssetVersion` 的 `AssetMediaBinding`，支持轮询、取消、重试、下载重试、大图预览与业务跳转）。本机门禁为后端 `131 passed`、前端 14 文件 / 57 tests（226 modules）、OpenAPI 281 paths / 403 operations，六服务 healthy；真实 Chrome 已完成失败、重试、取消、历史真实候选采用/放弃与重启恢复，三档无横向溢出。验收中同时修复了并发首次读取 Story Bible 的真实 500。真实 Provider 门禁最终使用 `.env` 中的 Ark 凭据和 `doubao-seedream-5.0-flash` 完成新生成 1 张 1280×720 PNG、下载、`SCENE_REFERENCE` 采用和 backend/production-worker 重启恢复；先前鉴权失败由宿主机旧 `ARK_API_KEY` 覆盖导致。详情见 `docs/phase-ui/batch4b-execution-report.md` 与 `docs/verification/phase-ui/batch4b/live-ark-close-verification.json`。

多入口创作第 4C 批已完成标准制作台对象上下文视频生成：支持镜头与分镜、文生/图生/首尾帧、画幅/时长/FPS/音轨/数量/Seed 能力参数、持久化任务与候选、取消终态和失败重试；迁移 `20261201_0034` 扩展视频采用角色并新增 `target_video_bindings` 正式绑定表。最新工作区门禁为后端 `135 passed`、前端 16 文件 / 62 tests（230 modules）、OpenAPI 291 paths / 414 operations；真实 Chrome 1440×900 / 768×1024 / 390×844 完成页面提交、Worker 完成、播放/下载、刷新与 API/Worker 重启恢复。当前仅启用测试环境 `simulated_video`，固定 `SIMULATED_NO_CHARGE` 且禁止采用；Seedance、可灵、Wan、Vidu、MiniMax、PixVerse 仍全部 fail-closed。详情见 `docs/phase-ui/batch4c-execution-report.md` 与 `docs/verification/phase-ui/batch4c/browser-verification.json`。

当前交互体验收口已完成首页单主视觉、材料分流、AI 导演四步引导、制作台四站流水线、项目中置工作空间快捷导航、项目中性的黑白配色、作品概览优先、素材声音分类、风格选择重排、项目回收/恢复和回收箱批量清理。项目批量移除使用迁移 `20261201_0033` 的 `projects.recycle_purged_at` 关闭界面恢复入口，同时保留底层审计记录；无限画布改造按负责人要求留到最后。

画布 + Agent V1 1A 已完成节点业务投影、共享 Session、Run 上下文快照和受控 Canvas Tool。1B 把对象图片/视频生成接入检查器并完成 Task/Media 候选回流。1C 进一步打通真实 PydanticAI/DeepSeek Runtime：服务端只接受 Settings 中的模型配置，将项目、分集、画布 revision、选区业务状态、`@` 引用、Profile、Skill 与 Tool Scope 固化为 Run 清单；画布会话使用收敛后的 Tool Scope，真实完成当前镜头读取总结、角色/场景引用节点创建和画布自动整理。真实 Ark `doubao-seedream-5.0-flash` 单次请求已完成 1 张 1280×720 PNG 的生成、下载、候选回流和 `SHOT_FIRST_FRAME` 正式采用，并验证刷新、待审批与 backend/Agent/media Worker 重启恢复。当前门禁为后端 `141 passed`、前端 18 文件 / 72 tests、262 modules；真实外部视频 Provider 仍未接入，SIMULATED 结果不得作为正式成片。

## 当前能力

- 标准制作台“AI 生成”：故事方向卡、人物角色卡、分集大纲、剧本草稿、分镜拆解、连贯性检查、局部改写建议；候选草稿与不可变修订持久化，支持预览、diff、局部修改、重新生成、接受/放弃、刷新恢复与下游影响；接受只经现有版本 Use Case 创建正式业务版本；分镜拆解/连贯性/局部改写当前为预览模式。

- 项目创建、编辑、状态、封面、删除和完整资料详情。
- 多入口“开始创作”、四种作品类型、四个项目一级工作空间和刷新后可恢复的当前集/剧本/画布上下文。
- 四制作类型可视化风格库、题材/标签筛选、完整样例预览、项目级稳定风格选择和刷新持久化。
- 标准制作台八阶段连续工作台、真实阶段状态/缺失项/下一动作、当前集导航、对象检查器、服务端 Scope AI 上下文和真实任务/审批底部条。
- 项目剧本基础编辑与不可变版本记录。
- 多分集创建、正文、状态、排序和删除。
- 角色、场景、道具结构性档案与分集多对多关联。
- 图片、视频、音频、文档和 ZIP 素材上传、预览、删除及分集关联。
- 多工作流创建、编辑、删除和复制；项目归属、分页画布读取、乐观并发与幂等保存。
- 官方 `@xyflow/vue` 无限画布、节点搜索和分类、右键菜单、多选、复制粘贴、撤销重做、自动保存和手动保存。
- 画布 + Agent V1 第一批判定返工：单一视口工作台、深色 Token、当前/其他画布节点与项目媒体 `@`、共享 Session、受控节点输出读取、审批创建/定位与切换前保存；待总控复核。
- 统一节点注册、业务引用、参数 Schema、端口类型、连接校验、循环策略和结构校验。
- 节点布局与节点配置独立持久化；1,000 节点和 1,000 边保存、读取与恢复门禁。
- 不可变工作流版本、版本说明、恢复记录和恢复后业务引用重新校验。
- Agent Definition/Profile 版本、项目 Session、自然语言任务和持久 Run/Step。
- 模型 Runtime Adapter、服务端 Tool Registry、Policy Gate 和持久人工审批。
- 三个版本化创作 Skill；只按需加载名称、摘要、正文和必要 references。
- 独立 `agent-worker`、PostgreSQL lease/心跳、恢复、取消、超时和最大尝试控制。
- 真实 Tool Manifest 包括业务读取、剧本/分集/角色写入、Canvas Command 引用节点、画布节点输出读取和受控布局写操作。
- 最小出站 MCP Client：工具发现、调用、超时和断开由独立 Worker 处理，结果按不可信内容返回。
- Agent SSE 事件、深色 Agent 工作区和 AI 运行中心。
- 第五阶段第二批 ProjectProductionProfile、Production Task/Attempt/Event、幂等与 lease 骨架。
- 第五阶段第三批 SourceDocument/SourceVersion、Story Bible、Character Bible/Relationship、Episode Outline 和 Structured Script。
- 第五阶段第四批 A AssetVersion、类型版本详情、Alias、Media Binding、Variant、CharacterState/Outfit 和旧资产兼容。
- 第五阶段第四批 B 真人表演/造型/场景/机位/笔记、2D Style Bible/角色设计/三视图/表情动作/服装/场景道具/Timeline 和动态漫 Panel。
- 第五阶段第五批戏剧 Scene、StoryEvent/知情状态、Shot、Storyboard 和 MotionComicSequence 编排。
- 第五阶段第六批 PromptVersion、ReviewDecision/独立锁、ContinuityIssue、Artifact/Basis 和两层以上 stale 传播。
- 第五阶段第七批独立 `production-worker`、四类真实非媒体 Executor、PostgreSQL claim/lease/heartbeat/timeout/cancel/retry/checkpoint。
- 项目级制作任务工作台、依赖/blocker、可恢复 Event SSE 和只读 Canvas Task 投影。
- 第五阶段补充完善：四种制作类型创建与受控转换、Organization/Project Membership、Production 认证失败关闭。
- 真实 DeepSeek 剧本解析/连续性草稿、人工确认写入；StoryBible/CharacterBible/Relationship/Outline/StructuredScript Agent Tool 纵深。
- PromptAdapter、动态漫气泡/裁切/图层/局部动作、Shot 复制/拆分/合并、故事板/表格双视图和 StructuredScript diff。
- 指定 Scene/角色/对白局部重写：真实模型只生成 Draft，确认后经既有 Use Case 创建不可变版本；锁定版本、跨项目、无效目标、幂等和 current 冲突均拒绝。
- 第六阶段 A：ImageProviderPort/Ark Adapter、图片 Job/Attempt/Event/Output/Usage、ProductionTask Worker 图片 Executor、SSRF 与图片头校验、Media/Artifact 原子提交和项目“AI 生成”页面。
- 第六阶段 B：模型注册表、项目模型绑定、Provider Factory、Ark/DashScope/BFL/Tencent Adapter、动态画幅与格式、模型快照和安全下载提交；三模型真实竞品对比完成。
- 第六阶段 C：统一 VIDEO 媒体参数、视频模型能力目录、模拟视频 Worker、真实文件字节/SHA/时长/FPS/音轨、取消/失败/超时/恢复和图片/视频统一页面。
- OrganizationMembership 与 ProjectMembership 同时进入项目列表、项目访问、成员添加及 Agent/Worker 授权链；`DISABLED` 成员无法靠另一层 membership 绕过。
- PostgreSQL 业务事实源、Alembic 双向迁移、统一错误和 OpenAPI。
- 本地 Storage Adapter 持久卷；可替换为未来 S3 兼容对象存储。

## 目录

```text
ai-shortdrama-saas/
├── AGENTS.md
├── README.md
├── docker-compose.yml
├── .github/workflows/ci.yml
├── .gitignore
├── .env.example
├── .gitattributes
├── docs/
├── frontend/          # Vue 3 + TypeScript + pnpm
├── backend/           # FastAPI + SQLAlchemy + Alembic + uv
├── scripts/           # 工具脚本
├── workflows/
├── infrastructure/
└── tests/
```

## 本地启动

依赖安装：

```powershell
Set-Location frontend
pnpm install --frozen-lockfile
Set-Location ../backend
uv sync --frozen --dev
```

Compose 启动：

```powershell
Set-Location ..
docker compose up --build
```

服务地址：

- 前端：`http://127.0.0.1:8080`
- API：`http://127.0.0.1:8000/api/v1`
- OpenAPI：`http://127.0.0.1:8000/api/docs`
- 就绪检查：`http://127.0.0.1:8000/api/v1/health/ready`

本机开发也可分别启动：

```powershell
docker compose up -d postgres redis

# 终端 1：API
Set-Location backend
uv run alembic upgrade head
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000

# 终端 2：Agent Worker
Set-Location backend
uv run python -m app.agent.worker

# 终端 3：前端
Set-Location frontend
pnpm dev --host 127.0.0.1

# 终端 4：Production Task Worker
Set-Location ../backend
uv run python -m app.production_worker
```

Windows 详细步骤见 [Windows 本地开发指南](docs/Windows本地开发指南.md)。

真实模型凭据只通过环境变量或密钥系统注入：

```powershell
$env:AGENT_PROVIDER="deepseek"
$env:AGENT_MODEL="deepseek-flash"
$env:AGENT_BASE_URL="https://api.deepseek.com"
$env:AGENT_API_KEY="<从密钥系统注入>"
$env:AGENT_THINKING_ENABLED="false"
```

火山方舟 Ark/Agent Plan 图片 Provider 配置（Agent Plan 是访问入口，模型名仍按实际可用模型或 Endpoint ID 填写，源码不硬编码）：

```powershell
$env:MEDIA_PROVIDER="ark"
# Agent Plan 使用 /api/plan/v3；标准 Ark 使用 /api/v3。
$env:ARK_API_BASE_URL="https://ark.cn-beijing.volces.com/api/plan/v3"
$env:ARK_API_KEY="<从密钥系统注入>"
$env:ARK_IMAGE_MODEL="doubao-seedream-5.0-flash"
$env:ARK_IMAGE_TIMEOUT_SECONDS="60"
$env:ARK_IMAGE_MAX_OUTPUT_BYTES="52428800"
```

模型目录默认键与新增 Provider 凭据均只通过环境变量或密钥系统注入：

```powershell
$env:MEDIA_DEFAULT_IMAGE_MODEL_KEY="doubao-seedream-5.0-flash"
$env:DASHSCOPE_API_BASE_URL="<业务空间专属 HTTPS Base URL>"
$env:DASHSCOPE_API_KEY="<从密钥系统注入>"
$env:BFL_API_KEY="<从密钥系统注入>"
$env:TENCENTCLOUD_SECRET_ID="<从密钥系统注入>"
$env:TENCENTCLOUD_SECRET_KEY="<从密钥系统注入>"
```

后端 pytest 强制使用独立 `TEST_DATABASE_URL` 与 `TEST_REDIS_URL`。数据库名必须包含 `_test`，且不能与 `DATABASE_URL` 相同；pytest 会自动迁移测试库、清空模型凭据，并在成功或失败后取消遗留 Run、撤销 lease 和软删除测试项目。真实 `agent-worker` 可以保持运行，不需要人工停止。

## 开始开发前

1. 阅读 `AGENTS.md` 和 `docs/` 中与任务相关的文档。
2. 执行 `git pull --ff-only`，确认本地没有遗漏的远端修改。
3. 复制 `.env.example` 为 `.env`，仅在本地填写真实配置。
4. 修改前检查现有目录和工作区状态，避免覆盖未提交内容。
5. 完成功能后执行必要测试，并同步更新开发进度和重要技术决策。
6. 每次开发结束前追加工作日志，提交并推送到 GitHub，确保每项工作都可追溯。

## 文档索引

- [产品需求文档](docs/产品需求文档.md)
- [系统架构设计](docs/系统架构设计.md)
- [技术选型](docs/技术选型.md)
- [数据库设计](docs/数据库设计.md)
- [API 接口规范](docs/API接口规范.md)
- [开发进度](docs/开发进度.md)
- [第五阶段开发总进度与任务追踪](docs/第五阶段开发进度与任务追踪.md)
- [工作日志](docs/工作日志.md)
- [开发决策记录](docs/开发决策记录.md)
- [开源组件实际采用清单](docs/开源组件实际采用清单.md)
- [Windows 本地开发指南](docs/Windows本地开发指南.md)
- [工程底座搭建执行报告](docs/工程底座搭建执行报告.md)
- [第六阶段 AI 短剧创作工作台执行报告](docs/第六阶段AI短剧创作工作台执行报告.md)
- [第三阶段无限画布与节点工作流执行报告](docs/第三阶段无限画布与节点工作流执行报告.md)
- [第四阶段 Agent 智能系统执行报告](docs/第四阶段Agent智能系统执行报告.md)
- [UI/UX 升级阶段规划](docs/UIUX升级阶段规划.md)
- [短剧制作平台交互调研与工作台调整建议](docs/短剧制作平台交互调研与工作台调整建议.md)
- [第六阶段整体产品体验深度调研与重构报告](docs/第六阶段整体产品体验深度调研与重构报告-2026-12-01.md)
- [交互改造第 1 批执行报告](docs/phase-ui/batch1-execution-report.md)
- [交互改造第 2 批执行报告](docs/phase-ui/batch2-execution-report.md)
- [交互改造第 3 批执行报告](docs/phase-ui/batch3-execution-report.md)
- [交互改造第 4A 批执行报告](docs/phase-ui/batch4a-execution-report.md)
- [交互改造第 4A 批返工复核证据](docs/verification/phase-ui/batch4a/revalidation/revalidation-evidence.json)
- [交互改造第 4B 批执行报告](docs/phase-ui/batch4b-execution-report.md)
- [交互改造第 4C 批执行报告](docs/phase-ui/batch4c-execution-report.md)
- [交互改造第 4C 批浏览器证据](docs/verification/phase-ui/batch4c/browser-verification.json)
- [交互改造第 4B 批初始验证记录](docs/verification/phase-ui/batch4b/test-results.json)
- [交互改造第 4B 批真实 Ark 单图闭环证据](docs/verification/phase-ui/batch4b/live-ark-close-verification.json)
- [交互改造第 4B 批浏览器证据](docs/verification/phase-ui/batch4b/local-browser-verification.json)
- [第 2 批视觉风格素材与授权清单](docs/phase-ui/style-assets-inventory.md)
- [V1 工作区交互参考清单](docs/V1工作区交互参考清单.md)
- [V1 工作区信息架构审计](docs/V1工作区信息架构审计.md)
- [V1 工作区交互线框评审](docs/V1工作区交互线框评审.md)
- [V1 工作区交互线框（设计预览）](docs/prototypes/v1-workspace-wireframe.html)
- [V1 工作区正式实现执行报告](docs/V1工作区正式实现执行报告.md)
- [设计系统开发说明](docs/design-system/README.md)
- [视觉方向与原则](docs/design-system/01-视觉方向与原则.md)
- [设计 Token](docs/design-system/02-设计Token.md)
- [基础组件](docs/design-system/03-基础组件.md)
- [工作台布局](docs/design-system/04-工作台布局.md)
- [交互与无障碍](docs/design-system/05-交互与无障碍.md)
- [响应式规则](docs/design-system/06-响应式规则.md)
- [UI/UX 设计基础执行报告](docs/UIUX设计基础执行报告.md)
- [双电脑协同开发规范](docs/双电脑协同开发规范.md)
- [家庭电脑接入指南](docs/家庭电脑接入指南.md)
- [双电脑协同开发环境搭建任务书](docs/双电脑协同开发环境搭建任务书.md)
- [交接包 V1 文档索引](docs/交接包V1-文档索引.md)
- [交接包 V1 差异与待确认项](docs/交接包V1-差异与待确认.md)
- [项目初始化执行报告](docs/项目初始化执行报告-2026-11-28.md)
- [项目完整开发路线图（DOCX）](docs/项目完整开发路线图.docx)
- [项目完整开发路线图（Markdown）](docs/项目完整开发路线图.md)
- [Toonflow 源码审计总览](docs/audits/Toonflow/00-审计总览.md)
- [ArcReel 源码审计总览](docs/audits/ArcReel/00-审计总览.md)
- [融合架构 V2 总览](docs/architecture-v2/00-融合设计总览.md)
- [开源组件选型与集成清单](docs/architecture-v2/19-开源组件选型与集成清单.md)
- [融合架构待确认问题](docs/architecture-v2/18-待负责人确认的问题.md)

### 画布 + Agent V1 文档

- [画布 + Agent V1 实施任务书](docs/phase-ui/canvas-agent-v1-task.md)
- [画布 + Agent V1 第一批执行报告](docs/phase-ui/canvas-agent-v1-batch1-execution-report.md)
- [画布 + Agent V1 1B 执行报告](docs/phase-ui/canvas-agent-v1-batch1b-execution-report.md)
- [画布 + Agent V1 1C 执行报告](docs/phase-ui/canvas-agent-v1-batch1c-execution-report.md)

## 当前阶段

UI/UX 基础已通过 PR #4 合并到 `main`，并从合并后的 `main` 创建 `phase4/agent-system`。第四阶段已经完成数据库、Agent Runtime/Worker、Tool/Skill/Policy/Approval、最小出站 MCP、API、SSE 和深色前端开发，并完成无模型凭据条件下的自动化、Compose、MCP 和浏览器验证。

第四阶段真实端到端已通过：DeepSeek `deepseek-flash` 在正式 Worker 中创建 1 个剧本、3 个分集和 3 个角色，并通过 Canvas Command Service 创建真实业务引用节点；审批、拒绝、取消、跨项目、SSE、Worker 重启和刷新恢复均验证通过。执行报告和验收 JSON 已更新为“通过”。

第四阶段通过 [PR #5](https://github.com/tiansiyuan520-coder/ai-shortdrama-saas/pull/5) 普通 merge commit `0e9a0c8301e784f1afaeec8ec5a555a4f7cd04b4` 合并到 `main`。PR CI run `46257276039` 和合并后 `main` CI run `46257413290` 的 Frontend、Backend、Compose configuration 三项均成功。第四阶段已封板。

V1 工作区线框 A/B 与交互基线已获项目负责人确认，并通过 [PR #6](https://github.com/tiansiyuan520-coder/ai-shortdrama-saas/pull/6) 普通 merge commit `2128902e5e6f5dce739cb9adfc6262ba7b990529` 合并到 `main`。PR CI run `46270425084` 和合并后 `main` CI run `46270593147` 的 Frontend、Backend、Compose configuration 三项均成功。本次只合并设计、评审和截图材料，未修改业务代码、API、数据库、Agent 状态机或工作流数据模型；正式 V1 页面、对象级 Agent 上下文和第五阶段生产引擎仍未开始。

V1 工作区第一轮产品化前端已完成五组项目导航、当前集与下一动作概览、Agent 业务化文案和审批/结果展示，并通过 [PR #7](https://github.com/tiansiyuan520-coder/ai-shortdrama-saas/pull/7) 普通 merge commit `a2ef903a33f3838db6fa80e6a1a9f239ad266976` 合并到 `main`。分支 CI `46277666300`、PR CI `46278181787` 和合并后 `main` CI `46278345388` 的 Frontend、Backend、Compose configuration 三项均成功。阶段分支保留，等待项目负责人最终验收。

第五阶段第一批已基于 `e683211cca32252406a18b017fc85175723bf5a4` 完成源码审计与架构设计，并完成负责人指出的文档一致性修订：内容模式只使用 `projects.project_type` 物理列，Profile 不重复保存；current 只由稳定父对象 `current_version_id` 表示；Phase 5 Task 使用 PostgreSQL Task/Attempt/Event/lease/polling，不引入 Outbox。审计结论建议采用统一 Asset 主干、结构化剧本增量兼容、Artifact Basis、项目级任务中心和两个单集低成本纵切；完整 3D 动漫、PDF/DOCX/OCR、ComfyUI/GPU 和正式多租户保持 HOLD，等待项目负责人确认。

第五阶段审计通过 [PR #8](https://github.com/tiansiyuan520-coder/ai-shortdrama-saas/pull/8) 普通 merge commit `d2295165e40549b3a3fd7137f6e72cd90e42da26` 合并到 `main`。审计提交为 `04e2d535a4d41dd54283e341c8c41576545069d8`；PR CI run `46282253760` 和合并后 `main` CI run `46282380101` 的 Frontend、Backend、Compose configuration 三个 job 均成功。阶段分支保留。本 PR 只含文档，未修改业务代码、数据库、迁移、CI、Compose 或依赖。

第五阶段第二批已在 `phase5/production-foundation` 完成数据底座及负责人复审修复：ProjectProductionProfile、内容模式兼容、版本摘要工具、Production Task/Attempt/Dependency/Event、Agent Run/Task Link、Task lease/claim 骨架、泛型 target 白名单和项目作用域收紧。新增迁移 `20261130_0006`、`20261130_0007`、`20261130_0008`，当前 head 为 `20261130_0008`。普通 HTTP Task 固定服务端 `USER + QUEUED`；Profile null、RUNNING Attempt 取消和同组织/同项目复合约束已完成重新验收。本批未开放任务页面，不包含 Outbox、DBOS、媒体、ComfyUI/GPU、真实模型调用或第三批业务，负责人复核通过，等待第五阶段末统一推送。

第五阶段第三批已完成故事、源文与结构化剧本底座：IDEA/纯文本/Markdown SourceVersion 与 Anchor、Story Bible、Character Bible、Character Relationship、Episode Outline、Legacy Script 与 Structured Script 不可变版本，以及对应真实 CRUD 页面。新增迁移 `20261130_0009`、`20261130_0010`。本批未调用真实模型。

第五阶段第四批 A 已完成版本化资产与连续性核心：统一 AssetVersion 和 Character/Scene/Prop 类型版本详情、Alias、版本媒体绑定、Variant、CharacterState/Outfit、旧资产 API/页面兼容和资产详情页。新增迁移 `20261130_0011`、`20261130_0012`、`20261130_0013`。

第五阶段第四批 B 已完成真人/2D 动漫专业资产体系：LIVE_ACTION 角色表演、服装、场景制作、Camera Setup、表演笔记和专业媒体引用；ANIME_2D Style Bible、角色设计、三视图、表情、姿势、动作/关键帧、服装、场景层、道具、Timeline/Track/Event；MOTION_COMIC Panel 设计资料。新增迁移 `20261130_0014`。

第五阶段第五批已完成戏剧 Scene、StoryEvent/知情状态、Shot、Storyboard 和 MotionComicSequence：复用 StructuredScript/ScriptLine、AssetVersion/Variant/CharacterState、第四批 MotionComicPanel 与真实媒体；新增迁移 `20261130_0015`，当前 head 为 `20261130_0015`。22 张新表使用稳定父对象 + 不可变版本、项目/分集复合约束、完整排序集合和数据库不可变触发器。前端新增“分镜工作台”。本批未实现 Prompt/Review/Artifact/stale、Task Worker、Agent Tool、导出、真实生成、ComfyUI/GPU、FFmpeg、3D 或计费。

第五阶段第六批已完成 PromptVersion、服务端摘要审核、独立版本锁、ContinuityIssue、Artifact/Basis 和多层 stale 传播；新增迁移 `20261130_0016`，当前 head 为 `20261130_0016`。17 张新表使用稳定对象 current、不可变版本/证据/事件和数据库审核/锁校验触发器；StructuredScript/Asset/Variant/State/Outfit/Scene/Shot/Storyboard/Prompt/Artifact 的锁定内容统一返回 `409 CONTENT_LOCKED`。前端新增“制作审核”工作台。真实 PostgreSQL 全量测试 `70 passed`，OpenAPI 207 paths / 318 operations；真实 Chrome 验证四层 STALE、幂等传播、受控恢复 CURRENT、锁和 Issue 持久化。本批未进入 Task Worker、Agent Tool、导出或真实生成。

第五阶段第七批已完成独立 `production-worker`、四类真实非媒体 Executor、PostgreSQL claim/lease/heartbeat/timeout/cancel/retry/checkpoint、依赖与 blocker、项目任务 API/UI、可恢复 SSE 和只读 Canvas Task 投影；新增迁移 `20261130_0017`，当前 head 为 `20261130_0017`，新增 `production_task_blockers`、`production_task_checkpoints` 并补齐 Task 运行限制/摘要字段。真实 PostgreSQL 全量测试 `74 passed`，前端 27 tests / 174 modules，OpenAPI 215 paths / 327 operations；真实 Chrome 19 张证据截图覆盖 RUNNING、BLOCKED、SUCCEEDED、CANCELLED、retry 和 Canvas 投影。本批不包含 Agent 生产 Tool、导出或真实媒体生成。

第五阶段第八批已完成四个工作模式、受控 Agent 生产 Tool、真实审批与业务链接、动态漫 Panel/Sequence 最小 Tool、3D 不可用门禁，以及真人/2D 动漫两个非媒体单集纵切。Tool Registry 共 20 个 Tool；所有写 Tool 强制人工审批和服务端项目 Scope，副作用只经既有 Application Use Case。新增迁移 `20261130_0018` 至 `20261130_0020`，当前 head 为 `20261130_0020`：新增 Session 上下文和 Invocation 业务链接，扩展 `MOTION_SEQUENCE` 链接类型，并将业务链接复合外键绑定到同组织/项目 Agent Run。真实 DeepSeek `deepseek-flash` 完成 LIVE_ACTION `78,410/5,188` Token、6 次审批、15 条业务链接和 3 个成功后端 Task；ANIME_2D 完成 `93,173/6,348` Token、7 次审批、19 条业务链接和 3 个成功后端 Task。ANIME_3D 真实模型正确拒绝写 Tool，业务链接为 0。真实 PostgreSQL/Valkey 全量测试 `79 passed`，前端 27 tests / 174 modules，OpenAPI 216 paths / 328 operations；12 张三档截图哈希全部唯一，Chrome/Chromium/Edge 进程 0，`5174/8001` 无监听。本批不包含真实媒体生成、3D 生产、导出、计费或第九批能力。

第五阶段第九批已完成版本化项目导出与最终硬化：稳定 Export、不可变 Version、有序 Item、规范 manifest、真实 ZIP、MediaStoragePort 持久化、CRC/hash/路径/大小/压缩比复验、manifest/ZIP 下载、版本激活、并发幂等和媒体删除保护。新增迁移 `20261130_0021`，当前 Alembic head 为 `20261130_0021`；SQLAlchemy metadata 155 张表。真实 PostgreSQL 完成 1,000 项导出，ZIP 1,001 个条目（含 manifest），门槛内完成并记录耗时、峰值内存和 SHA-256；全部迁移在空库执行 `upgrade head → downgrade base → upgrade head`，开发备份回放 152 张既有表、51,394 行 mismatch 0。真实 Chrome 三档完成创建、完整性验证、manifest/ZIP 下载和刷新恢复，9 张截图哈希全部唯一。真实 PostgreSQL/Valkey 全量 `83 passed`，前端 27 tests / 179 modules，OpenAPI 225 paths / 339 operations；Compose 六服务健康，Agent Worker 与 production-worker 保持运行，浏览器进程 0，`5174/8001` 无监听。阶段分支仍不 commit、push、PR 或合并，等待总控最终复核。

第五阶段补充完善已在 `phase5/completeness-hardening` 完成返工验收：四制作类型受控转换、Organization/Project Membership 双层授权、Production fail-closed、DeepSeek 解析/连续性/局部重写草稿确认、31 个 Agent Tool、PromptAdapter、动态漫独立结构、Shot 编辑和 StructuredScript diff。迁移 `20261130_0022` 新增 8 表，`20261130_0023` 新增局部重写 Draft 表，metadata 164；后端 `89 passed in 103.80s`，前端 27 tests / 183 modules，OpenAPI 242 paths / 359 operations；真实 `deepseek-flash` 局部重写 `864/115` Token 并确认生成第 2 个不可变版本，diff 返回真实 `Shot=1 / Prompt=1 / Artifact=1 / 下游=1`；24 张三档截图哈希唯一。当前等待总控复核，不 commit、push、PR 或 merge。

### 第五阶段文档

- [第五阶段生产引擎审计与架构设计报告](docs/第五阶段生产引擎审计与架构设计报告.md)
- [第五阶段生产引擎数据模型与迁移设计](docs/第五阶段生产引擎数据模型与迁移设计.md)
- [第五阶段生产引擎分批实施计划](docs/第五阶段生产引擎分批实施计划.md)
- [第五阶段待负责人确认问题](docs/第五阶段待负责人确认问题.md)
- [第五阶段第二批数据底座与契约执行报告](docs/第五阶段第二批数据底座与契约执行报告.md)
- [第五阶段第三批故事源文与结构化剧本执行报告](docs/第五阶段第三批故事源文与结构化剧本执行报告.md)
- [第五阶段第四批 A 版本化资产与连续性核心执行报告](docs/第五阶段第四批A版本化资产与连续性核心执行报告.md)
- [第五阶段第四批 B 真人 2D 动漫专业资产体系执行报告](docs/第五阶段第四批B真人2D动漫专业资产体系执行报告.md)
- [第五阶段第五批场景事件镜头分镜执行报告](docs/第五阶段第五批场景事件镜头分镜执行报告.md)
- [第五阶段第六批 Prompt 审核失效传播执行报告](docs/第五阶段第六批Prompt审核失效传播执行报告.md)
- [第五阶段第七批 Task Worker 与任务工作台执行报告](docs/第五阶段第七批TaskWorker与任务工作台执行报告.md)
- [第五阶段第八批 Agent Tool 与单集纵切执行报告](docs/第五阶段第八批AgentTool与单集纵切执行报告.md)
- [第五阶段第九批导出硬化与封板执行报告](docs/第五阶段第九批导出硬化与封板执行报告.md)
- [第五阶段补充完善生产闭环补齐执行报告](docs/第五阶段补充完善生产闭环补齐执行报告.md)
- [第六阶段 A 媒体任务底座与 Ark 图片生成执行报告](docs/第六阶段A媒体任务底座与Ark图片生成执行报告.md)
- [第六阶段 B 热门图片模型市调与多 Provider 接入执行报告](docs/第六阶段B热门图片模型市调与多Provider接入执行报告.md)
- [第六阶段 B 图片模型市场调研](docs/phase6b/图片模型市场调研.md)
- [第六阶段 B 模型实测对比](docs/phase6b/模型实测对比.json)
- [第六阶段 C 视频生成能力底座与本地模拟执行报告](docs/第六阶段C视频生成能力底座与本地模拟执行报告.md)
- [第六阶段 C 视频模型市场调研](docs/phase6c/视频模型市场调研.md)
- [第五阶段生产引擎最终验收报告](docs/第五阶段生产引擎最终验收报告.md)
- [第五阶段生产引擎最终能力与限制](docs/第五阶段生产引擎最终能力与限制.md)
- [第五阶段开发总进度与任务追踪](docs/第五阶段开发进度与任务追踪.md)

## 安全原则

不得提交 API Key、数据库密码、用户个人数据、私有证书、GPU 服务凭据、真实 `.env` 文件或公司内部资料。配置模板统一维护在 `.env.example`。跨 Windows 版本同步时使用 `.gitattributes` 统一文本行尾。
