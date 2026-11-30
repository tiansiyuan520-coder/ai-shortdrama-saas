<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import { useRoute } from "vue-router";

import ProjectTabs from "../features/studio/components/ProjectTabs.vue";
import StatePanel from "../features/studio/components/StatePanel.vue";
import StudioPageHeader from "../features/studio/components/StudioPageHeader.vue";
import { studioApi } from "../features/studio/api";
import { errorMessage } from "../features/studio/format";
import type { Episode, Project, StudioAsset } from "../features/studio/types";
import { governanceApi } from "../features/governance/api";
import type {
  ArtifactDependency,
  ArtifactStable,
  ArtifactVersion,
  ContinuityEvent,
  ContinuityIssue,
  PromptVersion,
  ReviewDecision,
  StablePrompt,
  VersionLock,
} from "../features/governance/types";

type WorkspaceTab = "prompt-review" | "continuity" | "artifact";

const route = useRoute();
const projectId = computed(() => String(route.params.projectId ?? ""));
const loading = ref(true);
const saving = ref(false);
const error = ref("");
const notice = ref("");
const activeTab = ref<WorkspaceTab>("prompt-review");

const project = ref<Project | null>(null);
const episodes = ref<Episode[]>([]);
const assets = ref<StudioAsset[]>([]);
const prompts = ref<StablePrompt[]>([]);
const promptVersions = reactive<Record<string, PromptVersion[]>>({});
const selectedPromptId = ref("");
const reviews = ref<ReviewDecision[]>([]);
const locks = ref<VersionLock[]>([]);
const issues = ref<ContinuityIssue[]>([]);
const issueEvents = reactive<Record<string, ContinuityEvent[]>>({});
const artifacts = ref<ArtifactStable[]>([]);
const artifactVersions = reactive<Record<string, ArtifactVersion[]>>({});
const artifactDependencies = reactive<Record<string, ArtifactDependency[]>>({});

const selectedPrompt = computed(
  () => prompts.value.find((item) => item.id === selectedPromptId.value) ?? null,
);
const selectedVersions = computed(() =>
  selectedPromptId.value ? (promptVersions[selectedPromptId.value] ?? []) : [],
);
const selectedCurrentVersion = computed(
  () =>
    selectedVersions.value.find(
      (version) => version.id === selectedPrompt.value?.current_version_id,
    ) ??
    selectedVersions.value[0] ??
    null,
);
const resourceTargets = computed(() => {
  const rows = [
    ...episodes.value.map((item) => ({
      label: `分集 · ${item.title}`,
      type: "EPISODE",
      id: item.id,
    })),
    ...assets.value.map((item) => ({
      label: `${item.asset_type} · ${item.name}`,
      type: "ASSET",
      id: item.id,
    })),
  ];
  return rows;
});
const allArtifactVersions = computed(() => Object.values(artifactVersions).flatMap((rows) => rows));

const promptForm = reactive({
  name: "",
  purpose: "SHOT_IMAGE",
  target_type: "EPISODE",
  target_id: "",
});
const promptVersionForm = reactive({
  instruction: "",
  negative_prompt: "",
  references_json: "[]",
  constraints_json: "[]",
});
const reviewForm = reactive({
  target_type: "PROMPT_VERSION",
  target_id: "",
  target_version_id: "",
  review_type: "PROMPT",
  decision: "APPROVED",
  reviewer_ref: "director",
  reviewer_role: "DIRECTOR",
  note: "",
  supersedes_review_id: "",
  evidence_json: "[]",
});
const lockActor = ref("director");
const lockReason = ref("版本已审核通过，内容定稿");
const issueForm = reactive({
  episode_id: "",
  scene_id: "",
  shot_id: "",
  asset_id: "",
  issue_type: "CHARACTER",
  severity: "MEDIUM",
  description: "",
  source_version_type: "",
  source_version_id: "",
  downstream_version_type: "",
  downstream_version_id: "",
  evidence_json: "[]",
});
const issueStatusForm = reactive<Record<string, string>>({});
const issueActor = ref("continuity-editor");
const artifactForm = reactive({
  name: "",
  artifact_type: "MANIFEST",
  target_type: "EPISODE",
  target_id: "",
});
const artifactVersionForm = reactive({
  artifact_id: "",
  payload_type: "MANIFEST",
  payload_json: '{"items":[]}',
  summary: "",
  inputs_json: "[]",
});
const dependencyForm = reactive({
  upstream_kind: "artifact",
  upstream_artifact_version_id: "",
  upstream_business_type: "STRUCTURED_SCRIPT_VERSION",
  upstream_business_id: "",
  upstream_business_version_id: "",
  downstream_artifact_version_id: "",
  relation_type: "UPSTREAM_TO_DOWNSTREAM",
});
const staleForm = reactive({
  trigger_type: "BUSINESS_VERSION",
  source_type: "STRUCTURED_SCRIPT_VERSION",
  source_version_id: "",
  actor_ref: "director",
});
const targetTypeLabels: Record<string, string> = {
  SCRIPT: "剧本",
  EPISODE: "分集",
  SCENE: "场景",
  SHOT: "镜头",
  STORYBOARD: "分镜",
  ASSET: "角色资产",
  ASSET_VERSION: "资产版本",
  CHARACTER_STATE: "角色状态",
  PROMPT: "画面描述",
  PROMPT_VERSION: "画面描述版本",
};
const currencyLabels: Record<string, string> = {
  CURRENT: "当前有效",
  STALE: "需要重新制作",
  BLOCKED: "受阻",
  MISSING: "版本缺失",
};

const tabs: Array<{ id: WorkspaceTab; label: string }> = [
  { id: "prompt-review", label: "画面描述与审核" },
  { id: "continuity", label: "连续性问题" },
  { id: "artifact", label: "结果版本与重新制作" },
];

function parseObject(value: string, label: string): Record<string, unknown> {
  const parsed: unknown = JSON.parse(value || "{}");
  if (!parsed || Array.isArray(parsed) || typeof parsed !== "object") {
    throw new Error(`${label} 必须是 JSON 对象`);
  }
  return parsed as Record<string, unknown>;
}

function parseArray(value: string, label: string): unknown[] {
  const parsed: unknown = JSON.parse(value || "[]");
  if (!Array.isArray(parsed)) throw new Error(`${label} 必须是 JSON 数组`);
  return parsed;
}

