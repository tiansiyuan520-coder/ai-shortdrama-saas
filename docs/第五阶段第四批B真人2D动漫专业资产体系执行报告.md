# 第五阶段第四批 B：真人/2D 动漫专业资产体系执行报告

## 1. 执行信息

- 日期：2026-11-30（Asia/Shanghai）
- 分支：`phase5/production-foundation`
- 本地 HEAD：`31ebeb3c3e574795961f1a7328e02a8348c6e5b0`
- Alembic head：`20261130_0014`
- 状态：实现、迁移、全量测试、浏览器验收、全仓 Ruff 修复和总控独立复核全部通过
- 范围：真人短剧专业制作资料、2D 动漫专业设计资料、动态漫 Panel 设计资料
- 不在范围：ANIME_3D、正式 Scene/Shot/Storyboard、Prompt/Review/Export、Agent 生产 Tool、真实生成、ComfyUI/GPU、3D Rig、任务页面和计费

本批完整保留工作区既有未提交修改；未 commit、push、创建 PR、合并 `main` 或进入第五批。

## 2. 实现结果

### 2.1 真人短剧专业资料

- 角色表演档案：稳定容器 + 不可变版本；绑定同项目 character Asset、AssetVersion、可选 VariantVersion / OutfitVersion。
- 表演版本保存表演基调、语言、口音、声音、体态、妆发、伤效、替身、肖像授权提示和到期日。
- 服装造型版本保存连续性、换装条件、污损、雨雪和特殊限制；OutfitVersion 引用使用独立有序行。
- 场景制作版本保存制作方式、场地、时代、季节、天气、美术、陈设、材质、颜色、反射、布光、声音/安全/拍摄限制和授权提示。
- Camera Setup 保存景别、角度、机位、焦段、运动、帧率、稳定、构图、轴线、灯位联动、收音、用途和顺序。
- Performance Note 保存动作 beat、情绪、台词节奏、视线、走位、前后文、分集范围和 CharacterStateVersion。
- 所有真人媒体通过 `live_action_media_bindings` 保存媒体 ID、用途、顺序和 SHA-256。

### 2.2 2D 动漫专业资料

- 项目级 Anime Style Bible 使用单稳定容器和不可变版本，覆盖线条、色彩、阴影、材质、背景、镜头语言、比例、眼睛、头发、服装、禁用风格和一致性规则。
- CharacterDesign 绑定 character Asset；设计版本绑定 source AssetVersion 和 StyleBibleVersion。
- ModelSheet 按 CharacterDesignVersion 保存不可变版本；Front/Three-quarter/Side/Back/Detail/Other 视图和媒体使用独立行。
- Expression、Pose、Action 均绑定同角色 CharacterDesignVersion；Action 拥有独立有序 keyframe 行。
- CostumeDesign 复用角色 AssetVariantVersion/OutfitVersion，不创建新的角色稳定 ID。
- Anime SceneDesign 绑定 scene AssetVersion，场景层使用独立有序行；PropDesign 绑定 prop AssetVersion。
- Animation Timeline 的 Track 和 Event 均使用独立行；事件引用动作、表情、姿势和媒体时验证同项目及时间线角色范围。
- 动态漫 Panel 保存构图、阅读节奏、进入/退出、镜头、字幕和音效提示；角色/场景/道具引用使用独立关系表。
- 动漫专业媒体通过 `anime_media_bindings` 保存，角色设计版本、ModelSheet View、表情、姿势、Keyframe、服装、场景、场景层、道具和 Panel 均可成为明确媒体目标。

### 2.3 生产类型门禁

- `LIVE_ACTION` 才可使用真人专业接口。
- `ANIME_2D` 才可使用 2D 动漫专业接口。
- `MOTION_COMIC` 才可使用动态漫 Panel 接口。
- `UNSPECIFIED`、错误制作类型和 `ANIME_3D` 返回 `409 PRODUCTION_TYPE_MISMATCH`，不猜测制作类型。
- 本批没有创建任何 ANIME_3D、Scene、Shot、Storyboard 或生成表。

## 3. 数据库与迁移

### 3.1 新增表

迁移 `20261130_0014_add_live_action_and_anime_professional_.py` 新增 42 张表：

真人：

- `live_action_character_profiles / _versions`
- `live_action_wardrobes / _versions / _version_outfits`
- `live_action_scene_profiles / _versions`
- `live_action_camera_setups / _versions`
- `live_action_performance_notes / _versions`
- `live_action_media_bindings`

2D 动漫：

- `anime_style_bibles / _versions`
- `anime_character_designs / _versions`
- `anime_character_model_sheet_versions / _views`
- `anime_character_expressions / _versions`
- `anime_character_poses / _versions`
- `anime_character_actions / _versions / _action_keyframes`
- `anime_character_costume_designs / _versions`
- `anime_scene_designs / _versions / _layers`
- `anime_prop_designs / _versions`
- `anime_media_bindings`

