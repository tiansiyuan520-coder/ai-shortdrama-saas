# Toonflow / ArcReel 源码审计

## 当前公开资料初查（不是完整源码审计）
Toonflow: https://github.com/HBAI-Ltd/Toonflow-app
公开 GitHub 页面显示 MIT、master、Bun workspaces；package.json 显示 apps/packages/nodes/tools/teams/ext 等 workspace，并出现 Vue Flow 与 Pi Agent 相关 patchedDependencies。MCP/Skill 文档显示可通过工具操作工作区、实时画布、节点和媒体。
ArcReel: https://github.com/ArcReel/ArcReel
README 声明 AGPL-3.0 和 NOTICE 附加条款，并提示商业部署/白标/再分发可联系作者。pyproject 显示 Python 3.12+、FastAPI、SQLAlchemy、MCP、Agent SDK 等依赖。

## 审计必须锁定
仓库URL、分支、commit SHA、tag、下载日期、LICENSE/NOTICE hash、锁文件、子模块/LFS。

## Toonflow逐项检查
package/workspaces/patches；Canvas组件/schema/保存恢复/撤销重做；
Agent Runtime入口/会话/模型循环；Tool Registry/schema/权限/取消；
Skill加载/版本/资源；Node Tools；MCP认证/工具/资源/取消；
Provider密钥与重试；服务端认证/文件访问/沙箱；完整依赖许可证；测试/构建/部署。

## ArcReel学习项
领域模型、Agent与领域服务边界、Provider抽象、任务队列恢复、成本追踪、迁移和部署。
商业SaaS默认不复制其AGPL代码；若需使用必须先获得法律意见和书面授权。

## 交付
audit/toonflow-file-map.md、toonflow-agent-flow.md、toonflow-canvas-contract.md、
toonflow-license-report.md、arcreel-domain-notes.md、arcreel-license-report.md、
reuse-decision-matrix.csv。

## 复用等级
A可复用；B仅借鉴设计独立实现；C需修改/替换依赖；D不可复用；HOLD信息不足。
本文件基于公开元数据和文档，尚未完成本地完整checkout、逐文件审计和依赖许可证扫描。
