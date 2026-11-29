<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { useRoute } from "vue-router";

import AppDialog from "../features/studio/components/AppDialog.vue";
import ProjectTabs from "../features/studio/components/ProjectTabs.vue";
import StatePanel from "../features/studio/components/StatePanel.vue";
import StudioPageHeader from "../features/studio/components/StudioPageHeader.vue";
import { studioApi } from "../features/studio/api";
import { errorMessage, formatDate } from "../features/studio/format";
import type { Project, Script, ScriptRevision, ScriptStatus } from "../features/studio/types";
import { SCRIPT_STATUS_LABELS } from "../features/studio/types";

const route = useRoute();
const projectId = computed(() => String(route.params.projectId ?? ""));
const project = ref<Project | null>(null);
const scripts = ref<Script[]>([]);
const selectedId = ref<string | null>(null);
const draftContent = ref("");
const saveNote = ref("");
const loading = ref(true);
const saving = ref(false);
const error = ref("");
const createOpen = ref(false);
const deleteOpen = ref(false);
const revisionsOpen = ref(false);
const revisions = ref<ScriptRevision[]>([]);

const createForm = reactive<{
  title: string;
  description: string;
  content: string;
  status: ScriptStatus;
}>({
  title: "",
  description: "",
  content: "",
  status: "draft",
});

const selected = computed(
  () => scripts.value.find((script) => script.id === selectedId.value) ?? null,
);
const unsaved = computed(
  () => Boolean(selected.value) && draftContent.value !== selected.value?.content,
);

async function load() {
  loading.value = true;
  error.value = "";
  try {
    const [projectData, scriptData] = await Promise.all([
      studioApi.getProject(projectId.value),
      studioApi.listScripts(projectId.value),
    ]);
    project.value = projectData;
    scripts.value = scriptData.items;
    if (!selectedId.value && scripts.value[0]) {
      selectScript(scripts.value[0]);
    }
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    loading.value = false;
  }
}

function selectScript(script: Script) {
  if (unsaved.value && !window.confirm("当前剧本有未保存修改，切换后将丢失。继续吗？")) {
    return;
  }
  selectedId.value = script.id;
  draftContent.value = script.content;
  saveNote.value = "";
}

function openCreate() {
  Object.assign(createForm, { title: "", description: "", content: "", status: "draft" });
  createOpen.value = true;
}

