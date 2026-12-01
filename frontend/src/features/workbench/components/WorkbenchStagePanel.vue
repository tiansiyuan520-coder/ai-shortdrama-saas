<script setup lang="ts">
import { UiEmptyState, UiStatusBadge } from "../../../design-system";
import type { WorkbenchStage } from "../model";

defineProps<{
  stage: WorkbenchStage;
  projectId: string;
  episodeLabel: string;
}>();
</script>

<template>
  <article class="stage-panel" :aria-labelledby="`workbench-stage-${stage.key}`">
    <header class="stage-panel__header">
      <div class="stage-panel__heading">
        <p class="stage-panel__eyebrow">
          STAGE {{ String(stage.index).padStart(2, "0") }} / 08 · {{ episodeLabel }}
        </p>
        <h1 :id="`workbench-stage-${stage.key}`">{{ stage.label }}</h1>
        <p>{{ stage.description }}</p>
      </div>
      <div class="stage-panel__actions">
        <UiStatusBadge :tone="stage.tone" :label="stage.stateLabel" />
        <RouterLink
          class="button-primary"
          :to="{
            name: stage.routeName,
            params: { projectId, ...stage.params },
            query: stage.query,
          }"
        >
          {{ stage.actionLabel }}
        </RouterLink>
      </div>
    </header>

    <section class="stage-facts" aria-label="当前阶段真实资料摘要">
      <div v-for="item in stage.facts" :key="item.label" class="stage-fact">
        <span>{{ item.label }}</span>
        <strong :class="`stage-fact--${item.tone ?? 'neutral'}`">{{ item.value }}</strong>
      </div>
    </section>

    <section v-if="stage.missing.length" class="stage-gaps" aria-labelledby="stage-gaps-title">
      <div>
        <p class="stage-section-eyebrow">仍需补齐</p>
        <h2 id="stage-gaps-title">未阻止查看，但会影响后续制作</h2>
      </div>
      <ul>
        <li v-for="gap in stage.missing" :key="gap">
          <span aria-hidden="true">!</span>
          {{ gap }}
        </li>
      </ul>
    </section>

    <section class="stage-objects" aria-labelledby="stage-objects-title">
      <div class="stage-section-heading">
        <div>
          <p class="stage-section-eyebrow">真实项目资料</p>
          <h2 id="stage-objects-title">当前阶段可用对象</h2>
        </div>
        <small>读取自现有业务 API，不使用本地业务副本</small>
      </div>
      <div v-if="stage.objects.length" class="stage-object-list">
        <article v-for="(item, index) in stage.objects" :key="`${item.label}-${index}`">
          <div>
            <strong>{{ item.label }}</strong>
            <p>{{ item.detail }}</p>
          </div>
          <UiStatusBadge v-if="item.status" :tone="item.tone ?? 'neutral'" :label="item.status" />
        </article>
      </div>
      <UiEmptyState
        v-else
        title="当前阶段还没有可展示资料"
        description="可以从下方完整编辑入口开始建立第一份真实业务资料。"
      />
    </section>

    <nav class="stage-editor-links" aria-label="当前阶段完整编辑入口">
      <span>打开完整编辑</span>
      <RouterLink
        v-for="link in stage.links"
        :key="`${link.label}-${link.routeName}`"
        :to="{
          name: link.routeName,
          params: { projectId, ...link.params },
          query: link.query,
        }"
      >
        {{ link.label }}
        <span aria-hidden="true">→</span>
      </RouterLink>
    </nav>
  </article>
</template>

<style scoped>
.stage-panel {
  min-width: 0;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  background:
    radial-gradient(520px 300px at 12% -10%, var(--color-action-soft), transparent 72%),
    var(--color-surface-panel);
  overflow: hidden;
}

.stage-panel__header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-xl);
  padding: var(--space-xl);
  border-bottom: 1px solid var(--color-divider);
}

.stage-panel__heading {
  min-width: 0;
}

.stage-panel__eyebrow,
.stage-section-eyebrow {
  margin: 0;
  color: var(--color-action-primary);
  font-family: var(--font-code);
  font-size: 0.66rem;
  font-weight: var(--weight-bold);
  letter-spacing: 0.1em;
  text-transform: uppercase;
}

.stage-panel__heading h1 {
  margin: var(--space-sm) 0;
  font-family: var(--font-editorial);
  font-size: clamp(2rem, 3.1vw, 3.5rem);
  letter-spacing: -0.055em;
  line-height: 0.96;
}

