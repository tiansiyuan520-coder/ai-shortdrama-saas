<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { useRoute } from "vue-router";

import AppDialog from "../features/studio/components/AppDialog.vue";
import ProjectTabs from "../features/studio/components/ProjectTabs.vue";
import StatePanel from "../features/studio/components/StatePanel.vue";
import StudioPageHeader from "../features/studio/components/StudioPageHeader.vue";
import { studioApi } from "../features/studio/api";
import { errorMessage } from "../features/studio/format";
import { API_BASE_URL } from "../shared/api/client";
import type { Episode, MediaAsset, StudioAsset } from "../features/studio/types";
import { professionalApi } from "../features/professional/api";
import type {
  ProductionProfile,
  ProfessionalKind,
  ProfessionalStable,
  ProfessionalVersion,
  StyleBible,
} from "../features/professional/types";

const route = useRoute();
const projectId = computed(() => String(route.params.projectId ?? ""));
const loading = ref(true);
const saving = ref(false);
const error = ref("");
const profile = ref<ProductionProfile | null>(null);
const assets = ref<StudioAsset[]>([]);
const episodes = ref<Episode[]>([]);
const media = ref<MediaAsset[]>([]);
const styleBible = ref<StyleBible | null>(null);
const styleVersions = ref<ProfessionalVersion[]>([]);
const collections = reactive<Record<ProfessionalKind, ProfessionalStable[]>>({
  "live-character-profile": [],
  wardrobe: [],
  "live-scene-profile": [],
  "camera-setup": [],
  "performance-note": [],
  "anime-character-design": [],
  expression: [],
  pose: [],
  action: [],
  "anime-costume-design": [],
  "anime-scene-design": [],
  "anime-prop-design": [],
  timeline: [],
  "motion-panel": [],
});
const histories = reactive<Record<string, ProfessionalVersion[]>>({});

const liveKinds: ProfessionalKind[] = [
  "live-character-profile",
  "wardrobe",
  "live-scene-profile",
  "camera-setup",
  "performance-note",
];
const animeKinds: ProfessionalKind[] = [
  "anime-character-design",
  "expression",
  "pose",
  "action",
  "anime-costume-design",
  "anime-scene-design",
  "anime-prop-design",
  "timeline",
];
const visibleKinds = computed(() => {
  if (profile.value?.production_type === "LIVE_ACTION") return liveKinds;
  if (profile.value?.production_type === "ANIME_2D") return animeKinds;
  if (profile.value?.production_type === "MOTION_COMIC") {
    return ["motion-panel"] as ProfessionalKind[];
  }
  return [] as ProfessionalKind[];
});

const labels: Record<ProfessionalKind, string> = {
  "live-character-profile": "角色表演档案",
  wardrobe: "服装与造型制作",
  "live-scene-profile": "场景制作档案",
  "camera-setup": "摄影机 Setup",
  "performance-note": "表演笔记",
  "anime-character-design": "角色设计",
  expression: "表情",
  pose: "姿势",
  action: "动作与关键帧",
  "anime-costume-design": "2D 服装设计",
  "anime-scene-design": "2D 场景设计",
  "anime-prop-design": "2D 道具设计",
  timeline: "动画 Timeline",
  "motion-panel": "动态漫 Panel",
};

const descriptions: Record<ProfessionalKind, string> = {
  "live-character-profile": "表演基调、声音、妆发、授权提示与版本快照。",
  wardrobe: "连续性、换装条件、污损雨雪状态和造型引用。",
  "live-scene-profile": "实景/棚拍方案、美术陈设、布光与拍摄限制。",
  "camera-setup": "景别、角度、镜头、运动、构图和收音要求。",
  "performance-note": "动作 beat、情绪、台词节奏、视线和走位。",
  "anime-character-design": "绑定角色、Style Bible 和不可变角色设计版本。",
  expression: "表情结构与媒体引用，均绑定角色设计版本。",
  pose: "姿势、四肢与剪影结构，保留完整历史版本。",
  action: "按角色设计版本维护动作和有序关键帧。",
  "anime-costume-design": "复用 Variant/Outfit，记录材质、颜色与褶皱。",
  "anime-scene-design": "透视、构图和独立场景层。",
  "anime-prop-design": "外观、材质、比例与时间连续性。",
  timeline: "轨道与事件为独立行，不执行真实动画。",
  "motion-panel": "动态漫构图、阅读节奏和引用；不生成媒体。",
};

const assetTypeByKind: Partial<Record<ProfessionalKind, "character" | "scene" | "prop">> = {
  "live-character-profile": "character",
  wardrobe: "character",
  "live-scene-profile": "scene",
  "camera-setup": "scene",
  "performance-note": "character",
  "anime-character-design": "character",
  "anime-costume-design": "character",
  "anime-scene-design": "scene",
  "anime-prop-design": "prop",
};

const designChildKinds: ProfessionalKind[] = ["expression", "pose", "action"];

type FormField = {
  key: string;
  label: string;
  type?: "text" | "textarea" | "number" | "select";
  options?: string[];
  placeholder?: string;
};

