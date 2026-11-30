# 第五阶段第四批 A：版本化资产与连续性核心执行报告

## 1. 执行信息

- 日期：2026-11-30（Asia/Shanghai）
- 基线：`31ebeb3c3e574795961f1a7328e02a8348c6e5b0`
- 分支：`phase5/production-foundation`
- Alembic head：`20261130_0013`
- 状态：主体实现、负责人复核阻塞项修复与独立复核全部通过；第四批 B 已派发
- 边界：未进入第四批 B，未进入第五批；未实现真人/动漫完整专属资料库、Scene、StoryEvent、Shot、Storyboard、Prompt、Review、ContinuityIssue、Artifact、Export、真实模型或真实媒体生成

## 2. 完成范围

### 2.1 统一 AssetVersion

- `assets` 保留稳定身份和旧展示字段，新增 `current_version_id`、`revision`。
- 新增不可变 `asset_versions`；版本包含名称、摘要、描述、别名快照、状态、content digest、basis digest 和创建人。
- current 由 `assets.current_version_id` 唯一表示，版本表没有 `current/is_current` 布尔字段。
- 版本只追加；旧资产编辑、媒体挂载和媒体卸载都会创建新版本，不原地覆盖历史快照。

### 2.2 类型版本详情

- 新增 `character_asset_version_details`、`scene_asset_version_details`、`prop_asset_version_details`。
- Character、Scene、Prop 的现有结构化详情均复制到 v1 版本详情。
- 旧 `asset_character_details / asset_scene_details / asset_prop_details` 保留，仅作为兼容来源和旧数据回退；current 存在时不作为新编辑事实源。

### 2.3 Alias 与媒体绑定

- 新增 `asset_aliases`；别名使用 NFC、trim、casefold 规范化，并按 `(asset_id, normalized_alias, locale)` 唯一。
- 旧 `assets.aliases` 文本保留；页面提供候选预览，不自动不可逆拆分。
- 新增 `asset_media_bindings`，每个绑定恰好指向 AssetVersion 或 AssetVariantVersion。
- 媒体角色支持 `REFERENCE / MODEL_SHEET / MULTI_ANGLE / VOICE / GENERATED_LOOK`，同时保留其他规范化角色值。
- 旧 `asset_media_links` 保留；迁移时复制到 v1 版本绑定。

### 2.4 Variant

- 新增稳定 `asset_variants` 与不可变 `asset_variant_versions`。
- Variant 类型支持 `COSTUME / AGE / INJURY / WEATHER / STATE / PRODUCT_CONFIGURATION`。
- 多个造型共享原 `Asset.id`；Variant 版本扩展属性使用 JSONB，schema version 必填且上限 16 KB。
- Variant current 和 revision 位于稳定父对象，激活使用 `base_revision + expected_current_version_id`。
- VariantVersion 必须记录同 Asset 的 `source_asset_version_id`，由复合外键兜底；来源 AssetVersion 摘要进入 Variant content/basis digest。
- VariantVersion 支持独立媒体集合和媒体 API，媒体变化通过新 VariantVersion 追加。

### 2.5 CharacterState / Outfit

- 新增 `character_states / character_state_versions` 与 `character_outfits / character_outfit_versions`。
- State 版本保存年龄、伤势、情绪、知情、身体、分集有效期和变化原因；分集必须同项目且起止顺序合理。
- Outfit 版本可绑定同一角色的 AssetVariantVersion；跨角色 Variant 被拒绝。
- 新增 `character_state_outfit_links`；数据库复合外键保证 State 版本和 Outfit 版本属于同一项目、同一角色。

### 2.6 负责人复核阻塞项修复

- AssetVersion 和 VariantVersion 改为先构造完整目标媒体集合，再计算 `content_digest`；摘要包含核心内容、类型详情或属性、媒体 ID、role、ordinal 和媒体 SHA-256。
- 版本、类型详情和全部媒体绑定在同一未提交事务写入；历史版本不存在提交后追加或删除媒体的路径。
- Asset media add/remove 和变体 media add/remove 均先生成完整目标快照，再创建并激活新版本。
- 旧 Asset PATCH 的 `reference_media_id` 在摘要计算前进入目标媒体集合。
- VariantVersion 新增非空 `source_asset_version_id` 和同组织/项目/asset 复合外键；未指定来源时使用 Asset current，current 为空返回 `409 ASSET_VERSION_REQUIRED`。
- 新增 VariantVersion 媒体 GET/POST/DELETE；历史版本写操作返回 `409 ASSET_VERSION_IMMUTABLE`。
- 媒体被任一 AssetVersion 或 VariantVersion 引用时删除返回 `409 MEDIA_IN_USE`；资产软删除或当前版本 detach 不解除历史引用。

