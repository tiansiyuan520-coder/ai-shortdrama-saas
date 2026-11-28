# ArcReel ComfyUI 与 GPU 适配审计

## 结论

**代码确认**：ArcReel 已实现真实 ComfyUI HTTP 接入，但定位是用户维护的单台/可访问 ComfyUI 服务，不是平台官方 GPU 云资源管理。

已实现：

- API Format workflow 导入；
- 节点绑定推断与手工修正；
- 图片、视频双媒体；
- 素材上传；
- `/prompt` 提交；
- `/history` 轮询；
- `/queue` 丢失判定；
- 产物下载和容器校验；
- 取消/中断；
- 视频 `prompt_id` 持久化和重启续查；
- ComfyUI 车道默认并发 1；
- 自定义端点测试连接与预览。

未实现：

- GPU 云实例创建、启停、续租、销毁；
- 官方 GPU pool；
- 用户自有 ComfyUI 的自动安装/tunnel；
- AutoDL 等平台适配；
- GPU 显存、成本、利用率和预算账本；
- 多租户 GPU 配额与公平调度；
- Custom Node/Model 供应链清单和隔离 Worker。

## 代码路径

- `lib/custom_provider/comfyui/import_shapes.py`
- `lib/custom_provider/comfyui/validator.py`
- `lib/custom_provider/comfyui/inference.py`
- `lib/custom_provider/comfyui/inference_rules.py`
- `lib/custom_provider/comfyui/request_builder.py`
- `lib/custom_provider/comfyui/comfyui_client.py`
- `lib/custom_provider/comfyui/comfyui_execution.py`
- `lib/custom_provider/comfyui/comfyui_backend.py`
- `lib/custom_provider/comfyui/comfyui_image_backend.py`
- `packages/arcreel-market-core/src/arcreel_market_core/comfyui/`
- `lib/backends/artifact_download_guard.py`
- `website/docs/guide/comfyui.md`

## Workflow 导入

`import_shapes.py::route_import_payload()` 识别三种形状：

- 端点定义；
- ComfyUI API Format workflow；
- ComfyUI UI Format workflow。

UI Format 带 `nodes[]` + `links`，没有 `/prompt` 所需的 `class_type` 节点表，因此直接拒绝。只接受 **Export (API)**。

优点：

- 明确区分画布存档和 API 提交格式。
- 把用户常见误操作变成结构化诊断。
- 以 API workflow 节点表为端点定义核心。

## 节点绑定

`bindings.py` 支持：

图片：

- prompt
- negative_prompt
- reference_images
- aspect_ratio
- width / height
- seed
- output

视频额外：

- start_image
- end_image
- reference_audio
- frames
- fps（只读）

必填：

- prompt
- output

手动绑定最强；`ARCREEL:<key>` 标题标记次之；随后按节点输入名、连接关系、class_type、外部节点族识别等推断。外部节点族包括 ComfyUI-Deploy、comfy-pack、ComfyUI-Serving-Toolkit。

## 参数换算

`request_builder.py` 处理：

- aspect ratio → 画幅枚举或宽高；
- resolution class → 像素目标；
- 帧数 = 秒数 × fps + 1 并按步长对齐；
- `fps` 只读，不覆写用户 workflow；
- seed 支持 `random` / `keep` / 未绑定；
- 缺失首尾帧时删除相应读图节点和不可达支路；
- 缺失参考图时，仅在安全可删时减少格子，否则可能重复最后一张，避免破坏必需输入；
- 删除支路影响产物链时拒绝提交。

## HTTP 协议

`ComfyuiClient` 使用：

- `POST /upload/image`
- `POST /prompt`
- `GET /history/{prompt_id}`
- `GET /queue`
- `GET /system_stats`
- 新版 `POST /api/jobs/{id}/cancel`
- 旧版 `POST /queue` 删除
- 旧版 `POST /interrupt`
- `GET /view`

上传名包含 task/job label，减少并行覆盖。凭证按端点 auth 定义渲染，跨源 302 不携带自定义凭证。

## 任务恢复

### 视频

