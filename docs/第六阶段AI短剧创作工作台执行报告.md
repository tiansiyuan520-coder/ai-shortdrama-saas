# 第六阶段 AI 短剧创作工作台执行报告

## 1. 报告状态

- 日期：2026-11-29 01:26（Asia/Shanghai）
- 分支：`phase6/studio-workbench`（从 `phase4/task1-engineering-foundation` 保留工作树创建）
- 会话开始复核提交：`61dc548`
- 当前 HEAD：`d195a8e`（会话期间由负责人提交的阶段一验收文档提交，不属于本次自动提交）
- 状态：第六阶段任务书范围内已完成开发、Compose 运行、完整验收、提交、推送和 CI，等待负责人确认合并
- Git：功能提交 `3fb306b`，CI 触发修复提交 `8ec6a97`，均已推送到 `origin/phase6/studio-workbench`
- GitHub Actions：run `46171258283` 已完成，结论 `success`；Backend、Frontend、Compose configuration 三个 job 全部成功
- 合并：未合并到 `main`
- 运行方式：Docker Compose 四服务，frontend、backend、postgres、redis 全部 healthy

## 2. 验收结论

第六阶段交付为真实可操作的工作台，而非静态页面。项目、剧本、分集、角色、场景、道具、素材及关联关系均可写入 PostgreSQL 并重新读取；前端、后端、迁移、自动化测试、真实浏览器操作和服务重启持久化均已实际验证。

恢复 VPN 后，完整 `docker compose build` 已真实执行成功，frontend 和 backend 镜像均完成导出并标记为 `Built`。随后执行 `docker compose up -d --build`，四服务稳定后全部 healthy。Compose 构建、运行健康、Compose 页面流程和容器重启持久化分别验证，不以本机 Uvicorn/Vite 的结果替代。

### Compose 镜像构建门禁

- 执行命令：`docker compose build`
- 结果：退出码 0
- frontend：`Image ai-shortdrama-saas-frontend Built`
- backend：`Image ai-shortdrama-saas-backend Built`
- `uv` 镜像元数据获取成功，后端依赖与代码层完成镜像导出
- 此结果只证明镜像构建成功，不单独证明四服务运行健康

### Compose 四服务运行门禁

- 状态：通过
- `frontend`、`backend`、`postgres`、`redis` 全部 `Up ... (healthy)`
- 容器内 Alembic：`20261129_0002 (head)`
- `8080` 首页、`/api/v1/health/ready`、`/api/docs`、`/api/openapi.json` 均为 HTTP 200
- healthy 响应只包含服务状态与 latency，不含连接串、密码、容器地址或内部主机名
- 现有 PostgreSQL/Valkey 数据卷保留，未删除或重建
- 通过 Compose 页面创建临时项目，刷新后仍可读取
- backend 容器重启后，Compose API 恢复 healthy，页面中的临时项目仍可读取
- 最后通过 Compose 页面删除临时项目，活动项目数恢复为 0

## 3. 前置条件与基线复核

已完成的复核：

- `README.md`、`docs/开发进度.md`、`docs/工作日志.md`、交接包 V1、架构 V2、技术选型、数据库/API 草案均已阅读。
- 起始 Git 工作区干净，HEAD 为 `61dc548`，与远端同名分支一致。
- 会话期间负责人另行提交 `d195a8e docs: record phase one acceptance and CI success`；本阶段改动基于该提交继续，未覆盖其内容，也未自动提交。
- 第四阶段四服务运行与健康证据可复核。
- PostgreSQL、Valkey、uv、pnpm、Python、Node 均可本机运行。
- `git pull --ff-only` 因当前 GitHub 网络连接被重置失败；未覆盖本地工作区，后续开发基于当前已验收分支继续进行。

发现并记录的文档冲突：

1. 根目录产品需求和系统架构仍写着“当前不开发业务代码”，但本次最新任务书明确要求开发第六阶段工作台。
2. 根目录数据库设计仍是概念草案，没有本阶段所需的完整字段和关系；本次依据最新任务书、阶段一已接受技术基线及 `architecture-v2` 参考模型实现，并写入 ADR-005。
3. Organization 是否作为 Tenant 尚无负责人正式确认；本阶段只保留内部默认组织作用域，不实现完整租户、登录或 RBAC。

## 4. 完成的功能

### 项目管理

