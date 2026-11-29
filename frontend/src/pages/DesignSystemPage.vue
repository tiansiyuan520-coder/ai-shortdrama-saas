<script setup lang="ts">
import { ref } from "vue";

import {
  UiAlert,
  UiButton,
  UiDialog,
  UiEmptyState,
  UiErrorState,
  UiIconButton,
  UiInput,
  UiInspectorSection,
  UiLoadingState,
  UiPanel,
  UiSelect,
  UiSplitWorkspace,
  UiStatusBadge,
  UiSwitch,
  UiTabs,
  UiTextarea,
  UiToolbar,
} from "../design-system";

type TokenRow = {
  token: string;
  label: string;
};

const colorTokens: TokenRow[] = [
  { token: "--color-bg-app", label: "应用背景" },
  { token: "--color-bg-deep", label: "深色底层" },
  { token: "--color-surface-panel", label: "面板" },
  { token: "--color-surface-raised", label: "抬升面板" },
  { token: "--color-surface-editor", label: "编辑器表面" },
  { token: "--color-surface-canvas", label: "画布" },
  { token: "--color-text-primary", label: "主文字" },
  { token: "--color-text-secondary", label: "次文字" },
  { token: "--color-text-tertiary", label: "弱文字" },
  { token: "--color-border-subtle", label: "细边框" },
  { token: "--color-border-strong", label: "强边框" },
  { token: "--color-action-primary", label: "主操作" },
  { token: "--color-action-primary-hover", label: "主操作高亮" },
  { token: "--color-status-success", label: "成功" },
  { token: "--color-status-danger", label: "风险" },
  { token: "--color-status-info", label: "信息" },
  { token: "--color-focus-ring", label: "焦点环" },
];

const typeTokens = [
  { token: "--text-xs", label: "辅助说明", sample: "镜头参数与辅助标签" },
  { token: "--text-sm", label: "紧凑正文", sample: "检查角色设定与场景连续性" },
  { token: "--text-md", label: "界面正文", sample: "把故事拆成可以执行的生产步骤。" },
  { token: "--text-lg", label: "面板标题", sample: "分镜生产准备" },
  { token: "--text-xl", label: "结构标题", sample: "第一集：逆光而来" },
  { token: "--text-display", label: "编辑型标题", sample: "让创作保持可见。" },
];

const spacingTokens = [
  { token: "--space-xs", label: "xs · 4px" },
  { token: "--space-sm", label: "sm · 8px" },
  { token: "--space-md", label: "md · 16px" },
  { token: "--space-lg", label: "lg · 24px" },
  { token: "--space-xl", label: "xl · 32px" },
  { token: "--space-2xl", label: "2xl · 48px" },
];

const gestureTokens = [
  { token: "--radius-sm", label: "小圆角" },
  { token: "--radius-md", label: "控件圆角" },
  { token: "--radius-lg", label: "面板圆角" },
  { token: "--radius-xl", label: "大面板圆角" },
  { token: "--shadow-float", label: "浮层" },
  { token: "--shadow-dropdown", label: "下拉菜单" },
  { token: "--shadow-dialog", label: "弹窗" },
  { token: "--shadow-canvas-toolbar", label: "画布工具条" },
];

const environmentTokens = [
  { name: "内容", value: "0" },
  { name: "悬浮工具", value: "20" },
  { name: "下拉", value: "60" },
  { name: "弹窗", value: "80" },
  { name: "通知", value: "100" },
];

const breakpointTokens = [
  { label: "桌面宽屏", value: "1440 px" },
  { label: "笔记本", value: "1280 px" },
  { label: "平板", value: "768 px" },
  { label: "手机", value: "390 px" },
];

const tabs = [
  { id: "overview", label: "项目概览" },
  { id: "episodes", label: "分集" },
  { id: "assets", label: "角色与场景" },
  { id: "disabled", label: "执行记录", disabled: true },
];

const activeTab = ref("overview");
const dialogOpen = ref(false);
const compactMode = ref(true);
const projectName = ref("逆光而来");
const genre = ref("urban-mystery");
const notes = ref("保留低饱和工作区底色，让剧本、资产和任务状态成为画面主体。");

