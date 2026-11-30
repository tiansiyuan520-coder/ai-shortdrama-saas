<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";

import {
  UiAlert,
  UiButton,
  UiEmptyState,
  UiErrorState,
  UiLoadingState,
  UiPanel,
  UiStatusBadge,
} from "../design-system";
import { exportsApi } from "../features/exports/api";
import {
  EXPORT_SOURCE_LABELS,
  type ExportInputItem,
  type ExportSource,
  type ExportSourceType,
  type ExportVerification,
  type ExportVersion,
  type ProductionExport,
} from "../features/exports/types";
import ProjectTabs from "../features/studio/components/ProjectTabs.vue";
import StudioPageHeader from "../features/studio/components/StudioPageHeader.vue";
import { errorMessage, formatBytes, formatDate } from "../features/studio/format";

const route = useRoute();
const projectId = computed(() => String(route.params.projectId ?? ""));
const loading = ref(true);
const actionLoading = ref(false);
const loadError = ref("");
const actionError = ref("");
const notice = ref("");
const sources = ref<ExportSource[]>([]);
const sourceTotal = ref(0);
const exports = ref<ProductionExport[]>([]);
const versions = ref<ExportVersion[]>([]);
const selectedExportId = ref("");
const selectedKeys = ref<string[]>([]);
const exportName = ref("");
const sourceQuery = ref("");
const verification = ref<ExportVerification | null>(null);
let versionSequence = 0;

const selectedExport = computed(
  () => exports.value.find((item) => item.id === selectedExportId.value) ?? null,
);
const currentVersion = computed(() => selectedExport.value?.current_version ?? null);
const selectedSources = computed(() => {
  const selected = new Set(selectedKeys.value);
  return sources.value.filter((source) => selected.has(sourceKey(source)));
});
const filteredSources = computed(() => {
  const query = sourceQuery.value.trim().toLowerCase();
  if (!query) return sources.value;
  return sources.value.filter((source) =>
    `${source.label} ${EXPORT_SOURCE_LABELS[source.source_type]}`.toLowerCase().includes(query),
  );
});
const groupedSources = computed(() => {
  const groups = new Map<ExportSourceType, ExportSource[]>();
  for (const source of filteredSources.value) {
    const items = groups.get(source.source_type) ?? [];
    items.push(source);
    groups.set(source.source_type, items);
  }
  return [...groups.entries()];
});
const estimatedMediaBytes = computed(() =>
  selectedSources.value.reduce((total, source) => total + (source.size_bytes ?? 0), 0),
);
const canCreate = computed(
  () =>
    !actionLoading.value && exportName.value.trim().length > 0 && selectedSources.value.length > 0,
);
const canAppend = computed(
  () => !actionLoading.value && selectedExport.value !== null && selectedSources.value.length > 0,
);

function sourceKey(source: ExportSource): string {
  return `${source.source_type}:${source.source_id}:${source.source_version_id}`;
}

function selected(source: ExportSource): boolean {
  return selectedKeys.value.includes(sourceKey(source));
}

function toggleSource(source: ExportSource) {
  const key = sourceKey(source);
  selectedKeys.value = selected(source)
    ? selectedKeys.value.filter((item) => item !== key)
    : [...selectedKeys.value, key];
  verification.value = null;
}

function toggleGroup(group: ExportSource[]) {
  const keys = group.map(sourceKey);
  const allSelected = keys.every((key) => selectedKeys.value.includes(key));
  selectedKeys.value = allSelected
    ? selectedKeys.value.filter((key) => !keys.includes(key))
    : [...new Set([...selectedKeys.value, ...keys])];
  verification.value = null;
}

function selectAllSources() {
  selectedKeys.value = sources.value.map(sourceKey);
  verification.value = null;
}

function selectCurrentVersionItems() {
  const current = currentVersion.value;
  if (!current) return;
  selectedKeys.value = current.items.map((item) =>
    sourceKey({
      source_type: item.source_type,
      source_id: item.source_id,
      source_version_id: item.source_version_id,
    } as ExportSource),
  );
  notice.value = `已选择 v${current.version_no} 的 ${current.item_count} 个真实版本`;
  verification.value = null;
}

