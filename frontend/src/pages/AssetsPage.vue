<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import { useRoute } from "vue-router";

import AppDialog from "../features/studio/components/AppDialog.vue";
import ProjectTabs from "../features/studio/components/ProjectTabs.vue";
import StatePanel from "../features/studio/components/StatePanel.vue";
import StudioPageHeader from "../features/studio/components/StudioPageHeader.vue";
import { studioApi } from "../features/studio/api";
import { errorMessage } from "../features/studio/format";
import type {
  AssetInput,
  AssetType,
  MediaAsset,
  Project,
  StudioAsset,
} from "../features/studio/types";
import { ASSET_STATUS_LABELS, ASSET_TYPE_LABELS } from "../features/studio/types";

const route = useRoute();
const projectId = computed(() => String(route.params.projectId ?? ""));
const assetType = computed<AssetType>(() => {
  if (route.name === "project-scenes") return "scene";
  if (route.name === "project-props") return "prop";
  return "character";
});
const typeLabel = computed(() => ASSET_TYPE_LABELS[assetType.value]);
const project = ref<Project | null>(null);
const assets = ref<StudioAsset[]>([]);
const media = ref<MediaAsset[]>([]);
const loading = ref(true);
const saving = ref(false);
const error = ref("");
const formOpen = ref(false);
const deleteOpen = ref(false);
const editing = ref<StudioAsset | null>(null);

const blankForm = (): AssetInput => ({
  asset_type: assetType.value,
  name: "",
  aliases: "",
  summary: "",
  description: "",
  status: "draft",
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
  reference_media_id: null,
});

const form = reactive<AssetInput>(blankForm());

async function load() {
  loading.value = true;
  error.value = "";
  try {
    const [projectData, assetData, mediaData] = await Promise.all([
      studioApi.getProject(projectId.value),
      studioApi.listAssets(projectId.value, assetType.value),
      studioApi.listMedia(projectId.value),
    ]);
    project.value = projectData;
    assets.value = assetData.items;
    media.value = mediaData.items;
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    loading.value = false;
  }
}

function openCreate() {
  editing.value = null;
  Object.assign(form, blankForm(), { asset_type: assetType.value });
  formOpen.value = true;
}

function openEdit(asset: StudioAsset) {
  editing.value = asset;
  Object.assign(form, {
    asset_type: asset.asset_type,
    name: asset.name,
    aliases: asset.aliases,
    summary: asset.summary,
    description: asset.description,
    status: asset.status,
    gender: asset.gender,
    age_description: asset.age_description,
    personality: asset.personality,
    appearance: asset.appearance,
    background: asset.background,
    role: asset.role,
    scene_type: asset.scene_type,
    location: asset.location,
    time_atmosphere: asset.time_atmosphere,
    lighting_atmosphere: asset.lighting_atmosphere,
    style_description: asset.style_description,
    prop_type: asset.prop_type,
    prop_appearance: asset.prop_appearance,
    usage_status: asset.usage_status,
    reference_media_id: asset.reference_media[0]?.media_id ?? null,
  } satisfies AssetInput);
  formOpen.value = true;
}