const genres = [
  { label: "都市悬疑", value: "urban-mystery" },
  { label: "古装传奇", value: "costume" },
  { label: "科幻未来", value: "science-fiction" },
];

const workspaceSections = [
  { label: "剧本", value: "12 场" },
  { label: "角色", value: "8 个" },
  { label: "分镜", value: "待编排" },
];
</script>

<template>
  <section class="design-system-page">
    <header class="design-hero">
      <div>
        <p class="eyebrow">Design system · dark studio foundation</p>
        <h1>像片场和剪辑软件一样，让创作信息始终在场。</h1>
        <p>
          深色专业创作工作台基线：暖琥珀主操作、青绿成功、砖红风险。此页面仅用于开发与验收入口，不代表第十阶段全面改版已开始。
        </p>
      </div>
      <div class="design-hero__actions">
        <UiButton variant="secondary" @click="dialogOpen = true">打开示例弹窗</UiButton>
        <UiButton @click="activeTab = 'overview'">查看工作台布局</UiButton>
      </div>
    </header>

    <UiAlert
      tone="info"
      title="范围说明"
      message="视觉参考由项目负责人提供，仅用于方向分析，不复制其页面代码、文案、品牌标识或业务数据。画布核心交互、业务 API、数据库模型和 Agent 系统均未改动。"
    />

    <div class="token-section">
      <div class="section-intro">
        <p class="eyebrow">01 · Visual semantics</p>
        <h2>颜色与层级</h2>
        <p>
          黑曜工作区、琥珀主操作与青绿/砖红状态色。层级主要由细边框、表面明度和间距表达，不堆叠厚重阴影。
        </p>
      </div>
      <div class="token-grid token-grid--color">
        <article v-for="item in colorTokens" :key="item.token" class="token-card">
          <span class="color-swatch" :style="{ background: `var(${item.token})` }" />
          <div>
            <strong>{{ item.label }}</strong>
            <code>{{ item.token }}</code>
          </div>
        </article>
      </div>
    </div>

    <UiPanel
      class="system-panel"
      eyebrow="Typography"
      title="编辑型与高密度字号阶梯"
      description="标题保留编辑型衬线风格，正文和密集工作区使用清晰的无衬线字体；继续使用系统字体栈。"
    >
      <div class="type-stack">
        <article
          v-for="item in typeTokens"
          :key="item.token"
          class="type-sample"
          :class="{
            'type-sample--editorial': item.token === '--text-display' || item.token === '--text-xl',
          }"
        >
          <div :style="{ fontSize: `var(${item.token})` }">{{ item.sample }}</div>
          <span>{{ item.label }}</span>
          <code>{{ item.token }}</code>
        </article>
      </div>
    </UiPanel>

    <div class="two-column-grid">
      <UiPanel eyebrow="Spacing" title="4px 基础网格">
        <div class="spacing-list">
          <div v-for="item in spacingTokens" :key="item.token" class="spacing-row">
            <span :style="{ width: `var(${item.token})` }" />
            <strong>{{ item.label }}</strong>
            <code>{{ item.token }}</code>
          </div>
        </div>
      </UiPanel>

      <UiPanel eyebrow="Shape & elevation" title="圆角、阴影与尺寸">
        <div class="shape-grid">
          <article v-for="item in gestureTokens" :key="item.token" class="shape-card">
            <div
              class="shape-sample"
              :style="{
                borderRadius: item.token.includes('radius')
                  ? `var(${item.token})`
                  : 'var(--radius-md)',
                boxShadow: item.token.includes('shadow') ? `var(${item.token})` : 'none',
              }"
            />
            <strong>{{ item.label }}</strong>
            <code>{{ item.token }}</code>
          </article>
        </div>
      </UiPanel>
    </div>

    <div class="three-column-grid">
      <UiPanel eyebrow="Layers" title="界面层级">
        <ol class="environment-list">
          <li v-for="item in environmentTokens" :key="item.name">
            <span>{{ item.name }}</span>
            <code>{{ item.value }}</code>
          </li>
        </ol>
      </UiPanel>

      <UiPanel eyebrow="Motion" title="动效节奏">
        <div class="environment-list">
          <div><span>快速反馈</span><code>--motion-fast · 120ms</code></div>
          <div><span>标准过渡</span><code>--motion-standard · 180ms</code></div>
          <div><span>进入与离开</span><code>--motion-slow · 280ms</code></div>
          <div><span>减少动态</span><code>prefers-reduced-motion</code></div>
        </div>
      </UiPanel>

      <UiPanel eyebrow="Responsive" title="验收断点">
        <div class="environment-list">
          <div v-for="item in breakpointTokens" :key="item.label">
            <span>{{ item.label }}</span>
            <code>{{ item.value }}</code>
          </div>
        </div>
      </UiPanel>
    </div>

    <UiPanel
      class="system-panel"
      eyebrow="Actions"
      title="按钮状态与尺寸"
      description="主按钮使用暖琥珀色和深色文字；普通按钮使用低对比深色表面。所有控件保留 focus-visible。"
    >
      <div class="component-row">
        <UiButton>主操作</UiButton>
        <UiButton variant="secondary">次级操作</UiButton>
        <UiButton variant="ghost">轻量操作</UiButton>
        <UiButton variant="danger">危险操作</UiButton>
        <UiButton loading>保存中</UiButton>
        <UiButton disabled>不可用</UiButton>
        <UiButton size="sm">小按钮</UiButton>
        <UiButton size="lg">大按钮</UiButton>
        <UiIconButton label="打开节点设置"><span aria-hidden="true">⚙</span></UiIconButton>
      </div>
    </UiPanel>

    <div class="two-column-grid two-column-grid--wide">
      <UiPanel
        eyebrow="Forms"
        title="输入、选择与开关"
        description="表单在深色面板上保持足够对比；错误与提示都保留文字语义，禁用状态不改变业务校验规则。"
      >
        <div class="form-stack">
          <UiInput
            v-model="projectName"
            label="项目名称"
            required
            hint="用于项目列表与详情标题。"
          />
          <UiSelect v-model="genre" label="题材" :options="genres" />
          <UiInput
            v-model="projectName"
            label="项目标识"
            error="项目名称已被占用，请使用另一个名称。"
          />
          <UiTextarea v-model="notes" label="创作备注" hint="只用于工作台说明，不写入节点配置。" />
          <UiSwitch
            v-model="compactMode"
            label="紧凑工作区"
            description="在笔记本尺寸下优先保留主内容空间。"
          />
        </div>
      </UiPanel>

      <UiPanel
        eyebrow="Feedback"
        title="状态、提示与空态"
        description="不同状态同时提供颜色、标记与文字。"
      >
        <div class="badge-row">
          <UiStatusBadge tone="neutral" label="未开始" />
          <UiStatusBadge tone="success" label="已完成" />
          <UiStatusBadge tone="warning" label="待确认" />
          <UiStatusBadge tone="danger" label="失败" />
          <UiStatusBadge tone="info" label="处理中" />
        </div>
        <div class="alert-stack">
          <UiAlert
            tone="error"
            title="保存失败"
            message="网络连接中断，当前编辑内容仍保留在页面。"
          />
          <UiAlert tone="warning" title="需要确认" message="该操作会影响当前工作流版本。" />
          <UiAlert tone="success" title="保存成功" message="工作流已写入业务数据库。" closable />
        </div>
      </UiPanel>
    </div>

    <div class="two-column-grid two-column-grid--wide">
      <UiPanel eyebrow="Navigation" title="键盘可操作的标签页">
        <UiTabs v-model="activeTab" :tabs="tabs" aria-label="示例项目区域">
          <template #default="{ activeTab: selectedTab }">
            <p class="tab-result">
              当前区域：<strong>{{ selectedTab }}</strong> · 使用左右方向键切换。
            </p>
          </template>
        </UiTabs>
        <div class="component-row component-row--spaced">
          <UiButton variant="secondary" @click="dialogOpen = true"> 演示焦点约束与关闭 </UiButton>
        </div>
      </UiPanel>

      <UiPanel eyebrow="States" title="加载、空态与错误">
        <div class="state-stack">
          <UiLoadingState title="正在读取创作资产" description="从业务数据库加载角色与场景引用。" />
          <UiEmptyState
            title="还没有工作流"
            description="建立工作流后，可在画布中编排真实业务节点。"
          />
          <UiErrorState
            title="工作流加载失败"
            description="服务暂时不可用，现有业务数据未被修改。"
          />
        </div>
      </UiPanel>
    </div>

    <div class="section-intro section-intro--spaced">
      <p class="eyebrow">02 · Workspace composition</p>
      <h2>创作工作台与无限画布结构</h2>
      <p>
        顶部命令栏、左侧窄导航、主工作区和右侧检查器保持稳定层级；手机隐藏上下文与助手面板，优先保留主内容。
      </p>
    </div>

    <UiToolbar aria-label="画布预览工具栏">
      <template #start>
        <UiStatusBadge tone="success" label="已保存" />
        <strong class="toolbar-title">第一集分镜编排</strong>
      </template>
      <template #center>
        <UiTabs v-model="activeTab" :tabs="tabs.slice(0, 3)" aria-label="工作台视图切换" />
      </template>
      <template #end>
        <UiButton variant="secondary" size="sm">适应画布</UiButton>
        <UiButton size="sm">保存</UiButton>
      </template>
    </UiToolbar>

    <UiSplitWorkspace aria-label="编辑器拆分工作区">
      <template #sidebar>
        <div class="preview-sidebar">
          <p class="eyebrow">Project / context</p>
          <h2>逆光而来</h2>
          <p class="preview-project-meta">9:16 · 12 集 · 6/12 已制作</p>
          <div class="preview-progress">
            <span>制作流程</span>
            <strong>N3 / 5</strong>
          </div>
          <ol class="preview-stage-list">
            <li><span>剧本</span><strong>已完成</strong></li>
            <li><span>资产</span><strong>2 项待补</strong></li>
            <li><span>分镜</span><strong>进行中</strong></li>
          </ol>
          <UiStatusBadge tone="warning" label="1 个风险项" />
          <div>
            <p class="eyebrow">Risk</p>
            <p class="preview-risk-copy">场景空间信息待补，进入分镜前需要确认走位。</p>
          </div>
        </div>
      </template>

      <div class="preview-canvas">
        <div class="preview-canvas__label">
          <span>CANVAS</span>
          <small>缩放 82% · 侧栏可在小屏折叠</small>
        </div>
        <article class="preview-node">
          <p>SCRIPT</p>
          <strong>第 1 集 · 逆光而来</strong>
          <small>引用剧本业务对象</small>
        </article>
        <article class="preview-node preview-node--accent">
          <p>SCENE</p>
          <strong>雨夜天台</strong>
          <small>场景与角色连续性</small>
        </article>
      </div>

      <template #inspector>
        <div class="preview-inspector">
          <UiInspectorSection eyebrow="Reference" title="业务引用">
            <p class="inspector-copy">剧本 · 第 1 集</p>
            <code class="inspector-code">script / ref_id</code>
          </UiInspectorSection>
          <UiInspectorSection eyebrow="Parameters" title="镜头参数">
            <div class="definition-list">
              <span>景别</span><strong>中近景</strong> <span>运镜</span><strong>缓慢推进</strong>
            </div>
          </UiInspectorSection>
          <UiInspectorSection eyebrow="Status" title="任务状态">
            <UiStatusBadge tone="info" label="尚未执行" />
          </UiInspectorSection>
          <UiInspectorSection eyebrow="Reserved" title="AI 助手 / 检查器">
            <p class="inspector-copy">
              助手功能区保留在第四阶段启用；当前只验证右侧面板位置与收起规则。
            </p>
          </UiInspectorSection>
        </div>
      </template>
    </UiSplitWorkspace>

    <div class="workspace-stat-row">
      <UiStatusBadge
        v-for="item in workspaceSections"
        :key="item.label"
        tone="neutral"
        :label="`${item.label} · ${item.value}`"
      />
    </div>

    <UiDialog
      :open="dialogOpen"
      title="创建短剧项目"
      description="示例只验证焦点进入、Tab 约束、Escape 关闭和关闭后焦点返回。"
      @close="dialogOpen = false"
    >
      <div class="form-stack">
        <UiInput v-model="projectName" label="项目名称" required />
        <UiSelect v-model="genre" label="题材" :options="genres" />
        <UiTextarea v-model="notes" label="项目说明" />
        <div class="dialog-actions">
          <UiButton variant="secondary" @click="dialogOpen = false">取消</UiButton>
          <UiButton @click="dialogOpen = false">确认</UiButton>
        </div>
      </div>
    </UiDialog>
  </section>