function inputItems(): ExportInputItem[] {
  return selectedSources.value.map((source) => ({
    source_type: source.source_type,
    source_id: source.source_id,
    source_version_id: source.source_version_id,
  }));
}

function idempotencyKey(prefix: string): string {
  const random =
    typeof crypto !== "undefined" && "randomUUID" in crypto
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
  return `${prefix}-${random}`;
}

async function writeClipboard(value: string) {
  try {
    await navigator.clipboard.writeText(value);
    notice.value = "SHA-256 已复制";
  } catch {
    actionError.value = "当前浏览器不允许复制摘要";
  }
}

async function loadSources() {
  const result = await exportsApi.listSources(projectId.value);
  sources.value = result.items;
  sourceTotal.value = result.total;
  if (!selectedKeys.value.length) selectAllSources();
}

async function loadExports(preferredId = "") {
  const result = await exportsApi.listExports(projectId.value);
  exports.value = result.items;
  const candidate =
    preferredId || selectedExportId.value || exports.value[0]?.current_version_id || "";
  const next =
    exports.value.find((item) => item.id === candidate) ??
    exports.value.find((item) => item.current_version_id === candidate) ??
    exports.value[0];
  selectedExportId.value = next?.id ?? "";
  if (next) await loadVersions(next.id);
  else versions.value = [];
}

async function loadVersions(exportId: string) {
  const sequence = ++versionSequence;
  const rows = await exportsApi.listVersions(projectId.value, exportId);
  if (sequence !== versionSequence) return;
  versions.value = rows;
}

async function loadPage() {
  if (!projectId.value) return;
  loading.value = true;
  loadError.value = "";
  try {
    await Promise.all([loadSources(), loadExports()]);
  } catch (cause) {
    loadError.value = errorMessage(cause);
  } finally {
    loading.value = false;
  }
}

async function selectExport(exportId: string) {
  selectedExportId.value = exportId;
  verification.value = null;
  try {
    await loadVersions(exportId);
  } catch (cause) {
    actionError.value = errorMessage(cause);
  }
}

async function createExport() {
  if (!canCreate.value) return;
  actionLoading.value = true;
  actionError.value = "";
  notice.value = "";
  try {
    const created = await exportsApi.createExport(
      projectId.value,
      exportName.value.trim(),
      inputItems(),
      idempotencyKey("export-create"),
    );
    exportName.value = "";
    await loadExports(created.id);
    notice.value = `已创建 ${created.name} v${created.current_version?.version_no ?? 1}`;
  } catch (cause) {
    actionError.value = errorMessage(cause);
  } finally {
    actionLoading.value = false;
  }
}

async function createVersion() {
  const target = selectedExport.value;
  if (!canAppend.value || !target) return;
  actionLoading.value = true;
  actionError.value = "";
  notice.value = "";
  try {
    const created = await exportsApi.createVersion(
      projectId.value,
      target.id,
      target.revision,
      target.current_version_id,
      inputItems(),
      idempotencyKey("export-version"),
    );
    await loadExports(target.id);
    selectCurrentVersionItems();
    notice.value = `已创建 ${target.name} 新版本 v${created.version_no}`;
  } catch (cause) {
    actionError.value = errorMessage(cause);
  } finally {
    actionLoading.value = false;
  }
}

async function activateVersion(version: ExportVersion) {
  const target = selectedExport.value;
  if (!target) return;
  if (!window.confirm(`将 ${target.name} 的当前版本切换为 v${version.version_no}？`)) return;
  actionLoading.value = true;
  actionError.value = "";
  try {
    await exportsApi.activateVersion(
      projectId.value,
      target.id,
      version.id,
      target.revision,
      target.current_version_id ?? "",
    );
    await loadExports(target.id);
    notice.value = `已激活 ${target.name} v${version.version_no}`;
  } catch (cause) {
    actionError.value = errorMessage(cause);
  } finally {
    actionLoading.value = false;
  }
}