async function createScript() {
  if (!createForm.title.trim()) {
    error.value = "请输入剧本名称";
    return;
  }
  saving.value = true;
  error.value = "";
  try {
    const script = await studioApi.createScript(projectId.value, createForm);
    scripts.value.push(script);
    selectScript(script);
    createOpen.value = false;
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function saveScript() {
  if (!selected.value) return;
  saving.value = true;
  error.value = "";
  try {
    const updated = await studioApi.saveScript(selected.value.id, {
      content: draftContent.value,
      note: saveNote.value,
      status: selected.value.status,
    });
    const index = scripts.value.findIndex((script) => script.id === updated.id);
    if (index >= 0) scripts.value[index] = updated;
    draftContent.value = updated.content;
    saveNote.value = "";
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function updateScriptMeta(
  payload: Partial<Pick<Script, "title" | "description" | "status">>,
) {
  if (!selected.value) return;
  error.value = "";
  try {
    const updated = await studioApi.updateScript(selected.value.id, payload);
    const index = scripts.value.findIndex((script) => script.id === updated.id);
    if (index >= 0) scripts.value[index] = updated;
  } catch (cause) {
    error.value = errorMessage(cause);
  }
}

async function openRevisions() {
  if (!selected.value) return;
  revisionsOpen.value = true;
  error.value = "";
  try {
    revisions.value = await studioApi.listScriptRevisions(selected.value.id);
  } catch (cause) {
    error.value = errorMessage(cause);
  }
}

async function deleteScript() {
  if (!selected.value) return;
  saving.value = true;
  try {
    await studioApi.deleteScript(selected.value.id);
    scripts.value = scripts.value.filter((script) => script.id !== selected.value?.id);
    deleteOpen.value = false;
    selectedId.value = null;
    draftContent.value = "";
    if (scripts.value[0]) selectScript(scripts.value[0]);
  } catch (cause) {
    error.value = errorMessage(cause);
    deleteOpen.value = false;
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
      eyebrow="Script workspace"
      title="剧本管理"
      description="用基础文本编辑器编写项目剧本。每次保存都会生成可追溯版本。"
    >
      <template #actions>
        <button class="button-primary" type="button" :disabled="loading" @click="openCreate">
          新建剧本
        </button>
      </template>
    </StudioPageHeader>

    <div v-if="error" class="inline-alert inline-alert--error" role="alert">
      <span>{{ error }}</span>
      <button type="button" @click="error = ''">关闭</button>
    </div>
    <StatePanel v-if="loading" kind="loading" title="正在读取剧本" />
    <StatePanel
      v-else-if="!scripts.length"
      title="还没有剧本"
      message="先建立剧本，再按剧本创建多个分集。"
    >
      <button class="button-primary" type="button" @click="openCreate">创建第一本剧本</button>
    </StatePanel>

    <div v-else class="editor-layout">
      <aside class="script-sidebar">
        <div class="script-sidebar__heading">
          <span>项目剧本</span>
          <small>{{ scripts.length }} 本</small>
        </div>
        <button
          v-for="script in scripts"
          :key="script.id"
          type="button"
          :class="['script-list-item', { active: script.id === selectedId }]"
          @click="selectScript(script)"
        >
          <span>{{ SCRIPT_STATUS_LABELS[script.status] }}</span>
          <strong>{{ script.title }}</strong>
          <small>{{ script.content.length }} 字 · 第 {{ script.current_revision }} 版</small>
        </button>
      </aside>

      <article v-if="selected" class="script-editor">
        <header class="script-editor__header">
          <div>
            <input
              class="title-input"
              :value="selected.title"
              maxlength="160"
              aria-label="剧本名称"
              @change="updateScriptMeta({ title: ($event.target as HTMLInputElement).value })"
            />
            <p>
              最近保存 {{ formatDate(selected.updated_at) }} · 当前第
              {{ selected.current_revision }} 版
            </p>
          </div>
          <div class="editor-controls">
            <select
              :value="selected.status"
              aria-label="剧本状态"
              @change="
                updateScriptMeta({
                  status: ($event.target as HTMLSelectElement).value as ScriptStatus,
                })
              "
            >
              <option v-for="(label, value) in SCRIPT_STATUS_LABELS" :key="value" :value="value">
                {{ label }}
              </option>
            </select>
            <button class="button-secondary" type="button" @click="openRevisions">版本记录</button>
            <button class="button-danger-ghost" type="button" @click="deleteOpen = true">
              删除剧本
            </button>
          </div>
        </header>
        <textarea
          v-model="draftContent"
          class="script-textarea"
          spellcheck="false"
          maxlength="2000000"
          placeholder="从这里开始写剧本。可以先记录故事梗概、人物关系、核心冲突和分集节奏。"
        />
        <footer class="editor-footer">
          <div>
            <span>{{ draftContent.length.toLocaleString("zh-CN") }} 字</span>
            <span v-if="unsaved" class="unsaved-dot">有未保存修改</span>
          </div>
          <div class="save-controls">
            <input v-model="saveNote" maxlength="240" placeholder="版本备注（可选）" />
            <button
              class="button-primary"
              type="button"
              :disabled="saving || !unsaved"
              @click="saveScript"
            >
              {{ saving ? "保存中…" : "保存新版本" }}
            </button>
          </div>
        </footer>
      </article>
    </div>

    <AppDialog :open="createOpen" title="新建剧本" @close="createOpen = false">
      <form class="studio-form" @submit.prevent="createScript">
        <label class="field field--full">
          <span>剧本名称 *</span>
          <input
            v-model="createForm.title"
            required
            maxlength="160"
            placeholder="例如：逆光而来 · 主剧本"
          />
        </label>
        <label class="field field--full">
          <span>简介</span>
          <textarea v-model="createForm.description" rows="3" maxlength="20000" />
        </label>
        <label class="field field--full">
          <span>初始内容</span>
          <textarea
            v-model="createForm.content"
            rows="10"
            maxlength="2000000"
            placeholder="可直接粘贴已有剧本；留空后再写也可以。"
          />
        </label>
        <label class="field">
          <span>状态</span>
          <select v-model="createForm.status">
            <option v-for="(label, value) in SCRIPT_STATUS_LABELS" :key="value" :value="value">
              {{ label }}
            </option>
          </select>
        </label>
        <div class="form-actions">
          <button class="button-secondary" type="button" @click="createOpen = false">取消</button>
          <button class="button-primary" type="submit" :disabled="saving">
            {{ saving ? "创建中…" : "创建剧本" }}
          </button>
        </div>
      </form>
    </AppDialog>

    <AppDialog
      :open="revisionsOpen"
      title="剧本版本记录"
      :description="selected ? `${selected.title} 的全部已保存版本` : ''"
      :wide="true"
      @close="revisionsOpen = false"
    >
      <div class="revision-list">
        <article v-for="revision in revisions" :key="revision.id">
          <div>
            <strong>第 {{ revision.version_no }} 版</strong>
            <span>{{ formatDate(revision.created_at) }}</span>
          </div>
          <p>{{ revision.note || "未填写版本备注" }}</p>
          <pre
            >{{ revision.content.slice(0, 800)
            }}{{ revision.content.length > 800 ? "\n…" : "" }}</pre>
        </article>
      </div>
    </AppDialog>

    <AppDialog :open="deleteOpen" title="删除剧本？" @close="deleteOpen = false">
      <div class="danger-confirm">
        <p>
          确认删除
          <strong>{{ selected?.title }}</strong>
          吗？如果剧本仍有关联分集，系统会阻止删除并提示先处理分集。
        </p>
        <div class="form-actions">
          <button class="button-secondary" type="button" @click="deleteOpen = false">取消</button>
          <button class="button-danger" type="button" :disabled="saving" @click="deleteScript">
            确认删除
          </button>
        </div>
      </div>
    </AppDialog>
  </section>
</template>