- 提交拿到 `prompt_id` 后立即持久化为 `provider_job_id`；
- 重启后直接轮询现有执行，不重新上传/提交；
- 用提交时 `submitted_base_url` 续查原机；
- `/history` 空时查 `/queue`，若不在队列且历史仍空，判 job lost。

### 图像

- `ImageGenerationRequest` 无任务 ID 持久化位；
- 重启时 running 图像任务标 `restart_lost_image`；
- 这是防止重复用 GPU 的保守设计。

### 取消

- 新版按 prompt ID cancel；
- 旧版排队项删除；
- 旧版运行项必须确认当前执行确属本任务才 `/interrupt`，否则拒绝误杀。

## 产物安全

- 只收图像/视频扩展名白名单；
- 下载后校验真实容器头；
- 容器不符删除暂存文件；
- 视频最大 2 GB、图像最大 256 MB；
- 下载目标经 `artifact_http_client` 校验；
- 每次请求和重定向都检查目的地。

`artifact_download_guard.py` 的现状：

- 拒绝非 http/https；
- 拒绝链路本地 `169.254.0.0/16`、`fe80::/10`；
- 拒绝 AWS/Aliyun 等云元数据单地址；
- 显式放行 loopback 和 RFC1918 私网，以支持自建 ComfyUI/Ollama。

这不是“没有任何 SSRF 防护”；准确说法是**有目的地闸门，但为自托管场景允许私网**。对 SaaS：

- 官方 ComfyUI Worker 应只连接内部注册的 Worker 地址；
- 用户自有 ComfyUI 应经已认证 Connector/Tunnel；
- 公网直连 URL 应做端口、DNS 重绑定和代理后解析校验；
- 不得允许任意用户通过平台 API 探测内网或云元数据。

## 并发与计费

- ComfyUI 的 image/video 车道默认上限 1；
- 一个进程共用一个 Worker；
- ComfyUI 默认倍率 0，调用成本记 0；
- 用户可改为非 0，并结合 Catalog 价目表估算；
- 真实电费、GPU 租用和排队成本需要自行核算。

这不是完整的 GPU 成本模型。

## GPU 云适配缺口

**未找到实现**：

- GPU Instance 表/状态机；
- 云账号与凭据管理；
- VPC/安全组/隧道；
- 镜像、模型和 Custom Node 安装；
- 健康检查、显存预检；
- 实例租约、空闲回收和自动销毁；
- 平台官方 GPU 与用户自有 ComfyUI 统一资源模型；
- GPU 任务优先级和配额；
- 计量 GPU 秒、显存峰值、模型下载成本；
- 失败补偿和预算保护。

## 我们可以独立设计的统一模型

```text
ComputeConnection
  ├── type: platform_gpu | byoc_comfyui | provider_api
  ├── tenant_id / project_scope
  ├── secret_ref / connector_id
  ├── capability_profile
  └── health / quota / status

ComfyWorkflowVersion
  ├── workflow_hash / immutable version
  ├── node_manifest
  ├── model_manifest
  ├── binding_schema
  └── compatibility

ComfyJob
  ├── task_id / tenant_id
  ├── connection_id
  ├── workflow_version_id
  ├── prompt_id / checkpoint
  ├── state / attempts / deadline
  └── resource_usage / billing
```

## 借鉴等级

| 设计 | 等级 | 说明 |
| --- | --- | --- |
| 仅接受 API Format | A | 独立实现 |
| 绑定推断 + 人工确认 | A | 保存不可变定义 |
| `ARCREEL:` 标题标记 | A/B | 可作为兼容约定 |
| seed/尺寸/帧数换算 | A | 增加单位测试和 capability manifest |
| 上传/提交/轮询/产物四段协议 | A | 使用专用 Comfy Worker |
| 视频 prompt ID 续跑 | A | 必须 |
| 图像无 job ID 即丢失 | B | 可设计任务 ID 持久化 |
| 远端取消 | A | 按版本能力和 ID |
| 私网放行 | C | SaaS 采用显式 BYOC connector |
| 默认并发 1 | B | 按 Worker/GPU 资源池配置 |
| GPU 调度/实例生命周期 | 未找到/HOLD | 必须独立设计 |