async function execute(action: () => Promise<void>, successMessage = "") {
  saving.value = true;
  error.value = "";
  notice.value = "";
  try {
    await action();
    notice.value = successMessage;
  } catch (reason) {
    error.value = errorMessage(reason);
  } finally {
    saving.value = false;
  }
}

async function loadPromptVersions(promptId: string) {
  const rows = await governanceApi.listPromptVersions(projectId.value, promptId);
  promptVersions[promptId] = rows;
}

async function loadArtifactDetails() {
  await Promise.all(
    artifacts.value.map(async (artifact) => {
      const versions = await governanceApi.listArtifactVersions(projectId.value, artifact.id);
      artifactVersions[artifact.id] = versions;
      const current = versions.find((version) => version.id === artifact.current_version_id);
      if (current) {
        artifactDependencies[current.id] = await governanceApi.listDependencies(
          projectId.value,
          current.id,
        );
      }
    }),
  );
}

async function reloadWorkspace() {
  const [reviewRows, lockRows, issueRows, artifactRows] = await Promise.all([
    governanceApi.listReviews(projectId.value),
    governanceApi.listLocks(projectId.value),
    governanceApi.listIssues(projectId.value),
    governanceApi.listArtifacts(projectId.value),
  ]);
  reviews.value = reviewRows;
  locks.value = lockRows;
  issues.value = issueRows;
  artifacts.value = artifactRows;
  await loadArtifactDetails();
}

async function loadPage() {
  loading.value = true;
  error.value = "";
  try {
    const [projectRow, episodePage, characters, scenes, props, promptRows] = await Promise.all([
      studioApi.getProject(projectId.value),
      studioApi.listEpisodes(projectId.value),
      studioApi.listAssets(projectId.value, "character"),
      studioApi.listAssets(projectId.value, "scene"),
      studioApi.listAssets(projectId.value, "prop"),
      governanceApi.listPrompts(projectId.value),
    ]);
    project.value = projectRow;
    episodes.value = episodePage.items;
    assets.value = [...characters.items, ...scenes.items, ...props.items];
    prompts.value = promptRows;
    if (!selectedPromptId.value && prompts.value[0]) {
      selectedPromptId.value = prompts.value[0].id;
    }
    if (!promptForm.target_id && episodes.value[0]) {
      promptForm.target_id = episodes.value[0].id;
      artifactForm.target_id = episodes.value[0].id;
      issueForm.episode_id = episodes.value[0].id;
    }
    if (selectedPromptId.value) {
      await loadPromptVersions(selectedPromptId.value);
    }
    await reloadWorkspace();
  } catch (reason) {
    error.value = errorMessage(reason);
  } finally {
    loading.value = false;
  }
}

async function createPrompt() {
  await execute(async () => {
    if (!promptForm.name.trim() || !promptForm.target_id.trim()) {
      throw new Error("画面描述名称与目标编号必填");
    }
    const row = await governanceApi.createPrompt(projectId.value, {
      ...promptForm,
      name: promptForm.name.trim(),
    });
    prompts.value.push(row);
    selectedPromptId.value = row.id;
    promptVersions[row.id] = [];
    promptForm.name = "";
  }, "画面描述已创建");
}

async function createPromptVersion() {
  await execute(async () => {
    const prompt = selectedPrompt.value;
    if (!prompt) throw new Error("请先选择画面描述");
    if (!promptVersionForm.instruction.trim()) throw new Error("画面描述正文不能为空");
    const version = await governanceApi.createPromptVersion(projectId.value, prompt.id, {
      instruction: promptVersionForm.instruction,
      negative_prompt: promptVersionForm.negative_prompt,
      schema_version: 1,
      references: parseArray(promptVersionForm.references_json, "Reference slots"),
      constraints: parseArray(promptVersionForm.constraints_json, "Constraints"),
      make_current: true,
      base_revision: prompt.revision,
      expected_current_version_id: prompt.current_version_id,
    });
    await loadPromptVersions(prompt.id);
    await reloadWorkspace();
    promptVersionForm.instruction = "";
    promptVersionForm.negative_prompt = "";
    promptVersionForm.references_json = "[]";
    promptVersionForm.constraints_json = "[]";
    reviewForm.target_type = "PROMPT_VERSION";
    reviewForm.target_id = prompt.id;
    reviewForm.target_version_id = version.id;
  }, "PromptVersion 已创建并激活");
}

async function activatePromptVersion(versionId: string) {
  const prompt = selectedPrompt.value;
  if (!prompt) return;
  await execute(async () => {
    await governanceApi.activatePromptVersion(
      projectId.value,
      prompt.id,
      versionId,
      prompt.revision,
      prompt.current_version_id,
    );
    await reloadWorkspace();
    await loadPromptVersions(prompt.id);
  }, "历史 PromptVersion 已激活");
}

function reviewCurrentPrompt() {
  const prompt = selectedPrompt.value;
  const version = selectedCurrentVersion.value;
  if (!prompt || !version) {
    error.value = "当前画面描述还没有版本";
    return;
  }
  reviewForm.target_type = "PROMPT_VERSION";
  reviewForm.target_id = prompt.id;
  reviewForm.target_version_id = version.id;
  reviewForm.review_type = "PROMPT";
  reviewForm.supersedes_review_id =
    reviews.value.find(
      (review) =>
        review.target_type === "PROMPT_VERSION" && review.target_version_id === version.id,
    )?.id ?? "";
  activeTab.value = "prompt-review";
}

async function createReview() {
  await execute(async () => {
    if (!reviewForm.target_id.trim() || !reviewForm.target_version_id.trim()) {
      throw new Error("审核目标与目标版本 ID 必填");
    }
    await governanceApi.createReview(projectId.value, {
      target_type: reviewForm.target_type,
      target_id: reviewForm.target_id,
      target_version_id: reviewForm.target_version_id,
      review_type: reviewForm.review_type,
      decision: reviewForm.decision,
      reviewer_ref: reviewForm.reviewer_ref,
      reviewer_role: reviewForm.reviewer_role,
      note: reviewForm.note,
      supersedes_review_id: reviewForm.supersedes_review_id || null,
      evidence: parseArray(reviewForm.evidence_json, "审核证据"),
    });
    await reloadWorkspace();
    reviewForm.note = "";
    reviewForm.evidence_json = "[]";
  }, "审核决定已保存，摘要由服务端从目标版本读取");
}

