# Toonflow 模型与 Provider 审计

## 模型 Provider 抽象

### 代码确认

Provider 契约位于 `packages/providers/types.d.ts`，覆盖：

- 文本模型：由 AI Provider 配置和 OpenAI/Anthropic 协议适配。
- 图片模型：`generateImage`
- 视频模型：`generateVideo`
- 音频模型：`generateAudio`
- 媒体估价：`getPrice`
- 账户余额：`getBalance`
- 任务恢复：`resumeTask`
- 媒体预处理：`processMedia`
- 供应商更新：`checkForUpdates`、`updateVendor`

`ProviderContext` 提供：

- 当前 Provider 配置；
- AbortSignal；
- 任务 checkpoint 保存；
- fetch、error redaction、hash、Bun.Image；
- 图片检查/缩放、音频裁剪转码；
- FFmpeg；
- 可选的桌面本机 terminal。

文本协议：

- `openai-completions`
- `openai-responses`
- `anthropic-messages`

Provider 列表和模型能力由 `packages/providers/index.ts` 和 `apps/server/src/utils/ai/provider.ts` 管理。

## 文本模型链路

### 源码

- `apps/server/src/utils/ai/index.ts`
- `apps/server/src/utils/ai/provider.ts`
- `apps/server/src/agent/runtime/model.ts`
- `apps/server/src/agent/runtime/requests.ts`
- `apps/server/src/utils/ai/files.ts`
- `apps/server/src/utils/ai/billingUsage.ts`

调用流程：

```text
Agent run
  -> getConfiguredModel
  -> ModelRuntime.create
  -> registerProvider / registerNativeProvider
  -> Pi Agent session
  -> createFileTransport
  -> protocol stream
  -> usage tracker / modelGateway
```

`createAgentModel()` 每次运行创建新的 `ModelRuntime` 和内存 Credential Store，不把明文 API Key 保持到全局 Runtime。

### Key 保存

单机文本 Provider 配置位于 `settings.customProviders`：

- provider id、label、apiUrl、apiKey、headers、protocol、models；
- 文件由 `conf` 以 `0o600` 写入 `settings.json`；
- 没有对 `apiKey` 再做字段级加密或 KMS。

Toonflow 账号 Provider 只保存账号 token 和账号返回 Provider 配置，前端快照会核验 token。

多租户模型 Provider：

- Provider 配置通过 `packages/multiTenant/models/secret.ts` 使用 AES-256-GCM；
- key 来自 `TOONFLOW_MULTI_TENANT_SECRET`，或 SQLite 部署的 `modelSecret.key`；
- AAD 区分 `cloud`、`execution`、`providers`；
- 路由快照 `modelRouteCipher` 加密存储。

## 媒体 Provider 加载

### 代码确认

`apps/server/src/utils/media/provider.ts`：

1. `parseProvider(source)` 用 Babel Parser 解析 TypeScript。
2. 供应商必须 `export default` 一个对象。
3. provider id、rules、models 等元数据只接受 JSON literal。
4. 把 TS 转译后放进 `node:vm` `SourceTextModule`。
5. 禁止 import、动态代码字符串、WASM。
6. module evaluate 超时 1 秒。
7. 生成时才调用 Provider 的 `generateImage/Video/Audio`。

VM 注入 `Buffer`、atob/btoa、URL、Blob、AbortController、timers 和宿主 tool，不注入完整 Node 模块。

注意：该模块注释明确“VM 只隔离可信供应商的全局上下文；不可信代码需要独立进程等更强隔离”。因此它不是完整的不可信代码沙箱。

## Provider 安装

- 文件限制 2 MB；
- 文件名 `<id>.ts`，id 小驼峰；
- 安装、保存、调试只允许本机；
- `terminal` 调用需要安装时二次确认；
- 多租户模式和 Toonflow 账号 Provider 禁止 terminal；
- Provider 更新仍以完整 TypeScript 源码替换，由宿主校验后写入。

## 任务、重试与恢复

### 代码确认

`apps/server/src/utils/media/tasks.ts`：

- 任务元数据文件最大 16 MB；
- Provider checkpoint 为 JSON，大 base64 媒体外置为私有 blob；
- 文件权限 0600，目录 0700；
- 输出媒体最大 100 MB；
- 输出文件保存 SHA-256；
- 同一任务序列化写入；
- 单进程最多 1,000 个活动任务；
- 关闭后内存缓存每 30 秒清理，文件记录保留；
- 任务状态为 running/interrupted/succeeded/failed/cancelled。

生成调用：

