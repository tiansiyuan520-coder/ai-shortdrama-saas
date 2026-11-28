# 模型 Provider 架构

## 目标

统一文本、图像、视频、TTS、音乐/音效、ComfyUI 和未来 GPU 服务，使业务层不依赖单一供应商 SDK。

领域与 Provider 的边界：

```text
业务生成意图
  → Capability Resolver
  → Provider Account / Model Catalog
  → Endpoint Adapter
  → External API / Comfy Runtime
```

## 核心实体

| 实体 | 说明 |
| --- | --- |
| Provider | 账户品牌/协议族 |
| ProviderAccount | 组织或平台拥有的凭证与额度 |
| Model | 业务可见模型 |
| Endpoint | 某模型的具体 API 协议 |
| Capability | 文本/图像/视频/音频能力 |
| PriceTable | 输入计价 |
| ProviderCost | 供应商实际成本 |
| ModelRoute | 能力、优先级、fallback、禁用 |
| SecretRef | KMS/Secret Manager 引用 |

Provider 不等于 Model。同一 Provider 可有多个能力不同、价格不同的模型与 Endpoint。

## Provider Port

```python
class TextProviderPort(Protocol):
    async def generate(...) -> TextResult: ...
    async def stream(...) -> AsyncIterator[TextEvent]: ...

class ImageProviderPort(Protocol):
    async def generate_image(...) -> ImageResult: ...

class VideoProviderPort(Protocol):
    async def submit_video(...) -> ProviderSubmission: ...
    async def poll_video(...) -> ProviderJobState: ...
    async def cancel_video(...) -> None: ...
    async def resume_video(...) -> VideoResult: ...

class AudioProviderPort(Protocol):
    async def synthesize(...) -> AudioResult: ...
```

## 文本模型

使用范围：

- 故事分析；
- 分集规划；
- 剧本规划；
- Prompt authoring；
- Agent 对话；
- 审核/摘要。

建议：

- Agent 层采用 PydanticAI 的多 Provider 能力；
- 业务文本任务调用内部 `TextGateway`，不是直接使用 PydanticAI；
- 可选 `LiteLLM` 作为兼容层，但禁止把其全局状态暴露给租户上下；
- 国内 Provider（Ark、DashScope、MiniMax、OpenAI-compatible）优先通过统一协议适配。

## 图像/视频/TTS

统一 capability snapshot：

- 输入模态；
- 参考图数量与类型；
- 首/尾帧；
- 参考音频；
- 时长档位；
- 分辨率/比例；
- 音频轨；
- seed；
- prompt 限制；
- 输出容器；
- 是否支持 resume；
- 是否需要异步轮询；
- 计费维度。

## Credentials

### 存储

- 业务表只存 `secret_ref`；
- 密钥在 KMS/Secret Manager 或加密 DB + KMS；
- 租户 Provider 与平台 Provider 分账；
- 写入审批、读取短时授权；
- 日志完全脱敏；
- 轮换时保留 connection 版本。

### 使用

Worker 启动任务时按 `provider_account_id + key_version` 获取密钥，不把明文写入 Task payload。

## Routing

路由优先级：

1. 项目显式模型；
2. 组织默认模型；
3. 平台推荐模型；
4. fallback 链。

硬约束：

- 能力匹配；
- 到期/停用状态；
- 地域/合规；
- 价格；
- rate limit；
- 预算。

排队时只保留 advisory provider；执行时重新解析，若漂移则 requeue 或失败，不静默换模型。

## 错误分类

| 类型 | 示例 | 重试 |
| --- | --- | --- |
| 本地输入错误 | 参数/参考图超限 | 不重试 |
| 认证/配额 | 401/402/403 | 不盲目重试 |
| 确定未送达 | connect timeout | 可重试 |
| 可能已提交 | 502/504 提交后 | 先查 checkpoint，不重提 |
| 轮询暂时故障 | 5xx/timeout | 可重试 |
| 内容拒答 | moderation refusal | 不重试同一 Prompt |
| 产物下载失败 | CDN 404 | 保留 job ID，可重试下载 |
| 能力漂移 | model/path 变更 | requeue/重新配置 |

## Usage 与价格

分开记录：

- `provider_usage`：token、字符、秒、分辨率、图像数、GPU 秒；
- `provider_cost`：供应商成本、币种、未定价原因；
- `customer_price`：平台定价；
- `entitlement_consumption`：套餐额度；
- `wallet_ledger`：预占/结算/释放；
- `adjustment`：退款/补偿。

金额用整数最小货币单位；视频秒和 token 等用量用数值+单位。

## Provider Adapter 模板

每个 Adapter 必须：

- 在 import 阶段不读 secrets；
- 接受注入式 Client/SecretProvider；
- 支持 timeout/retry classification；
- 返回规范化错误；
- 不在日志打印完整 Prompt（可配置摘要）；
- 映射 provider job ID；
- 支持 `resume` 或显式 `resumable=false`；
- 声明 capabilities 和 price source。

## ComfyUI

ComfyUI 是独立 Runtime 通道，复用 Provider 计费/路由模型，但执行由 `ComfyJob` + `RuntimeAdapter` 管理。详见 10 号文档。

## 兼容与降级

- 能力升级不自动改变历史任务。
- 模型停用不影响历史 Artifact。
- Fallback 必须保持内容语义与计费告知。
- 切换模型后，历史 Prompt/Basis 仍按原模型解释。
- 新的请求才使用新模型。

## 禁止

- 业务代码直接 import `openai`/`volcengine`/`dashscope` 等 SDK。
- 明文 API Key 进入项目 JSON、任务 payload、日志或对象存储。
- 仅凭 Provider 名称断定模型能力。
- 不计价或 `0` 成本静默吞掉未知模型。
- 跨租户共享 ProviderAccount 密钥而不经过平台账本。