async function lockReview(review: ReviewDecision) {
  await execute(async () => {
    await governanceApi.lockReview(projectId.value, review.id, lockActor.value, lockReason.value);
    await reloadWorkspace();
  }, "版本锁已创建");
}

async function releaseLock(lock: VersionLock) {
  await execute(async () => {
    const reason = window.prompt("请输入受控解锁原因", "需要新建修订版本");
    if (!reason?.trim()) throw new Error("解锁必须填写原因");
    await governanceApi.releaseLock(projectId.value, lock.id, lockActor.value, reason.trim());
    await reloadWorkspace();
  }, "版本锁已受控释放");
}

async function createIssue() {
  await execute(async () => {
    if (!issueForm.description.trim()) throw new Error("问题描述不能为空");
    await governanceApi.createIssue(projectId.value, {
      episode_id: issueForm.episode_id || null,
      scene_id: issueForm.scene_id || null,
      shot_id: issueForm.shot_id || null,
      asset_id: issueForm.asset_id || null,
      issue_type: issueForm.issue_type,
      severity: issueForm.severity,
      description: issueForm.description,
      source_version_type: issueForm.source_version_type || null,
      source_version_id: issueForm.source_version_id || null,
      downstream_version_type: issueForm.downstream_version_type || null,
      downstream_version_id: issueForm.downstream_version_id || null,
      evidence: parseArray(issueForm.evidence_json, "问题证据"),
    });
    await reloadWorkspace();
    issueForm.description = "";
    issueForm.evidence_json = "[]";
  }, "连续性问题已登记");
}

async function loadIssueEvents(issueId: string) {
  await execute(async () => {
    issueEvents[issueId] = await governanceApi.listIssueEvents(projectId.value, issueId);
  });
}

async function changeIssueStatus(issue: ContinuityIssue) {
  await execute(async () => {
    const status = issueStatusForm[issue.id] ?? "ACKNOWLEDGED";
    const note = window.prompt("本次状态变化备注", issue.resolution_note ?? "");
    if (note === null) throw new Error("已取消状态变化");
    await governanceApi.changeIssueStatus(projectId.value, issue.id, {
      status,
      actor_ref: issueActor.value,
      note,
    });
    await reloadWorkspace();
    await governanceApi.listIssueEvents(projectId.value, issue.id).then((rows) => {
      issueEvents[issue.id] = rows;
    });
  }, "问题状态已追加事件");
}

async function createArtifact() {
  await execute(async () => {
    if (!artifactForm.name.trim() || !artifactForm.target_id.trim()) {
      throw new Error("结果版本名称与目标编号必填");
    }
    const row = await governanceApi.createArtifact(projectId.value, artifactForm);
    artifacts.value.push(row);
    artifactVersionForm.artifact_id = row.id;
    await loadArtifactDetails();
  }, "结果版本已创建");
}

async function createArtifactVersion() {
  await execute(async () => {
    const artifact = artifacts.value.find((item) => item.id === artifactVersionForm.artifact_id);
    if (!artifact) throw new Error("请选择结果版本");
    const version = await governanceApi.createArtifactVersion(projectId.value, artifact.id, {
      payload_type: artifactVersionForm.payload_type,
      payload: parseObject(artifactVersionForm.payload_json, "结果版本内容"),
      payload_schema_version: 1,
      summary: artifactVersionForm.summary,
      inputs: parseArray(artifactVersionForm.inputs_json, "结果依据"),
      media: [],
      make_current: true,
      base_revision: artifact.revision,
      expected_current_version_id: artifact.current_version_id,
    });
    artifactDependencies[version.id] = [];
    await loadArtifactDetails();
    await reloadWorkspace();
  }, "结果版本记录已创建并激活");
}

async function activateArtifactVersion(artifact: ArtifactStable, versionId: string) {
  await execute(async () => {
    await governanceApi.activateArtifactVersion(
      projectId.value,
      artifact.id,
      versionId,
      artifact.revision,
      artifact.current_version_id,
    );
    await reloadWorkspace();
  }, "历史结果版本已激活；需重新计算依据");
}

async function createDependency() {
  await execute(async () => {
    if (!dependencyForm.downstream_artifact_version_id) {
      throw new Error("下游结果版本必填");
    }
    const payload: Record<string, unknown> = {
      downstream_artifact_version_id: dependencyForm.downstream_artifact_version_id,
      relation_type: dependencyForm.relation_type,
      ordinal: 0,
    };
    if (dependencyForm.upstream_kind === "artifact") {
      if (!dependencyForm.upstream_artifact_version_id) {
        throw new Error("上游结果版本必填");
      }
      payload.upstream_artifact_version_id = dependencyForm.upstream_artifact_version_id;
    } else {
      if (!dependencyForm.upstream_business_id || !dependencyForm.upstream_business_version_id) {
        throw new Error("业务稳定对象 ID 与版本 ID 必填");
      }
      payload.upstream_business_type = dependencyForm.upstream_business_type;
      payload.upstream_business_id = dependencyForm.upstream_business_id;
      payload.upstream_business_version_id = dependencyForm.upstream_business_version_id;
    }
    await governanceApi.createDependency(projectId.value, payload);
    await reloadWorkspace();
  }, "依赖边已追加");
}

async function triggerStale() {
  await execute(async () => {
    if (!staleForm.source_version_id.trim()) throw new Error("上游版本 ID 必填");
    await governanceApi.triggerStale(projectId.value, {
      trigger_type: staleForm.trigger_type,
      source_type: staleForm.source_type,
      source_version_id: staleForm.source_version_id,
      actor_ref: staleForm.actor_ref,
    });
    await reloadWorkspace();
  }, "需要重新制作的下游结果已更新");
}

async function recalculateArtifact(artifact: ArtifactStable) {
  await execute(async () => {
    await governanceApi.recalculateArtifact(projectId.value, artifact.id, "director");
    await reloadWorkspace();
  }, `${artifact.name} 已重新计算`);
}

