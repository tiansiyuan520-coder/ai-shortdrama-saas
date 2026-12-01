<script setup lang="ts">
import { computed } from "vue";

import { UiAlert, UiButton, UiInspectorSection, UiStatusBadge } from "../../../design-system";
import type { AgentProfile } from "../../agent/types";
import type { Episode, StudioAsset } from "../../studio/types";
import type { InspectorContext } from "../model";
import type { StableItem } from "../../storyboard/types";

const props = defineProps<{
  projectId: string;
  stageLabel: string;
  inspector: InspectorContext;
  assets: StudioAsset[];
  episodes: Episode[];
  storyboards: StableItem[];
  shots: StableItem[];
  allowedShotIds: Set<string>;
  profiles: AgentProfile[];
  profileSlug: string;
  creatingSession: boolean;
  agentNotice: string;
  agentError: string;
}>();

const emit = defineEmits<{
  "update:profileSlug": [value: string];
  selectAsset: [assetId: string];
  selectStoryboard: [storyboardId: string];
  selectShot: [shotId: string];
  createSession: [];
  clearAgentNotice: [];
}>();

const contextRows = computed(() => [
  {
    key: "project",
    label: "项目",
    value: props.inspector.projectName,
    meta: `${props.inspector.productionTypeLabel} · ${props.inspector.styleLabel}`,
  },
  {
    key: "script",
    label: "剧本",
    value: props.inspector.script?.title ?? "尚未选择",
    meta: props.inspector.script
      ? `修订 ${props.inspector.script.current_revision} · ${props.inspector.script.status}`
      : "从左侧剧本或分集继续",
  },
  {
    key: "episode",
    label: "分集",
    value: props.inspector.episode
      ? `EP${String(props.inspector.episode.episode_no).padStart(2, "0")} ${props.inspector.episode.title}`
      : "尚未选择",
    meta: props.inspector.episode?.status ?? "选择分集后显示真实资料",
  },
  {
    key: "storyboard",
    label: "分镜",
    value: props.inspector.storyboard?.name ?? "尚未选择",
    meta: props.inspector.storyboard
      ? props.inspector.storyboard.current_version_id
        ? "已有当前版本"
        : "尚无版本"
      : "只显示服务端已接受的选择",
  },
]);

const assetSelectValue = computed(() => props.inspector.asset?.id ?? "");
const storyboardSelectValue = computed(() => props.inspector.storyboard?.id ?? "");
const shotSelectValue = computed(() => props.inspector.shot?.id ?? "");
const availableShotOptions = computed(() =>
  props.shots.filter((shot) => props.allowedShotIds.has(shot.id)),
);

function onAssetChange(event: Event) {
  emit("selectAsset", (event.target as HTMLSelectElement).value);
}

function onStoryboardChange(event: Event) {
  emit("selectStoryboard", (event.target as HTMLSelectElement).value);
}

function onShotChange(event: Event) {
  emit("selectShot", (event.target as HTMLSelectElement).value);
}

function onProfileChange(event: Event) {
  emit("update:profileSlug", (event.target as HTMLSelectElement).value);
}
</script>

<template>
  <aside class="workbench-inspector" aria-label="对象检查器与 AI 助手">
    <header class="workbench-inspector__header">
      <div>
        <p>当前对象</p>
        <h2>{{ inspector.perspective }}</h2>
      </div>
      <UiStatusBadge tone="info" :label="stageLabel" />
    </header>

    <div class="context-selectors">
      <label>
        <span>当前分镜</span>
        <select :value="storyboardSelectValue" @change="onStoryboardChange">
          <option value="">尚未选择分镜</option>
          <option v-for="storyboard in storyboards" :key="storyboard.id" :value="storyboard.id">
            {{ storyboard.name }}
          </option>
        </select>
      </label>
      <label>
        <span>当前镜头</span>
        <select
          :value="shotSelectValue"
          :disabled="!availableShotOptions.length"
          @change="onShotChange"
        >
          <option value="">
            {{ inspector.storyboard ? "当前分镜无可用镜头链路" : "请先选择分镜" }}
          </option>
          <option v-for="shot in availableShotOptions" :key="shot.id" :value="shot.id">
            {{ shot.name }}
          </option>
        </select>
      </label>
      <label>
        <span>当前资产</span>
        <select :value="assetSelectValue" @change="onAssetChange">
          <option value="">尚未选择资产</option>
          <option v-for="asset in assets" :key="asset.id" :value="asset.id">
            {{ asset.name }}
          </option>
        </select>
      </label>
    </div>

    <div class="object-summary">
      <article v-for="row in contextRows" :key="row.key">
        <span>{{ row.label }}</span>
        <strong>{{ row.value }}</strong>
        <small>{{ row.meta }}</small>
      </article>
    </div>

    <UiInspectorSection
      title="上游依据"
      eyebrow="FROM UPSTREAM"
      description="当前对象所依赖的真实项目、剧本、版本和资产。"
    >
      <dl class="context-facts">
        <div v-for="item in inspector.upstream" :key="`${item.label}-${item.value}`">
          <dt>{{ item.label }}</dt>
          <dd :class="`fact-tone--${item.tone ?? 'neutral'}`">{{ item.value }}</dd>
        </div>
      </dl>
    </UiInspectorSection>

    <UiInspectorSection
      title="下游影响"
      eyebrow="TO DOWNSTREAM"
      description="按现有真实关系汇总，不使用本地推算的业务正文。"
    >
      <dl class="context-facts">
        <div v-for="item in inspector.downstream" :key="`${item.label}-${item.value}`">
          <dt>{{ item.label }}</dt>
          <dd :class="`fact-tone--${item.tone ?? 'neutral'}`">{{ item.value }}</dd>
        </div>
      </dl>
      <p v-if="!inspector.downstream.length" class="empty-copy">
        当前对象尚未形成可读取的下游关系。
      </p>
    </UiInspectorSection>

    <UiInspectorSection
      title="AI 助手"
      eyebrow="SERVER-SCOPED CONTEXT"
      description="上下文由服务端重新解析；前端只发送当前页面已读取到的真实业务 ID。"
    >
      <div class="agent-context">
        <span v-for="label in inspector.agentLabels" :key="label" class="agent-context__tag">
          {{ label }}
        </span>
      </div>

      <UiAlert v-if="agentError" tone="error" title="AI 会话未创建" :message="agentError" />
      <UiAlert
        v-else-if="agentNotice"
        tone="success"
        title="创作会话已创建"
        :message="agentNotice"
        closable
        @close="emit('clearAgentNotice')"
      />

      <label class="profile-select">
        <span>工作模式</span>
        <select :value="profileSlug" @change="onProfileChange">
          <option v-for="profile in profiles" :key="profile.slug" :value="profile.slug">
            {{ profile.name }}
          </option>
        </select>
      </label>

      <div class="agent-actions">
        <RouterLink class="button-secondary" :to="{ name: 'project-agent', params: { projectId } }">
          打开 AI 工作区
        </RouterLink>
        <UiButton :loading="creatingSession" @click="emit('createSession')">
          创建带当前上下文的新会话
        </UiButton>
      </div>
    </UiInspectorSection>
  </aside>
