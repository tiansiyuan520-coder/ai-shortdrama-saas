# 画布 + Agent V1 1B 实施任务书

## 1. 基线与状态

- 日期：2026-12-02（Asia/Shanghai）
- 分支：`codex/canvas-agent-1a`
- 工作区：`C:\Users\Administrator\.codex\worktrees\canvas-agent-1a\AI短剧平台`
- 1A 状态：已通过总控复核，现有未提交实现与证据全部保留。
- 1B 状态：本机实现、自动化、迁移回放和真实 Chrome 三档验收完成；待总控复核。
- 1B 不改写 4A、4B、4C 已验证链路，不建立第二套媒体、任务、Prompt、Artifact、费用或 Agent 事实源。

## 2. 本批目标

把现有对象视频/图片生成能力接到当前画布节点和 Agent，让用户不必离开画布：

1. 选中可生成的节点后，可在节点检查器里发起图片或视频生成。
2. 模型、画幅、时长、FPS、音轨、数量、Seed、参考素材均来自服务端已有能力目录和当前项目绑定。
3. 提交前显示真实目标版本、模型、参数、候选数量、费用状态和锁定风险。
4. 创建后继续走现有 `ProductionTask / MediaGenerationJob / Attempt / Event / Output / Usage` 链路，只显示服务端真实状态。
5. 完成的候选结果可以回流到画布，并与源镜头/分镜/资产保持明确引用；采用或放弃继续走 4B/4C 正式采用接口和版本锁校验。
6. Agent 可以把生成请求作为受审批工具执行，结果以任务/候选卡片或业务链接回到画布。

## 3. 节点生成入口

### 3.1 可生成节点

- `business.shot`：图片（首帧/尾帧/分镜静帧能力按服务端目录）和视频。
- `business.storyboard`：图片（分镜静帧）和视频。
- `business.character`、`business.scene`、`business.prop`：图片。
- `business.media`：只作为参考或已生成结果，不作为新的生成目标。
- `data.text` 的 AI 文本生成不进入 1B；留给后续批次，避免把 Agent 对话文本当正式草稿。

### 3.2 交互

- 检查器增加“生成”入口，默认不展开全部工程参数。
- 图片与视频使用一个统一的 `CanvasNodeGenerationPanel`，内部复用
  `ContextImageGenerationPanel` / `ContextVideoGenerationPanel` 和现有 API。
- 目标对象使用当前节点服务端 `business_projection` 中的真实
  `target_type / target_id / version_id`；不得从节点名称推断业务 ID。
- 节点引用失效、缺少 current version、项目无可用模型、模型未验证、Provider
  未配置、能力不匹配时全部 fail-closed。
- 不显示随机进度或伪造预计完成时间；只显示服务端状态与固定能力说明。
- 提交前必须先出现确认区，展示：
  - 源节点与版本；
  - 模型显示名和 Provider；
  - 生成模式；
  - 画幅、时长、FPS、音轨、数量、Seed、参考素材；
  - 费用状态；
  - 是否会修改正式版本（本批生成本身不修改正式版本）。
- 取消、失败、重试、下载、刷新恢复沿用现有媒体页面行为。

## 4. 候选结果回流画布

- 生成输出完成后，候选结果必须出现在画布上下文内，而不是只在另一个页面。
- 候选卡片至少显示真实缩略图/视频预览、媒体类型、模型、尺寸/时长、状态和采用状态。
- 采用、放弃、锁定冲突沿用现有 4B/4C 接口；客户端不得自行覆盖正式版本。
- 候选回流不能复制业务正文或媒体字节到节点配置。
- 节点配置只允许保存 job/output 的引用、视图状态和有限参数；权威状态继续从业务表和媒体 API 读取。
- 刷新页面和 Worker/backend 重启后，候选、状态、源节点关系必须恢复。
- 只开放用户明确操作的回流/采用；不得生成模拟成功、假进度或虚假成本。

## 5. Agent 生成工具

新增受控 Tool：