function statusTone(status: string) {
  if (status === "CURRENT" || status === "APPROVED" || status === "RESOLVED") return "success";
  if (status === "STALE" || status === "CHANGES_REQUESTED") return "warning";
  if (status === "BLOCKED" || status === "REJECTED") return "danger";
  return "neutral";
}

function targetTypeLabel(targetType: string): string {
  return targetTypeLabels[targetType] ?? targetType;
}

function currencyLabel(status: string): string {
  return currencyLabels[status] ?? status;
}

function promptLocked(versionId: string | null | undefined) {
  return Boolean(locks.value.find((lock) => lock.target_version_id === versionId));
}

watch(selectedPromptId, async (promptId) => {
  if (!promptId) return;
  error.value = "";
  try {
    await loadPromptVersions(promptId);
    const prompt = prompts.value.find((item) => item.id === promptId);
    if (prompt) {
      reviewForm.target_type = "PROMPT_VERSION";
      reviewForm.target_id = prompt.id;
      reviewForm.target_version_id = prompt.current_version_id ?? "";
    }
  } catch (reason) {
    error.value = errorMessage(reason);
  }
});

onMounted(loadPage);
</script>

<template>
  <section class="production-review-page">
    <StudioPageHeader
      eyebrow="第五阶段 · 制作治理"
      title="画面描述、审核与重新制作"
      description="所有审核摘要从目标版本读取，内容锁、审核结论和结果版本状态分别维护。"
    >
      <template #actions>
        <ProjectTabs :project-id="projectId" />
      </template>
    </StudioPageHeader>

    <div class="governance-toolbar">
      <div>
        <p class="eyebrow">当前项目</p>
        <strong>{{ project?.name ?? projectId }}</strong>
      </div>
      <button class="button-secondary" type="button" :disabled="saving" @click="loadPage">
        重新读取
      </button>
    </div>

    <div class="segmented-tabs" role="tablist" aria-label="制作治理工作区">
      <button
        v-for="tab in tabs"
        :key="tab.id"
        type="button"
        role="tab"
        :aria-selected="activeTab === tab.id"
        :class="{ active: activeTab === tab.id }"
        @click="activeTab = tab.id"
      >
        {{ tab.label }}
      </button>
    </div>

    <StatePanel v-if="loading" kind="loading" title="正在读取真实治理数据" />
    <StatePanel v-else-if="error" kind="error" title="读取或操作失败" :message="error" />
    <div v-if="notice" class="notice success" role="status">{{ notice }}</div>

    <template v-if="!loading">
      <section
        v-if="activeTab === 'prompt-review'"
        class="workspace-grid"
        data-testid="prompt-review-workspace"
      >
        <div class="workspace-column">
          <article class="governance-card">
            <header>
              <div>
                <p class="eyebrow">画面描述</p>
                <h2>画面描述列表</h2>
              </div>
              <span class="count">{{ prompts.length }} 个</span>
            </header>
            <StatePanel
              v-if="!prompts.length"
              kind="empty"
              title="还没有画面描述"
              message="创建画面描述后，再追加不可变版本。"
            />
            <div v-else class="prompt-list">
              <button
                v-for="prompt in prompts"
                :key="prompt.id"
                type="button"
                :class="{ active: prompt.id === selectedPromptId }"
                @click="selectedPromptId = prompt.id"
              >
                <span>{{ prompt.name }}</span>
                <small>{{ prompt.purpose }} · {{ targetTypeLabel(prompt.target_type) }}</small>
              </button>
            </div>
            <form class="compact-form" @submit.prevent="createPrompt">
              <label>
                <span>名称</span>
                <input v-model="promptForm.name" required maxlength="160" />
              </label>
              <label>
                <span>用途</span>
                <input v-model="promptForm.purpose" required maxlength="80" />
              </label>
              <label>
                <span>目标类型</span>
                <select v-model="promptForm.target_type">
                  <option
                    v-for="type in [
                      'SCRIPT',
                      'EPISODE',
                      'SCENE',
                      'SHOT',
                      'STORYBOARD',
                      'ASSET',
                      'ASSET_VERSION',
                      'CHARACTER_STATE',
                    ]"
                    :key="type"
                  >
                    {{ type }}
                  </option>
                </select>
              </label>
              <label>
                <span>目标 ID</span>
                <input v-model="promptForm.target_id" required />
              </label>
              <p v-if="resourceTargets.length" class="resource-hints">
                可用：
                <button
                  v-for="target in resourceTargets.slice(0, 4)"
                  :key="`${target.type}-${target.id}`"
                  type="button"
                  @click="
                    promptForm.target_type = target.type;
                    promptForm.target_id = target.id;
                  "
                >
                  {{ target.label }}
                </button>
              </p>
              <button class="button-primary" type="submit" :disabled="saving">创建画面描述</button>
            </form>
          </article>

          <article v-if="selectedPrompt" class="governance-card">
            <header>
              <div>
                <p class="eyebrow">不可变版本 · revision {{ selectedPrompt.revision }}</p>
                <h2>{{ selectedPrompt.name }} 版本</h2>
              </div>
              <span class="badge">{{ selectedPrompt.status }}</span>
            </header>
            <div class="version-stack">
              <div
                v-for="version in selectedVersions"
                :key="version.id"
                class="version-row"
                :data-current="version.id === selectedPrompt.current_version_id"
              >
                <div>
                  <strong>v{{ version.version_no }}</strong>
                  <span
                    v-if="version.id === selectedPrompt.current_version_id"
                    class="badge success"
                    >当前版本</span
                  >
                  <span v-if="promptLocked(version.id)" class="badge warning">LOCKED</span>
                </div>
                <p>{{ version.instruction }}</p>
                <code>content {{ version.content_digest.slice(0, 12) }}…</code>
                <code>basis {{ version.basis_digest.slice(0, 12) }}…</code>
                <button
                  v-if="version.id !== selectedPrompt.current_version_id"
                  class="button-secondary"
                  type="button"
                  :disabled="saving"
                  @click="activatePromptVersion(version.id)"
                >
                  激活此版本
                </button>
              </div>
            </div>
            <form class="stack-form" @submit.prevent="createPromptVersion">
              <label>
                <span>画面描述正文</span>
                <textarea v-model="promptVersionForm.instruction" rows="4" required />
              </label>
              <label>
                <span>排除内容</span>
                <textarea v-model="promptVersionForm.negative_prompt" rows="2" />
              </label>
              <div class="two-columns">
                <label>
                  <span>Reference slots JSON</span>
                  <textarea v-model="promptVersionForm.references_json" rows="5" />
                </label>
                <label>
                  <span>Constraints JSON</span>
                  <textarea v-model="promptVersionForm.constraints_json" rows="5" />
                </label>
              </div>
              <div class="form-actions">
                <button class="button-secondary" type="button" @click="reviewCurrentPrompt">
                  使用当前版本审核
                </button>
                <button class="button-primary" type="submit" :disabled="saving">
                  保存并激活新版本
                </button>
              </div>
            </form>
          </article>
        </div>

        <div class="workspace-column">
          <article class="governance-card">
            <header>
              <div>
                <p class="eyebrow">ReviewDecision</p>
                <h2>审核决定</h2>
              </div>
              <span class="count">{{ reviews.length }} 条</span>
            </header>
            <form class="stack-form" @submit.prevent="createReview">
              <div class="two-columns">
                <label>
                  <span>目标类型</span>
                  <select v-model="reviewForm.target_type">
                    <option
                      v-for="type in [
                        'STRUCTURED_SCRIPT_VERSION',
                        'ASSET_VERSION',
                        'ASSET_VARIANT_VERSION',
                        'CHARACTER_STATE_VERSION',
                        'CHARACTER_OUTFIT_VERSION',
                        'SCENE_VERSION',
                        'SHOT_VERSION',
                        'STORYBOARD_VERSION',
                        'PROMPT_VERSION',
                        'PRODUCTION_ARTIFACT_VERSION',
                      ]"
                      :key="type"
                    >
                      {{ targetTypeLabel(type) }}
                    </option>
                  </select>
                </label>
                <label>
                  <span>目标稳定对象 ID</span>
                  <input v-model="reviewForm.target_id" required />
                </label>
                <label>
                  <span>目标版本 ID</span>
                  <input v-model="reviewForm.target_version_id" required />
                </label>
                <label>
                  <span>审核类型</span>
                  <input v-model="reviewForm.review_type" required />
                </label>
                <label>
                  <span>结论</span>
                  <select v-model="reviewForm.decision">
                    <option>APPROVED</option>
                    <option>REJECTED</option>
                    <option>CHANGES_REQUESTED</option>
                  </select>
                </label>
                <label>
                  <span>Supersedes Review ID</span>
                  <input v-model="reviewForm.supersedes_review_id" />
                </label>
                <label>
                  <span>审核人</span>
                  <input v-model="reviewForm.reviewer_ref" required />
                </label>
                <label>
                  <span>角色</span>
                  <input v-model="reviewForm.reviewer_role" required />
                </label>
              </div>
              <label>
                <span>审核备注</span>
                <textarea v-model="reviewForm.note" rows="2" />
              </label>
              <label>
                <span>Evidence refs JSON</span>
                <textarea v-model="reviewForm.evidence_json" rows="3" />
              </label>
              <p class="form-note">
                content/basis digest 不接受客户端提交，创建时由服务端从目标版本读取。
              </p>
              <div class="form-actions">
                <label class="inline-field">
                  <span>锁操作人</span>
                  <input v-model="lockActor" />
                </label>
                <label class="inline-field grow">
                  <span>锁原因</span>
                  <input v-model="lockReason" />
                </label>
                <button class="button-primary" type="submit" :disabled="saving">
                  创建审核决定
                </button>
              </div>
            </form>

            <div class="review-list">
              <div v-for="review in reviews" :key="review.id" class="review-row">
                <div class="review-row__head">
                  <span :class="['badge', statusTone(review.decision)]">
                    {{ review.decision }}
                  </span>
                  <strong>{{ targetTypeLabel(review.target_type) }}</strong>
                  <small>{{ review.reviewer_ref }} · {{ review.reviewer_role }}</small>
                </div>
                <code>content {{ review.target_content_digest }}</code>
                <code>basis {{ review.target_basis_digest }}</code>
                <p v-if="review.note">{{ review.note }}</p>
                <small v-if="review.supersedes_review_id">
                  supersedes {{ review.supersedes_review_id }}
                </small>
                <button
                  v-if="review.decision === 'APPROVED'"
                  class="button-secondary"
                  type="button"
                  :disabled="saving"
                  @click="lockReview(review)"
                >
                  基于此审核锁定目标版本
                </button>
              </div>
            </div>
          </article>

          <article class="governance-card">
            <header>
              <div>
                <p class="eyebrow">独立锁账本</p>
                <h2>有效版本锁</h2>
              </div>
              <span class="count">{{ locks.length }} 个</span>
            </header>
            <StatePanel
              v-if="!locks.length"
              kind="empty"
              title="没有有效锁"
              message="APPROVED 审核通过摘要校验后才能创建。"
            />
            <div v-else class="lock-list">
              <div v-for="lock in locks" :key="lock.id" class="lock-row">
                <div>
                  <span class="badge warning">LOCKED</span>
                  <strong>{{ targetTypeLabel(lock.target_type) }}</strong>
                </div>
                <code>{{ lock.target_version_id }}</code>
                <p>{{ lock.lock_reason }}</p>
                <button
                  class="button-danger"
                  type="button"
                  :disabled="saving"
                  @click="releaseLock(lock)"
                >
                  受控解锁
                </button>
              </div>
            </div>
          </article>
        </div>
      </section>

      <section
        v-else-if="activeTab === 'continuity'"
        class="workspace-grid"
        data-testid="continuity-workspace"
      >
        <article class="governance-card">
          <header>
            <div>
              <p class="eyebrow">Continuity Issue</p>
              <h2>登记问题</h2>
            </div>
          </header>
          <form class="stack-form" @submit.prevent="createIssue">
            <div class="two-columns">
              <label>
                <span>分集</span>
                <select v-model="issueForm.episode_id">
                  <option value="">不限定</option>
                  <option v-for="episode in episodes" :key="episode.id" :value="episode.id">
                    {{ episode.title }}
                  </option>
                </select>
              </label>
              <label>
                <span>资产</span>
                <select v-model="issueForm.asset_id">
                  <option value="">不限定</option>
                  <option v-for="asset in assets" :key="asset.id" :value="asset.id">
                    {{ asset.name }}
                  </option>
                </select>
              </label>
              <label>
                <span>类型</span>
                <select v-model="issueForm.issue_type">
                  <option
                    v-for="type in [
                      'CHARACTER',
                      'COSTUME',
                      'PROP',
                      'SPACE',
                      'TIME',
                      'KNOWLEDGE',
                      'DIALOGUE',
                      'VISUAL',
                    ]"
                    :key="type"
                  >
                    {{ type }}
                  </option>
                </select>
              </label>
              <label>
                <span>严重度</span>
                <select v-model="issueForm.severity">
                  <option
                    v-for="level in ['INFO', 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL']"
                    :key="level"
                  >
                    {{ level }}
                  </option>
                </select>
              </label>
              <label>
                <span>来源版本类型</span>
                <input
                  v-model="issueForm.source_version_type"
                  placeholder="STRUCTURED_SCRIPT_VERSION"
                />
              </label>
              <label>
                <span>来源版本 ID</span>
                <input v-model="issueForm.source_version_id" />
              </label>
              <label>
                <span>下游版本类型</span>
                <input v-model="issueForm.downstream_version_type" placeholder="PROMPT_VERSION" />
              </label>
              <label>
                <span>下游版本 ID</span>
                <input v-model="issueForm.downstream_version_id" />
              </label>
            </div>
            <label>
              <span>问题描述</span>
              <textarea v-model="issueForm.description" rows="4" required />
            </label>
            <label>
              <span>Evidence refs JSON</span>
              <textarea v-model="issueForm.evidence_json" rows="4" />
            </label>
            <div class="form-actions">
              <label class="inline-field">
                <span>状态操作人</span>
                <input v-model="issueActor" />
              </label>
              <button class="button-primary" type="submit" :disabled="saving">登记问题</button>
            </div>
          </form>
        </article>

        <article class="governance-card" data-testid="continuity-list">
          <header>
            <div>
              <p class="eyebrow">问题账本</p>
              <h2>连续性问题</h2>
            </div>
            <span class="count">{{ issues.length }} 条</span>
          </header>
          <StatePanel
            v-if="!issues.length"
            kind="empty"
            title="还没有连续性问题"
            message="问题状态变化和证据均保留追加式记录。"
          />
          <div v-else class="issue-list">
            <div v-for="issue in issues" :key="issue.id" class="issue-row">
              <div class="issue-row__head">
                <span :class="['badge', statusTone(issue.status)]">{{ issue.status }}</span>
                <strong>{{ issue.issue_type }}</strong>
                <small>{{ issue.severity }}</small>
              </div>
              <p>{{ issue.description }}</p>
              <div class="issue-actions">
                <select v-model="issueStatusForm[issue.id]">
                  <option>OPEN</option>
                  <option>ACKNOWLEDGED</option>
                  <option>RESOLVED</option>
                  <option>WAIVED</option>
                </select>
                <button class="button-secondary" type="button" @click="changeIssueStatus(issue)">
                  追加状态事件
                </button>
                <button class="button-secondary" type="button" @click="loadIssueEvents(issue.id)">
                  读取事件
                </button>
              </div>
              <p v-if="issue.resolution_note" class="resolution-note">
                {{ issue.resolved_by }}：{{ issue.resolution_note }}
              </p>
              <div v-if="issueEvents[issue.id]" class="event-list">
                <span
                  v-for="event in issueEvents[issue.id]"
                  :key="event.id"
                  :class="['badge', statusTone(event.status)]"
                >
                  #{{ event.seq }} {{ event.status }} · {{ event.actor_ref }}
                </span>
              </div>
            </div>
          </div>
        </article>
      </section>

      <section v-else class="artifact-workspace" data-testid="artifact-workspace">
        <div class="workspace-grid">
          <article class="governance-card">
            <header>
              <div>
                <p class="eyebrow">结果版本</p>
                <h2>创建稳定身份</h2>
              </div>
            </header>
            <form class="stack-form" @submit.prevent="createArtifact">
              <div class="two-columns">
                <label>
                  <span>名称</span>
                  <input v-model="artifactForm.name" required maxlength="160" />
                </label>
                <label>
                  <span>结果版本类型</span>
                  <input v-model="artifactForm.artifact_type" required />
                </label>
                <label>
                  <span>目标类型</span>
                  <select v-model="artifactForm.target_type">
                    <option
                      v-for="type in [
                        'SCRIPT',
                        'EPISODE',
                        'SCENE',
                        'SHOT',
                        'STORYBOARD',
                        'ASSET',
                        'ASSET_VERSION',
                        'CHARACTER_STATE',
                        'PROMPT',
                      ]"
                      :key="type"
                    >
                      {{ targetTypeLabel(type) }}
                    </option>
                  </select>
                </label>
                <label>
                  <span>目标 ID</span>
                  <input v-model="artifactForm.target_id" required />
                </label>
              </div>
              <button class="button-primary" type="submit" :disabled="saving">创建结果版本</button>
            </form>
          </article>

          <article class="governance-card">
            <header>
              <div>
                <p class="eyebrow">版本与制作依据</p>
                <h2>创建不可变版本</h2>
              </div>
            </header>
            <form class="stack-form" @submit.prevent="createArtifactVersion">
              <div class="two-columns">
                <label>
                  <span>结果版本</span>
                  <select v-model="artifactVersionForm.artifact_id">
                    <option value="">请选择</option>
                    <option v-for="artifact in artifacts" :key="artifact.id" :value="artifact.id">
                      {{ artifact.name }}
                    </option>
                  </select>
                </label>
                <label>
                  <span>内容类型</span>
                  <input v-model="artifactVersionForm.payload_type" required />
                </label>
              </div>
              <label>
                <span>摘要</span>
                <input v-model="artifactVersionForm.summary" />
              </label>
              <label>
                <span>内容 JSON（≤16 KB）</span>
                <textarea v-model="artifactVersionForm.payload_json" rows="4" />
              </label>
              <label>
                <span>依据引用 JSON</span>
                <textarea v-model="artifactVersionForm.inputs_json" rows="4" />
              </label>
              <button class="button-primary" type="submit" :disabled="saving">
                创建并激活版本
              </button>
            </form>
          </article>
        </div>

        <article class="governance-card">
          <header>
            <div>
              <p class="eyebrow">有效状态与依赖关系</p>
              <h2>结果版本列表</h2>
            </div>
            <span class="count">{{ artifacts.length }} 个</span>
          </header>
          <StatePanel
            v-if="!artifacts.length"
            kind="empty"
            title="还没有结果版本"
            message="只保存结构化 manifest、文本或已有媒体引用。"
          />
          <div v-else class="artifact-grid">
            <div
              v-for="artifact in artifacts"
              :key="artifact.id"
              class="artifact-card"
              :data-currency="artifact.currency_status"
            >
              <div class="artifact-card__head">
                <div>
                  <strong>{{ artifact.name }}</strong>
                  <small
                    >{{ artifact.artifact_type }} ·
                    {{ targetTypeLabel(artifact.target_type) }}</small
                  >
                </div>
                <span :class="['badge', statusTone(artifact.currency_status)]">
                  {{ currencyLabel(artifact.currency_status) }}
                </span>
              </div>
              <code>当前版本 {{ artifact.current_version_id ?? "缺失" }}</code>
              <div class="artifact-version-stack">
                <div
                  v-for="version in artifactVersions[artifact.id] ?? []"
                  :key="version.id"
                  class="artifact-version"
                >
                  <div>
                    <strong>v{{ version.version_no }}</strong>
                    <span v-if="version.id === artifact.current_version_id" class="badge success"
                      >当前版本</span
                    >
                  </div>
                  <code>content {{ version.content_digest.slice(0, 12) }}…</code>
                  <code>basis {{ version.basis_digest.slice(0, 12) }}…</code>
                  <small>{{ version.summary }}</small>
                  <div class="version-actions">
                    <button
                      v-if="version.id !== artifact.current_version_id"
                      class="button-secondary"
                      type="button"
                      :disabled="saving"
                      @click="activateArtifactVersion(artifact, version.id)"
                    >
                      激活历史版本
                    </button>
                  </div>
                  <div v-if="artifactDependencies[version.id]?.length" class="dependency-list">
                    <span
                      v-for="edge in artifactDependencies[version.id]"
                      :key="edge.id"
                      class="dependency-tag"
                    >
                      {{ edge.relation_type }} · 上游
                      {{
                        edge.upstream_business_type ??
                        edge.upstream_artifact_version_id?.slice(0, 8) ??
                        "unknown"
                      }}
                    </span>
                  </div>
                </div>
              </div>
              <button
                class="button-primary"
                type="button"
                :disabled="saving || !artifact.current_version_id"
                @click="recalculateArtifact(artifact)"
              >
                受控重新计算当前结果
              </button>
            </div>
          </div>
        </article>

        <div class="workspace-grid">
          <article class="governance-card">
            <header>
              <div>
                <p class="eyebrow">Explicit dependency edge</p>
                <h2>追加依赖边</h2>
              </div>
            </header>
            <form class="stack-form" @submit.prevent="createDependency">
              <label>
                <span>上游类型</span>
                <select v-model="dependencyForm.upstream_kind">
                  <option value="artifact">结果版本</option>
                  <option value="business">业务版本</option>
                </select>
              </label>
              <label v-if="dependencyForm.upstream_kind === 'artifact'">
                <span>上游结果版本</span>
                <select v-model="dependencyForm.upstream_artifact_version_id">
                  <option value="">请选择</option>
                  <option
                    v-for="version in allArtifactVersions"
                    :key="version.id"
                    :value="version.id"
                  >
                    {{ version.artifact_id.slice(0, 8) }} · v{{ version.version_no }}
                  </option>
                </select>
              </label>
              <template v-else>
                <label>
                  <span>上游业务类型</span>
                  <input v-model="dependencyForm.upstream_business_type" />
                </label>
                <label>
                  <span>上游稳定对象 ID</span>
                  <input v-model="dependencyForm.upstream_business_id" />
                </label>
                <label>
                  <span>上游业务版本 ID</span>
                  <input v-model="dependencyForm.upstream_business_version_id" />
                </label>
              </template>
              <label>
                <span>下游结果版本</span>
                <select v-model="dependencyForm.downstream_artifact_version_id">
                  <option value="">请选择</option>
                  <option
                    v-for="version in allArtifactVersions"
                    :key="version.id"
                    :value="version.id"
                  >
                    {{ version.artifact_id.slice(0, 8) }} · v{{ version.version_no }}
                  </option>
                </select>
              </label>
              <label>
                <span>关系类型</span>
                <input v-model="dependencyForm.relation_type" required />
              </label>
              <button class="button-primary" type="submit" :disabled="saving">追加依赖边</button>
            </form>
          </article>

          <article class="governance-card" data-testid="stale-panel">
            <header>
              <div>
                <p class="eyebrow">下游结果重新制作</p>
                <h2>触发上游失效</h2>
              </div>
            </header>
            <form class="stack-form" @submit.prevent="triggerStale">
              <label>
                <span>触发来源</span>
                <select v-model="staleForm.trigger_type">
                  <option value="BUSINESS_VERSION">业务版本</option>
                  <option value="ARTIFACT_VERSION">结果版本</option>
                </select>
              </label>
              <label>
                <span>来源类型</span>
                <input v-model="staleForm.source_type" required />
              </label>
              <label>
                <span>来源版本 ID</span>
                <input v-model="staleForm.source_version_id" required />
              </label>
              <label>
                <span>操作人</span>
                <input v-model="staleForm.actor_ref" required />
              </label>
              <p class="form-note">
                沿真实依赖关系递归更新；受阻和版本缺失保持原状态，重复操作不会重复追加事件。
              </p>
              <button class="button-primary" type="submit" :disabled="saving">
                更新下游重新制作状态
              </button>
            </form>
          </article>
        </div>
      </section>
    </template>
  </section>