## 3. 数据模型与迁移

### 3.1 `20261130_0011`

`20261130_0011_asset_version_spine.py`：

- 扩展 `assets.current_version_id / revision`。
- 新增 AssetVersion、三类版本详情、Alias、Variant、VariantVersion 和 MediaBinding。
- 为 `media_assets` 增加 `(organization_id, project_id, id)` 唯一键，支持媒体同项目复合外键。
- 为 AssetVersion、VariantVersion 增加 current 指针所需的父对象/版本复合唯一键与可延迟外键。
- Backfill 每个未删除 Asset 的 v1 内容和类型详情，current 指向该 v1；删除资产不生成 v1。
- 将有效旧 AssetMediaLink 复制为 v1 版本媒体绑定，旧关联保留。

### 3.2 `20261130_0012`

`20261130_0012_character_state_outfit.py`：

- 新增 CharacterState/Version、CharacterOutfit/Version 和 State/Outfit Link。
- 所有稳定对象包含组织、项目、revision、current 和 timestamps。
- 所有版本和关联使用同组织/同项目复合外键与 `ON DELETE RESTRICT`。

### 3.3 `20261130_0013`

`20261130_0013_asset_version_basis_hardening.py`：

- 增加 AssetVersion `(organization_id, project_id, asset_id, id)` 复合唯一键。
- 为 AssetVariantVersion 增加非空 `source_asset_version_id` 和对应复合外键。
- 回填已有 VariantVersion 来源为所属 Asset 的 current AssetVersion；无 current 时明确失败并回滚，不伪造来源。
- 按包含完整媒体快照的新算法重算现有 AssetVersion content digest。
- 回填来源后重算 VariantVersion content/basis digest，摘要包含源 AssetVersion ID/content digest。
- downgrade 只移除来源列和约束，不删除版本行。

### 3.3 迁移验证

- 独立测试库 `ai_shortdrama_phase4a_test` 完成 `0010 -> 0011 -> 0012`。
- `0012 -> 0011 -> 0012` 单项回滚/恢复通过。
- `0011/0012 -> 0010 -> head` 联合回滚/恢复通过。
- 测试回填：4 个 Asset 中 3 个未删除资产生成 3 个 v1；软删除资产不建版本；Character/Scene/Prop 版本详情各 1；1 条旧媒体关联复制为 1 条版本绑定，旧关联保留。
- 开发库从 `0007` 实际升级到 `0012`；6 个活动资产全部生成 current v1。
- 开发库继续升级到 `0013`；修复前备份 `.codex-local/phase5-batch4a-fix-before-0013.dump`，5,769,886 bytes。
- `0013` 在专用修复库完成 `upgrade -> downgrade 0012 -> upgrade 0013`；已有 VariantVersion 来源回填和摘要重算通过。
- 旧测试库中一条直接 ORM 测试产生的孤立 VariantVersion 无 current AssetVersion，`0013` 按设计失败并完整回滚，未伪造来源。
- 开发库升级前后，23 组旧核心/第二批表的行数和旧字段数据摘要完全一致；大工作流数据未改写。
- 版本表不存在 `current/is_current`；`alembic check` 无新升级操作。
- 升级前逻辑备份：`.codex-local/phase5-batch4a-dev-before.dump`，5,582,353 bytes。

## 4. API

OpenAPI 路径由 78 增至 100。新增接口均要求项目作用域，项目软删除后直接资源入口统一 404。

### 4.1 Asset / Version

- `GET/POST /api/v1/assets/{asset_id}/versions`
- `GET /api/v1/asset-versions/{version_id}`
- `POST /api/v1/asset-versions/{version_id}/activate`

### 4.2 Alias