const versionFields: Record<ProfessionalKind, FormField[]> = {
  "live-character-profile": [
    { key: "performance_tone", label: "表演基调", type: "textarea" },
    { key: "speech_rhythm", label: "说话节奏", type: "textarea" },
    { key: "voice_description", label: "声音描述", type: "textarea" },
    { key: "makeup_hair_description", label: "妆发说明", type: "textarea" },
    {
      key: "portrait_authorization_status",
      label: "肖像授权提示",
      type: "select",
      options: ["UNKNOWN", "NOT_REQUIRED", "PENDING", "APPROVED", "EXPIRED"],
    },
  ],
  wardrobe: [
    { key: "display_name", label: "造型版本名", type: "text" },
    { key: "description", label: "造型说明", type: "textarea" },
    { key: "continuity_note", label: "连续性备注", type: "textarea" },
    { key: "damage_state", label: "污损状态", type: "text" },
    { key: "weather_state", label: "雨雪状态", type: "text" },
  ],
  "live-scene-profile": [
    {
      key: "production_mode",
      label: "制作方式",
      type: "select",
      options: ["REAL_LOCATION", "STUDIO", "EXTERIOR", "VIRTUAL_PRODUCTION"],
    },
    { key: "location", label: "场地", type: "text" },
    { key: "weather", label: "天气", type: "text" },
    { key: "art_direction", label: "美术方案", type: "textarea" },
    { key: "lighting_plan", label: "布光方案", type: "textarea" },
  ],
  "camera-setup": [
    { key: "shot_size", label: "景别", type: "text" },
    { key: "angle", label: "角度", type: "text" },
    { key: "lens_range", label: "镜头焦段", type: "text" },
    { key: "movement", label: "镜头运动", type: "textarea" },
    { key: "composition", label: "构图", type: "textarea" },
    { key: "purpose", label: "用途", type: "text" },
  ],
  "performance-note": [
    { key: "action_beats", label: "动作 Beat", type: "textarea" },
    { key: "emotion", label: "情绪", type: "textarea" },
    { key: "line_rhythm", label: "台词节奏", type: "textarea" },
    { key: "gaze", label: "视线", type: "textarea" },
    { key: "blocking", label: "走位", type: "textarea" },
  ],
  "anime-character-design": [
    { key: "concept", label: "设计概念", type: "textarea" },
    { key: "silhouette", label: "剪影规则", type: "textarea" },
    { key: "proportions", label: "比例", type: "textarea" },
    { key: "line_language", label: "线条语言", type: "textarea" },
    { key: "color_notes", label: "色彩说明", type: "textarea" },
  ],
  expression: [
    { key: "display_name", label: "表情名称", type: "text" },
    { key: "expression_description", label: "表情说明", type: "textarea" },
    { key: "eye_change", label: "眼型变化", type: "textarea" },
    { key: "mouth_change", label: "口型变化", type: "textarea" },
  ],
  pose: [
    { key: "display_name", label: "姿势名称", type: "text" },
    { key: "pose_description", label: "姿势说明", type: "textarea" },
    { key: "body_rotation", label: "身体旋转", type: "textarea" },
    { key: "limb_position", label: "四肢位置", type: "textarea" },
  ],
  action: [
    { key: "display_name", label: "动作名称", type: "text" },
    { key: "action_description", label: "动作说明", type: "textarea" },
    { key: "duration_ms", label: "时长（毫秒）", type: "number" },
    {
      key: "keyframes_json",
      label: "关键帧 JSON（独立行落库）",
      type: "textarea",
      placeholder: '[{"ordinal":0,"relative_time_ms":0,"action_note":"起始"}]',
    },
  ],
  "anime-costume-design": [
    { key: "display_name", label: "服装设计名", type: "text" },
    { key: "variant_version_id", label: "Variant Version ID", type: "text" },
    { key: "outfit_version_id", label: "Outfit Version ID（可选）", type: "text" },
    { key: "description", label: "设计说明", type: "textarea" },
    { key: "color_notes", label: "颜色", type: "textarea" },
    { key: "material_notes", label: "材质", type: "textarea" },
    { key: "fold_notes", label: "褶皱", type: "textarea" },
  ],
  "anime-scene-design": [
    { key: "display_name", label: "场景设计名", type: "text" },
    { key: "perspective", label: "透视", type: "textarea" },
    { key: "color_notes", label: "色彩", type: "textarea" },
    { key: "material_notes", label: "材质", type: "textarea" },
    {
      key: "layers_json",
      label: "场景层 JSON（独立行落库）",
      type: "textarea",
      placeholder: '[{"layer_role":"BACKGROUND","ordinal":0,"description":"背景"}]',
    },
  ],
  "anime-prop-design": [
    { key: "display_name", label: "道具设计名", type: "text" },
    { key: "appearance", label: "外观", type: "textarea" },
    { key: "material_notes", label: "材质", type: "textarea" },
    { key: "color_notes", label: "颜色", type: "textarea" },
    { key: "scale_notes", label: "比例", type: "text" },
  ],
  timeline: [
    { key: "title", label: "时间线标题", type: "text" },
    { key: "duration_ms", label: "总时长（毫秒）", type: "number" },
    { key: "frame_rate", label: "帧率", type: "text", placeholder: "24fps" },
    {
      key: "tracks_json",
      label: "轨道与事件 JSON（独立行落库）",
      type: "textarea",
      placeholder: '[{"track_type":"CHARACTER","name":"角色","ordinal":0,"events":[]}]',
    },
  ],
  "motion-panel": [
    { key: "composition", label: "构图", type: "textarea" },
    { key: "reading_rhythm", label: "阅读节奏", type: "textarea" },
    { key: "enter_direction", label: "进入方向", type: "text" },
    { key: "exit_direction", label: "退出方向", type: "text" },
    { key: "camera_hint", label: "镜头提示", type: "textarea" },
    { key: "subtitle_hint", label: "字幕提示", type: "textarea" },
  ],
};

