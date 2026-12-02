# 画布 + Agent V1 1B 执行报告

## 1. 基线与状态

- 日期：2026-12-02（Asia/Shanghai）
- 工作区：`C:\Users\Administrator\.codex\worktrees\canvas-agent-1a\AI短剧平台`
- 分支：`codex/canvas-agent-1a`
- 基线：`9c20846`，保留 1A 全部未提交修改、证据和 0035 迁移
- 状态：1B 实现、严格模型目录状态、自动化、迁移回放、真实 Chrome 三档与服务重启验收完成；未 commit、push、PR 或 merge，等待总控复核
- 迁移：未新增迁移，继续使用 `20261202_0035 (head)`

## 2. 完成内容

### 2.1 节点内生成入口

- `CanvasInspectorHost` 增加“生成图片 / 视频”入口；`CanvasNodeGenerationPanel` 在画布检查器内统一复用 `ContextImageGenerationPanel` 与 `ContextVideoGenerationPanel`。
- 生成目标只读取服务端 `business_projection` 的 `target_type / target_id / version_id`，不从名称、业务列表或客户端参数猜测 ID。
- 支持范围：Shot/Storyboard 图片和视频；角色/场景道具资产和 Scene 图片；Media 仍是参考或输出，不开放生成。
- 生成面板展示服务端模型目录、Provider、能力参数、费用状态与真实 Job 列表；没有估算进度条或伪造时间。
- Canvas 场景新增提交前确认区，明确展示源节点、源业务 ID、版本 ID、模型、Provider、用途/模式、尺寸/时长/FPS/音轨/数量/Seed/参考素材、费用与锁定风险。
- 返工后检查器内只保留一个中文“生成”标题、图片/视频切换和紧凑状态条；重复英文标题已移除，能力边界说明改为默认折叠。
- 窄屏生成检查器宽度调整为不超过可用视口；generation/video/jobs/list/card 的 `scrollWidth` 与 `clientWidth` 一致，所有可见内部元素递归检查为 0 溢出。
- 检查器打开时 768/390 的 AI 助手启动按钮隐藏；关闭检查器后恢复，不再遮挡生成、业务跳转或底部控件。
- 无法提交时由服务端目录、current version、Provider 配置、模型可用性、能力匹配和版本锁共同 fail-closed。
- 图片/视频模型目录统一按 `available && enabled && project_enabled && provider_configured && verification_status=VERIFIED` 判定可用；只有完整满足时显示绿色，其余全部使用灰色中性状态并显示明确原因。
- 无图片 Provider 时，页面显示灰色“图片模型不可用 / 未配置”，提交按钮禁用；不存在黄色风险态或绿色 Seedream 可用徽章。
- 模型目录逐项展示绿色/灰色状态；原生选择器只允许选择完整可用的模型。可用图片目录使用服务端测试夹具验证，仅打开确认区，不发 Provider 请求、不创建 Job。

### 2.2 候选回流

- 新增 `generation-references/sync` 薄适配接口，经现有 Workflow Use Case 写入确定性 `business.task` / `business.media` 引用节点与配置。
- `business.media` 投影增加只读 `generation` 字段，显示真实缩略图/视频内容路由、模型、尺寸/时长/FPS/音轨、Job 状态、SIMULATED 与采用/放弃状态。
- Task/Media 节点读取持久化 `output_config` 派生 `generation_source`，卡片和检查器显示“来源：镜头03 v1”；它不是前端临时状态，刷新和重启后保持。
- 节点只保存 Task/Job/Output/Media 引用、源节点引用、位置、尺寸和视图配置；不复制媒体字节、正文、Provider URL 或采用状态。
- 刷新时候选与已放弃/采用状态从业务表投影恢复；重复同步返回幂等回放，不创建重复节点。

### 2.3 Agent Tool

- `media.plan_canvas_generation`：只读，返回源节点、current version、模型目录、参数范围、费用/能力状态，不创建任务。
- `media.request_canvas_image` / `media.request_canvas_video`：高影响写，`approval_policy=always`、幂等、高风险审计。
- 写 Tool 仅接收 `workflow_id + node_id` 与模型目录内参数；服务端自行解析真实源对象和 current version，不接受 Provider key、Base URL、endpoint、密钥、稳定业务 ID、价格或账本字段。
- 审批卡在创建 AgentApproval 前由服务端预检并生成可读摘要；失败关闭时不出现可批准调用。批准后才复用 `create_context_image_job` / `create_context_video_job`，并返回真实 Job/Task ID、状态、费用状态和可定位 Canvas Node 链接。
- 图片审批摘要包含质量档位和 PNG/JPEG/WebP 格式；视频审批摘要包含 MP4/WebM 格式；均有自动化断言。
- 生成 Job 和 Task 引用节点在同一 Worker 事务内持久化；Tool 结果、Approval、Invocation、Business Link 和 Run 可从数据库恢复。

