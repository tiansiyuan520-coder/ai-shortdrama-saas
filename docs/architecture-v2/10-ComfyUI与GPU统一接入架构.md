# ComfyUI 与 GPU 统一接入架构

## 目标

同时支持：

- 模式 A：平台官方 GPU 云端服务。
- 模式 B：用户自有 ComfyUI。
- 未来：AutoDL、CompShare 等 GPU 云 Provider。

四层分离：

```text
Compute Provider   → 云实例生命周期
Runtime Connection → ComfyUI 服务连接
Workflow Definition→ 不可变 API workflow + bindings
Execution Adapter  → 提交/轮询/取消/产物
```

不能把 AutoDL 逻辑写进业务路由，也不能为每种 GPU 云复制一套短剧生产流程。

## 统一模型

### ComputeProvider

接口：

```text
quote(spec, duration)
createInstance(spec, tenant, project)
start/stop/restart/terminate(instance)
health(instance)
lease(instance, ttl)
meter(instance)
```

首版 Adapter：

- `PlatformGpuPoolProvider`：平台内部资源池。
- `AutodlComputeProvider`：AutoDL。
- `CompShareComputeProvider`：后续。

### ComputeInstance

表字段：

- ID、provider、org/project；
- GPU model、count、VRAM、CPU/RAM；
- image/model bundle version；
- endpoint/connection ref；
- state、lease、expire；
- cost rate；
- health；
- provider resource ID；
- created/terminated。

状态：

```text
REQUESTED → PROVISIONING → READY → BUSY →
DRAINING → STOPPING → STOPPED
              └→ FAILED/EXPIRED
```

## Comfy Connection

### 平台官方

- 内部注册 Endpoint；
- mTLS 或内网 Token；
- 不允许业务服务任意外连；
- 实例由平台 Compute Service 管理。

### 用户 BYOC

两种未来模式：

1. 公网 HTTPS Endpoint + allowlist。
2. 用户安装 BYOC Connector，主动向平台建立受控隧道。

推荐首版只用官方实例；BYOC 第二阶段。用户自带服务必须：

- 明确授权；
- 认证和租户绑定；
- 限制网络范围；
- 不将平台密钥透传；
- 健康检查；
- 清晰的失败责任。

## Workflow 版本

`ComfyWorkflowVersion`：

- `workflow_json`：API Format，不含 secrets；
- `schema_version`；
- `media_type`；
- `bindings_json`；
- `workflow_sha256`；
- `required_node_classes`；
- `required_models`；
- `required_custom_nodes`；
- `capabilities`；
- `source/license`；
- `created_by/status`。

只接受 ComfyUI API Format；UI 画布 `nodes/links` 格式拒绝。

## Binding

语义键：

- prompt、negative_prompt
- start_image、end_image
- reference_images
- reference_audio
- aspect_ratio、width、height
- frames、fps、seed
- output

每个 binding 记录：

- node ID；
- class_type；
- input；
- title；
- optional；
- conversion；
- purpose。

支持：

- 手工绑定；
- `ARCREEL:` 类标题标记思想可独立实现为 `SHORTDRAMA:`；
- 自动推断候选；
- 人工确认后才可发布；
- 重导入 rerun 推断并提示变更。

这里只借鉴 ArcReel 的 binding 思路，不复制实现。

## 统一任务接口

无论模式 A/B：

```text
POST /comfy/jobs
{
  project_id,
  workflow_version_id,
  connection_id,
  input_refs,
  parameters,
  idempotency_key
}
```

返回统一：

```text
job_id, task_id, status, provider_job_id,
progress, outputs, errors, cost
```

内部由 `RuntimeAdapter` 实现不同模式。

## 执行流程

```mermaid
flowchart TD
  J[业务请求] --> P[Workflow/参数/能力/预算]
  P --> C[选择 Connection/Compute]
  C --> W[创建持久 ComfyJob]
  W --> A[RuntimeAdapter]
  A --> U[upload input]
  U --> S[submit API workflow]
  S --> I[持久化 prompt_id/job]
  I --> Q[poll queue/history]
  Q --> D[download output]
  D --> V[容器/MIME/大小/摘要]
  V --> O[对象存储 + ArtifactVersion]
  O --> M[结算 GPU/Provider/用量]
```

## GPU 调度

调度键：

- tenant/org；
- project priority；
- GPU model/VRAM；
- workflow capability；
- runtime connection；
- queue；
- estimated runtime；
- budget；
- required model bundle。

算法：

1. 硬过滤能力与 GPU；
2. 用户/项目预算；
3. 优先级与公平队列；
4. 资源租约；
5. 打包同一用户的批量任务；
6. 空闲缩容。

禁止跨租户共享运行中 ComfyUI input/output 目录而无可信隔离。

## 资源适配器

```python
class ComputeProviderPort(Protocol):
    async def quote(...): ...
    async def provision(...): ...
    async def terminate(...): ...
    async def health(...): ...

class ComfyRuntimeAdapter(Protocol):
    async def inspect(...): ...
    async def upload(...): ...
    async def submit(...): ...
    async def poll(...): ...
    async def cancel(...): ...
    async def download(...): ...
```

业务层只依赖这两个 Port，不依赖 AutoDL/CompShare 的具体 API。

## 安全

- 业务 API 不接受用户任意内网 URL；
- 平台官方实例只连注册 Endpoint；
- BYOC 通过 Connector 或严格的 URL/DNS/端口允许列表；
- 每次 DNS 解析和重定向都校验；
- 禁止云元数据 IP；
- 文件上传限制、类型、字节和恶意内容扫描；
- 产物容器头校验；
- Custom Node 只在隔离 Comfy 环境；
- 不在 API 主进程执行工作流或节点；
- 每个连接独立密钥引用。

## 计费

分开记录：

- GPU 秒/卡型/显存；
- 实例启动/停止/闲置；
- 模型下载/存储；
- 出网流量；
- 平台服务费；
- 用户套餐扣减。

ComfyUI 自有 GPU 的默认“0 Provider 成本”不等于用户免费；平台可以有连接费、存储费或套餐费。

## 观测

指标：

- queue depth；
- GPU utilization；
- job latency；
- success rate；
- retry/cancel；
- warm start；
- prompt_id lost；
- billed GPU seconds；
- per-tenant quota。

## 未来 AutoDL

AutoDL Adapter 只负责：

- 账户/凭据；
- 实例规格与报价；
- 启停；
- 镜像/模型预装；
- 网络端点；
- 资源计量；
- 回收。

工作流、任务、结果、计费接口保持统一。

