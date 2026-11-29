<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import AppDialog from "../features/studio/components/AppDialog.vue";
import ProjectTabs from "../features/studio/components/ProjectTabs.vue";
import StatePanel from "../features/studio/components/StatePanel.vue";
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
const error = ref("");
const createOpen = ref(false);
const editOpen = ref(false);
const copyOpen = ref(false);
const deleteOpen = ref(false);
const selected = ref<Workflow | null>(null);
const form = reactive({ name: "", description: "" });

async function load() {
  loading.value = true;
  error.value = "";
  try {
    const [projectData, workflowData] = await Promise.all([
      studioApi.getProject(projectId.value),
      workflowApi.listWorkflows(projectId.value),
    ]);
    project.value = projectData;
    workflows.value = workflowData.items;
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    loading.value = false;
  }
}

function openCreate() {
  Object.assign(form, { name: "", description: "" });
  createOpen.value = true;
}

function openCopy(workflow: Workflow) {
  selected.value = workflow;
  Object.assign(form, {
    name: `${workflow.name} · 副本`,
    description: workflow.description,
  });
  copyOpen.value = true;
}

function openEdit(workflow: Workflow) {
  selected.value = workflow;
  Object.assign(form, { name: workflow.name, description: workflow.description });
  editOpen.value = true;
}

async function createWorkflow() {
  if (!form.name.trim()) {
    error.value = "请输入工作流名称";
    return;
  }
  saving.value = true;
  error.value = "";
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
    error.value = errorMessage(cause);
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
    error.value = errorMessage(cause);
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
    error.value = errorMessage(cause);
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
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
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
        <button class="button-primary" type="button" :disabled="loading" @click="openCreate">
          新建工作流
        </button>
      </template>
    </StudioPageHeader>

    <div v-if="error" class="inline-alert inline-alert--error" role="alert">
      <span>{{ error }}</span>
      <button type="button" @click="error = ''">关闭</button>
    </div>
    <StatePanel v-if="loading" kind="loading" title="正在读取工作流" />
    <StatePanel
      v-else-if="!workflows.length"
      title="这个项目还没有工作流"
      message="先建立工作流定义，再在画布中添加项目、剧本、分集、角色、场景、道具和素材节点。"
    >
      <button class="button-primary" type="button" @click="openCreate">创建工作流</button>
    </StatePanel>

    <div v-else class="workflow-card-grid">
      <article v-for="workflow in workflows" :key="workflow.id" class="workflow-card">
        <div class="workflow-card__top">
          <span class="workflow-mark">WF</span>
          <span class="workflow-revision">结构修订 r{{ workflow.revision }}</span>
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
          <RouterLink
            class="button-primary"
            :to="{
              name: 'project-workflow-editor',
              params: { projectId, workflowId: workflow.id },
            }"
          >
            打开画布
          </RouterLink>
          <button class="button-secondary" type="button" @click="openEdit(workflow)">
            编辑信息
          </button>
          <button class="text-button" type="button" @click="openCopy(workflow)">复制</button>
          <button
            class="text-button text-button--danger"
            type="button"
            @click="
              selected = workflow;
              deleteOpen = true;
            "
          >
            删除
          </button>
        </div>
      </article>
    </div>

    <AppDialog
      :open="createOpen"
      title="新建工作流"
      description="一个项目可以拥有多个工作流；业务节点引用当前项目中的真实业务对象。"
      @close="createOpen = false"
    >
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
          <button class="button-secondary" type="button" @click="createOpen = false">取消</button>
          <button class="button-primary" type="submit" :disabled="saving">
            {{ saving ? "创建中…" : "创建并打开" }}
          </button>
        </div>
      </form>
    </AppDialog>

    <AppDialog :open="editOpen" title="编辑工作流信息" @close="editOpen = false">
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
          <button class="button-secondary" type="button" @click="editOpen = false">取消</button>
          <button class="button-primary" type="submit" :disabled="saving">保存信息</button>
        </div>
      </form>
    </AppDialog>

    <AppDialog :open="copyOpen" title="复制工作流" @close="copyOpen = false">
      <form class="studio-form" @submit.prevent="copyWorkflow">
        <label class="field field--full">
          <span>新工作流名称 *</span>
          <input v-model="form.name" required maxlength="160" />
        </label>
        <p class="dialog-note">节点、配置和连接都会生成新 ID，业务对象仍使用原有引用。</p>
        <div class="form-actions">
          <button class="button-secondary" type="button" @click="copyOpen = false">取消</button>
          <button class="button-primary" type="submit" :disabled="saving">创建副本</button>
        </div>
      </form>
    </AppDialog>

    <AppDialog :open="deleteOpen" title="删除工作流？" @close="deleteOpen = false">
      <div class="danger-confirm">
        <p>
          确认删除 <strong>{{ selected?.name }}</strong> 吗？只删除工作流及其节点、配置和连接，
          不会删除被引用的项目、剧本、分集、资产或素材。
        </p>
        <div class="form-actions">
          <button class="button-secondary" type="button" @click="deleteOpen = false">取消</button>
          <button class="button-danger" type="button" :disabled="saving" @click="deleteWorkflow">
            确认删除
          </button>
        </div>
      </div>
    </AppDialog>
  </section>
</template>

<style scoped>
.workflow-card-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 1rem;
}

.workflow-card {
  display: grid;
  gap: 1rem;
  min-height: 300px;
  padding: 1.25rem;
  border: 1px solid var(--line);
  border-radius: 22px;
  background: rgba(255, 255, 255, 0.8);
  box-shadow: 0 14px 36px rgba(25, 42, 35, 0.07);
}

.workflow-card__top,
.workflow-actions,
.workflow-meta,
.workflow-stats {
  display: flex;
  align-items: center;
  gap: 0.65rem;
}

.workflow-card__top {
  justify-content: space-between;
}

.workflow-mark {
  display: grid;
  width: 2.7rem;
  height: 2.7rem;
  place-items: center;
  border-radius: 0.9rem;
  color: white;
  background: linear-gradient(145deg, #1f7a5a, #194733);
  font-weight: 800;
}

.workflow-revision {
  padding: 0.3rem 0.65rem;
  border-radius: 999px;
  color: var(--muted);
  background: #f2f5ef;
  font-size: 0.75rem;
}

.workflow-card h2 {
  margin: 0.2rem 0 0.5rem;
  font-size: 1.35rem;
}

.workflow-description {
  min-height: 3rem;
  margin: 0;
  color: var(--muted);
  line-height: 1.6;
}

.workflow-stats {
  flex-wrap: wrap;
  padding: 0.75rem 0;
  border-top: 1px solid var(--line);
  border-bottom: 1px solid var(--line);
  color: var(--muted);
  font-size: 0.85rem;
}

.workflow-stats strong {
  color: var(--ink);
}

.workflow-meta {
  flex-wrap: wrap;
  justify-content: space-between;
  color: var(--muted);
  font-size: 0.75rem;
}

.workflow-actions {
  flex-wrap: wrap;
}

.workflow-actions .button-primary {
  text-decoration: none;
}

.dialog-note {
  grid-column: 1 / -1;
  margin: 0;
  color: var(--muted);
  font-size: 0.85rem;
}
</style>