async function verifyVersion(version: ExportVersion) {
  const target = selectedExport.value;
  if (!target) return;
  actionLoading.value = true;
  actionError.value = "";
  try {
    verification.value = await exportsApi.verify(projectId.value, target.id, version.id);
    notice.value = verification.value.valid ? "完整性验证通过" : "完整性验证失败";
  } catch (cause) {
    actionError.value = errorMessage(cause);
  } finally {
    actionLoading.value = false;
  }
}

watch(selectedExportId, () => {
  verification.value = null;
});

onMounted(loadPage);
</script>

<template>
  <section class="export-page">
    <StudioPageHeader
      eyebrow="DELIVERY / EXPORT"
      title="项目交付导出"
      description="从真实当前版本生成不可变 ZIP 与 manifest；完整性、项目范围和下载摘要均可复核。"
    >
      <template #actions>
        <ProjectTabs :project-id="projectId" />
      </template>
    </StudioPageHeader>

    <UiAlert v-if="notice" tone="success" :title="notice" closable @close="notice = ''" />
    <UiAlert
      v-if="actionError"
      tone="error"
      title="导出操作失败"
      :message="actionError"
      closable
      @close="actionError = ''"
    />

    <UiLoadingState v-if="loading" label="正在读取真实导出源与历史版本" />
    <UiErrorState
      v-else-if="loadError"
      title="无法读取项目导出"
      :message="loadError"
      @retry="loadPage"
    />
    <div v-else class="export-layout">
      <aside class="export-builder">
        <UiPanel
          title="选择交付范围"
          eyebrow="REAL VERSION SOURCES"
          description="列表来自 PostgreSQL 当前版本与活动素材；选择后生成本次不可变快照。"
        >
          <div class="export-source-toolbar">
            <input
              v-model="sourceQuery"
              class="export-search"
              aria-label="筛选导出源"
              placeholder="筛选对象、类型或名称"
            />
            <UiButton variant="secondary" size="sm" @click="selectAllSources">
              全选 {{ sourceTotal }} 项
            </UiButton>
          </div>
          <p class="export-selection-summary">
            已选择 {{ selectedSources.length }} 项
            <span v-if="estimatedMediaBytes"
              >· 素材下限 {{ formatBytes(estimatedMediaBytes) }}</span
            >
          </p>
          <div v-if="!sources.length" class="export-source-empty">
            <UiEmptyState
              title="暂无可导出版本"
              description="先创建结构化剧本、资产、分镜或上传素材，再生成交付包。"
            />
          </div>
          <div v-else class="export-source-groups">
            <section
              v-for="[type, group] in groupedSources"
              :key="type"
              class="export-source-group"
            >
              <header>
                <strong>{{ EXPORT_SOURCE_LABELS[type] }}</strong>
                <button type="button" @click="toggleGroup(group)">
                  {{ group.every((source) => selected(source)) ? "取消本组" : "选择本组" }}
                </button>
              </header>
              <label
                v-for="source in group"
                :key="sourceKey(source)"
                class="export-source-item"
                :class="{ selected: selected(source) }"
              >
                <input type="checkbox" :checked="selected(source)" @change="toggleSource(source)" />
                <span>
                  <strong>{{ source.label }}</strong>
                  <small>
                    {{ source.source_type }} · {{ source.source_version_id.slice(0, 8) }}
                    <template v-if="source.size_bytes">
                      · {{ formatBytes(source.size_bytes) }}
                    </template>
                  </small>
                </span>
              </label>
            </section>
          </div>
        </UiPanel>

        <UiPanel title="生成版本" eyebrow="IMMUTABLE PACKAGE">
          <label class="export-name-field">
            <span>导出名称</span>
            <input
              v-model="exportName"
              aria-label="导出名称"
              maxlength="160"
              placeholder="例如：第一集评审交付包"
            />
          </label>
          <div class="export-create-actions">
            <UiButton :disabled="!canCreate" :loading="actionLoading" @click="createExport">
              创建新导出
            </UiButton>
            <UiButton
              variant="secondary"
              :disabled="!canAppend"
              :loading="actionLoading"
              @click="createVersion"
            >
              为当前导出创建新版本
            </UiButton>
          </div>
          <p class="export-muted">
            ZIP 使用固定条目时间与规范 JSON manifest；生成后会立即重新读取并校验 CRC、路径、
            哈希和大小。
          </p>
        </UiPanel>
      </aside>

      <main class="export-results">
        <UiEmptyState
          v-if="!exports.length"
          title="还没有导出包"
          description="从左侧选择真实版本后创建第一个不可变交付包。"
        />
        <template v-else>
          <section class="export-list" aria-label="项目导出列表">
            <button
              v-for="item in exports"
              :key="item.id"
              type="button"
              :class="{ active: item.id === selectedExportId }"
              @click="selectExport(item.id)"
            >
              <span>
                <strong>{{ item.name }}</strong>
                <small>
                  v{{ item.current_version?.version_no ?? "—" }} · revision {{ item.revision }} ·
                  {{ item.current_version?.item_count ?? 0 }} 项
                </small>
              </span>
              <UiStatusBadge tone="success" :label="item.status" />
            </button>
          </section>

          <UiPanel
            v-if="selectedExport && currentVersion"
            title="当前交付版本"
            eyebrow="CURRENT MANIFEST"
            :description="`${selectedExport.name} · v${currentVersion.version_no}`"
          >
            <div class="export-digest-grid">
              <div>
                <span>项目 Scope</span>
                <code>{{ projectId }}</code>
              </div>
              <div>
                <span>Export Version</span>
                <code>{{ currentVersion.id }}</code>
              </div>
              <div>
                <button type="button" @click="writeClipboard(currentVersion.export_digest)">
                  包 SHA-256
                </button>
                <code>{{ currentVersion.export_digest }}</code>
              </div>
              <div>
                <button type="button" @click="writeClipboard(currentVersion.basis_digest)">
                  Basis SHA-256
                </button>
                <code>{{ currentVersion.basis_digest }}</code>
              </div>
              <div>
                <span>规模</span>
                <strong>
                  {{ currentVersion.item_count }} 项 · {{ formatBytes(currentVersion.total_bytes) }}
                </strong>
              </div>
              <div>
                <span>生成时间</span>
                <strong>{{ formatDate(currentVersion.generated_at) }}</strong>
              </div>
            </div>
            <div class="export-downloads">
              <a
                class="button-primary"
                :href="exportsApi.manifestUrl(projectId, selectedExport.id, currentVersion.id)"
                download
              >
                下载 Manifest
              </a>
              <a
                class="button-secondary"
                :href="exportsApi.packageUrl(projectId, selectedExport.id, currentVersion.id)"
                download
              >
                下载 ZIP
              </a>
              <UiButton
                variant="secondary"
                :loading="actionLoading"
                @click="verifyVersion(currentVersion)"
              >
                完整性验证
              </UiButton>
            </div>

            <div
              v-if="verification"
              class="export-verification"
              :class="{ invalid: !verification.valid }"
            >
              <header>
                <UiStatusBadge
                  :tone="verification.valid ? 'success' : 'danger'"
                  :label="verification.valid ? '验证通过' : '验证失败'"
                />
                <span>{{ verification.zip_entry_count }} 个 ZIP 条目</span>
              </header>
              <p v-if="verification.errors.length">{{ verification.errors.join("；") }}</p>
              <div class="export-verification-controls">
                <span
                  v-for="(value, key) in verification.controls"
                  :key="key"
                  :class="{ pass: value }"
                >
                  {{ key }} · {{ value ? "PASS" : "FAIL" }}
                </span>
              </div>
            </div>

            <div class="export-item-table" role="table" aria-label="Manifest 文件项">
              <div role="row" class="export-item-row export-item-row--head">
                <span>相对路径</span>
                <span>来源版本</span>
                <span>MIME / 大小</span>
                <span>SHA-256</span>
              </div>
              <div
                v-for="item in currentVersion.items"
                :key="item.id"
                role="row"
                class="export-item-row"
              >
                <code>{{ item.relative_path }}</code>
                <span
                  >{{ item.source_type
                  }}<small>{{ item.source_version_id.slice(0, 13) }}</small></span
                >
                <span
                  >{{ item.mime_type }}<small>{{ formatBytes(item.size_bytes) }}</small></span
                >
                <code>{{ item.sha256.slice(0, 20) }}…</code>
              </div>
            </div>
          </UiPanel>

          <UiPanel
            title="版本历史"
            eyebrow="IMMUTABLE VERSIONS"
            description="激活只移动 stable current；历史 ZIP、manifest 和 items 保持不变。"
          >
            <div class="export-version-actions">
              <UiButton variant="secondary" size="sm" @click="selectCurrentVersionItems">
                用当前版本项填充选择
              </UiButton>
            </div>
            <div class="export-version-list">
              <article
                v-for="version in versions"
                :key="version.id"
                class="export-version-card"
                :class="{ current: version.id === selectedExport?.current_version_id }"
              >
                <header>
                  <div>
                    <strong>v{{ version.version_no }}</strong>
                    <span>{{ formatDate(version.generated_at) }}</span>
                  </div>
                  <UiStatusBadge
                    :tone="
                      version.id === selectedExport?.current_version_id ? 'success' : 'neutral'
                    "
                    :label="
                      version.id === selectedExport?.current_version_id ? '当前版本' : '历史版本'
                    "
                  />
                </header>
                <p>
                  {{ version.item_count }} 项 · {{ formatBytes(version.total_bytes) }} ·
                  {{ version.content_schema_version }}
                </p>
                <code>{{ version.export_digest }}</code>
                <div class="export-version-links">
                  <a
                    :href="exportsApi.manifestUrl(projectId, selectedExport!.id, version.id)"
                    download
                  >
                    Manifest
                  </a>
                  <a
                    :href="exportsApi.packageUrl(projectId, selectedExport!.id, version.id)"
                    download
                  >
                    ZIP
                  </a>
                  <button type="button" @click="verifyVersion(version)">验证</button>
                  <button
                    v-if="version.id !== selectedExport?.current_version_id"
                    type="button"
                    @click="activateVersion(version)"
                  >
                    设为当前
                  </button>
                </div>
              </article>
            </div>
          </UiPanel>
        </template>
      </main>
    </div>
  </section>
