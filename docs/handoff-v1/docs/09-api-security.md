# API、安全与合规

## API
REST `/api/v1`；OpenAPI为契约源；统一错误code/message/details/request_id；
写操作适用Idempotency-Key；UTC时间；cursor分页。
主要资源：auth、organizations、projects/episodes、scripts/assets/storyboards/shots、
canvases/nodes/edges、agent/runs/events/approvals、tasks、comfyui/connections/workflows/executions、
compute/providers/instances/estimates、billing/usage/ledger/invoices。
SSE用于Agent和任务单向事件；事件订阅必须验证租户和资源权限。

## 安全
租户隔离贯穿API、Repository、Worker、Storage、Events；
密钥加密、轮换、日志脱敏；签名URL短时有效；上传类型/大小/内容检查；
BYOC SSRF防护；Provider Worker与API主服务隔离；镜像扫描、依赖扫描、SBOM；
审计权限、密钥、实例、工作流、扣费、分享等操作。

## 许可证
Toonflow公开页面/package元数据标MIT，但仍要逐文件审查依赖、patches、素材和版权声明。
ArcReel README标AGPL-3.0并提NOTICE；商业SaaS默认不复制代码，使用前需律师意见/书面授权。
ComfyUI custom nodes、模型、LoRA、ControlNet、字体、素材各自核验商用许可。

## 中国市场合规待办
由专业人员评估个人信息保护、数据安全、网络安全、数据跨境、生成式AI/深度合成内容标识与审核、
ICP/经营性服务资质、版权/肖像/声音权、支付/发票/税务。本文不是法律意见。
