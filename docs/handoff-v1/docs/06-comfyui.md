# ComfyUI Cloud Hub

## 定位
统一管理平台托管第三方GPU实例上的ComfyUI和用户自有ComfyUI。共用工作流目录、参数映射、执行任务、进度、结果回传和成本记录。

## 组件
Connection Manager、Image/Runtime Catalog、Workflow Registry、Workflow Parser、
Parameter Mapper、Execution Manager、Result Collector、Instance Manager、Cost Meter、Sandbox/Security。

## 两种模式
Managed Compute：平台选择Provider/区域/GPU/镜像/存储/预算，用户看到套餐和预估费用。
BYOC：用户连接自有ComfyUI。优先考虑出站Connector/安全隧道；若填写URL，必须做SSRF防护、
DNS/IP校验、禁止私网与保留地址、端口白名单、重定向限制和出口网络控制。

## 工作流
保存ComfyUI API Format JSON；记录workflow_version、ComfyUI版本、custom node manifest、
model manifest、input schema、output mapping。发布前schema校验；执行绑定不可变版本。
模型需记录来源、hash、许可证、版本和目录。

## 执行
选择工作流→estimate→检查实例/模型/节点→审批→参数校验→创建Task→提交ComfyUI `/prompt`
并记录prompt_id→WebSocket或轮询→获取history/output→下载校验→对象存储→关联业务资产→记成本。
ComfyUI custom nodes视为不可信代码，不能在API主进程运行。

## 生命周期
requested/provisioning/booting/installing/healthy/busy/idle/stopping/stopped/releasing/released；
异常：provision_failed/unhealthy/billing_hold/terminated。实例创建必须有operation_id防重复。
