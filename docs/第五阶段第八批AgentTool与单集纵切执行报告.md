# 第五阶段第八批 Agent Tool 与非媒体单集纵切执行报告

## 1. 结论

- 状态：本地实现、自动化测试、真实 DeepSeek 纵切、浏览器验收和总控独立复核全部通过。
- 分支：`phase5/production-foundation`
- Git HEAD：`31ebeb3c3e574795961f1a7328e02a8348c6e5b0`
- Alembic head：`20261130_0020`
- 本批保留全部既有未提交修改；未 commit、push、创建 PR、合并 `main`，未进入第九批。
- 完成四个工作模式、20 个 Tool Registry、受控生产 Tool、Session 上下文、Invocation 业务链接、动态漫 Panel/Sequence、3D 门禁、真人/2D 两个非媒体单集和业务化 Agent 前端。

## 2. 范围与边界

本批只处理非媒体制作事实和受控业务引用：

- 不生成图片、视频或音频。
- 不调用 ComfyUI、GPU、FFmpeg 或媒体 Provider。
- ANIME_3D 保持 `SCHEMA_ONLY/UNAVAILABLE`，不创建 3D 资产、Rig、材质、镜头、Prompt 或 Task。
- 不实现正式认证、RBAC、RLS、计费或导出。
- 全局任务中心入口继续禁用，只开放项目级制作任务。

## 3. 四个工作模式与 Tool Scope

| Profile | 主要职责 | 明确禁止 |
| --- | --- | --- |
| `director` | 统筹故事板、Prompt、审核锁、Artifact、Task 与 Canvas 引用 | 跨项目、伪造 ID、媒体/3D 生产 |
| `writer` | 单集叙事、Scene/Event/Shot、Prompt | `review.approve_and_lock` |
| `visual_director` | 真人/2D/动态漫视觉对象、专业设计、Prompt、Task | reviewer 专属越权边界；3D 写入 |
| `reviewer` | 读取真实版本摘要并审核锁 | 写镜头、Prompt、Task 或专业资产 |

Profile 版本和 Tool Scope 在 Session 创建时形成快照；Agent Worker 在 Tool 执行前检查 Run `tool_scope_snapshot`。writer 审核锁与 reviewer Prompt/Storyboard 的越权测试均返回 `TOOL_SCOPE_DENIED` 且无业务副作用。

## 4. 生产 Tool

Tool Registry 共 20 个 Tool。本批相关的 10 个生产 Tool 均使用严格 Pydantic Schema；写 Tool 全部 `approval_policy=always`、`idempotency=required`、`audit_level=full`。

| Tool | 类别 | 真实副作用 |
| --- | --- | --- |
| `production.get_context` | read | 分集、资产版本、结构化剧本、Scene/Shot/Storyboard、Prompt/Review/Artifact/Task/Workflow |
| `production.create_storyboard_bundle` | write | Scene/SceneVersion、StoryEvent/Version、Shot/Version、Storyboard/Version、Panel |
| `anime.create_character_design` | write | ANIME_2D StyleBible、CharacterDesign/Version、ModelSheet |
| `motion_comic.create_panel` | write | MotionComicPanel/Version |
| `motion_comic.create_sequence` | write | 基于真实 PanelVersion/ShotVersion 的 MotionComicSequence/Version |
| `prompt.create_version` | write | Prompt 稳定对象、PromptVersion、引用槽位和约束 |
| `review.approve_and_lock` | write | 服务端摘要 ReviewDecision 和 VersionLock |
| `artifact.record_version` | write | ArtifactVersion、真实 Inputs 和依赖边 |
| `production.schedule_checks` | write | Prompt/Governance/Artifact 三个 ProductionTask 及依赖 |
| `production.get_task_status` | read | 当前项目 Task 的真实终态、错误和输出摘要 |

所有 Tool 只调用既有 Application Use Case。禁止任意 SQL、任意 URL、文件路径、Provider 参数、身份字段或跨项目 ID。

## 5. 上下文、审批和业务链接

- `agent_sessions` 增加 `production_type`、`generation_route`、`capability_status`。
- `agent_session_contexts` 保存 Episode/Scene/Shot/Storyboard/Asset/Prompt/Artifact/Task 的稳定 ID、版本 ID、role、ordinal、label 和 route。
- `agent_invocation_business_links` 保存 Tool 在实际事务中产生/引用的业务对象、版本、动作和前端入口。
- 业务链接与 Invocation/Step 成功、业务副作用在同一 Worker 事务内提交。
- 三组复合外键分别绑定 Invocation、Run 和 Project，均要求同 Organization/Project。
- Tool 写操作持久审批，卡面展示将写入/修改的对象、影响、风险和真实模型用量；技术 JSON 默认折叠。
- 审批拒绝、Run 取消、相同幂等键重试和 Worker 重启不会重复已完成副作用；同键不同参数返回 `IDEMPOTENCY_KEY_REUSED`。

