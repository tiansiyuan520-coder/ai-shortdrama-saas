# 路线图与验收

## Phase 0 审计定稿
锁定仓库commit、许可证/依赖审计、Provider API实测、ADR和ERD。未验证事项明确标记。

## Phase 1 SaaS骨架
Auth、组织、成员、RBAC、项目、审计、Postgres、对象存储、CI。
验收：跨组织访问全部拒绝；空库迁移成功；关键写操作有审计。

## Phase 2 短剧业务
项目/分集/剧本版本/角色/场景/道具/分镜/镜头/媒体。
验收：资产跨集复用、版本可追溯、Storyboard与Shot分离。

## Phase 3 Canvas
节点/边/保存恢复/撤销重做/业务引用/自动布局。
验收：节点只存引用；业务对象更新能刷新节点；并发冲突可见。

## Phase 4 Agent
Run、Tool/Skill Registry、Canvas Tools、审批、事件流。
验收：读取项目上下文、调用工具创建业务对象、权限拒绝、审批、取消/失败/恢复测试。

## Phase 5 ComfyUI/GPU
BYOC连接、工作流导入版本、执行、回传、AutoDL Provider。
验收：SSRF测试、真实AutoDL实例生命周期、prompt_id/结果记录、创建幂等、成本关联。
CompShare作为第二Provider阶段交付。

## Phase 6 计费
套餐、额度reserve/capture、成本账本、对账、运营后台。
验收：成功/失败/取消正确结算；重复事件不重复扣费；供应商成本可追溯。

## Phase 7 生产化
监控、告警、备份恢复、限流、渗透/负载测试和灾备演练。

## V1演示
注册→创建项目→导入故事→Agent拆剧→角色/场景→分镜/镜头→画布→选择BYOC或AutoDL
→ComfyUI生成→素材回传→成本明细→导出短片。
