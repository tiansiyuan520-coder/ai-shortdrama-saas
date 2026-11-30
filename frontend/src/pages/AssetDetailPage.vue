<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { useRoute } from "vue-router";

import ProjectTabs from "../features/studio/components/ProjectTabs.vue";
import StatePanel from "../features/studio/components/StatePanel.vue";
import StudioPageHeader from "../features/studio/components/StudioPageHeader.vue";
import { studioApi } from "../features/studio/api";
import { errorMessage, formatDate } from "../features/studio/format";
import type {
  AssetAlias,
  AssetMediaBinding,
  AssetVariant,
  AssetVariantType,
  AssetVariantVersion,
  AssetVersion,
  CharacterOutfit,
  CharacterOutfitVersion,
  CharacterState,
  CharacterStateOutfitLink,
  CharacterStateVersion,
  MediaAsset,
  Project,
  StudioAsset,
} from "../features/studio/types";
import { ASSET_STATUS_LABELS, ASSET_TYPE_LABELS } from "../features/studio/types";

const route = useRoute();
const projectId = computed(() => String(route.params.projectId ?? ""));
const assetId = computed(() => String(route.params.assetId ?? ""));
const project = ref<Project | null>(null);
const asset = ref<StudioAsset | null>(null);
const versions = ref<AssetVersion[]>([]);
const aliases = ref<AssetAlias[]>([]);
const aliasPreview = ref<{ candidates: string[]; note: string } | null>(null);
const media = ref<MediaAsset[]>([]);
const variants = ref<AssetVariant[]>([]);
const variantVersions = ref<AssetVariantVersion[]>([]);
const states = ref<CharacterState[]>([]);
const stateVersions = ref<CharacterStateVersion[]>([]);
const outfits = ref<CharacterOutfit[]>([]);
const outfitVersions = ref<CharacterOutfitVersion[]>([]);
const stateOutfits = ref<CharacterStateOutfitLink[]>([]);
const loading = ref(true);
const saving = ref(false);
const error = ref("");
const selectedVariant = ref<AssetVariant | null>(null);
const selectedState = ref<CharacterState | null>(null);
const selectedStateVersionId = ref("");
const selectedOutfit = ref<CharacterOutfit | null>(null);
const selectedOutfitVersionId = ref("");
const aliasText = ref("");
const selectedMediaId = ref("");
const selectedMediaRole = ref("REFERENCE");
const selectedVariantMediaId = ref("");
const selectedVariantMediaRole = ref("REFERENCE");
const newVariantType = ref<AssetVariantType>("COSTUME");
const newVariantName = ref("");
const newStateName = ref("");
const newOutfitName = ref("");

const currentVersion = computed(
  () => versions.value.find((item) => item.id === asset.value?.current_version_id) ?? null,
);
const typeLabel = computed(() =>
  asset.value ? ASSET_TYPE_LABELS[asset.value.asset_type] : "资产",
);
const assetVersionForm = reactive({
  display_name: "",
  summary: "",
  description: "",
  alias_summary: "",
  status: "draft" as StudioAsset["status"],
  gender: "",
  age_description: "",
  personality: "",
  appearance: "",
  background: "",
  role: "",
  scene_type: "",
  location: "",
  time_atmosphere: "",
  lighting_atmosphere: "",
  style_description: "",
  prop_type: "",
  prop_appearance: "",
  usage_status: "",
});
const selectedVariantCurrentVersion = computed(
  () =>
    variantVersions.value.find((item) => item.id === selectedVariant.value?.current_version_id) ??
    null,
);
const variantForm = reactive({
  display_name: "",
  description: "",
  attributesText: '{\n  "note": ""\n}',
});
const stateForm = reactive({
  age_description: "",
  injury_state: "",
  emotion_state: "",
  knowledge_state: "",
  physical_state: "",
  reason: "",
});
const outfitForm = reactive({
  display_name: "",
  description: "",
  asset_variant_version_id: "",
});

function fillVersionForm(version: AssetVersion | null) {
  if (!version) return;
  Object.assign(assetVersionForm, {
    display_name: version.display_name,
    summary: version.summary,
    description: version.description,
    alias_summary: version.alias_summary,
    status: version.status,
    ...version.detail,
    prop_appearance: version.detail.prop_appearance || version.detail.appearance,
  });
}