时间线与动态漫：

- `animation_timelines / _versions / _tracks / _events`
- `motion_comic_panels / _versions`
- `motion_comic_panel_character_refs`
- `motion_comic_panel_scene_refs`
- `motion_comic_panel_prop_refs`

### 3.2 数据库约束

- 每张专业表非空组织、项目、UUID 主键和创建时间；稳定父对象另有 revision/time。
- 稳定容器与不可变版本分离；current 只在稳定父对象 `current_version_id`。
- 版本表没有 `current/is_current/status` 生命周期字段。
- 版本号在父对象内唯一；current 指针使用同父对象可延迟复合外键。
- 项目、Asset、AssetVersion、VariantVersion、OutfitVersion、StyleBibleVersion、设计版本、分集、媒体和时间线子对象使用同组织/同项目复合外键。
- 所有关键关系为独立表；开放属性未用 JSONB 替代版本、引用、视图、层、轨道、事件或关键帧。
- current 切换使用 `FOR UPDATE`、`base_revision` 和 `expected_current_version_id`。
- 迁移为版本、视图、关键帧、场景层、轨道、事件、媒体引用和 Panel 引用安装 UPDATE/DELETE 拒绝触发器。

### 3.3 迁移验证

- `ai_shortdrama_batch4b_test` 完成 `upgrade 0014 -> downgrade 0013 -> upgrade 0014`。
- `alembic check`：`No new upgrade operations detected`。
- SQLAlchemy metadata：109 张表；本批新增 42 张专业表。
- 开发库升级前备份：`.codex-local/phase5-batch4b-dev-before-0014.dump`，5,771,094 bytes。
- 将备份恢复到独立 `_test` 库后，与升级后的开发库比较 67 张非专业表：
  - 比较内容：表行数 + 按 ID 排序的 `row_to_json` 文本 SHA-256。
  - 结果：0 mismatch。
  - 旧核心、第二批、第三批和第四批 A 数据未改写。
- 开发库从 `0013` 实际升级到 `0014`；最终 head `20261130_0014`。

证据：`docs/verification/phase5-batch4b/migration-data-invariance.json`。

### 3.4 全仓 Ruff 门禁修复复验

独立复核发现首次交付只检查了指定后端应用、测试和迁移文件，未真正执行
`backend` 根目录的全仓 Ruff 检查。复核命令在迁移
`20261130_0014_add_live_action_and_anime_professional_.py` 上发现：

- `I001`：Alembic/SQLAlchemy import block 排序不完整。
- `E501`：五处超长行，分别位于三个授权/场景层 CheckConstraint 和两个专业媒体 exactly-one-target CheckConstraint。

修复仅调整 import 顺序，并将五个 SQL 字符串用相邻字面量分行拼接；运行时字符串、约束名称、迁移步骤和表结构语义均未改变，未新增依赖。

复验结果：

- 从 `backend` 根目录执行 `ruff check .`：`All checks passed!`
- 从 `backend` 根目录执行 `ruff format --check .`：`129 files already formatted`
- 格式化后的 `0014` 在 `ai_shortdrama_batch4b_test` 重新执行 `alembic check`：无待生成操作。
- 重新执行 `upgrade 0014 -> downgrade 0013 -> upgrade 0014`：全部成功，最终 head `20261130_0014`。

## 4. API

OpenAPI 由 100 条路径增至 162 条路径、252 个操作。新增接口统一位于：

`/api/v1/projects/{project_id}/professional`

覆盖：

- LIVE：5 类稳定容器、详情、归档、版本历史和激活。
- Anime：Style Bible 初始化/读取/版本/激活；CharacterDesign/ModelSheet；Expression/Pose/Action/Keyframe；Costume；Scene/Layer；Prop；Timeline/Track/Event。
- Motion Comic：Panel 稳定容器、版本历史和激活。
- 所有直接资源先校验项目可见性；项目软删除后返回 `404 PROJECT_NOT_FOUND`。
- 跨项目资源不返回存在性信息；跨角色/设计/分集/媒体引用返回明确业务错误。
- 媒体删除增加 `LiveActionMediaBinding`、`AnimeMediaBinding` 和 `AnimationEvent.media_id` 检查；被不可变版本引用返回 `409 MEDIA_IN_USE`。

完整接口说明已更新到 `docs/API接口规范.md`。

## 5. 前端

新增项目资产导航入口：

- 路由：`/projects/:projectId/professional-assets`
- 页面：`frontend/src/pages/ProfessionalAssetsPage.vue`

页面根据 ProjectProductionProfile 切换：

- LIVE_ACTION：角色表演、服装造型、场景制作、摄影机 Setup、表演笔记。
- ANIME_2D：Style Bible、三视图、角色设计、表情、姿势、动作、服装设计、场景设计、道具设计、Timeline。
- MOTION_COMIC：动态漫 Panel。

