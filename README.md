# AI 短剧创作 SaaS 平台

面向商业化运营的 AI 短剧创作平台。项目当前处于“双电脑开发环境与项目规范初始化”阶段，尚未进入大规模业务开发。

## 当前目标

- 建立公司 Windows 10 电脑与家庭 Windows 11 电脑的可持续协同开发环境。
- 通过 GitHub Private 私有仓库同步代码、架构文档、开发规范与任务进度。
- 为平台官方 GPU 云端 ComfyUI 与用户自有 ComfyUI 建立统一接入边界。
- 在技术方案确认前，仅维护项目骨架、架构文档和开发约束。

## 目录

```text
ai-shortdrama-saas/
├── AGENTS.md
├── README.md
├── .gitignore
├── .env.example
├── .gitattributes
├── docs/
├── frontend/
├── backend/
├── workflows/
├── infrastructure/
└── tests/
```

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
- [双电脑协同开发规范](docs/双电脑协同开发规范.md)
- [家庭电脑接入指南](docs/家庭电脑接入指南.md)
- [双电脑协同开发环境搭建任务书](docs/双电脑协同开发环境搭建任务书.md)
- [交接包 V1 文档索引](docs/交接包V1-文档索引.md)
- [交接包 V1 差异与待确认项](docs/交接包V1-差异与待确认.md)
- [项目初始化执行报告](docs/项目初始化执行报告-2026-11-28.md)
- [Toonflow 源码审计总览](docs/audits/Toonflow/00-审计总览.md)
- [ArcReel 源码审计总览](docs/audits/ArcReel/00-审计总览.md)
- [融合架构 V2 总览](docs/architecture-v2/00-融合设计总览.md)
- [开源组件选型与集成清单](docs/architecture-v2/19-开源组件选型与集成清单.md)
- [融合架构待确认问题](docs/architecture-v2/18-待负责人确认的问题.md)

## 当前阶段

项目处于 Phase 0：文档基线、源码审计已完成，融合架构 V2 等待负责人验收，外部 Provider/GPU/ComfyUI 实测和 ADR 定稿尚未完成。当前只维护项目骨架与文档，不开始业务代码开发。交接包原文归档在 `docs/handoff-v1/`，其中的技术建议尚未自动转换为正式架构决策。

## 安全原则

不得提交 API Key、数据库密码、用户个人数据、私有证书、GPU 服务凭据、真实 `.env` 文件或公司内部资料。配置模板统一维护在 `.env.example`。跨 Windows 版本同步时使用 `.gitattributes` 统一文本行尾。
