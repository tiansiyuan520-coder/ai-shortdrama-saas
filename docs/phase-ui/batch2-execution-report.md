# 交互改造第 2 批：视觉风格库与题材选择执行报告

## 1. 报告状态

- 日期：2026-12-01（Asia/Shanghai）
- 分支：`phase-ui/creator-workspaces`
- 起始基线：`48a51254d2793f4587a4d5a0869b5a3fb64d60c0`
- 范围：仅完成“视觉风格库与题材选择”；未进入第 3 批
- Git：验证完成后只创建一个 Conventional Commit；不 push、不建 PR、不 merge
- 状态：自动化、真实 PostgreSQL/Valkey、迁移回放、Compose 和真实 Chrome 验收完成

## 2. 完成项

1. 创建作品继续遵循“起点 → 制作类型 → 题材与视觉风格 → 基本资料”的顺序。
2. 四类制作类型各提供 4 个可视化风格：真人、2D 动漫、3D 动漫、动态漫共 16 个。
3. 题材与视觉风格分层。题材使用 11 个稳定 genre key，不以“都市/悬疑/古装”等题材充当画风。
4. 风格卡显示主封面、角色/动作、场景/构图、氛围/光线参考图、名称、一句适用说明、色彩/光线/材质/人物比例/镜头语言/渲染特征标签。
5. 可查看 1600×1067 完整样例，并在预览中确认选择。
6. 可按制作类型、故事题材和风格特征标签筛选；筛选由服务端查询执行。
7. `AI 推荐 / 适合新手 / 热门` 来自服务端固定布尔字段，不随机生成。
8. 3D 动漫卡使用用户提供的三维视觉样例，并在卡片/预览中明确“真实 3D 渲染制作仍未开放”，未使用二维图冒充 3D。
9. 动态漫卡明确说明画面与分格是不代表已生成动态视频。
10. 创建时在同一事务保存制作类型、稳定风格 ID/版本、题材和项目选择关系；刷新后仍存在。
11. 项目概览显示当前风格、题材和版本，可在项目设置上下文打开同一风格库替换选择。
12. 保存失败显示服务端错误并保留旧选择；解除失败后重试成功。
13. 未新增“风格”一级导航；第 1 批的“项目概览 / AI 导演 / 标准制作台 / 无限画布”保持不变。
14. 小白页面未暴露 Prompt、Artifact、Tool 等内部技术词；机器可读元数据只在开发期证据和清单中可见。

## 3. 数据模型

迁移：`20261201_0030`，Revises `20261201_0029`。SQLAlchemy metadata 从 172 张增至 179 张。

| 表                             | 关键字段                                                                                | 约束与用途                                                       |
| ------------------------------ | --------------------------------------------------------------------------------------- | ---------------------------------------------------------------- |
| `style_catalog_styles`         | style key、production type、current version、status、order                              | 稳定风格身份；唯一 style key；只允许四制作类型和 ACTIVE/ARCHIVED |
| `style_catalog_versions`       | 名称、适用说明、色彩、光线、材质、人物比例、镜头、渲染、推荐标记、来源/授权状态、digest | 不可变风格版本；唯一 style/version；数据库触发器阻止更新和删除   |
| `style_catalog_media`          | role、ordinal、URL、尺寸、size、SHA、原始路径、原始 SHA、授权状态、用途                 | 每版本一张封面和三类参考；不可变；保留逐文件审计信息             |
| `style_catalog_genres`         | genre key、label、order                                                                 | 11 个稳定故事题材                                                |
| `style_catalog_version_genres` | version ID、genre key                                                                   | 风格与适用题材的多对多关系                                       |
| `style_catalog_version_tags`   | version ID、dimension、tag key、label、order                                            | 可查询的风格特征标签；复合主键                                   |
| `project_style_selections`     | org/project、style/version、production type、genre、selected by、时间                   | 每项目唯一当前选择；项目 Scope；版本必须支持所选题材             |

边界：

- 项目选择是独立关系，不把制作类型、题材和风格全部塞进一个 JSON。
- `projects.genre/style` 继续作为兼容显示镜像，在风格选择事务中从 catalog 同步；事实关系以 `project_style_selections` 与 catalog 为准。
- 项目已有 style selection 时，制作类型转换预览把 `style_selections` 计入正式资料 blocker，避免保留不兼容选择。
- 选择更新锁定 Project 行，然后锁/更新唯一 selection；并发首次写入只保留一行。

种子数据：

- 16 个稳定风格；
- 16 个 v1 版本；
- 64 个 Web 媒体记录；
- 11 个题材；
- 47 条版本/题材关系；
- 98 个版本特征标签。

## 4. API

新增/扩展：

| 方法 | 路径                                            | 说明                                                  |
| ---- | ----------------------------------------------- | ----------------------------------------------------- |
| GET  | `/api/v1/style-catalog`                         | 按 production type、genre、tag、q 查询当前风格版本    |
| GET  | `/api/v1/style-catalog/{style_id}`              | 读取单个当前风格与完整元数据                          |
| GET  | `/api/v1/projects/{project_id}/style-selection` | 读取项目选择；无选择返回 `null`                       |
| PUT  | `/api/v1/projects/{project_id}/style-selection` | 事务保存/替换项目选择；要求 EDITOR 或更高             |
| POST | `/api/v1/projects`                              | 可选同时提交 `style_id + genre_key`，与项目创建同事务 |