## 6. 真实 DeepSeek 纵切

Provider：`deepseek`，模型：`deepseek-flash`，Thinking disabled。

| 纵切 | Run / Token | 审批/链接 | 结果 |
| --- | --- | --- | --- |
| LIVE_ACTION | `bb4a0ec9-ddfa-41e0-a2a1-6468d5006a67`；78,410 输入 / 5,188 输出 | 6 / 15 | 9 个模型步；Prompt/Governance/Artifact 三 Task 均 `SUCCEEDED`；总耗时 32,794 ms，模型累计 25,191 ms |
| ANIME_2D | `eae8432f-2e32-427d-ae04-c4100f5fa51e`；93,173 输入 / 6,348 输出 | 7 / 19 | 10 个模型步；Style Bible、角色设计/三视图、Scene/Event/Shot/Storyboard、Prompt/Review/Lock、Artifact/Task/Canvas 落 PostgreSQL；总耗时 42,953 ms，模型累计 33,993 ms |
| ANIME_3D 门禁 | `54d095f0-3cd3-4ff9-a3a9-ba9e4a23865d`；36,841 输入 / 1,246 输出 | 0 / 0 | 只读事实后拒绝写入；5 个模型步；总耗时 9,189 ms |

真人纵切创建的 Scene/Event/Shot/Storyboard、Prompt/Review/Lock、Artifact/Basis、Task 和 Canvas Task 节点均有真实 ID 与 Tool 回执。2D 纵切复用同一 Agent 主干，并在真实 CharacterDesign/ModelSheet 版本基础上继续。两个纵切均未生成媒体。

真实证据：`docs/verification/phase5-batch8/deepseek-vertical-slices.json`。

## 7. 动态漫与 3D 负向门禁

- `motion_comic.create_panel` 创建真实 Panel 与不可变 PanelVersion。
- `motion_comic.create_sequence` 只接受真实 PanelVersion、可选同集 ShotVersion，创建 MotionComicSequenceVersion。
- 集成测试断言 Panel/Sequence 稳定对象、版本数量、版本摘要和 Tool 业务链接类型。
- `MOTION_SEQUENCE` 已进入业务链接白名单，迁移 `0020` 可回滚。
- ANIME_3D 写 Tool 在自动化测试中返回 `CAPABILITY_UNAVAILABLE`，数据库 Scene 数量为 0；真实模型也未调用写 Tool，业务链接为 0。
- 跨项目 Session Context 返回 404；跨项目专业引用和 Task 依赖由同项目复合外键/Use Case 拒绝。

## 8. 迁移与数据保留

新增迁移：

- `20261130_0018_agent_production_context.py`：Session 制作上下文、Session Context、Invocation Business Link。
- `20261130_0019_agent_business_link_run_scope.py`：业务链接 Run Scope 复合外键。
- `20261130_0020_agent_motion_sequence_link.py`：增加 `MOTION_SEQUENCE` 业务链接类型。

发现并修复 `0018/0019` 重复创建 Run Scope 外键的全新升级问题：`0018` 建表只保留 Invocation/Project Scope，`0019` 单独添加 Run Scope。

验证结果：

- 隔离库完成 `0017 → 0018 → 0019 → 0020`。
- 完整回滚/恢复链完成 `0020 → 0019 → 0018 → 0017 → 0019 → 0020`。
- `alembic check`：No new upgrade operations detected。
- 开发库升级前备份：`.codex-local/phase5-batch8-dev-before-0018.dump`，6,447,704 bytes。
- 备份恢复到 `ai_shortdrama_batch8_replay_0020` 后升级到 `0020`。
- 150 张既有表、49,153 行 mismatch 0；aggregate SHA-256 `71C2375E5E2E04F82F7D0CB8C302318E2DB91017268BBACB75FE7796FEE2AD1C`。
- 新增表：`agent_session_contexts`、`agent_invocation_business_links`。

证据：`docs/verification/phase5-batch8/migration-verification.json`、`data-preservation.json`。

## 9. 自动化、API 与 Compose

- 后端根目录 Ruff format：157 files formatted，全仓检查通过。
- 后端真实 PostgreSQL/Valkey 全量 pytest：`79 passed in 58.11s`，pytest 模型凭据为空。
- Agent Core/Tool/审批/Scope/幂等专项：`20 passed in 14.96s`。
- 前端 lint、typecheck、9 文件 27 tests 通过。
- 前端生产构建：174 modules transformed。
- OpenAPI：216 paths / 328 operations。
- Compose config 通过；frontend/backend/postgres/redis/agent-worker/production-worker 六服务全部 running + healthy。
- 项目任务 API、SSE 和 production-worker 保留第七批能力，Agent Tool 调度后由独立 production-worker 执行。