</template>

<style scoped>
.export-page {
  display: grid;
  gap: 18px;
}

.export-layout {
  display: grid;
  grid-template-columns: minmax(280px, 0.85fr) minmax(0, 1.7fr);
  align-items: start;
  gap: 18px;
}

.export-builder,
.export-results {
  display: grid;
  min-width: 0;
  gap: 16px;
}

.export-source-toolbar,
.export-create-actions,
.export-downloads,
.export-version-actions,
.export-version-links {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.export-search,
.export-name-field input {
  min-height: 38px;
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-md);
  color: var(--color-text-primary);
  background: var(--color-bg-deep);
}

.export-search {
  min-width: 0;
  flex: 1;
  padding: 0 10px;
}

.export-name-field {
  display: grid;
  gap: 6px;
  margin-bottom: 12px;
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
}

.export-name-field input {
  padding: 0 12px;
}

.export-selection-summary,
.export-muted {
  margin: 8px 0;
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
}

.export-source-groups {
  display: grid;
  max-height: 56vh;
  gap: 12px;
  overflow: auto;
}

.export-source-group {
  display: grid;
  gap: 6px;
}

.export-source-group > header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  color: var(--color-text-secondary);
}

.export-source-group > header button {
  border: 0;
  color: var(--color-action-primary);
  background: transparent;
  font-size: var(--text-xs);
}