async function saveAsset() {
  if (!form.name.trim()) {
    error.value = `${typeLabel.value}名称不能为空`;
    return;
  }
  saving.value = true;
  error.value = "";
  try {
    if (editing.value) {
      const updated = await studioApi.updateAsset(editing.value.id, form);
      const index = assets.value.findIndex((asset) => asset.id === updated.id);
      if (index >= 0) assets.value[index] = updated;
    } else {
      const created = await studioApi.createAsset(projectId.value, form);
      assets.value.unshift(created);
    }
    formOpen.value = false;
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function deleteAsset() {
  if (!editing.value) return;
  saving.value = true;
  try {
    await studioApi.deleteAsset(editing.value.id);
    assets.value = assets.value.filter((asset) => asset.id !== editing.value?.id);
    deleteOpen.value = false;
    formOpen.value = false;
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

function displayDescription(asset: StudioAsset): string {
  if (asset.asset_type === "character") {
    return asset.appearance || asset.personality || asset.summary;
  }
  if (asset.asset_type === "scene") {
    return asset.style_description || asset.location || asset.summary;
  }
  return asset.prop_appearance || asset.usage_status || asset.summary;
}

watch(
  () => route.name,
  () => void load(),
);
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
      eyebrow="Asset library"
      :title="`${typeLabel}管理`"
      :description="
        assetType === 'character'
          ? '维护角色身份、外貌、性格和参考图，为后续角色一致性生成做准备。'
          : assetType === 'scene'
            ? '记录地点、时间、光线和视觉风格，供多个分集复用。'
            : '记录道具外观、类型和使用状态，保持跨镜头连续性。'
      "
    >
      <template #actions>
        <button class="button-primary" type="button" :disabled="loading" @click="openCreate">
          新增{{ typeLabel }}
        </button>
      </template>
    </StudioPageHeader>

    <div v-if="error" class="inline-alert inline-alert--error" role="alert">
      <span>{{ error }}</span>
      <button type="button" @click="error = ''">关闭</button>
    </div>
    <StatePanel v-if="loading" kind="loading" :title="`正在读取${typeLabel}`" />
    <StatePanel
      v-else-if="!assets.length"
      :title="`还没有${typeLabel}资产`"
      :message="`创建${typeLabel}后，可在分集工作台中建立使用关联。`"
    >
      <button class="button-primary" type="button" @click="openCreate">
        创建第一个{{ typeLabel }}
      </button>
    </StatePanel>

    <div v-else class="asset-card-grid">
      <article v-for="asset in assets" :key="asset.id" class="asset-card">
        <div class="asset-card__visual">
          <img
            v-if="asset.reference_media[0] && asset.reference_media[0].media_kind === 'image'"
            :src="asset.reference_media[0].content_url"
            :alt="asset.name"
          />
          <div v-else class="asset-monogram">{{ asset.name.slice(0, 2) }}</div>
          <span class="status-pill" :data-status="asset.status">
            {{ ASSET_STATUS_LABELS[asset.status] }}
          </span>
        </div>
        <div class="asset-card__body">
          <p class="eyebrow">{{ typeLabel }} · {{ asset.episodes.length }} 集使用</p>
          <h2>{{ asset.name }}</h2>
          <p v-if="asset.aliases"><strong>别名：</strong>{{ asset.aliases }}</p>
          <p>{{ displayDescription(asset) || "尚未填写详细描述。" }}</p>
          <div v-if="asset.episodes.length" class="tag-row">
            <span v-for="episode in asset.episodes.slice(0, 4)" :key="episode.episode_id">
              EP{{ String(episode.episode_no).padStart(2, "0") }} {{ episode.title }}
            </span>
          </div>
          <div class="asset-card__actions">
            <RouterLink
              class="text-button"
              :to="{
                name: 'project-asset-detail',
                params: { projectId, assetId: asset.id },
              }"
            >
              打开资产版本 →
            </RouterLink>
            <button class="text-button" type="button" @click="openEdit(asset)">
              编辑档案（生成新版本）
            </button>
          </div>
        </div>
      </article>
    </div>

    <AppDialog
      :open="formOpen"
      :title="editing ? `编辑${typeLabel} · ${editing.name}` : `新增${typeLabel}`"
      description="结构化字段会独立保存到数据库，便于后续查询和生成任务引用。"
      :wide="true"
      @close="formOpen = false"
    >
      <form class="studio-form" @submit.prevent="saveAsset">
        <label class="field">
          <span>名称 *</span>
          <input v-model="form.name" required maxlength="160" />
        </label>
        <label class="field">
          <span>状态</span>
          <select v-model="form.status">
            <option v-for="(label, value) in ASSET_STATUS_LABELS" :key="value" :value="value">
              {{ label }}
            </option>
          </select>
        </label>
        <label class="field field--full">
          <span>别名</span>
          <input v-model="form.aliases" maxlength="1000" placeholder="多个别名可用逗号分隔" />
        </label>
        <label class="field field--full">
          <span>一句话简介</span>
          <textarea v-model="form.summary" rows="2" maxlength="20000" />
        </label>

        <template v-if="assetType === 'character'">
          <label class="field">
            <span>性别</span>
            <input v-model="form.gender" maxlength="60" />
          </label>
          <label class="field">
            <span>年龄描述</span>
            <input v-model="form.age_description" maxlength="120" placeholder="25 岁左右" />
          </label>
          <label class="field">
            <span>角色定位</span>
            <input v-model="form.role" maxlength="120" placeholder="主角 / 反派 / 配角" />
          </label>
          <label class="field">
            <span>参考图片</span>
            <select v-model="form.reference_media_id">
              <option :value="null">暂不关联</option>
              <option
                v-for="item in media.filter((entry) => entry.media_kind === 'image')"
                :key="item.id"
                :value="item.id"
              >
                {{ item.display_name }}
              </option>
            </select>
          </label>
          <label class="field field--full">
            <span>外貌描述</span>
            <textarea v-model="form.appearance" rows="4" maxlength="20000" />
          </label>
          <label class="field field--full">
            <span>性格与表演特征</span>
            <textarea v-model="form.personality" rows="3" maxlength="10000" />
          </label>
          <label class="field field--full">
            <span>人物背景</span>
            <textarea v-model="form.background" rows="4" maxlength="20000" />
          </label>
        </template>

        <template v-else-if="assetType === 'scene'">
          <label class="field">
            <span>场景类型</span>
            <input v-model="form.scene_type" maxlength="80" placeholder="室内 / 室外 / 特殊空间" />
          </label>
          <label class="field">
            <span>地点</span>
            <input v-model="form.location" maxlength="160" />
          </label>
          <label class="field">
            <span>时间氛围</span>
            <input
              v-model="form.time_atmosphere"
              maxlength="160"
              placeholder="清晨 / 雨夜 / 黄昏"
            />
          </label>
          <label class="field">
            <span>参考图片</span>
            <select v-model="form.reference_media_id">
              <option :value="null">暂不关联</option>
              <option
                v-for="item in media.filter((entry) => entry.media_kind === 'image')"
                :key="item.id"
                :value="item.id"
              >
                {{ item.display_name }}
              </option>
            </select>
          </label>
          <label class="field field--full">
            <span>光线氛围</span>
            <textarea v-model="form.lighting_atmosphere" rows="3" maxlength="10000" />
          </label>
          <label class="field field--full">
            <span>风格与空间描述</span>
            <textarea v-model="form.style_description" rows="5" maxlength="20000" />
          </label>
        </template>

        <template v-else>
          <label class="field">
            <span>道具类型</span>
            <input v-model="form.prop_type" maxlength="80" placeholder="随身物品 / 关键线索" />
          </label>
          <label class="field">
            <span>使用状态</span>
            <input
              v-model="form.usage_status"
              maxlength="80"
              placeholder="待出现 / 已使用 / 已损毁"
            />
          </label>
          <label class="field field--full">
            <span>参考图片</span>
            <select v-model="form.reference_media_id">
              <option :value="null">暂不关联</option>
              <option
                v-for="item in media.filter((entry) => entry.media_kind === 'image')"
                :key="item.id"
                :value="item.id"
              >
                {{ item.display_name }}
              </option>
            </select>
          </label>
          <label class="field field--full">
            <span>外观描述</span>
            <textarea v-model="form.prop_appearance" rows="5" maxlength="20000" />
          </label>
        </template>

        <label class="field field--full">
          <span>补充描述</span>
          <textarea v-model="form.description" rows="4" maxlength="50000" />
        </label>

        <div v-if="editing && editing.reference_media.length" class="reference-strip field--full">
          <span>已关联参考素材</span>
          <div>
            <a
              v-for="reference in editing.reference_media"
              :key="`${reference.media_id}-${reference.role}`"
              :href="reference.content_url"
              target="_blank"
              rel="noreferrer"
            >
              {{ reference.display_name }} · {{ reference.role }}
            </a>
          </div>
        </div>

        <div class="form-actions form-actions--split">
          <button
            v-if="editing"
            class="button-danger-ghost"
            type="button"
            @click="deleteOpen = true"
          >
            删除{{ typeLabel }}
          </button>
          <div>
            <button class="button-secondary" type="button" @click="formOpen = false">取消</button>
            <button class="button-primary" type="submit" :disabled="saving">
              {{ saving ? "保存中…" : "保存档案" }}
            </button>
          </div>
        </div>
      </form>
    </AppDialog>

    <AppDialog :open="deleteOpen" :title="`删除${typeLabel}？`" @close="deleteOpen = false">
      <div class="danger-confirm">
        <p>
          确认删除 <strong>{{ editing?.name }}</strong> 吗？已建立的分集关联将不再显示该资产。
        </p>
        <div class="form-actions">
          <button class="button-secondary" type="button" @click="deleteOpen = false">取消</button>
          <button class="button-danger" type="button" :disabled="saving" @click="deleteAsset">
            确认删除
          </button>
        </div>
      </div>
    </AppDialog>
  </section>
</template>