</template>

<style scoped>
.workbench-inspector {
  display: grid;
  min-width: 0;
  align-content: start;
  gap: 0;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  background: var(--color-surface-panel);
  overflow: hidden;
}

.workbench-inspector__header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-sm);
  padding: var(--space-lg);
  border-bottom: 1px solid var(--color-divider);
}

.workbench-inspector__header p {
  margin: 0;
  color: var(--color-action-primary);
  font-family: var(--font-code);
  font-size: 0.65rem;
  font-weight: var(--weight-bold);
  letter-spacing: 0.1em;
}

.workbench-inspector__header h2 {
  margin: 5px 0 0;
  overflow: hidden;
  font-family: var(--font-editorial);
  font-size: var(--text-xl);
  letter-spacing: -0.025em;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.context-selectors {
  display: grid;
  gap: var(--space-sm);
  padding: var(--space-md) var(--space-lg);
  border-bottom: 1px solid var(--color-divider);
}

.context-selectors label,
.profile-select {
  display: grid;
  gap: 5px;
  min-width: 0;
}

.context-selectors span,
.profile-select span {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.context-selectors select,
.profile-select select {
  width: 100%;
  min-height: var(--control-sm);
  padding: 0 var(--space-sm);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  color: var(--color-text-primary);
  background: var(--color-bg-deep);
}

.object-summary {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  border-bottom: 1px solid var(--color-divider);
}

.object-summary article {
  display: grid;
  gap: 3px;
  min-width: 0;
  padding: var(--space-md) var(--space-lg);
  border-right: 1px solid var(--color-divider);
  border-bottom: 1px solid var(--color-divider);
}

.object-summary article:nth-child(even) {
  border-right: 0;
}

.object-summary span,
.object-summary small {
  overflow: hidden;
  color: var(--color-text-tertiary);
  font-size: 0.66rem;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.object-summary strong {
  overflow: hidden;
  color: var(--color-text-primary);
  font-size: var(--text-sm);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.context-facts {
  display: grid;
  gap: var(--space-xs);
  margin: 0;
}

.context-facts div {
  display: grid;
  gap: 2px;
  padding-bottom: var(--space-xs);
  border-bottom: 1px solid var(--color-divider);
}

.context-facts div:last-child {
  padding-bottom: 0;
  border-bottom: 0;
}

.context-facts dt {
  color: var(--color-text-tertiary);
  font-size: 0.65rem;
}

.context-facts dd {
  margin: 0;
  overflow-wrap: anywhere;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
  line-height: var(--leading-sm);
}

.fact-tone--success {
  color: var(--color-status-success) !important;
}

.fact-tone--warning {
  color: var(--color-status-warning) !important;
}

.fact-tone--danger {
  color: var(--color-danger-text) !important;
}

.fact-tone--info {
  color: var(--color-action-primary) !important;
}

.agent-context {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-bottom: var(--space-md);
}

.agent-context__tag {
  max-width: 100%;
  padding: 4px 7px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-full);
  color: var(--color-text-secondary);
  background: var(--color-bg-deep);
  font-size: 0.66rem;
  overflow-wrap: anywhere;
}

.profile-select {
  margin-top: var(--space-md);
}

.agent-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-sm);
  margin-top: var(--space-md);
}

.agent-actions .button-secondary {
  display: inline-flex;
  min-height: var(--control-md);
  align-items: center;
  justify-content: center;
  padding: 0 var(--space-md);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  color: var(--color-text-primary);
  background: var(--color-surface-raised);
  font-size: var(--text-sm);
  font-weight: var(--weight-semibold);
  text-decoration: none;
}

.agent-actions .button-secondary:hover {
  border-color: var(--color-border-strong);
}

.empty-copy {
  margin: 0;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

@media (max-width: 460px) {
  .object-summary {
    grid-template-columns: minmax(0, 1fr);
  }

  .object-summary article {
    border-right: 0;
  }
}
</style>