</template>

<style scoped>
.design-system-page {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-lg);
  min-width: 0;
  padding-bottom: var(--space-2xl);
}

.design-hero {
  display: flex;
  align-items: end;
  justify-content: space-between;
  gap: var(--space-xl);
  padding: var(--space-xl) 0 var(--space-lg);
  border-bottom: 1px solid var(--color-divider);
}

.design-hero > div:first-child {
  max-width: 880px;
}

.design-hero h1 {
  max-width: 900px;
  margin: var(--space-md) 0;
  font-family: var(--font-editorial);
  font-size: var(--text-display);
  font-weight: var(--weight-bold);
  line-height: var(--leading-display);
  letter-spacing: -0.045em;
}

.design-hero p {
  max-width: 760px;
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--text-md);
  line-height: var(--leading-lg);
}

.design-hero__actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: var(--space-sm);
}

.eyebrow {
  color: var(--color-accent-strong);
  font-size: var(--text-xs);
  font-weight: var(--weight-heavy);
  letter-spacing: 0.12em;
  text-transform: uppercase;
}

.token-section,
.system-panel {
  margin-top: var(--space-sm);
}

.section-intro {
  margin-bottom: var(--space-md);
}

.section-intro h2 {
  margin: var(--space-sm) 0 var(--space-xs);
  font-family: var(--font-editorial);
  font-size: var(--text-2xl);
  letter-spacing: -0.035em;
}