</template>

<style scoped>
.production-review-page {
  display: grid;
  gap: 18px;
  min-width: 0;
}

.governance-toolbar,
.segmented-tabs,
.governance-card,
.notice {
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  background: var(--color-surface-raised);
}

.governance-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 14px 18px;
}

.governance-toolbar p,
.eyebrow {
  margin: 0 0 4px;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.segmented-tabs {
  display: flex;
  width: fit-content;
  max-width: 100%;
  padding: 4px;
  overflow-x: auto;
}

.segmented-tabs button {
  border: 0;
  border-radius: calc(var(--radius-lg) - 4px);
  background: transparent;
  color: var(--color-text-secondary);
  padding: 9px 16px;
  white-space: nowrap;
}

.segmented-tabs button.active {
  color: var(--color-text-primary);
  background: var(--color-bg-deep);
  box-shadow: inset 0 0 0 1px var(--color-border-subtle);
}

.workspace-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 18px;
  align-items: start;
  min-width: 0;
}

.workspace-column,
.artifact-workspace {
  display: grid;
  gap: 18px;
  min-width: 0;
}

.governance-card {
  min-width: 0;
  padding: 18px;
}

.governance-card > header,
.artifact-card__head,
.review-row__head,
.issue-row__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}

.governance-card h2 {
  margin: 0;
  font-size: 1.08rem;
}

