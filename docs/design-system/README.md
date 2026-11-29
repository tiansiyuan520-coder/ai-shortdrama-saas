# 设计系统开发说明

## 1. 定位

本项目正式采用“深色片场工作台 + 琥珀主操作 + 青绿成功 + 砖红风险”的编辑型专业创作方向。设计系统用于跨阶段复用，不等同于当前任务已经完成全站 UI/UX 改版。

路线图第四阶段 Agent 工作区与 AI 运行中心已直接使用本设计系统，没有建立第二套视觉 Token。Agent 页面只展示可观察的计划、Tool、Run/Step、审批和结果，不展示模型隐式思维链。

视觉方向由项目负责人提供的参考原型启发。参考文件只用于视觉分析，不复制其页面代码、文案、品牌标识或业务数据，也不作为第三方依赖登记。

正式入口：

- 代码根目录：`frontend/src/design-system/`
- Token：`frontend/src/design-system/tokens.css`
- 组件样式：`frontend/src/design-system/components.css`
- 组件源码：`frontend/src/design-system/components/`
- 统一导出：`frontend/src/design-system/index.ts`
- 开发预览：`http://127.0.0.1:5173/design-system` 或 Compose 前端服务的 `http://127.0.0.1:8080/design-system`

预览页不进入主业务导航。它用于开发、验收和回归，不作为用户运营入口。

## 2. 单一来源

- 新页面和新组件只能使用 `tokens.css` 中的语义 Token。
- 不新增第二套颜色、间距或阴影变量。
- 现有页面的主视觉颜色已统一迁移到深色语义 Token；允许尚未迁移的结构样式继续使用兼容别名，但不得保留浅色主视觉或叠加深色覆盖层。
- `--ink`、`--muted`、`--line` 等旧变量只作为兼容别名，最终指向语义 Token。
- CSS 媒体查询中的断点数值因 CSS 变量不能直接用于媒体查询而保留字面值；Token 中的断点值用于文档、测试和未来 TypeScript 使用。

## 3. 基础组件清单

| 组件                 | 主要能力                                                               | 当前使用                                                 |
| -------------------- | ---------------------------------------------------------------------- | -------------------------------------------------------- |
| `UiButton`           | primary/secondary/ghost/danger、sm/md/lg、loading、disabled、icon-only | 应用命令栏、预览页、项目页、工作流页、状态页、画布验证页 |
| `UiIconButton`       | 强制 `aria-label` 的图标按钮                                           | 预览页、弹窗关闭                                         |
| `UiInput`            | label、hint、error、required、disabled                                 | 预览页、弹窗示例                                         |
| `UiTextarea`         | label、hint、error、required、disabled                                 | 预览页、弹窗示例                                         |
| `UiSelect`           | label、options、hint、error、required、disabled                        | 预览页、弹窗示例                                         |
| `UiSwitch`           | 单一布尔开关，含文字说明                                               | 预览页                                                   |
| `UiDialog`           | `aria-modal`、标题关联、Escape、Tab 约束、焦点返回                     | 预览页、项目页、工作流页                                 |
| `UiTabs`             | 左右方向键、Home/End、跳过禁用项、active 状态                          | 预览页                                                   |
| `UiStatusBadge`      | neutral/success/warning/danger/info，图形标记加文字                    | 预览页、项目页、工作流页、状态页                         |
| `UiAlert`            | error/warning/info/success、可关闭、文字语义                           | 预览页、弹窗错误                                         |
| `UiEmptyState`       | 空状态标题、说明、操作插槽                                             | 预览页、项目页、工作流页                                 |
| `UiLoadingState`     | 加载状态与 `aria-live`                                                 | 预览页、项目页、工作流页                                 |
| `UiErrorState`       | 错误状态与重试插槽                                                     | 预览页、项目页、工作流页、状态页                         |
| `UiPanel`            | 工作面板容器与标题区                                                   | 预览页、状态页                                           |
| `UiToolbar`          | start/center/end 三段工具条结构                                        | 预览页                                                   |
| `UiInspectorSection` | 右侧属性检查器分组                                                     | 预览页                                                   |
| `UiSplitWorkspace`   | 侧栏、主内容、检查器三段布局                                           | 预览页                                                   |

页面组合组件 `ProjectContextRail` 使用现有项目与资产 API 显示真实项目卡、状态和资产数量。任务级风险源未接入前，只提供工作流结构校验入口，不展示模拟风险。

## 4. 使用规则

1. 页面级通用按钮、弹窗、状态提示优先使用项目组件。
2. 表单控件如果无特殊业务交互，优先使用 `UiInput`、`UiTextarea` 和 `UiSelect`。
3. 不允许只实现一个相似组件的局部副本；应先扩展公共组件的明确能力。
4. 已引入大型第三方 UI 库时，不在业务页面继续新增同职责叠层组件。
5. 组件 API 变化必须同步组件文档、测试和必要迁移。
6. 图标只使用文本符号或已经审计的现有资源；本任务未新增图标包。

## 5. Element Plus 策略

- 继续使用现有 `element-plus@2.14.9`，不更换技术栈。
- 不做全局 Element Plus 主题覆盖。
- 当前业务界面不再直接使用 Element Plus 默认按钮/标签样式；依赖保留用于后续经审查的受控接入。
- 新页面和新交互优先使用项目设计系统组件。
- 后续如必须使用 Element Plus，只能通过项目 Token 和薄封装适配，不引入默认蓝色视觉。

## 6. 验收与回归

- Token 或组件样式变化后必须运行 lint、typecheck、test、build。
- 设计系统预览页需在 `1440x900`、`1280x800`、`768x1024`、`390x844` 四个尺寸可读可操作。
- 交互控件必须有 `focus-visible`。
- 状态不得只依赖颜色。
- `prefers-reduced-motion` 下关闭非必要动画。
- 详细规范和本轮证据见同目录其余文档及 `docs/UIUX设计基础执行报告.md`。