### 2.4 Agent 模型与 Skill

- 继续显示服务端 Profile `model_policy`，未增加任意模型切换或客户端 Provider 参数。
- Director / Writer / Visual Director Profile 增加生成计划 Tool Scope；Director / Visual Director 增加两个受审批写 Tool。
- Skill 继续使用现有 `skill_allowlist`，没有新增 Registry。

## 3. API、数据库与迁移

- 新增 API 1 个路径 / 1 个操作：`POST /api/v1/projects/{project_id}/workflows/{workflow_id}/generation-references/sync`。
- 视频模型响应补充 `enabled / project_enabled / provider_configured`，与图片目录字段对齐，供前端执行统一严格门禁。
- 当前 OpenAPI：293 paths / 416 operations。
- 新增 3 个 Agent Tool manifest；写 Tool 不增加新的媒体状态机、队列、费用或 Provider 链路。
- 未新增表、列、索引或迁移。
- Workflow candidate/task 引用使用 `output_config`；不复制媒体字节或业务对象完整内容。
- 现有 `0034 -> 0035` 约束与 Run Snapshot 快照继续有效；空库 `0035 -> 0034 -> 0035` 与 `alembic check` 通过。

## 4. 自动化结果

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 后端静态检查 | `uv run ruff check .` | 通过 |
| 后端格式检查 | `uv run ruff format --check .` | 通过，225 files formatted |
| 后端全量测试 | `.venv\Scripts\python.exe -m pytest -q` | `140 passed in 179.10s`，使用独立 `ai_shortdrama_canvas1b_final_test` + Redis DB 3 |
| Alembic | `alembic current` / `alembic check` | `20261202_0035 (head)`，无新增操作 |
| 迁移回放 | 独立空库 `upgrade head -> downgrade 0034 -> upgrade head` | 通过 |
| 前端规范 | `pnpm --config.verifyDepsBeforeRun=false lint` | 通过 |
| 前端类型 | `pnpm --config.verifyDepsBeforeRun=false typecheck` | 通过 |
| 前端测试 | `pnpm --config.verifyDepsBeforeRun=false test` | 18 files / 72 tests passed |
| 前端构建 | `pnpm --config.verifyDepsBeforeRun=false build` | 262 modules built |
| Compose 配置 | `docker compose config --quiet` | 通过 |

新增集成测试覆盖：

- 计划 Tool 只读，计划阶段 Job 为 0；
- 图片 Provider 未配置时 `media.request_canvas_image` fail-closed；
- 未验证视频模型选择 fail-closed；
- 写 Tool 输入禁止 Provider/Key/Base URL；
- Agent Approval 前 Job 仍为 0，批准后才创建 Job/Task；
- Task 和 Candidate 引用节点、源节点和 Job/Output 关系持久化；
- `SIMULATED_VIDEO` 完成不标记真实模型成功，禁止正式采用；
- 重复同步不创建重复引用。
- Canvas 节点读取投影保留源节点名称和源版本；
- SIMULATED 确认按钮显示“确认创建模拟任务”，不显示“创建真实任务”。
- 图片/视频模型五项门禁、显式选中不可用模型、Provider 缺失灰色状态和目录徽章均有断言。

## 5. 真实 Chrome 证据

- 环境：Google Chrome、FastAPI 8001、Vite 5175、独立 PostgreSQL `ai_shortdrama_canvas1b_browser6_test`、Redis DB 4。
- Agent 使用 `deterministic-canvas-media-browser-runtime`，只验证真实 Tool Policy/Approval/Worker/持久化；不把它表述为真实 LLM 规划。
- 视频使用显式测试环境 `simulated_video`；没有真实外部视频 Provider 调用，UI 和证据固定标记 SIMULATED。
- 1440×900：检查图片 Provider 缺失时的灰色关闭态、绿色图片测试目录、视频 Server 目录、确认区、真实 Job 排队、取消、Agent 审批、批准后 Task 节点、SIMULATED 完成、候选视频回流、放弃候选。
- 图片 fail-closed 断言：API `default_model_id=null`，所有图片模型 `available=false`；页面显示 `图片模型不可用` 与 `暂无可用模型`，10 个目录项全部为灰色 `未配置 Provider`，绿色可用模型徽章为 0，提交按钮禁用。
- 图片可用目录使用测试进程内的无网络假凭据只读取服务端目录；断言完整五项条件、绿色徽章、质量/格式确认信息，确认区打开后 Job 数仍为 0，明确没有发送 Provider 请求。
- 视频浏览器夹具仅在独立 `_test` 库把本地 `simulated_video` 验证状态标记为 `VERIFIED`，用于继续覆盖既有 Job/Task/候选闭环；页面同时固定显示 `SIMULATED`，不代表真实视频 Provider 已接入。
- 768×1024 / 390×844：检查器内图片/视频入口与参数可访问，无横向溢出；模型目录截图实际滚动到目录项，图片/视频各展示绿色可用项与灰色不可用原因；Agent 关闭/打开后同一 Session 消息保留。
- 内部递归检查：1440 为 `424/424`（检查器）、`396/396`（生成）、`395/395`（视频）、`375/375`（任务区/列表）、`373/373`（Job 卡）；768 同上；390 为 `362/362`、`334/334`、`333/333`、`313/313`、`311/311`，内部溢出项均为 0。
- 768/390 额外保存“候选 + 来源：镜头03 v1”截图；检查器打开时 AI launcher display=`none`，关闭后恢复。
- 刷新：候选、源节点关系、Job/Output 与放弃状态恢复。
- 服务重启：保持 Vite 运行并停止、重启 API 后候选、放弃状态和 Agent 历史恢复；Agent/Production Worker 在主流程中由脚本启停。
- 浏览器 `page_errors=[]`、`console_errors=[]`、`request_failures=[]`；21 张 PNG 均来自当前最终代码。