页面提供：

- 真实 API 加载、错误和空状态。
- 稳定资料创建与二次确认归档。
- 不可变版本历史、当前版本标记和 activation。
- 表单必填校验、嵌套结构校验和确认。
- 现有素材选择与真实上传；上传后媒体选择自动回填。
- 专业媒体 SHA-256 和版本 digest 展示。
- 未展示 AI 生成、GPU、ComfyUI、正式分镜、任务进度或计费入口。

## 6. 自动化测试

### 6.1 后端

- Ruff check：通过。
- Ruff format check：通过，92 个指定文件格式正确。
- 全仓 Ruff 门禁：首次独立复核失败，修复 import 排序与 5 个 E501 后，`ruff check .` 与 `ruff format --check .` 均在 `backend` 根目录通过，129 个文件格式正确。
- 全量 pytest：`67 passed in 115.26s`。
- 测试库：`ai_shortdrama_batch4b_test`。
- Redis：`redis://127.0.0.1:6379/15`。
- 测试进程清空模型凭据，未调用真实模型。

专项覆盖：

- UNSPECIFIED 和制作类型不匹配。
- 同项目角色/场景/道具绑定。
- 跨项目、跨角色、跨设计、跨分集和跨媒体引用拒绝。
- 版本历史、current 激活和并发只一个成功。
- 版本、媒体、关键帧、轨道和事件数据库不可变。
- 被专业版本引用媒体返回 `409 MEDIA_IN_USE`。
- ModelSheet View、Keyframe、Track、Event 和 Layer 顺序约束。
- Timeline 角色事件引用范围。
- Motion Comic Panel 引用同项目校验。
- 项目软删除后直接入口 404。

### 6.2 前端

- lint：通过。
- typecheck：通过。
- Vitest：9 个文件、27 项测试通过。
- production build：通过，161 modules。

### 6.3 OpenAPI / Compose

- OpenAPI：162 paths / 252 operations。
- Compose：frontend/backend/postgres/redis healthy，agent-worker running。
- 正常 Compose 服务保留，无临时测试服务残留。

## 7. 浏览器验收

使用真实 Chrome + 一次性 Playwright 脚本：

- 脚本：`.codex-local/verify-phase5-batch4b-browser.mjs`
- 临时 Vite：`5174`
- 临时后端：`8001`
- 真实业务库：`ai_shortdrama`
- 未调用真实模型或生成媒体

真实 UI 操作：

1. 创建 LIVE_ACTION 项目、角色和场景。
2. 在页面创建角色表演档案并上传真实参考图片。
3. 保存表演版本，确认媒体 ID/SHA-256 和 digest。
4. 在页面创建 Camera Setup 并保存机位版本。
5. 创建 ANIME_2D 项目、角色和分集。
6. 在页面初始化 Style Bible 并保存版本。
7. 在页面创建角色设计并上传参考图片，保存设计版本。
8. 在页面保存三视图版本，确认 Front/Three-quarter/Side 三个独立 View。
9. 在页面创建 Timeline，保存两条 Track 和两条 Event。
10. 创建 MOTION_COMIC 项目并通过真实 API 创建 Panel 和版本；后续页面读取验收。
11. 刷新页面并停止/重启临时后端，再次读取全部 current 数据。
12. 三个临时项目通过业务 API 软删除。

结果：

- LIVE_ACTION、ANIME_2D、MOTION_COMIC 均覆盖 1440x900、768x1024、390x844。
- 每个产品三档各 1 张顶层截图；LIVE/ANIME 另各 3 张滚动详情截图；共 15 张。
- 15 个截图实际尺寸精确，SHA-256 全部唯一。
- 横向溢出 0，progressbar 0，consoleErrors 0，pageErrors 0，networkFailures 0，HTTP >=400 responses 0。
- 临时后端重启后 Live Profile、Camera、Anime Design、Timeline、Panel current 指针均可读取。
- 浏览器关闭后 `5174`、`8001` 均无监听；只保留正常 Compose 服务。

截图 SHA-256：