.stage-panel__heading > p {
  max-width: 700px;
  margin: 0;
  color: var(--color-text-secondary);
  line-height: var(--leading-lg);
}

.stage-panel__actions {
  display: flex;
  flex: 0 0 auto;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: var(--space-sm);
}

.stage-facts {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
  border-bottom: 1px solid var(--color-divider);
}

.stage-fact {
  display: grid;
  gap: 6px;
  min-width: 0;
  padding: var(--space-md) var(--space-lg);
  border-right: 1px solid var(--color-divider);
}

.stage-fact:last-child {
  border-right: 0;
}

.stage-fact span {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.stage-fact strong {
  overflow-wrap: anywhere;
  font-family: var(--font-code);
  font-size: var(--text-lg);
}

.stage-fact--success {
  color: var(--color-status-success);
}

.stage-fact--warning {
  color: var(--color-status-warning);
}

.stage-fact--danger {
  color: var(--color-danger-text);
}

.stage-fact--info {
  color: var(--color-action-primary);
}

.stage-gaps,
.stage-objects {
  padding: var(--space-xl);
  border-bottom: 1px solid var(--color-divider);
}

.stage-gaps {
  display: grid;
  gap: var(--space-md);
  background: color-mix(in srgb, var(--color-status-warning) 7%, transparent);
}

.stage-gaps h2,
.stage-section-heading h2 {
  margin: 5px 0 0;
  font-family: var(--font-editorial);
  font-size: var(--text-xl);
  letter-spacing: -0.025em;
}

.stage-gaps ul {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
  gap: var(--space-sm);
  margin: 0;
  padding: 0;
  list-style: none;
}

.stage-gaps li {
  display: flex;
  align-items: flex-start;
  gap: var(--space-sm);
  min-width: 0;
  padding: var(--space-sm) var(--space-md);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  color: var(--color-text-secondary);
  background: var(--color-bg-deep);
  font-size: var(--text-sm);
  line-height: var(--leading-sm);
}

.stage-gaps li span {
  color: var(--color-status-warning);
  font-family: var(--font-code);
  font-weight: var(--weight-bold);
}

.stage-section-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--space-md);
}

.stage-section-heading small {
  max-width: 360px;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
  text-align: right;
}

.stage-object-list {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
  gap: var(--space-sm);
  margin-top: var(--space-lg);
}

.stage-object-list article {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-md);
  min-width: 0;
  padding: var(--space-md);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  background: var(--color-bg-deep);
}

.stage-object-list article > div {
  min-width: 0;
}

.stage-object-list strong,
.stage-object-list p {
  overflow-wrap: anywhere;
}

.stage-object-list strong {
  color: var(--color-text-primary);
}

.stage-object-list p {
  margin: 4px 0 0;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
  line-height: var(--leading-sm);
}

.stage-editor-links {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-sm);
  padding: var(--space-lg) var(--space-xl);
}

.stage-editor-links > span {
  margin-right: var(--space-xs);
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
  font-weight: var(--weight-semibold);
}

.stage-editor-links a {
  display: inline-flex;
  min-height: var(--control-sm);
  align-items: center;
  gap: var(--space-xs);
  padding: 0 var(--space-md);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-full);
  color: var(--color-text-primary);
  background: var(--color-surface-raised);
  font-size: var(--text-sm);
  text-decoration: none;
}

.stage-editor-links a:hover {
  border-color: var(--color-action-soft-strong);
  color: var(--color-action-primary-hover);
}

.button-primary {
  display: inline-flex;
  min-height: var(--control-md);
  align-items: center;
  justify-content: center;
  padding: 0 var(--space-lg);
  border: 1px solid transparent;
  border-radius: var(--radius-md);
  color: var(--color-text-on-accent);
  background: var(--color-action-primary);
  font-weight: var(--weight-bold);
  text-decoration: none;
  white-space: nowrap;
}

.button-primary:hover {
  background: var(--color-action-hover);
}

@media (max-width: 720px) {
  .stage-panel__header,
  .stage-gaps,
  .stage-objects,
  .stage-editor-links {
    padding: var(--space-lg);
  }

  .stage-panel__header,
  .stage-section-heading {
    flex-direction: column;
    align-items: stretch;
  }

  .stage-panel__actions {
    justify-content: flex-start;
  }

  .stage-panel__actions .button-primary {
    width: 100%;
  }

  .stage-section-heading small {
    max-width: none;
    text-align: left;
  }
}
</style>
