# AI短剧创作SaaS — Codex交接包 V1.0

状态：架构基线草案；不是源码审计完成证明，也不是上线即用的生产系统。

## 已确认决策
- 面向中国市场的商业化、多租户 AI 短剧 SaaS。
- 新建独立项目，不合并 Toonflow 与 ArcReel 整仓。
- 审计后选择性复用 Toonflow 的画布、Agent、Tool、Skill、MCP 能力。
- ArcReel 主要参考业务流程；其 AGPL-3.0/NOTICE 代码默认不复制。
- Agent 是受控执行系统；画布与短剧业务共享同一事实源。
- ComfyUI 同时支持平台托管 GPU 实例和用户自有服务。
- GPU 由第三方供应商提供；国内优先 AutoDL、优云智算 CompShare。
- 首批真实链路：AutoDL + 用户自有 ComfyUI；CompShare 第二阶段。
- SaaS 从第一版设计租户、组织、权限、订阅、额度、成本账本和审计。

## 文档
- `CODEX.md`：Codex 总开发指令
- `docs/00-product.md`：产品范围
- `docs/01-architecture.md`：总体架构
- `docs/02-source-audit.md`：源码审计计划
- `docs/03-agent.md`：Agent Runtime
- `docs/04-canvas.md`：无限画布
- `docs/05-domain.md`：短剧业务模型
- `docs/06-comfyui.md`：ComfyUI Cloud Hub
- `docs/07-compute.md`：GPU Provider 与调度
- `docs/08-saas-billing.md`：多租户和计费
- `docs/09-api-security.md`：API、安全与合规
- `docs/10-roadmap.md`：路线图与验收
- `docs/adr/`：架构决策

## 使用方式
先将本包放入新仓库根目录。让 Codex 先阅读全部文档并输出理解摘要、冲突点和待确认项，暂不写业务代码。完成源码审计、Provider 实测和 ADR 定稿后再实施。

注意：公开 README/package 元数据不等于逐文件源码审计；供应商 API、商务条款、配额、账单和网络能力必须真实测试。本文档不是法律意见。