.count,
.badge {
  display: inline-flex;
  align-items: center;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-full);
  color: var(--color-text-secondary);
  padding: 3px 9px;
  font-size: var(--text-xs);
  white-space: nowrap;
}

.badge.success {
  border-color: color-mix(in srgb, var(--color-status-success) 45%, transparent);
  color: var(--color-status-success);
  background: color-mix(in srgb, var(--color-status-success) 10%, transparent);
}

.badge.warning {
  border-color: color-mix(in srgb, var(--color-status-warning) 45%, transparent);
  color: var(--color-status-warning);
  background: color-mix(in srgb, var(--color-status-warning) 10%, transparent);
}

.badge.danger {
  border-color: color-mix(in srgb, var(--color-status-danger) 45%, transparent);
  color: var(--color-status-danger);
  background: color-mix(in srgb, var(--color-status-danger) 10%, transparent);
}

.prompt-list,
.version-stack,
.review-list,
.lock-list,
.issue-list,
.event-list,
.artifact-version-stack,
.dependency-list {
  display: grid;
  gap: 10px;
}

.prompt-list {
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 180px), 1fr));
  margin-bottom: 14px;
}

.prompt-list button {
  display: grid;
  gap: 3px;
  min-width: 0;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  background: var(--color-bg-deep);
  color: var(--color-text-primary);
  padding: 12px;
  text-align: left;
}

