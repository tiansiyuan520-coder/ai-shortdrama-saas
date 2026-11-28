# Toonflow Skill 系统审计

## 代码路径

- Skill 加载与上下文：`apps/server/src/agent/skills/index.ts`
- Agent 资源装配：`apps/server/src/agent/runtime/resources.ts`
- SkillOperator：`packages/tools/skillOperator/src/index.ts`
- 安装/卸载/启停：`apps/server/src/utils/plugins/install.ts`、`apps/server/src/utils/skills/files.ts`
- 内置 Skill：
  - `packages/skills/canvas/SKILL.md`
  - `packages/skills/workflow/SKILL.md`
  - `packages/skills/v118workflow/SKILL.md`

## 文件结构

### 代码确认

`SKILL.md` 使用 YAML frontmatter：

```yaml
name: workflow
description: 技能用途
metadata:
  version: "4.2.0"
  displayName: 视频制作工作流
  author: Toonflow
  github: https://github.com/HBAI-Ltd/Toonflow-app
```

附加内容为任意目录内的 Markdown 和相关文本资源，例如：

- `references/`
- `references/methods/`
- `references/sop/`
- `old/`

技能安装支持单个 `SKILL.md`、ZIP、USTAR TAR、TAR.GZ/TGZ。技能包必须包含且仅包含一个主 `SKILL.md`，资源必须在同一根目录内。

## 加载

`loadAgentSkills(cwd, scope?)` 使用 Pi SDK `loadSkills()`：

- 工作区：`<cwd>/skill`
- 全局：`<data>/skills`
- `includeDefaults: false`
- 同一 name 下工作区版本优先

资源加载后：

- 没有 `skillOperator` 时，Pi SDK 的 Skill catalog 暴露给 Agent；
- 有 `skillOperator` 时，所有 Skill 的 `disableModelInvocation` 在 SDK 层置为 true，由 Agent 显式通过工具 list/read；
- 工作区 Skill 目录中的文件可通过 `ToolContext.files.readFile(..., readOnly=true)` 读取。

## 选择与执行

### 代码确认

Skill 本身没有可执行代码路径。选择由以下机制组合：

1. System Prompt 要求用户创作时优先查找 `workflow` Skill。
2. Pi SDK 或 SkillOperator 提供 Skill name/description/location。
3. 模型通过 read 读取正文和所需 references。
4. Skill 文档指定 Tool 调用顺序和确认门槛。
5. 实际副作用仍由 Tool 执行。

这是“模型选择 + 文档工作流 + Tool 执行”的模式，不存在独立的 Skill Runtime、Skill DAG 或脚本执行器。

### 未找到证据

- Skill 依赖声明；
- Skill 自动版本约束或兼容矩阵；
- Skill 级权限 Scope；
- Skill 调用链追踪；
- Skill 内置测试约定；
- 服务端强制阶段状态机。

Skill 的版本比较只根据 `metadata.version` 和安装请求的 SemVer，运行时不会阻止旧 references 与新 Tool 不兼容。

## 共享与扩展

- 工作区 `skill/` 可由用户和 Agent 本地维护。
- 全局 `data/skills/` 可通过插件市场或 SkillOperator 维护。
- `skillOperator` 的 `allowRead`、`allowCreate`、`allowUpdate` 是工具配置项。
- 新建默认小驼峰名称，已在安装层兼容小驼峰和短横线名称。
- 同名工作区 Skill 覆盖全局 Skill，但可以用 scope 明确读取全局版本。
- Skill 中相对链接以当前文件目录解析；跨技能引用依赖 Agent 实际读取。

## 内置 Skill 特点

`workflow` 是面向非专业创作者的长流程 SOP：

- 入口先判定任务、想法、小说或剧本；
- 逐步确认类型、画风、规格、剧本、资产、分镜、视频和交付；
- 明确生成前消耗算力确认；
- 规定何时读取 references，避免一次注入全部内容；
- 要求定稿同步写工作稿和画布文本节点。

`v118workflow` 提供旧版分集制作流程，强调剧本总画布、资产总画布和每集制作画布。`canvas` 提供画布操作手册和节点函数调用规则。

这些 Skill 说明设计者将创作方法、用户确认和操作规范放在 Markdown，而不是写死在 Runtime 中。

## 设计优点

1. Skill 是版本化知识包，适合持续迭代创作方法。
2. 正文按需读取，避免每个请求加载全部 references。
3. 工作区覆盖全局，支持项目定制。
4. Skill 文档和 Tool 分离，避免知识文本直接携带宿主代码。
5. 安装包路径、CRC、文件大小和主文件校验较完整。

## 问题与风险

1. 版本只是字符串比较，不提供依赖图或兼容验证。
2. “读取 Skill 后遵守”仍依赖模型服从，不是强制状态机。
3. 制作阶段、授权、确认和交付记录存在文本约定，未形成机器可验证 Event/Approval。
4. 长 Skill 对上下文成本高，但代码中有 references 分段设计。
5. 技能素材、示例图片、字体或第三方内容的许可证没有统一清单。
6. SkillOperator 允许 Agent 更新 Skill，可能改变自身未来行为，需版本锁定和审批。

## 借鉴等级

| 设计 | 等级 | 建议 |
| --- | --- | --- |
| SKILL.md + references 版本化知识包 | A | 可借鉴为独立 Skill Registry |
| workspace/global 同名覆盖 | B | 可用于项目定制，但需 org/project 权限 |
| 按需 read 目录 | A | 可减少上下文成本 |
| SkillOperator 允许自更新 | C | 需审批、版本锁定和审计 |
| Prompt-only 阶段确认 | D | 商业生产应改为服务端工单/审批 |
| 无依赖与兼容验证 | HOLD | 后续需定义完整 Skill manifest |

## 结论

Skill 系统本质上是“版本化 Markdown 知识库 + 模型驱动的流程执行”。它适合创作 SOP，但不具备可执行工作流引擎、强制审批或依赖管理。

我们可借鉴 Skill 包格式和按需加载方式，并把阶段状态、用户确认、生成授权和交付验收提升为结构化业务对象。
