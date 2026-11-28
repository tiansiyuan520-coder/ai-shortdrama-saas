# CODEX.md — 项目总指令

你是本项目资深架构师与工程师。目标是实现面向中国市场的商业化 AI 短剧 SaaS。

## 开发前
1. 阅读 README 与 docs 全部相关文档。
2. 先输出产品理解、模块边界、现状、未决问题和首个可交付切片；未获确认不要大规模写代码。
3. 检查 Git 状态、现有文件、锁文件、测试和运行环境，不覆盖用户工作。
4. 源码审计完成前，不得声称已复用 Toonflow/ArcReel 代码。

## 不可违反的约束
- 新建独立项目；不整仓拼接两个参考项目。
- 业务数据库是唯一事实源。Canvas Node 只保存业务对象引用、坐标、尺寸和视图配置。
- Agent 只能经授权 Tool/Use Case 修改业务数据；不得直接写 SQL 或任意修改画布 JSON。
- Agent Runtime、Tool Registry、Skill Registry、Provider Adapter、Task Runtime 必须有明确边界。
- 异步任务持久化，支持状态机、幂等、超时、取消、重试、审计事件。
- 每个请求、任务、Worker、文件、事件都必须校验 tenant/org/project 权限。
- Provider 凭证加密保存；日志禁止记录 Token、密钥和 Authorization Header。
- ComfyUI custom nodes 和用户工作流视为不可信代码，不得在 SaaS 主服务进程执行。
- GPU 供应商成本、用户用量、钱包流水分开记账；不能只用积分余额字段。
- 外部供应商调用必须经 Adapter；业务代码不得依赖单一供应商 SDK。
- 不得用 mock 冒充真实 GPU、真实生成、真实账单或已完成任务。
- 任何高成本、破坏性或对外发布操作必须有审批/权限检查。

## 工程规范
- API 前缀 `/api/v1`，OpenAPI 为契约源。
- 数据库变更必须有迁移脚本。
- 写操作支持适用范围内的 Idempotency-Key。
- 外部调用必须有超时、退避重试、错误映射和限流。
- 关键操作写审计日志；日志脱敏。
- 跨租户访问必须有负向测试。
- 每个阶段同步更新代码、测试和文档。

## 推荐顺序
1. 工程骨架/CI；2. Auth/Tenant/RBAC/Audit；3. 短剧领域与资产；
4. Canvas；5. Agent 最小闭环；6. Task Runtime；
7. BYOC ComfyUI；8. AutoDL Provider；9. CompShare Provider；
10. 计费；11. 更多 Agent、MCP、海外 Provider。

## 每次交付报告
修改文件、设计决策、迁移、API/事件变化、测试命令与结果、未完成项、安全/租户影响、文档更新。
