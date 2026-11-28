# GPU Provider 与调度

## 国内优先
P0候选：AutoDL；P1候选：优云智算CompShare；必支持：用户自有ComfyUI。
海外RunPod/Vast.ai/Modal等先预留接口。供应商候选不代表API、库存、商务条款、转售权限均已验证。

## Provider能力
list_regions、list_gpu_specs、check_capacity、create_instance(idempotency_key)、
get_instance、start、stop、release、get_usage、get_invoice。
不同Provider能力不完全相同，必须提供capability flags和错误码映射。

## 调度输入
套餐/预算、用户算力偏好、任务类型、GPU显存/驱动需求、镜像/工作流兼容、
区域/数据位置、库存/启动耗时、费率/存储/流量、优先级和截止时间。

## 策略
用户指定优先但不能绕过预算/安全；先满足显存和兼容，再考虑成本；
提交前估价和hard cap；租户并发配额、公平调度、空闲超时；
故障切换前判断是否安全重试；BYOC断线标记waiting_connection。

## AutoDL待实测
公开Pro API显示Token鉴权、创建/开机/关机/释放/保存镜像能力。需在真实账号验证认证要求、
GPU规格UUID、区域库存、镜像、启动命令、端口访问、文件存储、计费规则、API限流、
幂等和账单查询，以及平台代创建/转售算力的商务许可。

## CompShare待实测
公开创建接口要求创建前做容量检查，并存在账户配额、未支付订单和部分GPU/磁盘限制。
需实测库存、镜像、启动、账单、API限流和商务条款。

## 账本分离
Provider Cost Ledger、Customer Usage Ledger、Wallet/Quota Ledger、Invoice/Reconciliation分开；
追加式流水，不覆盖历史金额。