| 产品         | 场景          | 视口     | SHA-256                                                            |
| ------------ | ------------- | -------- | ------------------------------------------------------------------ |
| LIVE_ACTION  | 顶层          | 1440x900 | `A842779BFEA3DAE88FF641D5D3B69D9E0F4CA8501D0D8F0F1FE78B54CF8F62E3` |
| LIVE_ACTION  | 顶层          | 768x1024 | `CB5B9EC00556CA1924B28F9F7AA4CCCB8BEA184E34E230D9D0A6DB614B8B5BE1` |
| LIVE_ACTION  | 顶层          | 390x844  | `3363CD869B9AAFA1DDCAA56A533FBAD27D6B38B91C5C998926EB4FEB54BE7268` |
| LIVE_ACTION  | 机位详情      | 1440x900 | `543A9D67DB0461612186F18F03351260424436E59AB417227A67D2E4E12D3BA4` |
| LIVE_ACTION  | 机位详情      | 768x1024 | `1FCA8B2632214793994142FCE5B317B03CCA55BF90C826CDAC4561AF0D26AA2D` |
| LIVE_ACTION  | 机位详情      | 390x844  | `2358903BACBF1A346BC6642876381D616E6885B6F37DD759530431423A20D8C6` |
| ANIME_2D     | 顶层          | 1440x900 | `171D22E33E24344C5CE109F26EFF789C3D442CCAED92D5FF550FBDB528EA9CE2` |
| ANIME_2D     | 顶层          | 768x1024 | `87C2306DC7941DC18F379C9950AB9C670A0DB0B31DB567322A4CA0286F434863` |
| ANIME_2D     | 顶层          | 390x844  | `FA97FE7AE2D4DD1169E816D95D38C0C3F7BE81E9FDC5CAA961CCAE46AB62703A` |
| ANIME_2D     | Timeline 详情 | 1440x900 | `BE32BE6B5C387F91913F2AED4F77FFFC15232A1DDE6464C5D1BE45D1C3CFD864` |
| ANIME_2D     | Timeline 详情 | 768x1024 | `382DA53D270E854D5690BC1D9557ED3F750A4AF4A63180FC11C09851D4B451F6` |
| ANIME_2D     | Timeline 详情 | 390x844  | `521F43EDB79B888DF681214E777B238C555C8FB82653DC3672A51FEE05DD5449` |
| MOTION_COMIC | 顶层          | 1440x900 | `1CF2BA6110E42B86E64832FDFA3C24A71AF220C476F05684E39556E9ABCFA785` |
| MOTION_COMIC | 顶层          | 768x1024 | `2A2E87790E94E2C9FA8D5456C7F683236682A9C09FB9E8390B0E420E0C4A4502` |
| MOTION_COMIC | 顶层          | 390x844  | `7795564DC658E006559C795B233049051433B63575E7F362E34ECEAFDBEB5733` |

证据：

- `docs/verification/phase5-batch4b/browser-verification.json`
- `docs/verification/phase5-batch4b/test-results.json`
- `docs/verification/phase5-batch4b/migration-data-invariance.json`
- `docs/verification/phase5-batch4b/cleanup-evidence.json`
- `docs/verification/phase5-batch4b/*.png`

## 8. 已知问题与边界

- 当前仍是应用层组织/项目作用域与数据库复合约束，无正式认证、RBAC 或 RLS。
- 嵌套表单中的 View、Layer、Keyframe、Track、Event 和 Panel 引用使用 JSON 文本输入、服务端解析后写入独立业务表；尚未提供专业可视化编辑器。
- CostumeDesign 的 VariantVersion/OutfitVersion 选择在通用页面使用 ID 输入，真实解析和归属由 API/数据库校验。
- 尚未提供 Timeline 拖拽编辑、视频合成、FFmpeg 或真实动画执行。
- 尚无正式 Scene/Shot/Storyboard、Prompt/Review/Export、ContinuityIssue、Artifact、Agent 生产 Tool 或任务工作台。
- 尚无真实图片、视频、音频生成，未接入 ComfyUI/GPU 或 3D Rig/材质/灯光/渲染。
- 本批专业资料变化不会自动产生第六批 Artifact stale 传播。

## 9. Git 状态

- 分支：`phase5/production-foundation`
- 本地 HEAD：`31ebeb3c3e574795961f1a7328e02a8348c6e5b0`
- 既有与本批未提交修改完整保留。
- 未 commit。
- 未 push。
- 未创建 PR。
- 未合并 `main`。

## 10. 独立复核结论与完成边界

总控独立复核通过：

- 独立后端全量 pytest：`67 passed in 127.19s`。
- 前端 lint、typecheck、9 文件 27 项测试、161 modules build 全部通过。
- 全仓 `ruff check .` 为 `All checks passed!`，`ruff format --check .` 为 `129 files already formatted`。
- 独立执行 `alembic check` 无待生成操作；`0014 -> downgrade 0013 -> upgrade 0014` 成功，最终 head `20261130_0014`。
- 15 张截图 SHA-256 与证据文件一致且全部唯一；已人工检查 LIVE_ACTION、ANIME_2D、MOTION_COMIC 桌面和移动端画面。
- Compose frontend/backend/postgres/redis healthy，agent-worker running。
- 独立检查 Chrome/Chromium/Edge 进程数为 0，`5174`、`8001` 均无监听。

第四批 B 状态更新为通过，自动进入第五批“场景、事件、镜头和分镜”。继续不 commit、不 push、不创建 PR、不合并 `main`。
