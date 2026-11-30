# 第五阶段补充完善：生产闭环补齐

## 1. 目标与基线

原 V2.0 的“指定 10 集演示项目数量”不再作为硬门禁，但补齐影响真实产品闭环的能力。本任务不是大范围 UI 改版，也不进入真实媒体生成。

- 工作区：`D:\AI短剧平台`
- 新分支：`phase5/completeness-hardening`
- 内容基线：远程 `main` 的第五阶段合并树
- Alembic 基线：`20261130_0021`
- 后端基线：83 passed
- 前端基线：27 tests / 179 modules
- OpenAPI 基线：225 paths / 339 operations

完整保留工作区。不得 reset、checkout 到旧分支、rebase 远程主分支、提交、push、创建 PR 或合并；由总控在最终复核后发布。

## 2. 子批 A：制作类型选择与受控转换

### 2.1 创建项目选择制作类型

- 项目创建请求和前端创建表单增加制作类型选择：
  - LIVE_ACTION
  - ANIME_2D
  - ANIME_3D（明确“结构预研、不可生产”）
  - MOTION_COMIC
- 新 UI 必须要求选择；旧 API 兼容可保留 UNSPECIFIED 默认，但不得让正式工作台猜测类型。
- 创建时以事务写入 ProjectProductionProfile，不允许项目已创建但 Profile 丢失。
- 测试四种类型创建、Profile 回读、非法/缺失状态。

### 2.2 受控转换

- 新增项目制作类型转换预览 API/UI，比较旧/新类型的资产、场景、镜头、Prompt、Artifact 和任务数量。
- 明确转换影响：保留历史、保留稳定 ID、不把旧专业资料自动伪装成新类型。
- 转换必须：预览、显式确认、revision/expected current、写入审计事件。
- 有正式资产或锁定内容时不得仅改 type 字段完成转换。
- ANIME_3D 只能转为/保持“不可生产”的预研状态，除非以后另行授权。
- 项目成员/权限不足时转换拒绝。

## 3. 子批 B：剧本解析与 Agent 创作写入

### 3.1 自动剧本解析

- 以现有 Script / ScriptRevision / Episode 为来源，生成可校正的 `parse_draft`：
  - ScriptScene
  - Block/Line
  - 人物候选与真实 Asset 匹配
  - 场景、道具、服装、事件候选
  - Shot 候选
  - Source Anchor / ScriptLine 追溯
- 模型生成的结构必须先成为草稿，用户确认后才能创建 StructuredScriptVersion。
- 禁止模型伪造不存在的 Asset ID；未匹配候选保留 name_hint 和 unresolved 状态。
- 解析结果必须验证 Episode/Project/ScriptRevision 一致，Anchor 可追溯。
- 前端提供解析预览、校正、确认写入、错误/空/加载状态。

### 3.2 Agent 创作工具

新增真实 Tool：

- `story_bible.create_version`
- `character_bible.create_version`
- `character_relationship.create_version`
- `episode_outline.create_version`
- `structured_script.create_from_parse_draft`
- `script.parse_draft.create`
- `professional_assets.*` 的最小受控写入能力（真人/2D/动态漫）

所有写 Tool 必须：

- Tool Registry、严格 Schema、Policy、审批、幂等。
- 使用既有 Application Use Case，不直接写 SQL。
- 只接受真实 Project Scope 内对象。
- 与 Agent Run/Invocation 建立业务链接。
- 无法生成/校验时明确失败，不返回聊天假完成。

## 4. 子批 C：连续性检查

新增 `continuity.scan` / `continuity.create_issue` 受控能力：

- 读取当前 Episode/Scene/Shot/CharacterState/Outfit/Prop/Prompt 和来源剧本。
- 用真实模型发现：
  - 服装、伤势、道具归属冲突。
  - 死亡/离场后再次出场。
  - 知情状态冲突。
  - 时间、地点、空间关系和镜头方向冲突。
  - 角色外观和 AssetVersion 引用冲突。
- 每个问题必须包含 evidence refs、定位对象、严重度和修改建议。
- AI 输出先作为草稿，用户确认后创建 ContinuityIssue；已有 Issue 版本与事件保留。
- 识别结果必须经过服务端校验，不能只保存模型自由文本。
- 无模型或模型失败时明确返回，不生成假问题。
- 前端提供一次项目/分集扫描、问题复核和确认入口。

## 5. 子批 D：Prompt Adapter、动态漫与分镜编辑增强

### 5.1 Prompt Adapter

- 定义统一 PromptAdapter 接口：
  - adapter_key、adapter_version。
  - 真人/2D/动态漫结构映射。
  - capability snapshot。
  - 目标生成任务关联。
  - 图像/视频/动画未来用途枚举。
- 本阶段不调用模型 Provider，只提供注册、解析、能力校验和结构输出。
- PromptVersion 增加 adapter key/version、target generation purpose 和可选 generation task ref。
- 未注册 Adapter、类型不匹配和 3D 不可用明确拒绝。

### 5.2 动态漫

把动态漫从 Panel/Sequence 最小结构补强为真实制作规划：

- 对白框/气泡文字。
- 画面裁切。
- 局部动态、表情变化、局部动作。
- 平移、推拉、镜头运动。
- 角色/背景/前景/特效层引用。
- 阅读顺序、单格时长和转场。
- 所有子项使用独立表或可查询结构，不能塞入大 JSON。

### 5.3 分镜与剧本编辑增强

- Shot 支持复制、拆分、合并；保留来源 ScriptLine 和版本历史。
- 至少两种分镜视图：故事板 + 表格。
- Script/StructuredScript 版本差异接口和 UI。
- 指定 Scene/角色/对白的局部重写可以生成新版本草稿，不能覆盖锁定版本。
- 变更后展示受影响 Shot、Prompt、Artifact 的提示。

## 6. 访问隔离最小闭环

当前无正式登录。本补充至少要建立可验证的权限领域，而不是宣称已有完整 RBAC：

- OrganizationMembership、ProjectMembership、角色 OWNER/EDITOR/REVIEWER/VIEWER。
- 服务端 Authorization Port，测试中可注入可信 actor；生产默认拒绝匿名外部访问。
- Project/Asset/Export/Task/Agent API 统一检查 Project Membership。
- 不依赖前端传 organization_id 来决定租户。
- 为 PostgreSQL RLS 预留 session context 和迁移说明；若本批不启用 RLS，必须提供数据库复合约束、所有入口校验和跨租户负向测试。
- 完整登录、SSO、邀请邮件和计费仍不开发。

## 7. 必须验证

- 后端全仓 Ruff/format，真实 PostgreSQL/Valkey 全量 pytest。
- 前端 lint/typecheck/test/build。
- 所有新迁移可回滚，开发库备份，既有数据 mismatch 0。
- 真实 DeepSeek：
  - 文本剧本解析成功并确认写入 StructuredScript。
  - Agent 创建 StoryBible/CharacterBible/Outline/StructuredScript。
  - 连续性扫描返回真实问题并确认写入。
- 真人、2D、动态漫最小链路回归；3D 正确拒绝生产写入。
- Script 差异、Shot 复制/拆分/合并、Prompt Adapter、动态漫结构验证。
- Compose 六服务健康；OpenAPI/JSON/Markdown 校验。
- 浏览器三档测试和资源关闭；`5174/8001` 无监听。

## 8. 文档

新增补充分批执行报告和 `docs/verification/phase5-completeness/`，更新 README、开发进度、工作日志、第五阶段追踪、数据库、API、ADR、最终能力限制和组件清单。

完成后停止，等待总控复核。不得自行 commit、push、PR 或合并。