- `GET /api/v1/assets/{asset_id}/aliases/import-preview`
- `GET/POST /api/v1/assets/{asset_id}/aliases`
- `DELETE /api/v1/assets/{asset_id}/aliases/{alias_id}`

### 4.3 Media Binding

- `GET/POST /api/v1/asset-versions/{version_id}/media`
- `DELETE /api/v1/asset-versions/{version_id}/media/{binding_id}`

### 4.4 Variant

- `GET/POST /api/v1/assets/{asset_id}/variants`
- `GET /api/v1/asset-variants/{variant_id}`
- `GET/POST /api/v1/asset-variants/{variant_id}/versions`
- `POST /api/v1/asset-variant-versions/{version_id}/activate`
- `GET/POST /api/v1/asset-variant-versions/{version_id}/media`
- `DELETE /api/v1/asset-variant-versions/{version_id}/media/{binding_id}`

### 4.5 Character Continuity

- `GET/POST /api/v1/assets/{character_asset_id}/states`
- `GET/POST /api/v1/character-states/{state_id}/versions`
- `POST /api/v1/character-state-versions/{version_id}/activate`
- `GET/POST /api/v1/assets/{character_asset_id}/outfits`
- `GET/POST /api/v1/character-outfits/{outfit_id}/versions`
- `POST /api/v1/character-outfit-versions/{version_id}/activate`
- `GET/POST/DELETE /api/v1/character-state-versions/{version_id}/outfits`

旧 `GET/PATCH/DELETE /assets` 和 `/assets/{id}/media` 保留。旧 PATCH 自动创建并激活新版本；旧媒体挂载/卸载自动生成当前版本快照。

## 5. 前端

保持 V1 五组导航。新增路由：

- `/projects/:projectId/assets/:assetId`

资产详情页提供：

- 当前 AssetVersion、current/legacy 提示、版本历史与激活。
- Character/Scene/Prop 类型详情编辑，新保存自动创建版本。
- Alias 规范化列表、删除和旧文本导入预览。
- 当前版本媒体绑定与卸载，操作形成新版本。
- Variant/VariantVersion 创建、来源 AssetVersion、属性 JSON、历史和激活。
- VariantVersion 媒体显示、增删和来源版本提示；媒体变化自动形成新 VariantVersion。
- CharacterState/Outfit 创建、版本历史、激活及同角色关联。

现有 AssetsPage 保留列表和编辑；新增“打开资产版本”入口，旧编辑继续可用并生成新版本。未展示假 AI 生成或任务进度。

## 6. 自动化验证

- Ruff：通过
- Ruff format：121 个文件通过
- 后端全量 pytest：`65 passed in 98.20s`
- 测试库：`ai_shortdrama_phase4a_test`
- 业务库：`ai_shortdrama`
- 模型凭据：测试进程强制清空，未调用真实模型
- 前端 lint：通过
- 前端 typecheck：通过
- 前端测试：9 个文件、27 项通过
- 前端生产构建：157 modules
- Compose config：通过
- Compose 服务：backend/frontend/postgres/redis healthy，agent-worker running
- 后端 ready、前端首页、OpenAPI：HTTP 200

覆盖：

- 三类资产创建自动 v1，编辑生成 v2，旧 v1 详情不可变。
- 历史版本激活、并发版本号稳定和并发激活仅一个成功。
- Alias NFC/trim/casefold 规范化、唯一冲突和旧文本预览。
- 媒体绑定/卸载形成新版本，历史版本媒体保持，历史版本写操作 409。
- Variant 多造型共享 Asset ID、来源 AssetVersion、Variant 媒体、current 激活和属性大小限制。
- Asset/Variant 媒体集合变化会改变摘要；重复绑定不产生新版本，历史媒体保持不变。
- 被版本引用媒体返回 `409 MEDIA_IN_USE`；无版本引用媒体可删除。
- State/Outfit 版本、跨角色拒绝、同角色关联和分集范围顺序。
- 跨项目直接资源 404；项目软删除后全部新直接入口统一 404。
- CharacterBible 和 EpisodeAssetLink 继续使用稳定 Asset ID。
- 数据库 current 跨父对象、绑定双版本/零版本、同角色 Link 和删除 current 版本负向约束。