.export-source-item {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  padding: 9px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  background: var(--color-surface-raised);
}

.export-source-item.selected {
  border-color: var(--color-action-soft-strong);
  background: color-mix(in srgb, var(--color-action-soft) 65%, transparent);
}

.export-source-item input {
  margin-top: 3px;
}

.export-source-item span {
  display: grid;
  min-width: 0;
  gap: 3px;
}

.export-source-item strong,
.export-source-item small {
  overflow: hidden;
  text-overflow: ellipsis;
}

.export-source-item small {
  color: var(--color-text-tertiary);
  font-size: 11px;
}

.export-list {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 10px;
}

.export-list > button {
  min-width: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 13px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  color: var(--color-text-primary);
  background: var(--color-surface-raised);
  text-align: left;
}

.export-list > button.active {
  border-color: var(--color-action-primary);
  box-shadow: inset 0 0 0 1px var(--color-action-primary);
}

.export-list span {
  display: grid;
  min-width: 0;
  gap: 4px;
}

.export-list small {
  color: var(--color-text-tertiary);
}

.export-digest-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 9px;
}

.export-digest-grid > div {
  min-width: 0;
  display: grid;
  gap: 4px;
  padding: 10px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  background: var(--color-bg-deep);
}

.export-digest-grid span,
.export-digest-grid button {
  padding: 0;
  border: 0;
  color: var(--color-text-tertiary);
  background: transparent;
  font-size: var(--text-xs);
  text-align: left;
}