- 每个任务独立 AbortController；
- 保存 Provider 恢复数据；
- 输出文件先记录再写盘，失败避免部分交付；
- 恢复时只使用 Provider checkpoint，不重新提交已接单任务；
- 下载地址过期可调用一次 `resumeTask` 刷新；
- 未完成状态可标记 interrupted，待显式 resume。

### 文本重试

`apps/server/src/agent/runtime/requests.ts`：

- Pi SDK autoretries；
- 多租户路由禁用 SDK 自动重试，由 Gateway 结算逻辑决定；
- 请求收到 413 时尝试卸载旧图片上下文；
- 图片字节和请求 JSON 有本地预算；
- Retry 事件会通知 UI，并可在用户 steer 时打断退避。

### 媒体重试

- 没有统一的固定次数/指数退避控制器；
- Provider 自身负责 API retry；
- 宿主更重视任务 checkpoint、恢复和“不重复提交付费任务”；
- 明确失败和未知结果区分，避免自动重复扣费。

## 余额与成本

单机媒体 Provider：

- `getPrice` 在生成前估价；
- `getBalance` 可查询供应商账户余额；
- `apps/server/src/utils/media/billing.ts` 对同一 Provider/config/source revision + 请求哈希做 30 秒缓存；
- 生成完成会触发余额刷新；
- 成本仅来自供应商报价，没有供应商账单流水。

多租户：

- `packages/multiTenant/billing` 有 wallet、reserved/available 和 billing ledger；
- 模型路由有 salePrice、costPrice；
- 提交前按 maximumUsage 预占；
- 完成按实际 usage 结算；
- 失败/未提交/未交付可释放；
- 费用增加超过预占时 capped，不允许超过预留上限；
- 重复 requestId 校验 request hash，幂等较好。

限制：

- 只有用户级 wallet，没有 Organization、Subscription、Invoice、Refund、Adjustment。
- 成本只在 billing ledger 的 details/usage 内记 `costAmount`，没有独立 Provider Cost Ledger。
- 不支持按供应账单延迟进行 provisional cost 与对账。
- 没有真实的 GPU/存储/出网成本分类。

## 限流和超时

- 模型列表 30 秒、余额查询 20 秒、价格查询 8 秒。
- MCP 连接 15 秒、工具 30 分钟。
- 文本图片请求 20 MB、请求 JSON 32 MB。
- 单 Provider Provider query timeout 由调用点决定。
- 未发现统一网关上对模型调用、媒体生成、登录或文件接口的全局限流。
- 多租户预占会在余额不足时返回 402，但不是速率限制。

## 设计优点

1. Provider 接口覆盖文本、图片、视频、音频、估价、余额和任务恢复。
2. 媒体任务保存流程和输出哈希，恢复语义较认真。
3. “未提交/已提交/已交付”的计费状态区分可减少重复扣费。
4. 多租户执行快照加密，公开模型 ID 与上游身份分离。
5. 金额使用 micros 整数和 BigInt 计算，避免浮点误差。
6. 供应商是 Adapter，而不是分散在业务路由。

## 问题与风险

1. 单机 Provider 密钥明文在 settings.json，仅依赖 0600。
2. Provider VM 不是不可信代码沙箱。
3. 媒体 Provider 无统一退避/限流/熔断。
4. 没有统一出图/出视频的任务队列，任务与 Server 生命周期绑定。
5. 多租户只有用户钱包，没有商业套餐和企业对账。
6. 没有 AutoDL/CompShare/ComfyUI 原生 Provider 实现。
7. Provider 源码可调用 terminal，存在高权限本机执行风险。

## 借鉴等级

| 设计 | 等级 | 建议 |
| --- | --- | --- |
| Provider 接口字段 | A | 可借鉴，再补 idempotency、timeout、rate limit、capability |
| AES-GCM 路由执行快照 | A | 可借鉴，配 KMS 和轮换 |
| checkpoint + 输出哈希 | A | 可借鉴到 Task Runtime |
| micros + reserved/captured ledger | B | 借鉴，扩展成本/用量/发票/退款四类账本 |
| 单机明文 API Key | D | 不采用 |
| Provider VM 同进程执行 | D | 商业 SaaS 需隔离 Worker |
| 无统一任务队列 | D | 不采用 |
| 模型自动恢复/重试细节 | B | 保留语义，放入持久 Task State Machine |

## 结论

Toonflow 在 Provider 抽象、恢复 checkpoint、媒体输出校验和金额整数化方面有很强参考价值；在密钥管理、进程隔离、供应商成本与商业化计费方面仍属于轻量方案。

我们的 Provider Adapter 应采用服务端凭证注入、最小权限 Token、独立 Worker、标准错误映射、限流、审计和分离账本。