const stableOpen = ref(false);
const stableKind = ref<ProfessionalKind>("live-character-profile");
const stableForm = reactive({
  name: "",
  asset_id: "",
  design_id: "",
  episode_id: "",
  character_design_id: "",
  panel_order: 0,
});

const versionOpen = ref(false);
const versionStable = ref<ProfessionalStable | null>(null);
const versionKind = ref<ProfessionalKind>("live-character-profile");
const versionForm = reactive<Record<string, string>>({});
const versionMediaId = ref("");
const versionMakeCurrent = ref(true);

const styleOpen = ref(false);
const styleForm = reactive<Record<string, string>>({});

const modelOpen = ref(false);
const modelForm = reactive({
  design_version_id: "",
  title: "",
  description: "",
  views_json: '[{"view_type":"FRONT","ordinal":0,"illustration_note":"正面"}]',
});

const deleteOpen = ref(false);
const deleteTarget = ref<{ kind: ProfessionalKind; stable: ProfessionalStable } | null>(null);

const assetsForStable = computed(() =>
  assets.value.filter((asset) => asset.asset_type === assetTypeByKind[stableKind.value]),
);
const characterAssets = computed(() =>
  assets.value.filter((asset) => asset.asset_type === "character"),
);
const designStables = computed(() => collections["anime-character-design"]);
const designVersions = computed(() =>
  designStables.value.flatMap((design) =>
    (histories[design.id] ?? []).map((version) => ({ design, version })),
  ),
);
const styleCurrent = computed(() => styleBible.value?.current_version_id ?? "");

function defaultVersionValue(field: FormField): string {
  if (field.type === "number") return "0";
  if (field.options?.length) return field.options[0] ?? "";
  if (field.key.endsWith("_json")) {
    return field.key === "tracks_json"
      ? '[{"track_type":"CHARACTER","name":"角色轨道","ordinal":0,"events":[]}]'
      : "[]";
  }
  return "";
}

function initializeVersionForm(kind: ProfessionalKind) {
  for (const key of Object.keys(versionForm)) delete versionForm[key];
  for (const field of versionFields[kind]) versionForm[field.key] = defaultVersionValue(field);
  versionMediaId.value = "";
  versionMakeCurrent.value = true;
}

function initializeStyleForm() {
  for (const key of Object.keys(styleForm)) delete styleForm[key];
  styleForm.line_style = "";
  styleForm.color_palette = "";
  styleForm.shadow_style = "";
  styleForm.background_style = "";
  styleForm.consistency_rules = "";
}

async function load() {
  loading.value = true;
  error.value = "";
  try {
    const [projectProfile, assetData, episodeData, mediaData] = await Promise.all([
      fetch(`${API_BASE_URL}/projects/${projectId.value}/production-profile`).then(
        async (response) => {
          if (!response.ok) throw new Error(`制作配置读取失败（${response.status}）`);
          return (await response.json()) as ProductionProfile;
        },
      ),
      studioApi.listAssets(projectId.value, "character"),
      studioApi.listEpisodes(projectId.value),
      studioApi.listMedia(projectId.value),
    ]);
    profile.value = projectProfile;
    assets.value = assetData.items;
    for (const type of ["scene", "prop"] as const) {
      const response = await studioApi.listAssets(projectId.value, type);
      assets.value.push(...response.items);
    }
    episodes.value = episodeData.items;
    media.value = mediaData.items;

    await Promise.all(
      visibleKinds.value.map(async (kind) => {
        collections[kind] = await professionalApi.listStables(projectId.value, kind);
        await Promise.all(
          collections[kind].map(async (stable) => {
            histories[stable.id] = await professionalApi.listVersions(
              projectId.value,
              kind,
              stable.id,
            );
          }),
        );
      }),
    );

    if (profile.value.production_type === "ANIME_2D") {
      try {
        styleBible.value = await professionalApi.getStyleBible(projectId.value);
        styleVersions.value = styleBible.value
          ? await professionalApi.listStyleVersions(projectId.value)
          : [];
      } catch {
        styleBible.value = null;
        styleVersions.value = [];
      }
    }
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    loading.value = false;
  }
}

