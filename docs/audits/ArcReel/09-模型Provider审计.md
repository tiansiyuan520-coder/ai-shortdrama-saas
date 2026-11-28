# ArcReel 模型 Provider 审计

## 结论

**代码确认**：ArcReel 的 Provider 体系分层较清晰，值得借鉴为统一 Provider Adapter 基线：

```text
Provider Registry
  → ProviderSpec（provider × media × endpoint）
  → Catalog Model / Catalog Entry
  → Endpoint / Capability
  → Backend Adapter
  → Request / Result / Metered Usage
```

其重点是“模型身份、端点身份、能力、价格、路径和密钥”分离，而不是在每个调用点拼 Provider if/else。

## 内置 Provider

`lib/backends/providers.py` 与 `backend_assembly/specs.py` 显示：

- Gemini AI Studio
- Gemini Vertex
- Ark
- Ark Agent Plan
- DashScope
- MiniMax
- Kling
- Grok
- Vidu
- OpenAI
- Agnes
- NewAPI / OpenAI-compatible
- Anthropic（Agent 侧）
- OpenRouter（常量与兼容通道）
- 自定义 Provider

具体媒体能力因 Endpoint 而异，不能把 Provider 名称视为固定模型列表。

## 能力模型

Endpoint/Capability 中包含：

- media type
- 文本/图像/视频/音频请求能力
- 首帧、尾帧、参考图
- 参考音频
- duration tiers / max duration
- resolution / aspect ratio
- generate_audio
- seed
- prompt 长度
- 轮询/续跑支持
- 计费/usage 方式

`lib/backends/backend_assembly/specs.py` 提供 builtin video capability snapshot；`lib/custom_provider/capability_view.py` 对自定义端点叠加 capability overrides。

优点：

- 工作流规划可在提交前查视频能力，动态收紧时长枚举和参考图数量。
- 排队期间配置漂移不会被静默接受；执行时重新投影并核对 Provider。
- 能力不是只看 Provider 名，而是能看到实际 model/endpoint。

## 内置与自定义

### 内置 Provider

- `PROVIDER_REGISTRY` 声明 Provider 元数据。
- `BuiltinProviderModelState` 控制模型启停、默认、endpoint binding、multiplier。
- `CatalogOfficialSync` 和 `CatalogUserEntry` 支持官方目录与用户覆盖。

### 自定义 Provider

- `CustomProvider` 保存 base URL、API Key、image/video/audio worker 上限。
- `CustomProviderModel` 保存 model、endpoint、能力覆盖、路径覆盖、multiplier。
- `CustomEndpoint` 存声明式定义 JSON。
- `DeclarativeJobEngine` 支持 submit、poll、download、状态/文本/usage 提取。
- 支持 OpenAI-compatible、Gemini、Anthropic 等 known formats。

### ComfyUI

另见 `11-ComfyUI与GPU适配审计.md`。ComfyUI 是独立协议实现，不走普通声明式 runtime 作为硬依赖。

## 模型身份

视频排队只存 `advisory provider`，实际 Provider 和 Endpoint 在执行开始时按当前项目/模型/能力重新解析。提交成功后：

- `provider_job_id` 单独持久化；
- `submitted_base_url` 单独持久化；
- `execution_checkpoint_json` 记录冻结请求；
- 续跑用提交时的域名，而不是用户当前修改后的 base URL。

这是较强的成本与恢复设计。

## API Key 和凭证

### 存储

`lib/db/models/credential.py`：

- `provider`
- `name`
- `api_key`
- `credentials_path`
- `base_url`
- `access_key`
- `secret_key`
- `is_active`

`AgentAnthropicCredential` 也直接保存 `api_key`。

`CustomProvider` 直接保存 `api_key`；对象存储和资产库保存 access/secret key；`ProviderConfig` 有 `is_secret` 标记但值仍是 Text。

### 读取与展示

源码见掩码/脱敏日志和对第三方跨源重定向凭证的限制，但**未找到数据库列级加密、KMS 封装、信封加密或租户密钥隔离**。

**重要区分**：

- API 响应掩码
- 日志脱敏
- 数据库静态加密

前者不能替代后者。SaaS 必须使用 KMS/信封加密，密钥只在 Worker 内存短期解密，并支持轮换和租户隔离。

## 失败、限流和重试

**代码确认**：

- `should_retry_submit` 只重试确定未送达的传输错误和可重试 HTTP 状态。
- `should_retry_poll` 对查询使用更宽的重试集合。
- 产物下载有独立重试和大小上限。
- Provider × media 并发限制避免过度请求。
- 没有找到统一的租户/Provider 全局 token bucket 或速率限制。

## 成本与计量

- `ApiCall` 记录 token、媒体时长、分辨率、生成音频、成本、币种、未定价原因和缓存 token。
- Video `metered_usage` 能将分辨率、时长、音频模式投影到计费事实。
- Catalog Entry 提供价目表；Provider model 有 multiplier。

问题：

- 成本和用户钱包不是同一模型。
- 没有成本预估预占/冻结，只在提交准入和批次确认中展示估算。
- 没有跨租户预算硬限制。

## Provider Adapter 可借鉴性

### 应保留的设计

1. Provider 是账户/凭据/能力集合，不是模型本身。
2. Endpoint 是具体协议和路由。
3. Catalog Model 是可选择产品身份。
4. Capability 是请求前事实，不是帮助文本。
5. 请求提交时冻结模型、endpoint、prompt、输入摘要和能力。
6. Provider Job ID 先写库。
7. 排队期间配置可变，执行身份必须在调用前核对。
8. 失败分类要区分“确定未送达”“可能已收单”“轮询失败”“产物下载失败”。

### 必须替换

1. 明文凭证存储。
2. 单全局 Provider 并发配置。
3. 无租户级速率与预算。
4. ComfyUI URL 缺少 SSRF 防护。
5. 部分 Provider 无法续跑。
6. 成本账本不完整。

## Provider 适配矩阵

| 能力 | 等级 | 说明 |
| --- | --- | --- |
| Provider/Endpoint/Model/Capability 分层 | A | 独立实现统一 Adapter 协议 |
| Catalog-driven price/usage | A/B | 价目表与账单分离 |
| 提交前能力闸门 | A | 必做 |
| 请求事实冻结 | A | 计费与审计基线 |
| Job ID/Endpoint 持久化 | A | 防重复收费 |
| Provider-specific resume | B | 平台统一声明能力，不可续跑显式提示 |
| 自定义声明式端点 | B | 需模板沙箱、URL 安全、版本签名 |
| 明文凭证字段 | D | 不能复制 |
| 单机 Provider 并发设置 | C | 改为租户/Provider/Endpoint/GPU 多层配额 |