.export-digest-grid code {
  overflow-wrap: anywhere;
  color: var(--color-action-primary-hover);
  font-size: var(--text-xs);
}

.export-downloads {
  margin-top: 12px;
}

.export-verification {
  display: grid;
  gap: 8px;
  margin-top: 12px;
  padding: 12px;
  border: 1px solid var(--color-success-border);
  border-radius: var(--radius-md);
  background: var(--color-success-soft);
}

.export-verification.invalid {
  border-color: var(--color-danger-border);
  background: var(--color-danger-soft);
}

.export-verification header,
.export-version-card header,
.export-version-card header > div {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.export-verification-controls {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.export-verification-controls span {
  padding: 3px 6px;
  border-radius: var(--radius-full);
  color: var(--color-danger-primary);
  background: var(--color-danger-soft);
  font-size: 10px;
}

.export-verification-controls span.pass {
  color: var(--color-success-primary);
  background: var(--color-success-soft);
}

.export-item-table {
  margin-top: 14px;
  overflow-x: auto;
}

.export-item-row {
  display: grid;
  grid-template-columns: minmax(220px, 1.4fr) minmax(180px, 1fr) minmax(140px, 0.8fr) minmax(
      160px,
      1fr
    );
  gap: 10px;
  min-width: 780px;
  padding: 9px 4px;
  border-bottom: 1px solid var(--color-border-subtle);
  font-size: var(--text-xs);
}

.export-item-row--head {
  color: var(--color-text-tertiary);
  font-weight: var(--weight-semibold);
}

.export-item-row span {
  display: grid;
  gap: 2px;
}

.export-item-row small {
  color: var(--color-text-tertiary);
}

.export-version-list {
  display: grid;
  gap: 10px;
}

.export-version-card {
  display: grid;
  gap: 8px;
  padding: 12px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  background: var(--color-bg-deep);
}

.export-version-card.current {
  border-color: var(--color-success-border);
}

.export-version-card header {
  justify-content: flex-start;
}

.export-version-card header > div {
  justify-content: flex-start;
}

.export-version-card span,
.export-version-card p {
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.export-version-card code {
  overflow-wrap: anywhere;
  color: var(--color-text-tertiary);
  font-size: 10px;
}

.export-version-links a,
.export-version-links button {
  padding: 0;
  border: 0;
  color: var(--color-action-primary);
  background: transparent;
  font-size: var(--text-xs);
}

@media (max-width: 960px) {
  .export-layout {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (max-width: 640px) {
  .export-digest-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .export-source-toolbar {
    align-items: stretch;
    flex-direction: column;
  }
}
</style>