.prompt-list button.active {
  border-color: var(--color-action-primary);
  box-shadow: inset 3px 0 0 var(--color-action-primary);
}

.prompt-list small,
.artifact-card small,
.review-row small,
.issue-row small {
  color: var(--color-text-secondary);
}

.compact-form,
.stack-form {
  display: grid;
  gap: 11px;
}

.compact-form {
  grid-template-columns: repeat(2, minmax(0, 1fr));
  padding-top: 14px;
  border-top: 1px solid var(--color-border-subtle);
}

.compact-form label,
.stack-form label,
.inline-field {
  display: grid;
  gap: 5px;
  min-width: 0;
}

.compact-form label > span,
.stack-form label > span,
.inline-field > span {
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

input,
select,
textarea {
  width: 100%;
  min-width: 0;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  background: var(--color-bg-deep);
  color: var(--color-text-primary);
  padding: 9px 10px;
  font: inherit;
}

textarea {
  resize: vertical;
}

.two-columns {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.form-actions,
.version-actions,
.issue-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: end;
  justify-content: space-between;
  gap: 8px;
}

.inline-field {
  min-width: 130px;
}

.inline-field.grow {
  flex: 1;
}

.button-primary,
.button-secondary,
.button-danger,
.resource-hints button {
  min-height: var(--control-sm);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  padding: 0 12px;
  font: inherit;
}

.button-primary {
  border-color: var(--color-action-primary);
  background: var(--color-action-primary);
  color: var(--color-text-on-accent);
}

.button-secondary {
  background: var(--color-bg-deep);
  color: var(--color-text-primary);
}

.button-danger {
  border-color: color-mix(in srgb, var(--color-status-danger) 60%, transparent);
  background: color-mix(in srgb, var(--color-status-danger) 12%, transparent);
  color: var(--color-status-danger);
}

.compact-form > button,
.stack-form > button {
  justify-self: start;
}

.resource-hints {
  grid-column: 1 / -1;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.resource-hints button {
  min-height: 26px;
  padding: 2px 8px;
  background: transparent;
  color: var(--color-action-primary);
}

.version-row,
.review-row,
.lock-row,
.issue-row,
.artifact-card,
.artifact-version {
  display: grid;
  gap: 7px;
  min-width: 0;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  background: var(--color-bg-deep);
  padding: 12px;
}

.version-row[data-current="true"] {
  border-color: color-mix(in srgb, var(--color-status-success) 50%, var(--color-border-subtle));
}

.version-row > div,
.artifact-version > div {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.version-row p,
.review-row p,
.lock-row p,
.issue-row p,
.artifact-version small {
  margin: 0;
  overflow-wrap: anywhere;
}

code {
  display: block;
  overflow-wrap: anywhere;
  color: var(--color-text-secondary);
  font-size: 0.74rem;
}

.form-note,
.resolution-note {
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.artifact-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 280px), 1fr));
  gap: 12px;
}

.artifact-card[data-currency="STALE"] {
  border-color: color-mix(in srgb, var(--color-status-warning) 55%, transparent);
}

.artifact-card[data-currency="BLOCKED"],
.artifact-card[data-currency="MISSING"] {
  border-color: color-mix(in srgb, var(--color-status-danger) 55%, transparent);
}

.dependency-tag {
  border-left: 2px solid var(--color-action-primary);
  color: var(--color-text-secondary);
  padding: 2px 0 2px 8px;
  font-size: var(--text-xs);
}

.notice {
  padding: 10px 14px;
  color: var(--color-status-success);
  background: color-mix(in srgb, var(--color-status-success) 8%, var(--color-surface-raised));
}

@media (max-width: 960px) {
  .workspace-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 620px) {
  .governance-card,
  .governance-toolbar {
    padding: 14px;
  }

  .compact-form,
  .two-columns {
    grid-template-columns: 1fr;
  }

  .governance-card > header {
    align-items: stretch;
  }

  .form-actions {
    align-items: stretch;
  }

  .form-actions > button,
  .inline-field {
    width: 100%;
  }
}
</style>
