# SaaS多租户与计费

## 模型
User、Organization、Membership、Project、ProjectMember、Subscription、Plan、UsagePolicy。
个人用户也创建个人Organization，统一权限模型。

## 角色
Owner、Admin、Editor、Member、Viewer、Billing Manager。每个API/Tool/Worker都校验org/project/resource归属，
不能只靠前端隐藏按钮。

## 账务
subscriptions、plans、usage_quotas、usage_ledger、provider_cost_ledger、
invoices、invoice_items、payment_transactions、refunds、adjustments、audit_logs。

## 多维用量
LLM token/request、图片次数/规格、视频秒数/模型、GPU秒/小时、存储GB-month、出网流量、
Agent Run/Tool调用。对用户可展示统一额度，但内部保留原始单位。

## 扣费
提交前estimate并reserve；完成后capture；失败/取消按实际成本与规则结算或释放预留；
供应商账单延迟时记录provisional cost；每个账务动作带幂等键。
供应商成本与用户售价分开计算，报价包含GPU、存储、流量、支付、平台运营、风险和毛利。
