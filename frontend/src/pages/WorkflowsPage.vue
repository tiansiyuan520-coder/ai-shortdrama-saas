<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import {
  UiAlert,
  UiButton,
  UiDialog,
  UiEmptyState,
  UiErrorState,
  UiLoadingState,
  UiStatusBadge,
} from "../design-system";
import ProjectTabs from "../features/studio/components/ProjectTabs.vue";
import StudioPageHeader from "../features/studio/components/StudioPageHeader.vue";
import { studioApi } from "../features/studio/api";
import { errorMessage, formatDate } from "../features/studio/format";
import type { Project } from "../features/studio/types";
import { workflowApi } from "../features/workflows/api";
import type { Workflow } from "../features/workflows/types";

const route = useRoute();
const router = useRouter();
const projectId = computed(() => String(route.params.projectId ?? ""));
const project = ref<Project | null>(null);
const workflows = ref<Workflow[]>([]);
const loading = ref(true);
const saving = ref(false);
const loadError = ref("");
const actionError = ref("");
const createOpen = ref(false);
const editOpen = ref(false);
const copyOpen = ref(false);
const deleteOpen = ref(false);
const selected = ref<Workflow | null>(null);
const form = reactive({ name: "", description: "" });

async function load() {
  loading.value = true;
  loadError.value = "";
  try {
    const [projectData, workflowData] = await Promise.all([
      studioApi.getProject(projectId.value),
      workflowApi.listWorkflows(projectId.value),
    ]);
    project.value = projectData;
    workflows.value = workflowData.items;
  } catch (cause) {
    loadError.value = errorMessage(cause);
  } finally {
    loading.value = false;
  }
}

function openCreate() {
  Object.assign(form, { name: "", description: "" });
  actionError.value = "";
  createOpen.value = true;
}

function openCopy(workflow: Workflow) {
  selected.value = workflow;
  actionError.value = "";
  Object.assign(form, {
    name: `${workflow.name} · 副本`,
    description: workflow.description,
  });
  copyOpen.value = true;
}

function openEdit(workflow: Workflow) {
  selected.value = workflow;
  actionError.value = "";
  Object.assign(form, { name: workflow.name, description: workflow.description });
  editOpen.value = true;
}