.section-intro p:last-child {
  max-width: 820px;
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
  line-height: var(--leading-md);
}

.section-intro--spaced {
  margin-top: var(--space-xl);
}

.token-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--space-sm);
}

.token-card {
  display: flex;
  align-items: center;
  gap: var(--space-md);
  padding: var(--space-md);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface-primary);
}

.color-swatch {
  width: 40px;
  height: 40px;
  flex: 0 0 auto;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  box-shadow: inset 0 0 0 1px var(--color-surface-glass);
}

.token-card strong,
.token-card code,
.type-sample span,
.type-sample code,
.shape-card strong,
.shape-card code {
  display: block;
}

.token-card strong,
.shape-card strong {
  font-size: var(--text-sm);
}

.token-card code,
.shape-card code,
.type-sample code {
  margin-top: var(--space-xs);
  overflow-wrap: anywhere;
  color: var(--color-text-tertiary);
  font-family: var(--font-code);
  font-size: 0.7rem;
}

.type-stack {
  display: grid;
}

.type-sample {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 140px 140px;
  align-items: end;
  gap: var(--space-md);
  padding: var(--space-md) 0;
  border-bottom: 1px solid var(--color-divider);
  font-family: var(--font-ui);
}

.type-sample:last-child {
  border-bottom: 0;
}

