# AI 短剧创作 SaaS 平台

面向商业化运营的 AI 短剧创作平台。路线图第一阶段至第三阶段已合并 `main`；当前正在执行跨阶段 UI/UX 设计基础，采用“深色片场工作台 + 琥珀主操作 + 青绿成功 + 砖红风险”方向，为后续页面建立统一 Token、组件、工作台布局和无障碍基线。完整全站改版安排在后续第十阶段，第四阶段 Agent 系统暂不启动。画布仍只是可视化编辑器，持久化事实源统一为 Workflow 业务模型。

## 当前能力

- 项目创建、编辑、状态、封面、删除和完整资料详情。
- 项目剧本基础编辑与不可变版本记录。
- 多分集创建、正文、状态、排序和删除。
- 角色、场景、道具结构性档案与分集多对多关联。
- 图片、视频、音频、文档和 ZIP 素材上传、预览、删除及分集关联。
- 多工作流创建、编辑、删除和复制；项目归属、分页画布读取、乐观并发与幂等保存。
- 官方 `@xyflow/vue` 无限画布、节点搜索和分类、右键菜单、多选、复制粘贴、撤销重做、自动保存和手动保存。
- 统一节点注册、业务引用、参数 Schema、端口类型、连接校验、循环策略和结构校验。
- 节点布局与节点配置独立持久化；1,000 节点和 1,000 边保存、读取与恢复门禁。
- 不可变工作流版本、版本说明、恢复记录和恢复后业务引用重新校验。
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
Set-Location backend
uv run alembic upgrade head
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000

Set-Location ../frontend
pnpm dev --host 127.0.0.1
```

Windows 详细步骤见 [Windows 本地开发指南](docs/Windows本地开发指南.md)。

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
- [工作日志](docs/工作日志.md)
- [开发决策记录](docs/开发决策记录.md)
- [开源组件实际采用清单](docs/开源组件实际采用清单.md)
- [Windows 本地开发指南](docs/Windows本地开发指南.md)
- [工程底座搭建执行报告](docs/工程底座搭建执行报告.md)
- [第六阶段 AI 短剧创作工作台执行报告](docs/第六阶段AI短剧创作工作台执行报告.md)
- [第三阶段无限画布与节点工作流执行报告](docs/第三阶段无限画布与节点工作流执行报告.md)
- [UI/UX 升级阶段规划](docs/UIUX升级阶段规划.md)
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

## 当前阶段

路线图第一至第三阶段已通过 PR 合并到 `main`。当前分支为 `design/ui-foundation`，只建立跨阶段 UI/UX 设计基础、`/design-system` 预览页和两个低风险页面的小范围试点，不改变后端 API、数据库或画布核心交互。完整改版留待后续第十阶段；Agent、Tool/Skill/MCP 执行、任务队列、真实模型、GPU/ComfyUI、视频合成和计费仍禁止提前开发。

## 安全原则

不得提交 API Key、数据库密码、用户个人数据、私有证书、GPU 服务凭据、真实 `.env` 文件或公司内部资料。配置模板统一维护在 `.env.example`。跨 Windows 版本同步时使用 `.gitattributes` 统一文本行尾。