截图与指标：

- `docs/verification/canvas-agent-v1-batch1b/browser-verification.json`
- `1b-1440-image-fail-closed.png`
- `1b-1440-image-model-ready.png`
- `1b-1440-confirmation.png`
- `1b-1440-task-queued.png`
- `1b-1440-cancelled.png`
- `1b-1440-agent-approval.png`
- `1b-1440-agent-completed.png`
- `1b-1440-candidate.png`
- `1b-1440-candidate-rejected.png`
- `1b-768x1024.png`
- `1b-768x1024-image-model-fail-closed.png`
- `1b-768x1024-image-model-ready.png`
- `1b-768x1024-video-model-catalog.png`
- `1b-768x1024-candidate-source.png`
- `1b-390x844.png`
- `1b-390x844-image-model-fail-closed.png`
- `1b-390x844-image-model-ready.png`
- `1b-390x844-video-model-catalog.png`
- `1b-390x844-candidate-source.png`
- `1b-1440-refresh-rejected.png`
- `1b-1440-service-restart.png`

## 6. 未完成与风险

1. 当前本机无可用图片 Provider 凭据，真实图片生成未执行；1440 fail-closed 使用真实无凭据进程验证。绿色目录截图使用独立测试进程中的服务端目录夹具，只验证状态和禁用/允许规则，没有发送外部请求。
2. 真实外部视频 Provider 仍全部未实现/未验证；本轮视频成功均为 `SIMULATED_SUCCEEDED / SIMULATED_NO_CHARGE`，禁止作为正式成片采用。
3. Agent 浏览器闭环使用 deterministic Runtime，真实验证对象是 Tool 权限、审批、Job/Task 创建、业务链接和 UI；不代表真实 LLM 已稳定选择生成工具。
4. 浏览器中拒绝候选已实测；正式视频采用仍由 4C Provider/版本锁测试覆盖，模拟视频采用继续被服务端拒绝。
5. 浏览器 `simulated_video` 的 `VERIFIED` 状态是独立 `_test` 库夹具，仅用于保持既有生成、候选和重启闭环；正常迁移种子仍是 `SIMULATED_ONLY`，UI 会显示灰色不可验证状态。真实视频 Provider 仍未接入。
6. 未实现 TTS、音频生成、3D、FFmpeg 成片、整图一键运行、节点删除、清空画布或自动覆盖锁定版本。

## 7. 交付文件

- `docs/verification/canvas-agent-v1-batch1b/changed-files.txt`
- `docs/verification/canvas-agent-v1-batch1b/implementation.patch`
- `docs/verification/canvas-agent-v1-batch1b/test-results.json`
- `docs/verification/canvas-agent-v1-batch1b/migration-verification.json`
- `docs/verification/canvas-agent-v1-batch1b/screenshot-dimensions.json`
- `docs/verification/canvas-agent-v1-batch1b/sensitive-info-scan.json`

## 8. 交付补丁校验

- `git apply --cached --check docs/verification/canvas-agent-v1-batch1b/implementation.patch` 实际退出码为 `0`。
- patch headers 与 `changed-files.txt` 行数一致：`113 / 113`。
- 已排除 6 张旧 1A E2E 截图、旧 1A 浏览器索引/清单/旧 patch、三个 CRLF-only 历史批次目录、浏览器媒体缓存和 `__pycache__`。
- patch 中用 UTF-8 二进制流直接写出，未经由 PowerShell 文本重写换行，二进制补丁头有效。
- 不含被排除截图前缀或三个历史验证目录前缀。
- 校验结果另见 `docs/verification/canvas-agent-v1-batch1b/patch-validation.json`。