- 项目列表、创建、详情、编辑、状态、封面和二次确认删除。
- 基本信息包含名称、简介、内容模式、题材、风格、目标受众、预计集数、单集时长、状态、创建/更新时间。
- 删除将项目和子业务记录软删除，保留历史记录。

### 剧本管理

- 项目内多剧本创建、查看、标题/状态编辑、文本保存和删除。
- 每次内容变化生成不可变版本，可查看版本列表和备注。
- 有关联分集时阻止删除剧本。

### 分集管理

- 项目内多分集创建、查看、正文/标题/梗概/状态/时长编辑和删除。
- 全量顺序提交与上下移动，服务端校验顺序集合完整且无重复。
- 支持关联角色、场景、道具和素材。

### 角色、场景、道具

- 统一资产实体保存稳定 ID、项目归属、类型、名称、别名、简介、描述、状态和关联。
- 角色含性别、年龄、性格、外貌、背景、定位。
- 场景含类型、地点、时间氛围、光线氛围、风格描述。
- 道具含类型、外观和使用状态。
- 三类资产均支持创建、编辑、删除、引用素材和多集复用。

### 素材

- 支持 JPG/PNG/WebP/GIF、MP4/WebM/MOV、MP3/WAV/OGG、PDF/DOC/DOCX/TXT/Markdown/ZIP。
- 单文件限制 50 MB，服务端流式写入并计算 SHA-256、大小和 MIME。
- 文件由 `MediaStoragePort` 管理；本地适配器使用持久目录和 `.trash` 回收目录。
- 素材可关联到项目和分集，也可作为角色/场景/道具参考素材。
- 前端支持图片、视频、音频预览，文档下载和二次确认删除。

### 业务关系

独立关系表覆盖：

- 项目与剧本、分集、资产、素材。
- 分集与角色、场景、道具。
- 分集与素材。
- 资产与参考素材。

未使用单个 JSON 字段代替可查询业务关系。

## 5. 新增和修改的文件

### 后端新增

- `backend/app/application/common.py`
- `backend/app/application/projects.py`
- `backend/app/application/scripts.py`
- `backend/app/application/episodes.py`
- `backend/app/application/assets.py`
- `backend/app/application/media.py`
- `backend/app/api/v1/dependencies.py`
- `backend/app/api/v1/routes/projects.py`
- `backend/app/api/v1/routes/scripts.py`
- `backend/app/api/v1/routes/episodes.py`
- `backend/app/api/v1/routes/assets.py`
- `backend/app/api/v1/routes/media.py`
- `backend/app/schemas/studio.py`
- `backend/app/infrastructure/storage.py`
- `backend/migrations/versions/20261129_0002_studio_domain.py`
- `backend/tests/test_studio_integration.py`

### 后端修改

- `backend/app/api/v1/router.py`
- `backend/app/core/config.py`
- `backend/app/core/errors.py`
- `backend/app/infrastructure/database.py`
- `backend/app/infrastructure/database_models.py`
- `backend/app/main.py`
- `backend/pyproject.toml`
- `backend/uv.lock`

### 前端新增

- `frontend/src/features/studio/api.ts`
- `frontend/src/features/studio/types.ts`
- `frontend/src/features/studio/format.ts`
- `frontend/src/features/studio/components/AppDialog.vue`
- `frontend/src/features/studio/components/ProjectTabs.vue`
- `frontend/src/features/studio/components/StatePanel.vue`
- `frontend/src/features/studio/components/StudioPageHeader.vue`
- `frontend/src/pages/ProjectsPage.vue`
- `frontend/src/pages/ProjectDetailPage.vue`
- `frontend/src/pages/ScriptsPage.vue`
- `frontend/src/pages/EpisodesPage.vue`
- `frontend/src/pages/AssetsPage.vue`
- `frontend/src/pages/MediaPage.vue`
- `frontend/public/favicon.svg`

### 前端修改

- `frontend/src/App.vue`
- `frontend/src/router/index.ts`
- `frontend/src/shared/api/client.ts`
- `frontend/src/styles/base.css`
- `frontend/eslint.config.js`
- `frontend/index.html`

### 工程与文档

