# 设计 Token

## 1. Token 来源

唯一实现来源：`frontend/src/design-system/tokens.css`。

Token 使用语义命名。颜色 Token 表达角色，而不是表达具体色名。

## 2. 颜色

| 类别   | Token                                             | 用途                        |
| ------ | ------------------------------------------------- | --------------------------- |
| 页面   | `--color-bg-app`                                  | 黑曜应用背景                |
| 页面   | `--color-bg-deep`                                 | 导航和侧栏深色底层          |
| 表面   | `--color-surface-panel`                           | 常规面板                    |
| 表面   | `--color-surface-raised`                          | 抬升面板、输入框、节点      |
| 编辑器 | `--color-surface-editor`                          | 主创作工作区                |
| 画布   | `--color-surface-canvas`                          | 无限画布                    |
| 文字   | `--color-text-primary`                            | 暖白主文字                  |
| 文字   | `--color-text-secondary`                          | 次级文字                    |
| 文字   | `--color-text-tertiary`                           | 弱文字、元数据              |
| 结构   | `--color-border-subtle` / `--color-border-strong` | 细边框、分割线与强边框      |
| 操作   | `--color-action-primary`                          | 暖琥珀主操作                |
| 操作   | `--color-action-primary-hover`                    | 高亮琥珀                    |
| 操作   | `--color-action-pressed`                          | 按下态                      |
| 状态   | `--color-status-success`                          | 青绿成功                    |
| 状态   | `--color-status-warning`                          | 琥珀警告                    |
| 状态   | `--color-status-danger`                           | 砖红风险                    |
| 状态   | `--color-status-info`                             | 蓝灰信息                    |
| 纸面   | `--color-paper*`                                  | 海报、纸张、字幕和内容预览  |
| 焦点   | `--color-focus-ring`                              | 高亮琥珀 `focus-visible` 环 |

兼容别名 `--ink`、`--muted`、`--canvas`、`--surface`、`--line`、`--accent`、`--accent-dark`、`--green` 继续指向新语义 Token。旧页面颜色值已迁移到深色 Token，不通过浅色底色叠加深色覆盖层过渡。

## 3. 字体

| Token              | 内容                                                         |
| ------------------ | ------------------------------------------------------------ |
| `--font-ui`        | Segoe UI、Microsoft YaHei、Noto Sans SC、系统无衬线回退      |
| `--font-editorial` | Iowan Old Style、Palatino、Songti SC、Noto Serif SC、Georgia |
| `--font-code`      | Cascadia Code、SFMono、Consolas、系统等宽                    |

字号阶梯为 `--text-xs`、`--text-sm`、`--text-md`、`--text-lg`、`--text-xl`、`--text-2xl` 和 `--text-display`。对应行高使用 `--leading-*`，字重使用 `--weight-regular`、`--weight-medium`、`--weight-semibold`、`--weight-bold`、`--weight-heavy`。

## 4. 间距与尺寸

- 间距基于 4px 网格：`xs=4`、`sm=8`、`md=16`、`lg=24`、`xl=32`、`2xl=48`。
- 控件高度：`--control-sm=32px`、`--control-md=40px`、`--control-lg=48px`。
- 面板宽度：`--panel-width-narrow`、`--panel-width-default`、`--inspector-width`、`--sidebar-width`。
- 弹窗宽度：`--dialog-width-sm`、`--dialog-width-md`、`--dialog-width-lg`。

## 5. 圆角与阴影

- `--radius-sm` 用于小标签或紧凑控件。
- `--radius-md` 用于按钮、输入框和节点。
- `--radius-lg` 用于普通面板。
- `--radius-xl` 用于工作台、弹窗和大幅容器。
- `--shadow-float`、`--shadow-dropdown`、`--shadow-dialog`、`--shadow-canvas-toolbar` 分别表达浮层、下拉、弹窗和画布工具条。

## 6. 动效与层级

- `--motion-fast=120ms`、`--motion-standard=180ms`、`--motion-slow=280ms`。
- 统一缓动为 `--motion-easing`。
- `prefers-reduced-motion` 将动效时长改为接近零。
- 层级为内容 0、悬浮工具 20、下拉 60、弹窗 80、通知 100。

## 7. 响应式断点

- 桌面宽屏 `1440px`
- 笔记本 `1280px`
- 平板 `768px`
- 手机 `390px`

媒体查询中的断点字面值用于实际 CSS；Token 值用于文档和未来脚本/测试。组件内部选择 960px 和 640px 作为布局折叠阈值，以匹配现有前端宽度和内容密度。