.type-sample--editorial div {
  font-family: var(--font-editorial);
  font-weight: var(--weight-bold);
  letter-spacing: -0.035em;
}

.type-sample span {
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
}

.two-column-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-md);
}

.three-column-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-md);
}

.spacing-row {
  display: grid;
  grid-template-columns: 56px 1fr auto;
  align-items: center;
  gap: var(--space-sm);
  min-height: 32px;
}

.spacing-row > span {
  height: 8px;
  border-radius: var(--radius-full);
  background: var(--color-action-primary);
}

.spacing-row strong {
  font-size: var(--text-sm);
}

.spacing-row code,
.environment-list code,
.inspector-code {
  color: var(--color-text-tertiary);
  font-family: var(--font-code);
  font-size: var(--text-xs);
}

.shape-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-sm);
}

.shape-card {
  display: grid;
  grid-template-columns: 48px 1fr;
  align-items: center;
  gap: var(--space-sm);
  padding: var(--space-sm);
  border: 1px solid var(--color-divider);
  border-radius: var(--radius-md);
}

.shape-card code {
  grid-column: 2;
  margin-top: 0;
}

.shape-sample {
  grid-row: 1 / 3;
  width: 40px;
  height: 40px;
  border: 1px solid var(--color-border);
  background: var(--color-surface-secondary);
}

.environment-list {
  display: grid;
  gap: var(--space-sm);
  margin: 0;
  padding: 0;
  list-style: none;
}