- `docker-compose.yml`
- `.env.example`
- `README.md`
- `docs/开发决策记录.md`
- `docs/开发进度.md`
- `docs/工作日志.md`
- `docs/开源组件实际采用清单.md`
- `docs/third-party/README.md`
- `docs/third-party/backend-inventory.json`
- `docs/third-party/frontend-inventory.json`
- `docs/verification/phase6-project-list.png`
- `docs/verification/phase6-project-detail.png`
- `docs/verification/phase6-project-cover.png`
- `docs/verification/phase6-studio-browser-verification.json`
- `docs/verification/phase6-restart-persistence.json`
- `docs/verification/phase6-compose-after-restart.png`
- `docs/verification/phase6-compose-verification.json`

## 6. 数据库模型与迁移

迁移版本：`20261129_0002_studio_domain`，前置版本 `20261128_0001`。

新增 12 张业务表：

| 表 | 用途 |
| --- | --- |
| `projects` | 短剧项目 |
| `scripts` | 项目剧本当前内容 |
| `script_revisions` | 剧本不可变版本 |
| `episodes` | 分集正文、状态和排序 |
| `media_assets` | 素材对象元数据 |
| `assets` | 角色/场景/道具统一资产 |
| `asset_character_details` | 角色专属结构字段 |
| `asset_scene_details` | 场景专属结构字段 |
| `asset_prop_details` | 道具专属结构字段 |
| `episode_asset_links` | 分集和资产多对多关系 |
| `asset_media_links` | 资产和参考素材关系 |
| `episode_media_links` | 分集和素材关系 |

模型规则：

- 所有业务主表和关系表含 `organization_id`，当前写入内部默认组织作用域。
- 主键使用 UUID；业务对象均有稳定独立 ID。
- 时间使用带时区 PostgreSQL `timestamptz`，创建/更新时间由数据库维护。
- 项目封面通过外键指向项目素材，删除素材时 `SET NULL`。
- 类型、状态使用数据库检查约束，关键查询关系建立索引。
- 删除业务对象使用 `deleted_at` 软删除；当前素材对象删除移入存储回收区。

真实迁移验证：

- 独立临时 PostgreSQL 库完成 `upgrade -> downgrade base -> upgrade head`。
- 当前 `ai_shortdrama` 库完成 `0002 -> 0001 -> 0002`。
- 最终版本：`20261129_0002 (head)`。
- 数据库实际存在 `fk_projects_cover_media` 外键。
- 临时迁移测试数据库已删除。

## 7. API 接口清单

OpenAPI 当前包含 22 个路径、39 个方法，文档地址 `/api/docs`。

### 项目

| 方法 | 路径 |
| --- | --- |
| GET | `/api/v1/projects` |
| POST | `/api/v1/projects` |
| GET | `/api/v1/projects/{project_id}` |
| PATCH | `/api/v1/projects/{project_id}` |
| DELETE | `/api/v1/projects/{project_id}` |

### 剧本

| 方法 | 路径 |
| --- | --- |
| GET | `/api/v1/projects/{project_id}/scripts` |
| POST | `/api/v1/projects/{project_id}/scripts` |
| GET | `/api/v1/scripts/{script_id}` |
| PATCH | `/api/v1/scripts/{script_id}` |
| POST | `/api/v1/scripts/{script_id}/save` |
| GET | `/api/v1/scripts/{script_id}/revisions` |
| DELETE | `/api/v1/scripts/{script_id}` |

### 分集与关联

| 方法 | 路径 |
| --- | --- |
| GET | `/api/v1/projects/{project_id}/episodes` |
| POST | `/api/v1/projects/{project_id}/episodes` |
| POST | `/api/v1/projects/{project_id}/episodes/reorder` |
| GET | `/api/v1/episodes/{episode_id}` |
| PATCH | `/api/v1/episodes/{episode_id}` |
| DELETE | `/api/v1/episodes/{episode_id}` |
| GET/POST | `/api/v1/episodes/{episode_id}/assets` |
| DELETE | `/api/v1/episodes/{episode_id}/assets/{asset_id}` |
| GET/POST | `/api/v1/episodes/{episode_id}/media` |
| DELETE | `/api/v1/episodes/{episode_id}/media/{media_id}` |

### 资产

| 方法 | 路径 |
| --- | --- |
| GET/POST | `/api/v1/projects/{project_id}/assets` |
| GET/PATCH/DELETE | `/api/v1/assets/{asset_id}` |
| POST | `/api/v1/assets/{asset_id}/media` |
| DELETE | `/api/v1/assets/{asset_id}/media/{media_id}` |

