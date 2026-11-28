# Toonflow MCP 系统审计

## 入站 MCP Server

### 代码路径

- 协议适配：`packages/mcp/src/index.ts`
- 客户端桥：`packages/mcp/src/client.ts`
- stdio 入口：`packages/mcp/src/stdio.ts`
- 宿主控制：`apps/server/src/utils/mcp/control.ts`
- 工具暴露：`apps/server/src/utils/mcp/tools.ts`
- 服务配置：`apps/server/src/utils/mcp/servers.ts`
- DXT/MCPB：`apps/server/src/utils/mcp/dxt.ts`
- 独立监听：`apps/server/src/utils/mcp/runtime.ts`

### 代码确认

入站 `/mcp` 使用官方 `@modelcontextprotocol/*` SDK 2.x：

- Streamable HTTP；
- 会话 ID；
- 支持协议版本自动协商；
- 工具调用传入 AbortSignal；
- 支持 MCP resources，不提供 subscribe 或 listChanged；
- 默认端口 `10588`，依次尝试后续 31 个端口；
- 仅监听 `127.0.0.1`；
- 每个实例端口不同，配置和 token 保存在 data 目录。

鉴权：

- 设置中生成至少 32 字符 Bearer token；
- Host/Origin 校验；
- stdio 运行信息文件含 PID、URL、token，权限 0600；
- 关闭或更换 token 会取消全部控制连接。

## 页面控制桥

MCP 操作画布或 UI 时，不直接修改前端状态：

1. 浏览器页面以 SSE 连接 `/api/mcp/control/events`。
2. MCP 调用 `callControl()`。
3. SSE 下发 `call`，浏览器 `useCanvasTools` 执行。
4. 页面 POST `/api/mcp/control/result`。
5. 服务端 finish Promise。

画布操作按画布并行；新增/切换/重命名等环境操作与其他命令互斥。控制桥要求页面 Origin、`x-toonflow-workspace:1` 和 MCP token。

## MCP 暴露的工具

`getMcpTools()` 暴露：

- `getAppState`
- 画布查询和写入工具
- `runAgent`
- 文件/媒体传输 `workspaceFiles`
- `listAppOperations` / `appOperation`
- 插件市场搜索/安装
- 文档操作和设置
- `resources/list` / `resources/read` 读取全局 Skill

工具输入统一包装为：

```json
{
  "target": {
    "connectionId": "uuid",
    "directory": "absolute",
    "canvasId": "canvas.json"
  },
  "args": {}
}
```

## 出站 MCP Client

`mcpServerSchema` 支持：

- stdio：command、args、env、cwd；
- HTTP：URL、headers；
- SSE：URL、headers。

连接超时 15 秒。工具调用最多等待 30 分钟。外部 MCP Tool 被映射为 `mcp_<sanitized>_<hash>`，防止不同 Server 重名冲突。

连接失败不会阻止其他 MCP 服务，失败服务会变成一个明确的 `connectionError` 工具，提示 Agent 该服务不可用。

结果文本限制约 50 KB，大结果截断并提示分页或缩小查询。错误中的 token、请求头、URL 查询参数会脱敏。

## 权限

### 代码确认

- 服务配置管理仅本机请求。
- 入站 MCP 使用独立 Bearer token。
- 页面操作必须绑定活动控制连接。
- 安装插件仍需用户在页面确认。
- 多租户运行时对 `/mcp` 有访问路径校验，但 MCP token 本身保存于当前共享 data 配置，不是按 Organization/Project 签发的短期 Scope。

### 未找到证据

- MCP Tool 级 Scope。
- 每个租户独立 MCP 入口或 token。
- 外部 MCP 服务器风险评级、审批或网络白名单。
- MCP 调用审计日志和用量账本。
- 跨租户 MCP 隔离测试。

## 安全边界

### 代码确认

- stdio 可以启动用户配置的任意命令。
- DXT/MCPB 导入会校验 ZIP/TAR 路径、入口存在、版本、文件模式和平台，但最终仍执行包内 Node/Python/Binary。
- 外部 MCP 是独立进程，但与 Toonflow 共享当前用户和网络环境。
- 入站 MCP 配置说明明确指出 MCP token 只保护 MCP 入口，Linux 远程部署需要反向代理认证保护整个站点。

### 风险

1. 本地 MCP stdio 实质上是“用户授权的本机命令执行入口”，不是安全沙箱。
2. 远程多用户 SaaS 若使用共享 MCP token，无法实现组织级隔离。
3. MCP Tool 结果可能包含恶意指令文本，Agent 系统提示将其视为资料，但仍是间接提示注入风险。
4. 外部 MCP 连接可写入或读取宿主能力，需 Tool Scope、审批和网络策略。

## 设计优点

1. 入站和出站都遵循官方 MCP SDK，协议兼容性较好。
2. 会话、取消、资源读取和 stdio 桥都传递 AbortSignal。
3. 控制调用分配 UUID 并有超时、取消和断线失败。
4. 错误脱敏和结果大小限制明确。
5. 单 Server 失败不会拖垮其他 MCP tools。
6. DXT 导入有较细致的包路径和文件校验。

## 问题和风险

1. 会话和连接状态在内存，不持久化。
2. 没有 Tool 级权限、审批、审计和计费。
3. 多租户下 token 不是租户/项目 Scope。
4. stdio/MCPB 是用户配置的可执行代码，不适合在 SaaS API 进程内直接启动。
5. 远程 HTTP MCP 没有统一域名/IP allowlist，缺少 SSRF 防护。

## 借鉴等级

| 设计 | 等级 | 建议 |
| --- | --- | --- |
| 官方 MCP Streamable HTTP/stdio | A | 可独立实现兼容层 |
| 页面控制桥 | B | 可借鉴绑定活动会话和取消 |
| MCP 失败隔离 | A | 保留按 Server 故障隔离 |
| DXT 静态校验 | B | 校验可借鉴，执行须放入隔离 Worker |
| 共享 Bearer token | C | 改为按 org/project 短期 token |
| 本机进程执行 MCP | D | 商业 SaaS 主服务不应采用 |

## 结论

MCP 协议实现本身具有较高参考价值，尤其是会话、取消、资源和失败隔离。安全模型仍面向本地可信用户；我们应采用租户 Scope、Tool 审批、外部域名白名单和独立执行进程。