.environment-list > div,
.environment-list > li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-sm);
  padding-bottom: var(--space-sm);
  border-bottom: 1px solid var(--color-divider);
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
}

.environment-list > :last-child {
  padding-bottom: 0;
  border-bottom: 0;
}

.component-row,
.badge-row,
.workspace-stat-row,
.dialog-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-sm);
}

.component-row--spaced {
  margin-top: var(--space-md);
}

.form-stack,
.alert-stack,
.state-stack {
  display: grid;
  gap: var(--space-md);
}

.tab-result {
  margin: var(--space-md) 0 0;
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
}

.toolbar-title {
  overflow: hidden;
  font-size: var(--text-sm);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.preview-sidebar {
  display: grid;
  align-content: start;
  gap: var(--space-sm);
  padding: var(--space-md);
}

.preview-sidebar h2 {
  margin: var(--space-xs) 0 var(--space-sm);
  font-size: var(--text-lg);
}

.preview-project-meta {
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.preview-progress {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--space-sm) 0;
  border-top: 1px solid var(--color-divider);
  border-bottom: 1px solid var(--color-divider);
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.preview-progress strong {
  color: var(--color-action-primary);
}

.preview-stage-list {
  display: grid;
  gap: var(--space-sm);
  margin: 0;
  padding: 0;
  list-style: none;
}

.preview-stage-list li {
  display: flex;
  justify-content: space-between;
  gap: var(--space-sm);
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.preview-stage-list strong {
  color: var(--color-text-primary);
  font-weight: var(--weight-semibold);
}

.preview-risk-copy {
  margin: var(--space-xs) 0 0;
  padding: var(--space-sm);
  border: 1px solid var(--color-warning-border);
  border-radius: var(--radius-md);
  color: var(--color-warning-text);
  background: var(--color-warning-background);
  font-size: var(--text-xs);
  line-height: var(--leading-xs);
}

.preview-canvas {
  position: relative;
  display: grid;
  min-height: 420px;
  grid-template-columns: repeat(2, minmax(180px, 240px));
  align-content: center;
  justify-content: center;
  gap: var(--space-2xl);
  padding: var(--space-xl);
  background:
    radial-gradient(circle at 50% 20%, var(--color-action-soft), transparent 24rem),
    var(--color-surface-canvas);
}

.preview-canvas__label {
  position: absolute;
  top: var(--space-md);
  left: var(--space-md);
  display: flex;
  flex-direction: column;
  gap: 2px;
  color: var(--color-text-tertiary);
  font-family: var(--font-code);
  font-size: var(--text-xs);
}

.preview-node {
  display: grid;
  gap: var(--space-sm);
  padding: var(--space-md);
  border: 1px solid var(--color-border);
  border-top: 3px solid var(--color-action-primary);
  border-radius: var(--radius-lg);
  background: var(--color-surface-primary);
  box-shadow: var(--shadow-float);
}

.preview-node--accent {
  border-top-color: var(--color-accent);
}

.preview-node p {
  margin: 0;
  color: var(--color-accent-strong);
  font-family: var(--font-code);
  font-size: var(--text-xs);
}

.preview-node strong {
  font-size: var(--text-md);
}

.preview-node small {
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.preview-inspector {
  display: grid;
}

.inspector-copy {
  margin: 0 0 var(--space-xs);
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
}

.definition-list {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--space-xs);
  font-size: var(--text-sm);
}

.definition-list span {
  color: var(--color-text-secondary);
}

.dialog-actions {
  justify-content: flex-end;
  padding-top: var(--space-sm);
}

@media (max-width: 1100px) {
  .token-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .three-column-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (max-width: 820px) {
  .design-hero {
    align-items: flex-start;
    flex-direction: column;
  }

  .design-hero__actions {
    justify-content: flex-start;
  }

  .token-grid,
  .two-column-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .type-sample {
    grid-template-columns: 1fr;
    gap: var(--space-xs);
  }
}

@media (max-width: 560px) {
  .design-system-page {
    gap: var(--space-md);
  }

  .token-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .shape-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .preview-canvas {
    min-height: auto;
    grid-template-columns: 1fr;
    gap: var(--space-md);
    padding-top: 72px;
  }
}
</style>