## 7. 浏览器验收

真实 Chrome 单次 Playwright 流程：

1. 运行中临时 API 和 Vite 均使用当前源码。
2. 通过真实 API 创建项目、Character/Scene/Prop、EpisodeAssetLink 和 CharacterBible。
3. 在素材页上传真实 1×1 PNG。
4. 在旧 AssetsPage 编辑角色，自动形成新版本。
5. 打开资产详情，激活历史 v1，再切回 current v2。
6. 将上传媒体关联为版本快照。
7. 创建 COSTUME Variant 和版本，并显示来源 AssetVersion。
8. 在 UI 将真实图片绑定到当前 VariantVersion，确认摘要变化。
9. 创建 CharacterState 和版本、Outfit 和版本，并关联同一角色。
10. 刷新页面后数据仍读取。
11. 停止并重启临时后端，页面重新加载后版本和连续性数据仍读取。

结果：

- Character/Scene/Prop × 1440x900、768x1024、390x844，共 9 张截图。
- 9 张截图尺寸精确，横向溢出 0，progressbar 0，任务中心始终禁用。
- consoleErrors、pageErrors、networkFailures 均为 0。
- VariantVersion 媒体绑定成功，新 VariantVersion digest 与绑定前不同，来源 AssetVersion 保持不变。
- 临时项目软删除后项目读取 404 且不在活动项目列表。
- 浏览器已关闭，临时后端 `8001` 和 Vite `5174` 端口均已关闭；只保留正常 Compose 服务。

证据：

- `docs/verification/phase5-batch4a-revalidation/browser-verification.json`
- `docs/verification/phase5-batch4a-revalidation/test-results.json`
- `docs/verification/phase5-batch4a-revalidation/asset-character-*.jpg`
- `docs/verification/phase5-batch4a-revalidation/asset-scene-*.jpg`
- `docs/verification/phase5-batch4a-revalidation/asset-prop-*.jpg`
- 原始 `docs/verification/phase5-batch4a/` 保留，不覆盖历史证据

## 8. 已知问题与未完成项

- Compose 重建时 `ghcr.io/astral-sh/uv:0.13.10` TLS 握手超时；前端新镜像已构建，后端/Worker 使用同版本缓存镜像并只读挂载当前源码和迁移后恢复。该本地覆盖文件在 `.codex-local/`，未改 Dockerfile 或依赖。
- 当前无正式认证、RBAC 或 RLS，仅有应用层 org/project 作用域和数据库复合约束。
- Alias 旧文本仅做预览，不自动拆分。
- Variant 属性只做 schema version 和 16 KB 上限，不提供真人/动漫专属字段校验；属于第四批 B。
- State/Outfit 页面为基础表单，不支持批量编排、时间线或跨集连续性自动推导。
- Stale/Review/Artifact Basis 留到第六批；本批变化不会自动传播 stale。
- 未实现 Scene、StoryEvent、Shot、Storyboard、Prompt、Review、Export、真实模型或真实媒体生成。

## 9. Git 状态

- 分支：`phase5/production-foundation`
- 基线/本地 HEAD/`origin/main`：`31ebeb3c3e574795961f1a7328e02a8348c6e5b0`
- 既有和本轮未提交工作区完整保留；当前 32 个已跟踪文件修改、169 个未跟踪文件
- 未 commit
- 未 push
- 未创建 PR
- 未合并 `main`

## 10. 复核结论与下一批

第四批 A 独立复核通过：

- 后端全量 pytest `65 passed in 32.01s`。
- Ruff 与格式检查通过，123 个文件格式正确。
- 前端 9 个测试文件、27 项测试通过，生产构建 157 modules。
- Alembic head `20261130_0013`，`alembic check` 无待生成操作。
- OpenAPI 为 100 条路径；Compose backend/frontend/postgres/redis healthy，agent-worker running。
- 九张 Character/Scene/Prop × 三档截图 SHA-256 全部唯一，无溢出、无 console/page/network error。
- 浏览器流程结束后 Chrome/Playwright、临时 Vite 与临时后端均已关闭，`5174/8001` 无监听。

据此自动进入第四批 B“真人/2D 动漫专业资产体系”，继续不 commit、不 push、不创建 PR、不合并 `main`。