### 素材与健康检查

| 方法 | 路径 |
| --- | --- |
| GET/POST | `/api/v1/projects/{project_id}/media` |
| GET/PATCH/DELETE | `/api/v1/media/{media_id}` |
| GET | `/api/v1/media/{media_id}/content` |
| GET | `/api/v1/health/live` |
| GET | `/api/v1/health/ready` |

统一错误结构沿用请求 ID 和稳定错误码；业务校验、资源不存在、冲突和不支持媒体类型不会返回内部堆栈。

## 8. 开源组件与许可证

本阶段新增直接依赖：

| 组件 | 版本 | 许可证 | 用途 | 结论 |
| --- | --- | --- | --- | --- |
| `python-multipart` | 0.0.34 | Apache-2.0 | FastAPI multipart 上传解析 | 使用；类型、大小和存储边界仍由业务层控制 |

沿用并实际使用：

| 组件 | 版本 | 许可证 | 用途 |
| --- | --- | --- | --- |
| Vue | 3.5.46 | MIT | 前端框架 |
| Vue Router | 5.5.3 | MIT | 页面路由 |
| Pinia | 4.1.0 | MIT | 既有 UI 状态基础 |
| Element Plus | 2.14.9 | MIT | 基础按钮/标签 |
| TypeScript | 6.0.3 | Apache-2.0 | 类型检查 |
| Vite | 8.4.0 | MIT | 构建与开发服务 |
| FastAPI | 0.165.0 | MIT | API/OpenAPI |
| Pydantic | 2.14.4 | MIT | 请求/响应校验 |
| SQLAlchemy | 2.1.9 | MIT | async ORM |
| Alembic | 1.20.1 | MIT | 迁移 |
| asyncpg | 0.32.0 | Apache-2.0 | PostgreSQL 驱动 |
| PostgreSQL 16 Alpine | 16 | PostgreSQL License + Alpine 包 | 业务事实源 |
| Valkey 8 Alpine | 8 | BSD-3-Clause + Alpine 包 | 缓存 |

文件存储、路径解析和 SHA-256 使用 Python 标准库，没有引入新的对象存储 SDK。浏览器验收使用工作区外的 `playwright-core` 工具，不加入项目运行时依赖。

未采用 Tiptap、ArtPlayer、对象存储 SDK、FFmpeg、DBOS、PydanticAI、MCP 或任何 GPU/ComfyUI Provider，避免超出本阶段范围。

## 9. 实际测试与证据

### 后端质量与 API 测试

命令：

```powershell
uv run ruff check .
uv run ruff format --check .
$env:TEST_DATABASE_URL="postgresql+asyncpg://.../ai_shortdrama"
$env:TEST_REDIS_URL="redis://127.0.0.1:6379/0"
uv run pytest -q
```

结果：`8 passed in 2.39s`。

集成测试覆盖：

- 项目创建、修改、查询、软删除、服务重启后读取。
- 剧本创建、第二版本保存、版本倒序读取。
- 三个分集创建、正文修改、排序、删除。
- 角色、场景、道具创建、编辑、删除。
- 图片上传、元数据读取、内容字节一致性和 SHA-256。
- 资产参考素材、分集资产、分集素材和项目封面关联。
- 素材删除后内容返回 404，项目封面自动清空，活动文件目录为空。
- 项目删除后项目、剧本和分集均不可访问。

### 前端质量

命令：

```powershell
pnpm lint
pnpm typecheck
pnpm test
pnpm build
```

结果：

- ESLint、Prettier 格式检查通过。
- `vue-tsc --noEmit` 通过。
- Vitest 2 个测试文件、4 项测试通过，包含 204 删除响应测试。
- Vite 生产构建成功，1650 个模块转换完成。

### 真实浏览器测试（本机实现期）

使用真实 Chrome 执行完整用户旅程，结果 `ok=true`，`consoleErrors=[]`，`pageErrors=[]`：

1. 项目列表空状态加载。
2. 创建项目并进入详情。
3. 创建剧本并保存第二版本。
4. 创建两个分集。
5. 创建角色、场景、道具。
6. 上传真实 PNG 素材。
7. 素材关联分集。
8. 项目详情展示剧本数、分集数、素材、三类资产。
9. 页面刷新后数据重新读取。
10. 设置项目封面并更新状态为制作中。
11. 二次确认删除项目并返回列表。