async function load() {
  loading.value = true;
  error.value = "";
  try {
    const assetData = await studioApi.getAsset(assetId.value);
    asset.value = assetData;
    project.value = await studioApi.getProject(projectId.value);
    const [versionData, aliasData, aliasPreviewData, mediaData, variantData] = await Promise.all([
      studioApi.listAssetVersions(assetId.value, projectId.value),
      studioApi.listAssetAliases(assetId.value, projectId.value),
      studioApi.previewAssetAliases(assetId.value, projectId.value),
      studioApi.listMedia(projectId.value),
      studioApi.listAssetVariants(assetId.value, projectId.value),
    ]);
    versions.value = versionData.items;
    aliases.value = aliasData;
    aliasPreview.value = aliasPreviewData;
    media.value = mediaData.items;
    variants.value = variantData.items;
    fillVersionForm(currentVersion.value);
    const allVariantVersions = await Promise.all(
      variants.value.map((variant) =>
        studioApi.listAssetVariantVersions(variant.id, projectId.value),
      ),
    );
    variantVersions.value = allVariantVersions.flat();
    if (!selectedVariant.value && variants.value[0]) {
      selectedVariant.value = variants.value[0];
      variantForm.display_name = variants.value[0].name;
      variantForm.description = "";
      variantForm.attributesText = '{\n  "note": ""\n}';
    }
    if (assetData.asset_type === "character") {
      const [stateData, outfitData] = await Promise.all([
        studioApi.listCharacterStates(assetId.value, projectId.value),
        studioApi.listCharacterOutfits(assetId.value, projectId.value),
      ]);
      states.value = stateData.items;
      outfits.value = outfitData.items;
      if (states.value[0]) await selectState(states.value[0]);
      if (outfits.value[0]) await selectOutfit(outfits.value[0]);
    }
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    loading.value = false;
  }
}