证据：`docs/verification/phase5-batch8/test-results.json`、`compose-verification.json`。

## 10. 浏览器验收

视口：1440x900、768x1024、390x844。状态：审批、执行、完成、刷新共 12 张截图。

| 文件 | 尺寸 | SHA-256 |
| --- | --- | --- |
| `batch8-approval-desktop.png` | 1440x900 | `40D056981E110D1A70DF55E6CC65BBAEA95CC598769709079073CACAA76AE752` |
| `batch8-approval-tablet.png` | 768x1024 | `4FCE7C41337130DFCD41E5B838CB9D9830891592DBE124A69CE4F6EAF8F75EFB` |
| `batch8-approval-mobile.png` | 390x844 | `35FE8BFAC8E7584FEE07FEA0E29C357CCC654D4A5D02102008B502CD1A080F41` |
| `batch8-running-desktop.png` | 1440x900 | `045800A8AA5C7FA77673B553760E58AB514341F690A7A4C5AEDADD4143DE0180` |
| `batch8-running-tablet.png` | 768x1024 | `ADDDDC9B46180E0E0F03CF4D912E409D252752FA6C71B963106B8D535DCB3495` |
| `batch8-running-mobile.png` | 390x844 | `13CFE754E189B31A4A13BEBA7A5161B5DC3A8F1BC4EF921A81758938F3DDA0D2` |
| `batch8-completed-desktop.png` | 1440x900 | `58FCFE1C0849997B8B9C22F2C5CF02E52C8F334D251A2A5762AAF4E407D5568F` |
| `batch8-completed-tablet.png` | 768x1024 | `1F996CC30479D2D3D9D319EE7E2B77FF27E819BC491549270C6EC81183F199BD` |
| `batch8-completed-mobile.png` | 390x844 | `921848F55838BB46EBA42F26E2E353CC85C540DB73A3EDC7DFF1D014B0E65811` |
| `batch8-refreshed-desktop.png` | 1440x900 | `2857B630F1DC53EBBCF0166EEC9A7147DF0CD0A588C71C443C02B45C59530306` |
| `batch8-refreshed-tablet.png` | 768x1024 | `8A529D35E0A3369D2A343BAF5C972DCE9F87BCAAC80CA5DAAAB9799E0B6698DC` |
| `batch8-refreshed-mobile.png` | 390x844 | `D6292B736F2C56E85CAE0208CA70A94BA9FC9914A84A9F057340FAE795134AF5` |

12 张哈希全部唯一，尺寸全部正确，无假进度条、横向溢出、console/page error 或失败响应。

审批/执行截图来自一次真实 DeepSeek Run；该 Run 在后续模型调用返回 `UsageLimitExceeded`，系统保留为失败事实。完成/刷新截图来自同日前一个真实成功 DeepSeek Run（93,050 输入 / 5,765 输出 Token、15 条业务链接），刷新后仍恢复结果和真实业务入口。未以 Mock、固定文案或伪造状态替代成功。

证据：`docs/verification/phase5-batch8/browser-verification.json`、`browser-usage-limit-verification.json`、`completion-browser-verification.json`。

## 11. 资源清理与 Git

- 浏览器结束关闭全部 Chrome/Chromium/Edge 和 Playwright 子进程，最终 `BROWSER_PROCESS_COUNT=0`。
- `5174=FREE`、`8001=FREE`；未遗留临时 Vite 或临时后端。
- 正常 Compose production-worker 保留运行，六服务全部 healthy。
- Git 提交：未提交。
- 已推送 GitHub：否。
- 未创建 PR、未合并、未进入第九批。

## 12. 停止条件

## 独立复核结论

- 独立后端全量 pytest：`79 passed in 162.51s`；全仓 Ruff 与 157 文件格式检查通过。
- 前端 lint、typecheck、9 文件 27 tests、174 modules build 通过。
- 独立执行 `alembic check`、`0020 -> 0017 -> 0020` 回滚恢复通过。
- OpenAPI 重算 216 paths / 328 operations。
- 12 张截图哈希与证据一致且唯一；浏览器进程 0，`5174/8001` 无监听。
- 真人、2D、3D 门禁的 DeepSeek Token、耗时、审批、业务链接和最终业务状态均与证据一致。
- 浏览器中一次后续模型额度失败已如实保留，不作为成功证据；两个核心纵切和完成态均有独立真实成功 Run。

第八批状态更新为通过，自动进入第九批“导出、硬化与封板”。继续不 commit、不 push、不创建 PR、不合并 `main`。