错误边界：

- 风格未开放/归档：`409 STYLE_NOT_AVAILABLE`
- 风格与项目制作类型不一致：`409 STYLE_PRODUCTION_TYPE_MISMATCH`
- 风格不支持所选题材：`409 STYLE_GENRE_MISMATCH`
- 未确认制作类型：`409 STYLE_PRODUCTION_TYPE_REQUIRED`
- 项目不可见/软删除：`404 PROJECT_NOT_FOUND`
- `style_id` 与 `genre_key` 不同时提供：`422 VALIDATION_ERROR`

OpenAPI 实测：267 paths / 388 operations，比第 1 批的 264 / 384 新增 3 条路径、4 个操作。

## 5. 前端

新增：

- `frontend/src/features/style-catalog/`
- `features/style-catalog/components/StyleLibrary.vue`
- `features/style-catalog/api.ts`
- `features/style-catalog/types.ts`
- `features/style-catalog/catalog.ts`
- `features/style-catalog/catalog.test.ts`

接入：

- `ProjectsPage.vue` 创建弹窗内嵌风格库；
- `ProjectDetailPage.vue` 项目概览与项目设置上下文打开/替换风格；
- 第 1 批 `ProjectTabs`、工作空间状态和项目路由未重做；
- 风格库支持加载、空、错误、保存失败和重试。

## 6. 素材与授权

详细逐文件来源、路径、用途和授权状态：

- [视觉风格素材清单](style-assets-inventory.md)
- [逐文件 SHA-256 清单](../verification/phase-ui/batch2/style-assets-manifest.json)
- [3D / 非 3D 来源分类复核](../verification/phase-ui/batch2/style-asset-validation.json)

汇总：

- 用户提供原型目录：`D:\AI片场\prototype\assets\looks`
- 未入库原图目录：`original/`，原始文件均约 3 MB、1881×1254
- 仓库 Web JPG：80 个，7,244,847 bytes
- Web JPG SHA-256：80 个全部唯一
- 全部状态：`USER_PROVIDED_PROTOTYPE_COMMERCIAL_CLEARANCE_PENDING`
- 没有新增字体、图标包或第三方运行时依赖
- 没有调用图片/视频模型，没有真实生成费用

3D 样例：

- 仅采用 `anim3d-*` 来源；
- 经人工目检具有三维体积、材质反射和体积光/全局光；
- UI 与 API 明确保留“原始生成链路待核实、真实 3D 渲染未开放”；
- 未把 `anim*` 二维图当成 3D，未把 3D 白模预演当正式 3D 渲染。

## 7. 自动化与真实数据库验证

后端：

- `uv run ruff check .`：通过
- `uv run ruff format --check .`：通过，206 files formatted
- `uv run pytest -q`：`117 passed in 125.28s`
- 数据库：真实 PostgreSQL `ai_shortdrama_test`
- 缓存：真实 Valkey test DB
- 模型凭据：测试启动前清空

前端：

- `pnpm lint`：通过
- `pnpm typecheck`：通过
- `pnpm test`：11 files / 34 tests passed
- `pnpm build`：203 modules，生产构建成功

新增集成测试覆盖：

- 四制作类型各 4 个风格；
- 3D 样例与授权/验证说明；
- 类型、题材、标签过滤；
- 创建时原子选择；
- 项目内替换与刷新持久化；
- 禁用风格、类型不匹配、题材不匹配；
- 项目隔离；
- 并发首次选择。

证据：

- [测试结果](../verification/phase-ui/batch2/test-results.json)

## 8. 迁移与数据保留

- 开发库升级前备份：`.codex-local/phase-ui-batch2-before-0030.dump`
- 备份大小：7,134,182 bytes
- 备份 SHA-256：`445c83dcbbb3fdf3fd4758c542f6e57edca0499263eb013197c0a9a7327ddbaa`
- 开发库：`0029 -> 0030`，当前 `20261201_0030 (head)`
- 独立库：空库 `upgrade head`
- 独立库：`0030 -> 0029 -> 0030`
- `alembic check`：无新操作
- 备份回放：恢复 172 张既有业务表、53,216 行；升级后比较 mismatch 0
- 新增表：正好 7 张

证据：

- [迁移验证](../verification/phase-ui/batch2/migration-verification.json)
- [数据保留比较](../verification/phase-ui/batch2/migration-data-preservation.json)

## 9. Compose 与接口

- frontend、backend、postgres、redis、agent-worker、production-worker 六服务全部 healthy
- 前后端镜像真实重建
- `/api/v1/health/ready`：HTTP 200，`healthy`
- `/api/docs` / OpenAPI：HTTP 200
- 风格目录引用的 80 个封面/预览/参考 URL 全部经 `8080` 静态服务返回 HTTP 200
- 容器 Alembic：`20261201_0030 (head)`

证据：

