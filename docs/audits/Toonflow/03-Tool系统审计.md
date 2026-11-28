# Toonflow Tool 系统审计

## 入口与注册

### 代码确认

- 工具运行时协议：`packages/toolScaffold/src/runtime.ts`
- 工具浏览器加载器：`packages/toolScaffold/src/client.ts`
- 工具构建器：`packages/toolScaffold/index.ts`
- 服务端扫描和加载：`apps/server/src/utils/plugins/tools.ts`
- 默认插件初始化：`apps/server/src/utils/plugins/initialize.ts`
- Agent 工具装配：`apps/server/src/agent/tools/index.ts`
- 内置工具目录：`packages/tools/*`
- 工具安装：`apps/server/src/utils/plugins/install.ts`

工具包目录结构：

```text
packages/tools/<name>/
├── package.json
├── build.ts
├── readme.md
├── src/index.ts
├── src/*.vue             # 可选工具卡片
└── i18n/*.json           # 可选
```

构建结果：

```text
data/tools/<name>.tool.js
```

文件包含：

- 第一行 `/*! toonflowTool:<JSON> */` 元数据。
- 可选第二行 `/*! toonflowToolClient:<JSON> */` 浏览器 UMD 组件代码和 CSS。
- 后续为 bundled ESM 服务端模块，默认导出 `ToolPlugin`。

### 元数据

`toolMetadataSchema` 校验：

- `name`、`version`、`displayName`、`description`；
- 包级 `prompt`、`readme`；
- Vue 组件名；
- `author`、GitHub URL；
- `configRules`，即 form-create JSON Rule；
- 可选本地模型声明。

工具文件名必须匹配小驼峰 name。元数据在安装和服务端列表中只静态读取，不执行插件代码。

## 创建和调用

`createTools(context)` 返回 Pi `ToolDefinition[]`。

Tool 参数使用 Zod → JSON Schema。执行时 Pi SDK：

1. 校验参数；
2. 调用 `execute(toolCallId, params, signal, onUpdate, extensionContext)`；
3. 把返回 content/details 写入模型会话；
4. 失败以 Tool Result/错误进入 Agent 下一轮。

`ToolContext` 提供：

- 工作区 `cwd`、`files`、`resolvePath`、`writeFile`；
- `canvas`、`question`、`skills`、`assets`、`sandbox`；
- `asr`、`ffmpeg`、`executeFfmpeg`、`media`；
- `model` 本地模型客户端；
- `requireDirectModelAccess` 多租户模型直连限制；
- `browser` 桌面浏览器桥。

文件工具统一使用 `@toonflow/file`，不直接暴露 fs。读取方法可额外允许全局 Skill 目录，写入仍限制当前工作区。

## 权限

### 代码确认

- 插件安装、启停、配置保存、卸载均要求本机请求。
- Workspace Tool 配置可选择 readOnly；此时只注册 read/ls/search。
- Canvas Node Function 有 `agentNodeTools` 分类开关。
- 多租户下 `requireDirectModelAccess` 阻止插件直接调用自有 Provider 密钥。
- Tool 配置只传入当前工具自己的 config。

### 未找到证据

- ToolDefinition 级 RBAC Scope。
- Tool 风险等级和通用审批状态。
- 服务端 Tool 执行沙箱。
- 任务级幂等键字段。
- 每次 Tool 调用写独立审计日志。

## 扩展方式

### 代码确认

- 新建 `packages/tools/<name>`。
- `build.ts` 调用 `createToolConfig()`。
- `src/index.ts` 默认导出 `validateConfig` 和 `createTools`。
- 根目录 `bun run build:tools` 构建默认工具。
- 用户通过本机设置导入 `.tool.js` 或插件市场。
- Agent 每轮重新调用 `listTools()` / `loadTool()`，安装后的工具下一轮可用。

### 重名与错误

- 所有 Tool name 必须全局唯一，包括内置、节点服务、MCP 和团队工具。
- 重名会报两个来源，阻止本轮 Agent 启动。
- 单个 Tool 插件加载失败会阻止当前 Agent 工具装配，而不是仅禁用该插件。
- 第三方 Tool 抛出的错误会补充插件名称。

## 安全边界

### 代码确认

`apps/server/src/utils/plugins/tools.ts` 的注释明确写道：

> 工具是可信的服务端代码，不是沙箱。

安装校验只包含：

- 文件名与 metadata；
- Bun Transpiler 语法扫描；
- 默认导出；
- 组件脚本语法扫描；
- 包大小、版本、元数据。

安装后 `loadToolModule()` 使用 `import(pathToFileURL(path).href)` 在主 Server 进程中执行。工具拥有进程内全部 Node/Bun 能力，宿主提供的路径限制只约束使用 `context.files` 的代码，不能阻止插件自行调用原生 fs、网络或子进程。

因此：

- 插件市场不是不可信代码市场；
- 第三方工具可读取 Server 环境、其他工作区和密钥配置；
- 工具隔离程度不足以接受商业 SaaS 用户上传任意 Tool。

## 设计优点

1. 单文件 Tool 加首行元数据便于安装、升级和静态列表。
2. Zod + JSON Schema 契约清楚。
3. ToolContext 把文件、画布、媒体、模型能力收口，减少插件重复封装。
4. 包级 Prompt 与动态 promptGuidelines 只向模型暴露本轮可用工具。
5. 可选 Vue 工具卡片复用宿主运行时，不重复打包 Vue/Element Plus。
6. 只传递本工具配置，不传全应用设置。

## 问题和风险

1. 没有通用风险/审批/Scope 元数据。
2. 同进程动态 import，第三方代码完全受信任。
3. 每次 Agent 启动重新加载工具，插件损坏可能阻止整个 Agent。
4. 文件锁和本地配置是单进程设计。
5. 工具配置中的 API Key 写入 `settings.json`，单机模式只依赖文件权限。
6. 没有 Tool 调用审计、幂等和计费策略字段。

## 借鉴等级

| 设计 | 等级 | 建议 |
| --- | --- | --- |
| 单文件工具 + 静态 manifest | B | 可借鉴，但服务端执行必须移到受限 Worker/沙箱 |
| ToolContext 能力注入 | A | 我们应使用最小权限 Capability Token |
| Zod JSON Schema | A | 可保留为 Tool 输入契约基础 |
| 包级 Prompt / promptGuidelines | B | 可借鉴，但还要有服务端 Policy Enforcement |
| 可信同进程插件 | D | 商业 SaaS 不应采用 |
| 本机-only 安装确认 | B | 管理端安装可保留，但必须加签名和审核 |

## 结论

Tool 设计在开发体验、契约和 UI 扩展方面成熟；安全模型是“可信本地插件”，不是“第三方不可信代码”。我们应复用契约表面和能力封装思路，重新实现进程隔离、权限校验、审批、审计与计费。