证据：

- [项目列表截图](verification/phase6-project-list.png)
- [项目详情截图](verification/phase6-project-detail.png)
- [项目封面与状态截图](verification/phase6-project-cover.png)
- [浏览器验收 JSON](verification/phase6-studio-browser-verification.json)
- [服务重启持久化证据](verification/phase6-restart-persistence.json)

### Compose 版最终浏览器验收

使用真实 Chrome 访问 `http://127.0.0.1:8080`，结果 `ok=true`，`consoleErrors=[]`，`pageErrors=[]`：

1. Compose Nginx 页面加载成功。
2. 通过页面创建临时项目。
3. 页面刷新后从 PostgreSQL 重新读取项目。
4. 执行 `docker compose restart backend`。
5. Compose 健康接口恢复 `healthy`，database/cache 均为 up。
6. 再次刷新 Compose 页面，临时项目数据仍可读取。
7. 通过 Compose 页面删除临时项目。
8. 最终活动项目数为 0，未影响既有数据。

证据：

- [Compose 页面重启后截图](verification/phase6-compose-after-restart.png)
- [Compose 验收 JSON](verification/phase6-compose-verification.json)

### 服务与接口

- `GET http://127.0.0.1:8080/api/v1/health/ready`：HTTP 200，database/cache 均为 up。
- `http://127.0.0.1:8080/`：HTTP 200。
- `http://127.0.0.1:8080/api/docs`：HTTP 200。
- `http://127.0.0.1:8080/api/openapi.json`：HTTP 200。
- 容器内 Alembic：`20261129_0002 (head)`。
- `docker compose config --quiet` 通过。
- frontend、backend、postgres、redis 四服务全部 healthy。
- 最终复查时间点之后的容器日志无 `Traceback`、`CRITICAL`、`FATAL`、`panic`、`ERROR`、`Exception` 或 `failed`。
- 故意重启 backend 时，frontend 曾短暂记录 upstream connection refused；backend 恢复 health 后页面与 API 自动恢复。该现象由受控重启触发，无未解决故障。

## 10. 已知问题

1. 当前 API 没有真实登录、Organization 成员、项目权限或 PostgreSQL RLS；默认组织作用域只是未来扩展位，不是隔离完成。
2. 本地文件存储适配器缺少生产所需的签名 URL、对象生命周期、备份、内容扫描和内容分发能力。
3. 项目/资产软删除后保留数据库与历史对象，当前 UI 没有恢复入口。
4. 删除项目不会立即清理对象文件；这是保留审计/恢复空间的开发期策略，生产需要独立保留策略和清理任务。
5. 前端基础编辑器使用 `textarea`，没有富文本、结构化剧本指令、协作冲突或 AI 编辑。
6. 根目录产品、架构、数据库文档尚未正式合并；本次冲突和实现边界已记录在 ADR-005，仍需负责人统一文档状态。

## 11. 尚未完成的内容

以下内容属于任务书明确不做或必须后续评审：

- 用户注册、登录和找回密码。
- 完整多组织/多租户、RBAC、RLS 和真实项目成员权限。
- 订阅、积分、钱包、支付、订单和账单。
- 无限画布、Agent、Tool/Skill/MCP、任务执行引擎。
- AI 剧本生成、自动分集、角色/场景/道具生成。
- 图片、视频、音频模型调用，ComfyUI/GPU Provider。
- 自动分镜、视频合成和真实媒体处理。
- 生产对象存储、病毒扫描、内容审核和发布流程。

## 12. 下一阶段建议

1. 先人工验收本阶段页面和 API，并确认工作区改动。
2. 负责人确认 Organization/Tenant、认证、项目权限矩阵、RLS 和对象存储供应商。
3. 单独实现身份/组织/项目访问控制，再接真实租户隔离负向测试。
4. 将本地 Storage Adapter 替换为受控 S3 兼容 Adapter，并补签名 URL、生命周期、哈希校验和垃圾回收。
5. 在确认任务架构后再实现 Agent/画布/工作流；业务实体仍以稳定 ID 被引用，不复制正文进入节点。
6. 若要进入第七阶段，应由负责人另行明确范围；本次任务停止于第六阶段，不自动开始后续阶段。