function openCreate(kind: ProfessionalKind) {
  stableKind.value = kind;
  stableForm.name = "";
  stableForm.asset_id = "";
  stableForm.design_id = "";
  stableForm.episode_id = "";
  stableForm.character_design_id = "";
  stableForm.panel_order = 0;
  stableOpen.value = true;
}

async function saveStable() {
  if (!stableForm.name.trim()) {
    error.value = "资料名称不能为空";
    return;
  }
  const kind = stableKind.value;
  const assetType = assetTypeByKind[kind];
  if (assetType && !stableForm.asset_id) {
    error.value = "请选择绑定资产";
    return;
  }
  if (designChildKinds.includes(kind) && (!stableForm.asset_id || !stableForm.design_id)) {
    error.value = "表情、姿势和动作必须绑定角色与角色设计";
    return;
  }
  const payload: Record<string, unknown> = { name: stableForm.name.trim() };
  if (assetType) payload.asset_id = stableForm.asset_id;
  if (designChildKinds.includes(kind)) {
    payload.character_asset_id = stableForm.asset_id;
    payload.design_id = stableForm.design_id;
  }
  if (kind === "timeline") {
    payload.episode_id = stableForm.episode_id || null;
    payload.character_design_id = stableForm.character_design_id || null;
  }
  if (kind === "motion-panel") {
    payload.episode_id = stableForm.episode_id || null;
    payload.panel_order = stableForm.panel_order;
  }
  saving.value = true;
  error.value = "";
  try {
    const created = await professionalApi.createStable(projectId.value, kind, payload);
    collections[kind].unshift(created);
    histories[created.id] = [];
    stableOpen.value = false;
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

function openVersion(stable: ProfessionalStable, kind: ProfessionalKind) {
  versionStable.value = stable;
  versionKind.value = kind;
  initializeVersionForm(kind);
  versionOpen.value = true;
}

function parseJsonArray(value: string, key: string): unknown[] {
  const parsed = JSON.parse(value || "[]") as unknown;
  if (!Array.isArray(parsed)) throw new Error(`${key} 必须是 JSON 数组`);
  return parsed;
}

function sourceAssetVersion(stable: ProfessionalStable): string | null {
  const assetId = stable.character_asset_id || stable.scene_asset_id || stable.prop_asset_id;
  return assets.value.find((asset) => asset.id === assetId)?.current_version_id ?? null;
}

function buildVersionPayload(): Record<string, unknown> {
  const stable = versionStable.value;
  if (!stable) throw new Error("未选择专业资料");
  const kind = versionKind.value;
  const payload: Record<string, unknown> = {
    make_current: versionMakeCurrent.value,
    base_revision: stable.revision,
    expected_current_version_id: stable.current_version_id,
  };
  for (const field of versionFields[kind]) {
    const value = versionForm[field.key] ?? "";
    if (field.key.endsWith("_json")) {
      const key = field.key.replace("_json", "");
      payload[key] = parseJsonArray(value, field.label);
    } else if (field.type === "number") {
      payload[field.key] = value === "" ? null : Number(value);
    } else {
      payload[field.key] = value;
    }
  }

  if (kind === "camera-setup") {
    payload.source_scene_asset_version_id = sourceAssetVersion(stable);
  } else if (
    kind === "live-character-profile" ||
    kind === "wardrobe" ||
    kind === "live-scene-profile" ||
    kind === "performance-note" ||
    kind === "anime-character-design" ||
    kind === "anime-costume-design" ||
    kind === "anime-scene-design" ||
    kind === "anime-prop-design"
  ) {
    payload.source_asset_version_id = sourceAssetVersion(stable);
  }
  if (
    kind === "anime-character-design" ||
    kind === "anime-costume-design" ||
    kind === "anime-scene-design" ||
    kind === "anime-prop-design"
  ) {
    payload.style_bible_version_id = styleCurrent.value;
  }
  if (designChildKinds.includes(kind)) {
    const designVersion = histories[stable.design_id ?? ""]?.[0]?.id;
    if (!designVersion) throw new Error("当前角色设计还没有版本，请先保存角色设计版本");
    payload.character_design_version_id = designVersion;
  }
  if (kind === "timeline") {
    payload.episode_id = stable.episode_id;
    payload.character_design_id = stable.character_design_id;
  }
  if (versionMediaId.value) {
    payload.media = [{ media_id: versionMediaId.value, role: "REFERENCE", ordinal: 0 }];
  }
  return payload;
}

async function saveVersion() {
  if (!versionStable.value) return;
  saving.value = true;
  error.value = "";
  try {
    const created = await professionalApi.createVersion(
      projectId.value,
      versionKind.value,
      versionStable.value.id,
      buildVersionPayload(),
    );
    histories[versionStable.value.id] = [
      created,
      ...(histories[versionStable.value.id] ?? []).filter((row) => row.id !== created.id),
    ];
    if (versionMakeCurrent.value) {
      versionStable.value.current_version_id = created.id;
      versionStable.value.revision += 1;
      versionStable.value.status = "ACTIVE";
    }
    versionOpen.value = false;
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function activateVersion(
  stable: ProfessionalStable,
  kind: ProfessionalKind,
  version: ProfessionalVersion,
) {
  saving.value = true;
  error.value = "";
  try {
    const activated = await professionalApi.activateVersion(
      projectId.value,
      kind,
      stable.id,
      version.id,
      stable.revision,
      stable.current_version_id,
    );
    histories[stable.id] = (histories[stable.id] ?? []).map((row) =>
      row.id === activated.id ? activated : row,
    );
    stable.current_version_id = activated.id;
    stable.revision += 1;
    stable.status = "ACTIVE";
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function createStyleBible() {
  saving.value = true;
  error.value = "";
  try {
    styleBible.value = await professionalApi.createStyleBible(projectId.value);
    styleVersions.value = [];
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function saveStyleVersion() {
  if (!(styleForm.line_style ?? "").trim() && !(styleForm.color_palette ?? "").trim()) {
    error.value = "至少填写线条风格或色彩规范";
    return;
  }
  if (!styleBible.value) return;
  saving.value = true;
  error.value = "";
  try {
    const created = await professionalApi.createStyleVersion(projectId.value, {
      ...styleForm,
      make_current: true,
      base_revision: styleBible.value.revision,
      expected_current_version_id: styleBible.value.current_version_id,
    });
    styleVersions.value.unshift(created);
    styleBible.value.current_version_id = created.id;
    styleBible.value.revision += 1;
    styleBible.value.status = "ACTIVE";
    styleOpen.value = false;
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function activateStyleVersion(version: ProfessionalVersion) {
  if (!styleBible.value) return;
  saving.value = true;
  try {
    const activated = await professionalApi.activateStyleVersion(
      projectId.value,
      version.id,
      styleBible.value.revision,
      styleBible.value.current_version_id,
    );
    styleVersions.value = styleVersions.value.map((row) =>
      row.id === activated.id ? activated : row,
    );
    styleBible.value.current_version_id = activated.id;
    styleBible.value.revision += 1;
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function saveModelSheet() {
  if (!modelForm.design_version_id || !modelForm.title.trim()) {
    error.value = "三视图必须选择角色设计版本并填写标题";
    return;
  }
  saving.value = true;
  error.value = "";
  try {
    JSON.parse(modelForm.views_json || "[]");
    await professionalApi.createModelSheet(projectId.value, {
      design_version_id: modelForm.design_version_id,
      title: modelForm.title.trim(),
      description: modelForm.description,
      views: parseJsonArray(modelForm.views_json, "三视图"),
    });
    modelOpen.value = false;
    await load();
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

function requestArchive(stable: ProfessionalStable, kind: ProfessionalKind) {
  deleteTarget.value = { stable, kind };
  deleteOpen.value = true;
}

async function archiveStable() {
  if (!deleteTarget.value) return;
  saving.value = true;
  error.value = "";
  try {
    await professionalApi.archiveStable(
      projectId.value,
      deleteTarget.value.kind,
      deleteTarget.value.stable.id,
    );
    collections[deleteTarget.value.kind] = collections[deleteTarget.value.kind].filter(
      (stable) => stable.id !== deleteTarget.value?.stable.id,
    );
    deleteOpen.value = false;
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function uploadReference(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  saving.value = true;
  error.value = "";
  try {
    const form = new FormData();
    form.append("file", file);
    form.append("display_name", file.name.replace(/\.[^.]+$/, ""));
    const uploaded = await studioApi.uploadMedia(projectId.value, form);
    media.value.unshift(uploaded);
    versionMediaId.value = uploaded.id;
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
    input.value = "";
  }
}

function currentVersion(stable: ProfessionalStable): ProfessionalVersion | null {
  return histories[stable.id]?.find((version) => version.id === stable.current_version_id) ?? null;
}

onMounted(load);
</script>

<template>
  <section class="professional-page">
    <div class="breadcrumb-row">
      <RouterLink :to="{ name: 'project-detail', params: { projectId } }"> ← 项目概览 </RouterLink>
      <ProjectTabs :project-id="projectId" />
    </div>

    <StudioPageHeader
      eyebrow="Professional production data"
      title="专业制作资料"
      description="以 PostgreSQL 不可变版本维护真人、2D 动漫与动态漫制作资料。这里仅保存结构化设计，不生成图片、视频或 3D 资产。"
    />

    <div v-if="error" class="inline-alert inline-alert--error" role="alert">
      <span>{{ error }}</span>
      <button type="button" @click="error = ''">关闭</button>
    </div>
    <StatePanel v-if="loading" kind="loading" title="正在读取专业制作资料" />
    <StatePanel
      v-else-if="!visibleKinds.length"
      title="尚未启用专业制作类型"
      message="请先在项目配置中明确选择 LIVE_ACTION、ANIME_2D 或 MOTION_COMIC；系统不会猜测制作类型。"
    />

    <template v-else>
      <div class="professional-hero">
        <div>
          <span class="status-pill" data-status="active">
            {{ profile?.production_type }}
          </span>
          <strong>{{ profile?.capability_status }}</strong>
        </div>
        <p>所有版本均为不可变快照，激活操作使用 revision 和 current version 两个并发条件。</p>
      </div>

      <section
        v-if="profile?.production_type === 'ANIME_2D'"
        class="professional-section professional-section--style"
      >
        <div class="professional-section__heading">
          <div>
            <p class="eyebrow">Project level</p>
            <h2>Anime Style Bible</h2>
            <p>线条、色彩、阴影、比例和一致性规则；不是项目简介中的 style 字符串。</p>
          </div>
          <button
            v-if="!styleBible"
            class="button-primary"
            type="button"
            :disabled="saving"
            @click="createStyleBible"
          >
            创建 Style Bible
          </button>
          <button
            v-else
            class="button-primary"
            type="button"
            @click="
              initializeStyleForm();
              styleOpen = true;
            "
          >
            保存新版本
          </button>
        </div>
        <StatePanel
          v-if="!styleBible"
          title="Style Bible 尚未初始化"
          message="初始化后保存真实版本，角色、场景和道具设计才能引用。"
        />
        <div v-else class="professional-version-list">
          <div v-if="!styleVersions.length" class="empty-inline">尚无 Style Bible 版本。</div>
          <article v-for="version in styleVersions" :key="version.id">
            <div>
              <strong>v{{ version.version_no }} · {{ version.line_style || "风格规范" }}</strong>
              <small>{{ version.content_digest }}</small>
            </div>
            <button
              v-if="styleBible.current_version_id !== version.id"
              class="text-button"
              type="button"
              :disabled="saving"
              @click="activateStyleVersion(version)"
            >
              激活
            </button>
            <span v-else class="status-pill" data-status="active">当前</span>
          </article>
        </div>
      </section>

      <section
        v-if="profile?.production_type === 'ANIME_2D'"
        class="professional-section professional-section--style"
      >
        <div class="professional-section__heading">
          <div>
            <p class="eyebrow">Character model sheet</p>
            <h2>三视图 / Model Sheet</h2>
            <p>视图使用独立行，支持正面、三分之四、侧面、背面和细节。</p>
          </div>
          <button
            class="button-secondary"
            type="button"
            @click="
              modelForm.design_version_id = '';
              modelForm.title = '';
              modelForm.description = '';
              modelOpen = true;
            "
          >
            保存三视图版本
          </button>
        </div>
      </section>

      <section v-for="kind in visibleKinds" :key="kind" class="professional-section">
        <div class="professional-section__heading">
          <div>
            <p class="eyebrow">{{ kind.split("-")[0]!.toUpperCase() }} professional</p>
            <h2>{{ labels[kind] }}</h2>
            <p>{{ descriptions[kind] }}</p>
          </div>
          <button class="button-primary" type="button" @click="openCreate(kind)">
            新增{{ labels[kind] }}
          </button>
        </div>

        <StatePanel
          v-if="!collections[kind].length"
          title="暂无记录"
          :message="`创建${labels[kind]}后保存专业版本。`"
        >
          <button class="button-primary" type="button" @click="openCreate(kind)">创建第一项</button>
        </StatePanel>

        <div v-else class="professional-grid">
          <article v-for="stable in collections[kind]" :key="stable.id" class="professional-card">
            <header>
              <div>
                <p class="eyebrow">r{{ stable.revision }} · {{ stable.status }}</p>
                <h3>{{ stable.name }}</h3>
              </div>
              <span v-if="currentVersion(stable)" class="status-pill" data-status="active">
                v{{ currentVersion(stable)?.version_no }}
              </span>
            </header>
            <p class="professional-card__digest">
              {{
                currentVersion(stable)
                  ? `digest ${currentVersion(stable)?.content_digest.slice(0, 12)}`
                  : "尚无当前版本"
              }}
            </p>
            <div class="professional-version-list">
              <div v-if="!histories[stable.id]?.length" class="empty-inline">
                保存版本后可查看不可变历史。
              </div>
              <article v-for="version in histories[stable.id] ?? []" :key="version.id">
                <div>
                  <strong>v{{ version.version_no }}</strong>
                  <small>{{ version.content_digest.slice(0, 12) }}</small>
                </div>
                <button
                  v-if="stable.current_version_id !== version.id"
                  class="text-button"
                  type="button"
                  :disabled="saving"
                  @click="activateVersion(stable, kind, version)"
                >
                  激活
                </button>
                <span v-else class="status-pill" data-status="active">当前</span>
              </article>
            </div>
            <footer>
              <button class="button-secondary" type="button" @click="openVersion(stable, kind)">
                保存新版本
              </button>
              <button
                class="button-danger-ghost"
                type="button"
                @click="requestArchive(stable, kind)"
              >
                归档
              </button>
            </footer>
          </article>
        </div>
      </section>
    </template>

    <AppDialog
      :open="stableOpen"
      :title="`新增${labels[stableKind]}`"
      description="稳定容器保存身份和 current 指针；内容通过新版本写入。"
      :wide="true"
      @close="stableOpen = false"
    >
      <form class="studio-form" @submit.prevent="saveStable">
        <label class="field">
          <span>资料名称 *</span>
          <input v-model="stableForm.name" required maxlength="160" />
        </label>
        <label v-if="assetTypeByKind[stableKind]" class="field">
          <span
            >绑定{{
              assetTypeByKind[stableKind] === "character"
                ? "角色"
                : assetTypeByKind[stableKind] === "scene"
                  ? "场景"
                  : "道具"
            }}
            *</span
          >
          <select v-model="stableForm.asset_id" required>
            <option value="">请选择</option>
            <option v-for="asset in assetsForStable" :key="asset.id" :value="asset.id">
              {{ asset.name }}
            </option>
          </select>
        </label>
        <template v-if="designChildKinds.includes(stableKind)">
          <label class="field">
            <span>角色 *</span>
            <select v-model="stableForm.asset_id" required>
              <option value="">请选择</option>
              <option v-for="asset in characterAssets" :key="asset.id" :value="asset.id">
                {{ asset.name }}
              </option>
            </select>
          </label>
          <label class="field">
            <span>角色设计 *</span>
            <select v-model="stableForm.design_id" required>
              <option value="">请选择</option>
              <option v-for="design in designStables" :key="design.id" :value="design.id">
                {{ design.name }}
              </option>
            </select>
          </label>
        </template>
        <template v-if="stableKind === 'timeline' || stableKind === 'motion-panel'">
          <label class="field">
            <span>关联分集</span>
            <select v-model="stableForm.episode_id">
              <option value="">项目级</option>
              <option v-for="episode in episodes" :key="episode.id" :value="episode.id">
                EP{{ episode.episode_no }} {{ episode.title }}
              </option>
            </select>
          </label>
        </template>
        <label v-if="stableKind === 'timeline'" class="field">
          <span>角色设计</span>
          <select v-model="stableForm.character_design_id">
            <option value="">不限定角色</option>
            <option v-for="design in designStables" :key="design.id" :value="design.id">
              {{ design.name }}
            </option>
          </select>
        </label>
        <label v-if="stableKind === 'motion-panel'" class="field">
          <span>Panel 顺序</span>
          <input v-model.number="stableForm.panel_order" type="number" min="0" />
        </label>
        <div class="form-actions field--full">
          <button class="button-secondary" type="button" @click="stableOpen = false">取消</button>
          <button class="button-primary" type="submit" :disabled="saving">
            {{ saving ? "保存中…" : "创建" }}
          </button>
        </div>
      </form>
    </AppDialog>

    <AppDialog
      :open="versionOpen"
      :title="`${labels[versionKind]} · 保存新版本`"
      :description="versionStable ? `稳定 ID：${versionStable.id}` : ''"
      :wide="true"
      @close="versionOpen = false"
    >
      <form class="studio-form" @submit.prevent="saveVersion">
        <div
          v-if="designChildKinds.includes(versionKind)"
          class="field field--full reference-strip"
        >
          <span
            >角色设计版本自动使用当前设计 v{{
              histories[versionStable?.design_id ?? ""]?.[0]?.version_no
            }}</span
          >
        </div>
        <div
          v-if="
            [
              'anime-character-design',
              'anime-costume-design',
              'anime-scene-design',
              'anime-prop-design',
            ].includes(versionKind)
          "
          class="field field--full reference-strip"
        >
          <span
            >Style Bible
            {{
              styleCurrent
                ? `v${styleVersions.find((item) => item.id === styleCurrent)?.version_no}`
                : "尚未保存"
            }}</span
          >
        </div>
        <label
          v-for="field in versionFields[versionKind]"
          :key="field.key"
          class="field"
          :class="{ 'field--full': field.type === 'textarea' }"
        >
          <span>{{ field.label }}</span>
          <select v-if="field.type === 'select'" v-model="versionForm[field.key]">
            <option v-for="option in field.options" :key="option" :value="option">
              {{ option }}
            </option>
          </select>
          <textarea
            v-else-if="field.type === 'textarea'"
            v-model="versionForm[field.key]"
            rows="3"
            :placeholder="field.placeholder"
          />
          <input
            v-else
            v-model="versionForm[field.key]"
            :type="field.type === 'number' ? 'number' : 'text'"
            :min="field.type === 'number' ? 0 : undefined"
            :placeholder="field.placeholder"
          />
        </label>
        <label class="field">
          <span>专业媒体</span>
          <select v-model="versionMediaId">
            <option value="">不关联媒体</option>
            <option v-for="item in media" :key="item.id" :value="item.id">
              {{ item.display_name }}
            </option>
          </select>
        </label>
        <label class="field field--full">
          <span>上传新的参考素材</span>
          <input type="file" :disabled="saving" @change="uploadReference" />
        </label>
        <label class="field field--full checkbox-row">
          <input v-model="versionMakeCurrent" type="checkbox" />
          <span>保存后立即激活（使用 revision 并发校验）</span>
        </label>
        <div class="form-actions field--full">
          <button class="button-secondary" type="button" @click="versionOpen = false">取消</button>
          <button class="button-primary" type="submit" :disabled="saving">
            {{ saving ? "保存中…" : "保存版本" }}
          </button>
        </div>
      </form>
    </AppDialog>

    <AppDialog
      :open="styleOpen"
      title="保存 Anime Style Bible 新版本"
      :wide="true"
      @close="styleOpen = false"
    >
      <form class="studio-form" @submit.prevent="saveStyleVersion">
        <label class="field field--full">
          <span>线条风格</span>
          <textarea v-model="styleForm.line_style" rows="3" />
        </label>
        <label class="field field--full">
          <span>色彩规范</span>
          <textarea v-model="styleForm.color_palette" rows="3" />
        </label>
        <label class="field">
          <span>阴影</span>
          <textarea v-model="styleForm.shadow_style" rows="3" />
        </label>
        <label class="field">
          <span>背景</span>
          <textarea v-model="styleForm.background_style" rows="3" />
        </label>
        <label class="field field--full">
          <span>一致性规则</span>
          <textarea v-model="styleForm.consistency_rules" rows="3" />
        </label>
        <div class="form-actions field--full">
          <button class="button-secondary" type="button" @click="styleOpen = false">取消</button>
          <button class="button-primary" type="submit" :disabled="saving">保存并激活</button>
        </div>
      </form>
    </AppDialog>

    <AppDialog :open="modelOpen" title="保存三视图版本" :wide="true" @close="modelOpen = false">
      <form class="studio-form" @submit.prevent="saveModelSheet">
        <label class="field field--full">
          <span>角色设计版本 *</span>
          <select v-model="modelForm.design_version_id" required>
            <option value="">请选择</option>
            <option v-for="item in designVersions" :key="item.version.id" :value="item.version.id">
              {{ item.design.name }} · v{{ item.version.version_no }}
            </option>
          </select>
        </label>
        <label class="field">
          <span>标题 *</span>
          <input v-model="modelForm.title" required maxlength="160" />
        </label>
        <label class="field">
          <span>说明</span>
          <input v-model="modelForm.description" maxlength="20000" />
        </label>
        <label class="field field--full">
          <span>Views JSON（独立行落库）</span>
          <textarea v-model="modelForm.views_json" rows="5" />
        </label>
        <div class="form-actions field--full">
          <button class="button-secondary" type="button" @click="modelOpen = false">取消</button>
          <button class="button-primary" type="submit" :disabled="saving">保存三视图</button>
        </div>
      </form>
    </AppDialog>

    <AppDialog :open="deleteOpen" title="归档专业资料？" @close="deleteOpen = false">
      <div class="danger-confirm">
        <p>
          确认归档
          <strong>{{ deleteTarget?.stable.name }}</strong>？历史版本和媒体引用仍保留，直接入口将返回
          404。
        </p>
        <div class="form-actions">
          <button class="button-secondary" type="button" @click="deleteOpen = false">取消</button>
          <button class="button-danger" type="button" :disabled="saving" @click="archiveStable">
            确认归档
          </button>
        </div>
      </div>
    </AppDialog>
  </section>
</template>

<style scoped>
.professional-page {
  display: grid;
  gap: 24px;
}

.professional-hero,
.professional-section {
  border: 1px solid var(--border-subtle);
  border-radius: 18px;
  background: var(--surface-raised);
}

.professional-hero {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 18px 22px;
}

.professional-hero p,
.professional-section__heading p {
  margin: 8px 0 0;
  color: var(--text-secondary);
}

.professional-section {
  padding: 22px;
}

.professional-section__heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 20px;
  margin-bottom: 18px;
}

.professional-section--style {
  background:
    linear-gradient(120deg, color-mix(in srgb, var(--accent) 8%, transparent), transparent 48%),
    var(--surface-raised);
}

.professional-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 360px), 1fr));
  gap: 16px;
}

.professional-card {
  display: grid;
  gap: 14px;
  min-width: 0;
  padding: 18px;
  border: 1px solid var(--border-subtle);
  border-radius: 14px;
  background: var(--surface-base);
}

.professional-card header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.professional-card h3,
.professional-section h2 {
  margin: 0;
}

.professional-card__digest,
.professional-version-list small {
  overflow-wrap: anywhere;
  color: var(--text-tertiary);
  font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
  font-size: 0.76rem;
}

.professional-version-list {
  display: grid;
  gap: 8px;
}

.professional-version-list article {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
}

.professional-card footer,
.professional-section__heading button,
.form-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.empty-inline {
  color: var(--text-tertiary);
  font-size: 0.9rem;
}

.checkbox-row {
  display: flex;
  align-items: center;
  gap: 10px;
}

@media (max-width: 700px) {
  .professional-hero,
  .professional-section__heading {
    align-items: stretch;
    flex-direction: column;
  }

  .professional-section {
    padding: 16px;
  }
}
</style>