async function saveAssetVersion() {
  if (!asset.value || !assetVersionForm.display_name.trim()) {
    error.value = "版本名称不能为空";
    return;
  }
  saving.value = true;
  error.value = "";
  const detail = {
    gender: assetVersionForm.gender,
    age_description: assetVersionForm.age_description,
    personality: assetVersionForm.personality,
    appearance: assetVersionForm.appearance,
    background: assetVersionForm.background,
    role: assetVersionForm.role,
    scene_type: assetVersionForm.scene_type,
    location: assetVersionForm.location,
    time_atmosphere: assetVersionForm.time_atmosphere,
    lighting_atmosphere: assetVersionForm.lighting_atmosphere,
    style_description: assetVersionForm.style_description,
    prop_type: assetVersionForm.prop_type,
    prop_appearance: assetVersionForm.prop_appearance,
    usage_status: assetVersionForm.usage_status,
  };
  try {
    await studioApi.createAssetVersion(assetId.value, projectId.value, {
      display_name: assetVersionForm.display_name,
      summary: assetVersionForm.summary,
      description: assetVersionForm.description,
      alias_summary: assetVersionForm.alias_summary,
      status: assetVersionForm.status,
      ...(asset.value.asset_type === "character"
        ? { character: detail }
        : asset.value.asset_type === "scene"
          ? { scene: detail }
          : { prop: detail }),
      make_current: true,
      base_revision: asset.value.revision,
      expected_current_version_id: asset.value.current_version_id,
    });
    await load();
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function activateVersion(version: AssetVersion) {
  if (!asset.value) return;
  try {
    await studioApi.activateAssetVersion(
      version.id,
      projectId.value,
      asset.value.revision,
      asset.value.current_version_id,
    );
    await load();
  } catch (cause) {
    error.value = errorMessage(cause);
  }
}

async function createAlias() {
  if (!aliasText.value.trim()) {
    error.value = "别名不能为空";
    return;
  }
  saving.value = true;
  try {
    await studioApi.createAssetAlias(assetId.value, projectId.value, aliasText.value);
    aliasText.value = "";
    aliases.value = await studioApi.listAssetAliases(assetId.value, projectId.value);
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function deleteAlias(alias: AssetAlias) {
  try {
    await studioApi.deleteAssetAlias(assetId.value, alias.id, projectId.value);
    aliases.value = aliases.value.filter((item) => item.id !== alias.id);
  } catch (cause) {
    error.value = errorMessage(cause);
  }
}

async function attachMedia() {
  if (!currentVersion.value || !selectedMediaId.value) {
    error.value = "请选择素材";
    return;
  }
  saving.value = true;
  try {
    await studioApi.addAssetVersionMedia(
      currentVersion.value.id,
      projectId.value,
      selectedMediaId.value,
      selectedMediaRole.value,
    );
    selectedMediaId.value = "";
    await load();
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function removeMedia(binding: AssetMediaBinding) {
  if (!currentVersion.value) return;
  saving.value = true;
  try {
    await studioApi.deleteAssetVersionMedia(currentVersion.value.id, binding.id, projectId.value);
    await load();
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function createVariant() {
  if (!newVariantName.value.trim()) {
    error.value = "Variant 名称不能为空";
    return;
  }
  saving.value = true;
  try {
    const variant = await studioApi.createAssetVariant(assetId.value, projectId.value, {
      variant_type: newVariantType.value,
      name: newVariantName.value,
    });
    newVariantName.value = "";
    variants.value.push(variant);
    await selectVariant(variant);
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function selectVariant(variant: AssetVariant) {
  selectedVariant.value = variant;
  variantForm.display_name = variant.name;
  variantForm.description = "";
  variantForm.attributesText = '{\n  "note": ""\n}';
  variantVersions.value = await studioApi.listAssetVariantVersions(variant.id, projectId.value);
}

async function refreshSelectedVariant() {
  if (!selectedVariant.value) return;
  const refreshed = await studioApi.listAssetVariants(assetId.value, projectId.value);
  variants.value = refreshed.items;
  const current = variants.value.find((item) => item.id === selectedVariant.value?.id);
  if (current) await selectVariant(current);
}

async function saveVariantVersion() {
  if (!selectedVariant.value || !variantForm.display_name.trim()) return;
  let attributes: Record<string, unknown>;
  try {
    attributes = JSON.parse(variantForm.attributesText) as Record<string, unknown>;
  } catch {
    error.value = "Variant attributes 必须是合法 JSON";
    return;
  }
  saving.value = true;
  try {
    await studioApi.createAssetVariantVersion(selectedVariant.value.id, projectId.value, {
      display_name: variantForm.display_name,
      description: variantForm.description,
      attributes,
      attributes_schema_version: 1,
      make_current: true,
      base_revision: selectedVariant.value.revision,
      expected_current_version_id: selectedVariant.value.current_version_id,
    });
    await refreshSelectedVariant();
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function activateVariantVersion(version: AssetVariantVersion) {
  if (!selectedVariant.value) return;
  try {
    await studioApi.activateAssetVariantVersion(
      version.id,
      projectId.value,
      selectedVariant.value.revision,
      selectedVariant.value.current_version_id,
    );
    await refreshSelectedVariant();
  } catch (cause) {
    error.value = errorMessage(cause);
  }
}

async function attachVariantMedia() {
  if (!selectedVariantCurrentVersion.value || !selectedVariantMediaId.value) {
    error.value = "请选择 Variant 版本和素材";
    return;
  }
  saving.value = true;
  error.value = "";
  try {
    await studioApi.addAssetVariantVersionMedia(
      selectedVariantCurrentVersion.value.id,
      projectId.value,
      selectedVariantMediaId.value,
      selectedVariantMediaRole.value,
    );
    selectedVariantMediaId.value = "";
    await refreshSelectedVariant();
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function removeVariantMedia(binding: AssetMediaBinding) {
  if (!selectedVariantCurrentVersion.value) return;
  saving.value = true;
  error.value = "";
  try {
    await studioApi.deleteAssetVariantVersionMedia(
      selectedVariantCurrentVersion.value.id,
      binding.id,
      projectId.value,
    );
    await refreshSelectedVariant();
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function createState() {
  if (!newStateName.value.trim()) return;
  saving.value = true;
  try {
    const state = await studioApi.createCharacterState(
      assetId.value,
      projectId.value,
      newStateName.value,
    );
    newStateName.value = "";
    states.value.push(state);
    await selectState(state);
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function selectState(state: CharacterState) {
  selectedState.value = state;
  const refreshed = await studioApi.listCharacterStates(assetId.value, projectId.value);
  states.value = refreshed.items;
  const currentState = states.value.find((item) => item.id === state.id) ?? state;
  selectedState.value = currentState;
  stateVersions.value = await studioApi.listCharacterStateVersions(
    currentState.id,
    projectId.value,
  );
  selectedStateVersionId.value =
    currentState.current_version_id ?? stateVersions.value[0]?.id ?? "";
  if (selectedStateVersionId.value) {
    stateOutfits.value = await studioApi.listCharacterStateOutfits(
      selectedStateVersionId.value,
      projectId.value,
    );
  } else {
    stateOutfits.value = [];
  }
}

async function saveStateVersion() {
  if (!selectedState.value) return;
  saving.value = true;
  try {
    await studioApi.createCharacterStateVersion(selectedState.value.id, projectId.value, {
      ...stateForm,
      make_current: true,
      base_revision: selectedState.value.revision,
      expected_current_version_id: selectedState.value.current_version_id,
    });
    await selectState(selectedState.value);
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function activateStateVersion(version: CharacterStateVersion) {
  if (!selectedState.value) return;
  try {
    await studioApi.activateCharacterStateVersion(
      version.id,
      projectId.value,
      selectedState.value.revision,
      selectedState.value.current_version_id,
    );
    await selectState(selectedState.value);
  } catch (cause) {
    error.value = errorMessage(cause);
  }
}

async function createOutfit() {
  if (!newOutfitName.value.trim()) return;
  saving.value = true;
  try {
    const outfit = await studioApi.createCharacterOutfit(
      assetId.value,
      projectId.value,
      newOutfitName.value,
    );
    newOutfitName.value = "";
    outfits.value.push(outfit);
    await selectOutfit(outfit);
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function selectOutfit(outfit: CharacterOutfit) {
  selectedOutfit.value = outfit;
  const refreshed = await studioApi.listCharacterOutfits(assetId.value, projectId.value);
  outfits.value = refreshed.items;
  const currentOutfit = outfits.value.find((item) => item.id === outfit.id) ?? outfit;
  selectedOutfit.value = currentOutfit;
  outfitVersions.value = await studioApi.listCharacterOutfitVersions(
    currentOutfit.id,
    projectId.value,
  );
  selectedOutfitVersionId.value =
    currentOutfit.current_version_id ?? outfitVersions.value[0]?.id ?? "";
  outfitForm.display_name = currentOutfit.name;
  outfitForm.description = "";
}

async function saveOutfitVersion() {
  if (!selectedOutfit.value || !outfitForm.display_name.trim()) return;
  saving.value = true;
  try {
    await studioApi.createCharacterOutfitVersion(selectedOutfit.value.id, projectId.value, {
      display_name: outfitForm.display_name,
      description: outfitForm.description,
      asset_variant_version_id: outfitForm.asset_variant_version_id || null,
      make_current: true,
      base_revision: selectedOutfit.value.revision,
      expected_current_version_id: selectedOutfit.value.current_version_id,
    });
    await selectOutfit(selectedOutfit.value);
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function activateOutfitVersion(version: CharacterOutfitVersion) {
  if (!selectedOutfit.value) return;
  try {
    await studioApi.activateCharacterOutfitVersion(
      version.id,
      projectId.value,
      selectedOutfit.value.revision,
      selectedOutfit.value.current_version_id,
    );
    await selectOutfit(selectedOutfit.value);
  } catch (cause) {
    error.value = errorMessage(cause);
  }
}

async function linkOutfit() {
  if (!selectedStateVersionId.value || !selectedOutfitVersionId.value) {
    error.value = "请选择状态版本与服装版本";
    return;
  }
  saving.value = true;
  try {
    await studioApi.linkCharacterStateOutfit(
      selectedStateVersionId.value,
      projectId.value,
      selectedOutfitVersionId.value,
    );
    stateOutfits.value = await studioApi.listCharacterStateOutfits(
      selectedStateVersionId.value,
      projectId.value,
    );
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function chooseStateVersion() {
  if (!selectedStateVersionId.value) {
    stateOutfits.value = [];
    return;
  }
  stateOutfits.value = await studioApi.listCharacterStateOutfits(
    selectedStateVersionId.value,
    projectId.value,
  );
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
      eyebrow="Asset continuity"
      :title="asset?.name || '资产版本'"
      :description="`${typeLabel}稳定身份、不可变版本、造型与角色连续性。`"
    >
      <template #actions>
        <RouterLink
          v-if="asset"
          class="button-secondary"
          :to="{
            name:
              asset.asset_type === 'scene'
                ? 'project-scenes'
                : asset.asset_type === 'prop'
                  ? 'project-props'
                  : 'project-characters',
            params: { projectId },
          }"
        >
          返回{{ typeLabel }}列表
        </RouterLink>
      </template>
    </StudioPageHeader>

    <div v-if="error" class="inline-alert inline-alert--error" role="alert">
      <span>{{ error }}</span>
      <button type="button" @click="error = ''">关闭</button>
    </div>
    <StatePanel v-if="loading" kind="loading" title="正在读取资产版本" />

    <div v-else-if="asset" class="asset-detail-layout">
      <section class="asset-summary-panel">
        <div>
          <span class="status-pill" :data-status="asset.status">
            {{ ASSET_STATUS_LABELS[asset.status] }}
          </span>
          <p class="eyebrow">{{ typeLabel }} · {{ asset.asset_type }}</p>
          <h2>{{ asset.name }}</h2>
          <p>{{ asset.summary || "尚未填写一句话简介。" }}</p>
        </div>
        <dl>
          <div>
            <dt>当前版本</dt>
            <dd>v{{ asset.current_version_no ?? "legacy" }}</dd>
          </div>
          <div>
            <dt>容器修订</dt>
            <dd>{{ asset.revision }}</dd>
          </div>
          <div>
            <dt>来源状态</dt>
            <dd>{{ asset.legacy ? "legacy 回退" : "current 版本" }}</dd>
          </div>
          <div>
            <dt>集使用</dt>
            <dd>{{ asset.episodes.length }}</dd>
          </div>
        </dl>
        <code v-if="asset.content_digest">digest {{ asset.content_digest.slice(0, 16) }}</code>
      </section>

      <section class="asset-panel">
        <header>
          <div>
            <p class="eyebrow">Immutable version</p>
            <h2>保存新版本</h2>
          </div>
          <span>保存后成为 current 快照</span>
        </header>
        <form class="studio-form" @submit.prevent="saveAssetVersion">
          <label class="field">
            <span>版本名称 *</span>
            <input v-model="assetVersionForm.display_name" required maxlength="160" />
          </label>
          <label class="field">
            <span>状态</span>
            <select v-model="assetVersionForm.status">
              <option v-for="(label, value) in ASSET_STATUS_LABELS" :key="value" :value="value">
                {{ label }}
              </option>
            </select>
          </label>
          <label class="field field--full">
            <span>别名摘要</span>
            <input v-model="assetVersionForm.alias_summary" maxlength="1000" />
          </label>
          <label class="field field--full">
            <span>一句话简介</span>
            <textarea v-model="assetVersionForm.summary" rows="2" />
          </label>
          <label class="field field--full">
            <span>完整描述</span>
            <textarea v-model="assetVersionForm.description" rows="3" />
          </label>

          <template v-if="asset.asset_type === 'character'">
            <label class="field"
              ><span>性别</span><input v-model="assetVersionForm.gender"
            /></label>
            <label class="field">
              <span>年龄描述</span><input v-model="assetVersionForm.age_description" />
            </label>
            <label class="field">
              <span>角色定位</span><input v-model="assetVersionForm.role" />
            </label>
            <label class="field field--full">
              <span>外貌描述</span><textarea v-model="assetVersionForm.appearance" rows="3" />
            </label>
            <label class="field field--full">
              <span>性格</span><textarea v-model="assetVersionForm.personality" rows="2" />
            </label>
            <label class="field field--full">
              <span>背景</span><textarea v-model="assetVersionForm.background" rows="3" />
            </label>
          </template>

          <template v-else-if="asset.asset_type === 'scene'">
            <label class="field">
              <span>场景类型</span><input v-model="assetVersionForm.scene_type" />
            </label>
            <label class="field">
              <span>地点</span><input v-model="assetVersionForm.location" />
            </label>
            <label class="field">
              <span>时间氛围</span><input v-model="assetVersionForm.time_atmosphere" />
            </label>
            <label class="field field--full">
              <span>光线氛围</span
              ><textarea v-model="assetVersionForm.lighting_atmosphere" rows="2" />
            </label>
            <label class="field field--full">
              <span>空间与风格</span
              ><textarea v-model="assetVersionForm.style_description" rows="3" />
            </label>
          </template>

          <template v-else>
            <label class="field">
              <span>道具类型</span><input v-model="assetVersionForm.prop_type" />
            </label>
            <label class="field">
              <span>使用状态</span><input v-model="assetVersionForm.usage_status" />
            </label>
            <label class="field field--full">
              <span>外观</span><textarea v-model="assetVersionForm.prop_appearance" rows="3" />
            </label>
          </template>

          <div class="form-actions field--full">
            <button class="button-primary" type="submit" :disabled="saving">
              {{ saving ? "保存中…" : "保存新版本并激活" }}
            </button>
          </div>
        </form>
      </section>

      <section class="asset-panel">
        <header>
          <div>
            <p class="eyebrow">History</p>
            <h2>版本历史</h2>
          </div>
          <span>{{ versions.length }} 个不可变版本</span>
        </header>
        <article v-for="version in versions" :key="version.id" class="asset-version-row">
          <div>
            <strong>v{{ version.version_no }} · {{ version.display_name }}</strong>
            <small>{{ formatDate(version.created_at) }} · {{ version.created_by }}</small>
            <p>{{ version.summary || version.description || "无摘要" }}</p>
          </div>
          <div class="asset-version-row__actions">
            <span v-if="version.id === asset.current_version_id">当前</span>
            <button v-else class="text-button" type="button" @click="activateVersion(version)">
              激活
            </button>
          </div>
        </article>
      </section>

      <section class="asset-panel">
        <header>
          <h2>别名</h2>
          <span>NFC + trim + casefold 唯一</span>
        </header>
        <div class="inline-form">
          <input v-model="aliasText" placeholder="输入别名" maxlength="240" />
          <button class="button-secondary" type="button" :disabled="saving" @click="createAlias">
            创建别名
          </button>
        </div>
        <div class="tag-row">
          <span v-for="alias in aliases" :key="alias.id">
            {{ alias.alias }}
            <button type="button" aria-label="删除别名" @click="deleteAlias(alias)">×</button>
          </span>
        </div>
        <p v-if="aliasPreview" class="helper-copy">
          旧文本：{{ aliasPreview.candidates.join(" / ") || "无" }}。{{ aliasPreview.note }}
        </p>
      </section>

      <section class="asset-panel">
        <header>
          <h2>参考媒体</h2>
          <span>绑定当前版本快照</span>
        </header>
        <div class="inline-form">
          <select v-model="selectedMediaId">
            <option value="">选择素材</option>
            <option v-for="item in media" :key="item.id" :value="item.id">
              {{ item.display_name }} · {{ item.media_kind }}
            </option>
          </select>
          <select v-model="selectedMediaRole">
            <option value="REFERENCE">参考</option>
            <option value="MODEL_SHEET">模型表</option>
            <option value="MULTI_ANGLE">多角度</option>
            <option value="VOICE">声音</option>
            <option value="GENERATED_LOOK">生成造型</option>
          </select>
          <button class="button-secondary" type="button" :disabled="saving" @click="attachMedia">
            关联为版本快照
          </button>
        </div>
        <div v-if="currentVersion?.media_bindings.length" class="reference-list">
          <a
            v-for="binding in currentVersion.media_bindings"
            :key="binding.id"
            :href="binding.content_url"
            target="_blank"
            rel="noreferrer"
          >
            {{ binding.display_name }} · {{ binding.role }}
          </a>
          <button
            v-for="binding in currentVersion.media_bindings"
            :key="`remove-${binding.id}`"
            class="text-button"
            type="button"
            @click="removeMedia(binding)"
          >
            移除 {{ binding.display_name }}
          </button>
        </div>
        <p v-else class="empty-copy">当前版本尚无参考媒体。</p>
      </section>

      <section class="asset-panel asset-panel--wide">
        <header>
          <div>
            <p class="eyebrow">Variants</p>
            <h2>造型与衍生版本</h2>
          </div>
          <span>共享稳定 Asset ID</span>
        </header>
        <form class="inline-form" @submit.prevent="createVariant">
          <select v-model="newVariantType">
            <option value="COSTUME">服装造型</option>
            <option value="AGE">年龄</option>
            <option value="INJURY">伤势</option>
            <option value="WEATHER">天气</option>
            <option value="STATE">状态</option>
            <option value="PRODUCT_CONFIGURATION">产品配置</option>
          </select>
          <input v-model="newVariantName" placeholder="Variant 名称" required />
          <button class="button-secondary" type="submit" :disabled="saving">创建 Variant</button>
        </form>
        <div class="asset-split">
          <div class="asset-list-column">
            <button
              v-for="variant in variants"
              :key="variant.id"
              type="button"
              :class="{ active: selectedVariant?.id === variant.id }"
              @click="selectVariant(variant)"
            >
              <strong>{{ variant.name }}</strong>
              <small>{{ variant.variant_type }} · {{ variant.status }}</small>
            </button>
            <p v-if="!variants.length" class="empty-copy">尚未创建 Variant。</p>
          </div>
          <form v-if="selectedVariant" class="studio-form" @submit.prevent="saveVariantVersion">
            <label class="field">
              <span>版本显示名</span><input v-model="variantForm.display_name" required />
            </label>
            <label class="field"> <span>属性 Schema</span><input value="v1" disabled /> </label>
            <label class="field field--full">
              <span>描述</span><textarea v-model="variantForm.description" rows="2" />
            </label>
            <label class="field field--full">
              <span>扩展属性 JSON（≤16 KB）</span>
              <textarea v-model="variantForm.attributesText" rows="5" />
            </label>
            <div class="form-actions field--full">
              <button class="button-primary" type="submit" :disabled="saving">
                保存 Variant 版本
              </button>
            </div>
            <div class="field--full">
              <p v-if="selectedVariantCurrentVersion" class="helper-copy">
                来源 AssetVersion：v{{ selectedVariantCurrentVersion.source_asset_version_no }} ·
                {{ selectedVariantCurrentVersion.source_asset_version_id }}
              </p>
              <article v-for="version in variantVersions" :key="version.id" class="compact-version">
                <span>v{{ version.version_no }} · {{ version.display_name }}</span>
                <span v-if="version.id === selectedVariant.current_version_id">当前</span>
                <button
                  v-else
                  class="text-button"
                  type="button"
                  @click="activateVariantVersion(version)"
                >
                  激活
                </button>
              </article>
            </div>
            <div v-if="selectedVariantCurrentVersion" class="variant-media field--full">
              <div>
                <h3>VariantVersion 参考媒体</h3>
                <p class="helper-copy">
                  媒体变化会创建新的 VariantVersion，并重新计算完整媒体快照摘要。
                </p>
              </div>
              <div class="inline-form">
                <select v-model="selectedVariantMediaId">
                  <option value="">选择素材</option>
                  <option v-for="item in media" :key="item.id" :value="item.id">
                    {{ item.display_name }} · {{ item.media_kind }}
                  </option>
                </select>
                <select v-model="selectedVariantMediaRole">
                  <option value="REFERENCE">参考</option>
                  <option value="MODEL_SHEET">模型表</option>
                  <option value="MULTI_ANGLE">多角度</option>
                  <option value="GENERATED_LOOK">生成造型</option>
                </select>
                <button
                  class="button-secondary"
                  type="button"
                  :disabled="saving"
                  @click="attachVariantMedia"
                >
                  关联 Variant 媒体
                </button>
              </div>
              <div class="reference-list">
                <a
                  v-for="binding in selectedVariantCurrentVersion.media_bindings"
                  :key="binding.id"
                  :href="binding.content_url"
                  target="_blank"
                  rel="noreferrer"
                >
                  {{ binding.display_name }} · {{ binding.role }}
                </a>
                <button
                  v-for="binding in selectedVariantCurrentVersion.media_bindings"
                  :key="`remove-${binding.id}`"
                  class="text-button"
                  type="button"
                  @click="removeVariantMedia(binding)"
                >
                  移除 {{ binding.display_name }}
                </button>
              </div>
              <p v-if="!selectedVariantCurrentVersion.media_bindings.length" class="empty-copy">
                当前 VariantVersion 尚无参考媒体。
              </p>
            </div>
          </form>
        </div>
      </section>

      <section v-if="asset.asset_type === 'character'" class="asset-panel asset-panel--wide">
        <header>
          <div>
            <p class="eyebrow">Continuity</p>
            <h2>Character State 与 Outfit</h2>
          </div>
          <span>同一角色连续性版本</span>
        </header>
        <div class="asset-split">
          <div class="asset-list-column">
            <form class="inline-form" @submit.prevent="createState">
              <input v-model="newStateName" placeholder="状态名称" required />
              <button class="button-secondary" type="submit">创建 State</button>
            </form>
            <button
              v-for="state in states"
              :key="state.id"
              type="button"
              :class="{ active: selectedState?.id === state.id }"
              @click="selectState(state)"
            >
              <strong>{{ state.name }}</strong>
              <small>修订 {{ state.revision }}</small>
            </button>
            <p v-if="!states.length" class="empty-copy">尚未创建角色状态。</p>
          </div>
          <form v-if="selectedState" class="studio-form" @submit.prevent="saveStateVersion">
            <label class="field"
              ><span>年龄语境</span><input v-model="stateForm.age_description"
            /></label>
            <label class="field"><span>伤势</span><input v-model="stateForm.injury_state" /></label>
            <label class="field field--full"
              ><span>情绪</span><textarea v-model="stateForm.emotion_state" rows="2" />
            </label>
            <label class="field field--full"
              ><span>知情状态</span><textarea v-model="stateForm.knowledge_state" rows="2" />
            </label>
            <label class="field field--full"
              ><span>身体状态</span><textarea v-model="stateForm.physical_state" rows="2" />
            </label>
            <label class="field field--full"
              ><span>变化原因</span><textarea v-model="stateForm.reason" rows="2" />
            </label>
            <div class="form-actions field--full">
              <button class="button-primary" type="submit" :disabled="saving">
                保存 State 版本
              </button>
            </div>
            <div class="field--full">
              <article v-for="version in stateVersions" :key="version.id" class="compact-version">
                <span>v{{ version.version_no }} · {{ version.reason || "未填写原因" }}</span>
                <span v-if="version.id === selectedState.current_version_id">当前</span>
                <button
                  v-else
                  class="text-button"
                  type="button"
                  @click="activateStateVersion(version)"
                >
                  激活
                </button>
              </article>
            </div>
          </form>
        </div>

        <div class="asset-split">
          <div class="asset-list-column">
            <form class="inline-form" @submit.prevent="createOutfit">
              <input v-model="newOutfitName" placeholder="服装名称" required />
              <button class="button-secondary" type="submit">创建 Outfit</button>
            </form>
            <button
              v-for="outfit in outfits"
              :key="outfit.id"
              type="button"
              :class="{ active: selectedOutfit?.id === outfit.id }"
              @click="selectOutfit(outfit)"
            >
              <strong>{{ outfit.name }}</strong>
              <small>修订 {{ outfit.revision }}</small>
            </button>
            <p v-if="!outfits.length" class="empty-copy">尚未创建服装。</p>
          </div>
          <form v-if="selectedOutfit" class="studio-form" @submit.prevent="saveOutfitVersion">
            <label class="field">
              <span>服装显示名</span><input v-model="outfitForm.display_name" required />
            </label>
            <label class="field">
              <span>可选 Variant 版本</span>
              <select v-model="outfitForm.asset_variant_version_id">
                <option value="">不绑定 Variant</option>
                <option v-for="version in variantVersions" :key="version.id" :value="version.id">
                  v{{ version.version_no }} · {{ version.display_name }}
                </option>
              </select>
            </label>
            <label class="field field--full">
              <span>描述</span><textarea v-model="outfitForm.description" rows="2" />
            </label>
            <div class="form-actions field--full">
              <button class="button-primary" type="submit" :disabled="saving">
                保存 Outfit 版本
              </button>
            </div>
            <div class="field--full">
              <article v-for="version in outfitVersions" :key="version.id" class="compact-version">
                <span>v{{ version.version_no }} · {{ version.display_name }}</span>
                <span v-if="version.id === selectedOutfit.current_version_id">当前</span>
                <button
                  v-else
                  class="text-button"
                  type="button"
                  @click="activateOutfitVersion(version)"
                >
                  激活
                </button>
              </article>
            </div>
          </form>
        </div>

        <div class="continuity-link-panel">
          <label class="field">
            <span>状态版本</span>
            <select v-model="selectedStateVersionId" @change="chooseStateVersion">
              <option v-for="version in stateVersions" :key="version.id" :value="version.id">
                v{{ version.version_no }} · {{ version.reason || "未填写原因" }}
              </option>
            </select>
          </label>
          <label class="field">
            <span>服装版本</span>
            <select v-model="selectedOutfitVersionId">
              <option v-for="version in outfitVersions" :key="version.id" :value="version.id">
                v{{ version.version_no }} · {{ version.display_name }}
              </option>
            </select>
          </label>
          <button class="button-secondary" type="button" :disabled="saving" @click="linkOutfit">
            关联状态与服装
          </button>
          <div class="tag-row field--full">
            <span v-for="link in stateOutfits" :key="link.id">
              {{ link.outfit_display_name }} · {{ link.role }}
            </span>
            <p v-if="!stateOutfits.length" class="empty-copy">该状态版本尚未关联服装。</p>
          </div>
        </div>
      </section>
    </div>
  </section>
</template>

<style scoped>
.asset-detail-layout {
  display: grid;
  grid-template-columns: minmax(280px, 0.85fr) minmax(0, 1.15fr);
  gap: 16px;
}
.asset-summary-panel,
.asset-panel {
  min-width: 0;
  padding: 18px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  background: var(--color-surface-raised);
}
.asset-summary-panel {
  align-self: start;
  position: sticky;
  top: 16px;
}
.asset-summary-panel h2,
.asset-panel h2 {
  margin: 6px 0 10px;
}
.asset-summary-panel dl {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  margin: 18px 0;
}
.asset-summary-panel dl div {
  padding: 10px;
  border-radius: var(--radius-md);
  background: var(--color-bg-deep);
}
.asset-summary-panel dt {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}
.asset-summary-panel dd {
  margin: 4px 0 0;
  font-weight: 600;
}
.asset-summary-panel code {
  color: var(--color-text-tertiary);
  word-break: break-all;
}
.asset-panel > header {
  display: flex;
  align-items: start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}
.asset-panel--wide {
  grid-column: 1 / -1;
}
.asset-version-row {
  display: flex;
  align-items: start;
  justify-content: space-between;
  gap: 14px;
  padding: 12px 0;
  border-bottom: 1px solid var(--color-border-subtle);
}
.asset-version-row p {
  margin: 6px 0 0;
  color: var(--color-text-secondary);
}
.asset-version-row small,
.compact-version small {
  color: var(--color-text-tertiary);
}
.asset-version-row__actions {
  flex: 0 0 auto;
}
.asset-split {
  display: grid;
  grid-template-columns: minmax(220px, 0.72fr) minmax(0, 1fr);
  gap: 16px;
  margin-top: 14px;
}
.asset-list-column {
  display: grid;
  align-content: start;
  gap: 8px;
}
.asset-list-column > button {
  display: grid;
  gap: 4px;
  padding: 10px 12px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  text-align: left;
  background: var(--color-bg-deep);
}
.asset-list-column > button.active {
  border-color: var(--color-action-primary);
}
.reference-list {
  display: grid;
  gap: 8px;
  margin-top: 14px;
}
.variant-media {
  display: grid;
  gap: 10px;
  margin-top: 12px;
  padding-top: 14px;
  border-top: 1px solid var(--color-border-subtle);
}
.variant-media h3 {
  margin: 0;
}
.reference-list a {
  color: var(--color-action-primary-hover);
}
.tag-row span button {
  margin-left: 4px;
  padding: 0 4px;
  color: var(--color-text-tertiary);
}
.compact-version {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 0;
  border-bottom: 1px solid var(--color-border-subtle);
}
.continuity-link-panel {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) auto;
  align-items: end;
  gap: 10px;
  margin-top: 18px;
  padding-top: 18px;
  border-top: 1px solid var(--color-border-subtle);
}
.continuity-link-panel .field--full {
  grid-column: 1 / -1;
}
@media (max-width: 960px) {
  .asset-detail-layout,
  .asset-split,
  .continuity-link-panel {
    grid-template-columns: 1fr;
  }
  .asset-summary-panel {
    position: static;
  }
}
</style>