- [Compose / OpenAPI](../verification/phase-ui/batch2/compose-openapi-verification.json)

## 10. 真实 Chrome 验收

浏览器：

- 可执行文件：`C:\Program Files\Google\Chrome\Application\chrome.exe`
- 版本：Chrome `158.0.8127.89`
- 地址：`http://127.0.0.1:8080`

真实完成：

1. 在“开始创作”弹窗选择已有剧本起点；
2. 切换作品类型，验证 3D 过滤不混入 2D 卡；
3. 选择“悬疑”验证只出现适配风格，并确认题材不是画风名称；
4. 改选“仙侠”并按“体积云光”过滤；
5. 打开 3D 仙侠光影 1600×1067 完整样例；
6. 选择风格并创建真实 3D 动漫项目；
7. API 断言制作类型、题材、稳定风格 ID 和版本关系全部持久化；
8. 项目内从“家庭 · 3D 治愈萌系”成功替换为“仙侠 · 3D 仙侠光影”；
9. 受控注入一次 503：页面显示“风格未保存”，旧选择保持；
10. 解除失败后对同一目标重试成功；
11. 刷新后风格、题材和版本仍存在；
12. 项目一级导航保持第 1 批四项；
13. 没有新增“风格”一级导航；
14. 临时项目最终删除并返回 404。

三档视口核心截图：

| 状态         | 1440×900   | 768×1024   | 390×844    |
| ------------ | ---------- | ---------- | ---------- |
| 创建风格库   | 无横向溢出 | 无横向溢出 | 无横向溢出 |
| 大图完整预览 | 无横向溢出 | 无横向溢出 | 无横向溢出 |
| 项目已选风格 | 无横向溢出 | 无横向溢出 | 无横向溢出 |

字段实测：

| 视口     | `innerWidth` | `clientWidth` | `scrollWidth` | 截图实际宽×高 |
| -------- | ------------ | ------------- | ------------- | ------------- |
| 1440×900 | 1440         | 1440          | 1440          | 1440×900      |
| 768×1024 | 768          | 768           | 768           | 768×1024      |
| 390×844  | 390          | 390           | 390           | 390×844       |

共 10 张 PNG：9 张三态核心截图 + 1 张保存失败截图。10 个 SHA-256 全部唯一，文件实际尺寸与浏览器 JSON 一致。`pageErrors=[]`、意外 `consoleErrors=[]`、request failures=0；受控 503 的页面提示和单条预期 console 记录单独保存在 `expectedControlledErrors / expectedConsoleErrors`。

证据：

- [浏览器 JSON](../verification/phase-ui/batch2/browser-verification.json)
- [PNG 尺寸与哈希复核](../verification/phase-ui/batch2/screenshot-pixel-verification.json)
- `docs/verification/phase-ui/batch2/create-style-library-{1440x900,768x1024,390x844}.png`
- `docs/verification/phase-ui/batch2/style-preview-{1440x900,768x1024,390x844}.png`
- `docs/verification/phase-ui/batch2/project-selected-style-{1440x900,768x1024,390x844}.png`
- `docs/verification/phase-ui/batch2/style-save-error-1440x900.png`

验收结束后 Playwright 真实 Chrome 已关闭；`5174 / 8001 / 9222` 无测试监听。

敏感信息扫描覆盖 128 个新增/修改文件：真实私钥、Bearer Token、非占位 API Key、数据库密码和 `sk-*` 密钥匹配数均为 0。README 中保留的 `<从密钥系统注入>` 属于占位说明，不是凭据。

## 11. 已知问题与边界

1. 所有素材仅供开发期使用，商业授权、肖像/商标/AI 生成权利链尚未审查。
2. 3D 卡有真实三维视觉样例，但真实 3D 角色、绑定、动作、材质渲染和 Provider/Worker 仍未实现；卡片已明确未开放。
3. 动态漫卡只有二维画面和分格方向，没有真实动作或动态视频样例。
4. 风格只保存适用题材与视觉特征，尚未自动把风格参数注入 Prompt/角色/场景/镜头；这属于后续制作链路。
5. 项目正式认证、完整 RBAC 和 RLS 仍未实现；当前继续使用 development/test actor 与应用层 Project Scope。
6. 已有无风格选择的旧项目仍可打开风格库；正式类型转换为避免残留不兼容风格，要求先治理已有选择。
7. 本批不包含 AI 导演真实状态机、统一生成费用门禁、标准制作台阶段重构、真实媒体生成或 3D 渲染。

## 12. 下一批建议

1. 第 3 批严格按任务书进入“标准制作台阶段式工作台”。
2. 将风格选择作为项目默认视觉上下文，通过明确 Adapter 注入后续 Prompt/角色/场景/镜头，不复制第二套风格正文。
3. 在制作台阶段映射时保留当前风格入口，但继续放在项目设置/概览上下文，不新增一级“风格”导航。
4. 正式商用前建立素材替换/授权复核流程，并把 `PENDING_REVIEW` 状态接入发布门禁。
5. 真实 3D 动漫能力另立 Render Adapter/Worker 任务，不以视觉样例替代真实渲染验收。
