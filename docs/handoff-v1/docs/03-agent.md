# Agent Runtime

## 组件
Agent Gateway、Planner、Runtime、Tool Registry、Skill Registry、Context Builder、
Approval Gate、Execution Store、Event Publisher、项目知识/记忆模块。

## Tool契约
每个工具定义 name/description/version、input/output JSON Schema、required_scopes、
risk_level(read/write/costly/destructive/external)、idempotency、timeout、handler、audit event。
工具分组：Project、Script、Asset、Storyboard、Canvas、Generation、ComfyUI、Compute、Billing查询、Export。

## Skill契约
版本化目录：SKILL.md、schemas、references、tests。Skill提供知识和操作步骤；真正副作用必须走Tool。
不能指示Agent绕过权限或执行任意脚本。

## Agent角色
总控AI导演、编剧、美术、导演、分镜、生成、剪辑。V1先用一个Runtime+不同Profile/Skill/Tool Scope，
不要过早做复杂分布式Agent网络。

## 状态机
Run: queued → planning → awaiting_approval → running → waiting_external → succeeded；
终态还包括 failed/cancelled/expired。Step: pending/running/waiting/succeeded/failed/skipped/cancelled。
每次状态转换写事件，任务重复投递必须幂等。

## 审批
超预算、启动/延长GPU、大批量生成、删除覆盖资产、跨项目移动、公开分享、不可撤销操作必须确认。

## Canvas操作
先读取项目/画布/选中状态；读取节点摘要；查询节点工具schema；经Canvas Use Case执行；
接收事件后重新读取核验。模型不得直接写Canvas JSON。

## 可观测
Agent Run、步骤、模型调用、Token、Tool调用、耗时、错误、审批、预估/实际费用均可追踪并按租户隔离。