async function createWorkflow() {
  if (!form.name.trim()) {
    actionError.value = "请输入工作流名称";
    return;
  }
  saving.value = true;
  actionError.value = "";
  try {
    const created = await workflowApi.createWorkflow(projectId.value, {
      name: form.name.trim(),
      description: form.description.trim(),
    });
    createOpen.value = false;
    await router.push({
      name: "project-workflow-editor",
      params: { projectId: projectId.value, workflowId: created.id },
    });
  } catch (cause) {
    actionError.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function updateWorkflow() {
  if (!selected.value || !form.name.trim()) return;
  saving.value = true;
  try {
    const updated = await workflowApi.updateWorkflow(selected.value.id, {
      name: form.name.trim(),
      description: form.description.trim(),
    });
    const index = workflows.value.findIndex((workflow) => workflow.id === updated.id);
    if (index >= 0) workflows.value[index] = updated;
    editOpen.value = false;
  } catch (cause) {
    actionError.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function copyWorkflow() {
  if (!selected.value || !form.name.trim()) return;
  saving.value = true;
  try {
    const copied = await workflowApi.copyWorkflow(selected.value.id, form.name.trim());
    copyOpen.value = false;
    await router.push({
      name: "project-workflow-editor",
      params: { projectId: projectId.value, workflowId: copied.id },
    });
  } catch (cause) {
    actionError.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function deleteWorkflow() {
  if (!selected.value) return;
  saving.value = true;
  try {
    await workflowApi.deleteWorkflow(selected.value.id);
    workflows.value = workflows.value.filter((workflow) => workflow.id !== selected.value?.id);
    deleteOpen.value = false;
  } catch (cause) {
    actionError.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

function openWorkflow(workflow: Workflow) {
  void router.push({
    name: "project-workflow-editor",
    params: { projectId: projectId.value, workflowId: workflow.id },
  });
}

function requestDelete(workflow: Workflow) {
  selected.value = workflow;
  actionError.value = "";
  deleteOpen.value = true;
}

onMounted(load);
</script>

<template>
  <section>
    <div class="breadcrumb-row">
      <RouterLink :to="{ name: 'project-detail', params: { projectId } }">
        ← {{ project?.name || "项目" }}
      </RouterLink>
      <ProjectTabs :project-id="projectId" />
    </div>

    <StudioPageHeader
      eyebrow="Workflow definitions"
      title="工作流"
      description="用无限画布定义创作流程。节点只引用现有项目业务对象，不复制剧本、角色、场景或素材正文。"
    >
      <template #actions>
        <UiButton :disabled="loading" @click="openCreate">新建工作流</UiButton>
      </template>
    </StudioPageHeader>

    <UiLoadingState v-if="loading" title="正在读取工作流" />
    <UiErrorState v-else-if="loadError" title="工作流列表加载失败" :description="loadError">
      <UiButton variant="secondary" @click="load">重新加载</UiButton>
    </UiErrorState>
    <UiEmptyState
      v-else-if="!workflows.length"
      title="这个项目还没有工作流"
      description="先建立工作流定义，再在画布中添加项目、剧本、分集、角色、场景、道具和素材节点。"
    >
      <UiButton @click="openCreate">创建工作流</UiButton>
    </UiEmptyState>

    <div v-else class="workflow-card-grid">
      <article v-for="workflow in workflows" :key="workflow.id" class="workflow-card">
        <div class="workflow-card__top">
          <span class="workflow-mark">WF</span>
          <UiStatusBadge tone="neutral" :label="`结构修订 r${workflow.revision}`" />
        </div>
        <div>
          <p class="eyebrow">无限画布 · 节点定义</p>
          <h2>{{ workflow.name }}</h2>
          <p class="workflow-description">
            {{ workflow.description || "尚未填写工作流说明。" }}
          </p>
        </div>
        <div class="workflow-stats">
          <span
            ><strong>{{ workflow.node_count }}</strong> 节点</span
          >
          <span
            ><strong>{{ workflow.edge_count }}</strong> 连接</span
          >
          <span
            ><strong>{{ workflow.schema_version }}</strong> Schema</span
          >
        </div>
        <div class="workflow-meta">
          <span>更新于 {{ formatDate(workflow.updated_at) }}</span>
          <span>创建于 {{ formatDate(workflow.created_at) }}</span>
        </div>
        <div class="workflow-actions">
          <UiButton size="sm" @click="openWorkflow(workflow)">打开画布</UiButton>
          <UiButton variant="secondary" size="sm" @click="openEdit(workflow)">编辑信息</UiButton>
          <UiButton variant="ghost" size="sm" @click="openCopy(workflow)">复制</UiButton>
          <UiButton
            variant="ghost"
            size="sm"
            class="danger-text-button"
            @click="requestDelete(workflow)"
          >
            删除
          </UiButton>
        </div>
      </article>
    </div>

    <UiDialog
      :open="createOpen"
      title="新建工作流"
      description="一个项目可以拥有多个工作流；业务节点引用当前项目中的真实业务对象。"
      @close="createOpen = false"
    >
      <UiAlert
        v-if="actionError"
        class="dialog-alert"
        tone="error"
        title="无法创建工作流"
        :message="actionError"
        closable
        @close="actionError = ''"
      />
      <form class="studio-form" @submit.prevent="createWorkflow">
        <label class="field field--full">
          <span>工作流名称 *</span>
          <input v-model="form.name" required maxlength="160" placeholder="例如：第一集生产流程" />
        </label>
        <label class="field field--full">
          <span>说明</span>
          <textarea v-model="form.description" rows="4" maxlength="20000" />
        </label>
        <div class="form-actions">
          <UiButton variant="secondary" type="button" @click="createOpen = false">取消</UiButton>
          <UiButton type="submit" :loading="saving">
            {{ saving ? "创建中…" : "创建并打开" }}
          </UiButton>
        </div>
      </form>
    </UiDialog>

    <UiDialog :open="editOpen" title="编辑工作流信息" @close="editOpen = false">
      <UiAlert
        v-if="actionError"
        class="dialog-alert"
        tone="error"
        title="无法保存工作流信息"
        :message="actionError"
        closable
        @close="actionError = ''"
      />
      <form class="studio-form" @submit.prevent="updateWorkflow">
        <label class="field field--full">
          <span>工作流名称 *</span>
          <input v-model="form.name" required maxlength="160" />
        </label>
        <label class="field field--full">
          <span>说明</span>
          <textarea v-model="form.description" rows="4" maxlength="20000" />
        </label>
        <div class="form-actions">
          <UiButton variant="secondary" type="button" @click="editOpen = false">取消</UiButton>
          <UiButton type="submit" :loading="saving">保存信息</UiButton>
        </div>
      </form>
    </UiDialog>

    <UiDialog :open="copyOpen" title="复制工作流" @close="copyOpen = false">
      <UiAlert
        v-if="actionError"
        class="dialog-alert"
        tone="error"
        title="无法复制工作流"
        :message="actionError"
        closable
        @close="actionError = ''"
      />
      <form class="studio-form" @submit.prevent="copyWorkflow">
        <label class="field field--full">
          <span>新工作流名称 *</span>
          <input v-model="form.name" required maxlength="160" />
        </label>
        <p class="dialog-note">节点、配置和连接都会生成新 ID，业务对象仍使用原有引用。</p>
        <div class="form-actions">
          <UiButton variant="secondary" type="button" @click="copyOpen = false">取消</UiButton>
          <UiButton type="submit" :loading="saving">创建副本</UiButton>
        </div>
      </form>
    </UiDialog>

    <UiDialog :open="deleteOpen" title="删除工作流？" size="sm" @close="deleteOpen = false">
      <UiAlert
        v-if="actionError"
        class="dialog-alert"
        tone="error"
        title="无法删除工作流"
        :message="actionError"
        closable
        @close="actionError = ''"
      />
      <div class="danger-confirm">
        <p>
          确认删除 <strong>{{ selected?.name }}</strong> 吗？只删除工作流及其节点、配置和连接，
          不会删除被引用的项目、剧本、分集、资产或素材。
        </p>
        <div class="form-actions">
          <UiButton variant="secondary" type="button" @click="deleteOpen = false">取消</UiButton>
          <UiButton variant="danger" type="button" :loading="saving" @click="deleteWorkflow">
            确认删除
          </UiButton>
        </div>
      </div>
    </UiDialog>
  </section>
</template>

<style scoped>
.workflow-card-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, var(--panel-width-default)), 1fr));
  gap: var(--space-md);
}

.workflow-card {
  display: grid;
  gap: var(--space-md);
  min-height: 300px;
  padding: var(--space-lg);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-xl);
  background: var(--color-surface-primary);
  box-shadow: var(--shadow-float);
}

.workflow-card__top,
.workflow-actions,
.workflow-meta,
.workflow-stats {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
}

.workflow-card__top {
  justify-content: space-between;
}

.workflow-mark {
  display: grid;
  width: var(--control-md);
  height: var(--control-md);
  place-items: center;
  border-radius: var(--radius-md);
  color: var(--color-text-inverse);
  background: var(--color-action-primary);
  font-weight: var(--weight-heavy);
}

.workflow-card h2 {
  margin: var(--space-xs) 0 var(--space-sm);
  font-size: var(--text-lg);
}

.workflow-description {
  min-height: 3rem;
  margin: 0;
  color: var(--color-text-secondary);
  line-height: var(--leading-md);
}

.workflow-stats {
  flex-wrap: wrap;
  padding: var(--space-sm) 0;
  border-top: 1px solid var(--color-divider);
  border-bottom: 1px solid var(--color-divider);
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
}

.workflow-stats strong {
  color: var(--color-text-primary);
}

.workflow-meta {
  flex-wrap: wrap;
  justify-content: space-between;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.workflow-actions {
  flex-wrap: wrap;
}

.danger-text-button {
  color: var(--color-danger-text);
}

.dialog-note {
  grid-column: 1 / -1;
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
}

.dialog-alert {
  margin-bottom: var(--space-md);
}
</style>