- `media.plan_canvas_generation`：只读生成计划，读取源节点、当前版本、能力目录，
  返回可用模型、参数范围和费用/能力状态。不得创建任务。
- `media.request_canvas_image`：高影响写，必须人工审批；通过现有
  `create_context_image_job` Use Case 创建任务与 Job。
- `media.request_canvas_video`：高影响写，必须人工审批；通过现有
  `create_context_video_job` Use Case 创建任务与 Job。

约束：

- Tool 入参使用 `workflow_id + node_id`，由服务端解析源业务对象和 current version。
- 客户端不得传 Provider key、Base URL、endpoint、密钥或价格。
- 模型 `model_id` 只能来自服务端目录；禁用、未验证、未绑定或不可用一律拒绝。
- 所有写 Tool 使用 `approval_policy="always"`、幂等键、Project Scope、版本存在性和锁定检查。
- Agent 只执行已允许的 Tool；不得把对话文本直接当生成结果。
- 生成成功后返回真实 job/task ID、状态、费用状态和业务链接。
- 画布应出现对应任务或候选引用卡；候选状态以服务端读模型为准。

## 6. Agent 模型与 Skill

- Agent 对话框继续显示服务端模型策略，不允许客户端传入原始 Provider 密钥、Base URL 或任意 endpoint。
- 若增加 Agent 模型偏好选择，只能从服务端返回的已配置、允许列表中选择；选择必须写入
  Session/Run 快照并服务端复核。没有该接口时保持只读标签，不伪造模型切换。
- Skill 继续使用现有 `skill_allowlist`，画布工具栏不创建第二套 Skill 注册体系。

## 7. API 与数据库

- 优先复用现有 `/media/context-image-generation/*` 与
  `/media/context-video-generation/*` API。
- 如新增画布专用 endpoint，只做 Source Node 解析与适配，不复制媒体状态机。
- 如现有字段无法表达候选回流，允许新增最小、可逆迁移；必须提供 upgrade/downgrade、
  Scope/版本/锁负向测试。不得复制媒体或 Artifact 正文。

## 8. 明确不做

- TTS、音频生成、3D、FFmpeg 成片、整张画布一键运行。
- 删除节点、清空画布或自动覆盖已审核/锁定版本。
- 自由切换任意 Agent 模型或客户端直连 Provider。
- 把候选媒体字节写进 `workflow_nodes`。
- 新增第二套队列或前端伪造任务。

## 9. 测试与浏览器验收

后端必须覆盖：

- 可用/禁用/未验证/未绑定模型 fail-closed；
- 跨项目和跨画布节点拒绝；
- 失效节点、缺少 current version、锁定版本拒绝；
- Agent 生成 Tool 的审批、幂等、取消/失败；
- 同一请求重复提交不创建第二个 Job；
- 候选采用/放弃继续走 4B/4C，刷新和重启可恢复。

前端与真实浏览器至少覆盖：

- 选中镜头在检查器内看到图片/视频服务端模型和真实参数；
- 参数确认后创建任务，显示真实排队/执行/失败/完成状态；
- 关闭/打开 Agent 不丢会话；
- Agent 审批后创建生成任务并返回可定位的任务/候选链接；
- 图片和视频候选回到画布，采用/放弃与源节点关系保持；
- 1440×900、768×1024、390×844 无遮挡、无横向溢出，画布输入和关键操作可访问；
- 0 page error、0 意外 console error；
- 报告记录 simulated 与真实 Provider 的实际边界，不把 deterministic 或 simulated
  结果写成真实模型成功。

## 10. 完成定义

1. 节点内真实图片/视频生成入口可用。
2. 服务端模型目录和能力 fail-closed。
3. 生成确认、状态轮询、取消、失败、重试、刷新恢复可用。
4. 候选回流画布并可通过现有采用链路成为正式结果。
5. Agent 至少完成一个受审批的生成触发闭环。
6. 全量后端、前端、迁移、Compose、真实浏览器和重启恢复通过。
7. 未新增第二套任务、媒体、计费或 Agent 事实源。
