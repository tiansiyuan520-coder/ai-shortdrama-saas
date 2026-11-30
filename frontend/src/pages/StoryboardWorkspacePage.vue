<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import { useRoute } from "vue-router";

import AppDialog from "../features/studio/components/AppDialog.vue";
import ProjectTabs from "../features/studio/components/ProjectTabs.vue";
import StatePanel from "../features/studio/components/StatePanel.vue";
import StudioPageHeader from "../features/studio/components/StudioPageHeader.vue";
import { studioApi } from "../features/studio/api";
import { errorMessage } from "../features/studio/format";
import type { Episode, MediaAsset, StudioAsset } from "../features/studio/types";
import { storyApi } from "../features/story/api";
import type { ScriptLine, ScriptScene, StructuredScriptVersion } from "../features/story/types";
import { API_BASE_URL } from "../shared/api/client";
import { professionalApi } from "../features/professional/api";
import { storyboardApi } from "../features/storyboard/api";
import type { StableItem, WorkspaceItemKind } from "../features/storyboard/types";
import type { ProductionProfile } from "../features/professional/types";

const route = useRoute();
const projectId = computed(() => String(route.params.projectId ?? ""));
const loading = ref(true);
const saving = ref(false);
const error = ref("");
const profile = ref<ProductionProfile | null>(null);
const episodes = ref<Episode[]>([]);
const selectedEpisodeId = ref("");
const assets = ref<StudioAsset[]>([]);
const media = ref<MediaAsset[]>([]);
const structuredVersions = ref<StructuredScriptVersion[]>([]);
const motionPanels = ref<StableItem[]>([]);
const motionPanelVersions = ref<Record<string, Record<string, unknown>[]>>({});
const collections = reactive<Record<WorkspaceItemKind, StableItem[]>>({
  scene: [],
  event: [],
  shot: [],
  storyboard: [],
  sequence: [],
});
const versions = reactive<Record<string, Record<string, unknown>[]>>({});
const viewMode = ref<"storyboard" | "table">("storyboard");

const kinds = computed<WorkspaceItemKind[]>(() => {
  if (profile.value?.production_type === "MOTION_COMIC") {
    return ["scene", "event", "shot", "storyboard", "sequence"];
  }
  if (
    profile.value?.production_type === "LIVE_ACTION" ||
    profile.value?.production_type === "ANIME_2D"
  ) {
    return ["scene", "event", "shot", "storyboard"];
  }
  return [];
});
const labels: Record<WorkspaceItemKind, string> = {
  scene: "戏剧 Scene",
  event: "Story Event",
  shot: "Shot",
  storyboard: "Storyboard",
  sequence: "动态漫 Sequence",
};
const descriptions: Record<WorkspaceItemKind, string> = {
  scene: "绑定场景/角色/道具版本与结构化剧本 Scene。",
  event: "参与者、知情变化、动作决策和来源台词。",
  shot: "景别、机位、运动、时长与资产/台词/连续性引用。",
  storyboard: "不可变分镜版本、有序 Panel、Shot 与真实媒体。",
  sequence: "复用 MotionComicPanelVersion，编排阅读顺序与段落。",
};
const selectedEpisode = computed(
  () => episodes.value.find((episode) => episode.id === selectedEpisodeId.value) ?? null,
);
const currentStructured = computed(
  () =>
    structuredVersions.value.find(
      (version) =>
        version.id ===
        (structuredVersions.value.find(
          (item) =>
            item.version_no === Math.max(...structuredVersions.value.map((row) => row.version_no)),
        )?.id ?? ""),
    ) ??
    structuredVersions.value[0] ??
    null,
);
const scriptScenes = computed<ScriptScene[]>(() => currentStructured.value?.scenes ?? []);
const scriptLines = computed<ScriptLine[]>(() =>
  scriptScenes.value.flatMap((scene) => scene.blocks.flatMap((block) => block.lines)),
);
const characters = computed(() => assets.value.filter((asset) => asset.asset_type === "character"));
const sceneAssets = computed(() => assets.value.filter((asset) => asset.asset_type === "scene"));
const propAssets = computed(() => assets.value.filter((asset) => asset.asset_type === "prop"));

const createOpen = ref(false);
const createKind = ref<WorkspaceItemKind>("scene");
const createForm = reactive({
  name: "",
  order: 0,
  scene_id: "",
});

const versionOpen = ref(false);
const versionKind = ref<WorkspaceItemKind>("scene");
const versionStable = ref<StableItem | null>(null);
const versionForm = reactive<Record<string, string | number | null>>({});

const deleteOpen = ref(false);
const deleteTarget = ref<{ kind: WorkspaceItemKind; stable: StableItem } | null>(null);
const splitOpen = ref(false);
const splitTarget = ref<StableItem | null>(null);
const splitAtMs = ref(500);
const mergeOpen = ref(false);
const mergeTarget = ref<StableItem | null>(null);
const mergeOtherId = ref("");
const motionEditorOpen = ref(false);
const motionEditTarget = ref<StableItem | null>(null);
const motionEditForm = reactive<Record<string, string | number | null>>({});

function currentVersion(stable: StableItem): Record<string, unknown> | null {
  return (
    versions[stable.id]?.find((row) => row.id === stable.current_version_id) ??
    versions[stable.id]?.[0] ??
    null
  );
}

function shotDuration(stable: StableItem): number {
  const duration = Number(currentVersion(stable)?.duration_ms ?? 0);
  return Number.isFinite(duration) && duration > 0 ? duration : 1000;
}

function versionItems(stable: StableItem, key: string): Array<Record<string, unknown>> {
  const value = currentVersion(stable)?.[key];
  return Array.isArray(value) ? (value as Array<Record<string, unknown>>) : [];
}

function mergeCandidates(stable: StableItem): StableItem[] {
  return collections.shot.filter(
    (item) => item.id !== stable.id && item.scene_id === stable.scene_id,
  );
}

function defaultSceneAssetRef(): Array<Record<string, unknown>> {
  const asset = sceneAssets.value[0];
  return asset
    ? [
        {
          scene_asset_id: asset.id,
          asset_version_id: asset.current_version_id,
          role: "PRIMARY",
          ordinal: 0,
        },
      ]
    : [];
}

function defaultCharacterRef(): Array<Record<string, unknown>> {
  const asset = characters.value[0];
  return asset
    ? [
        {
          character_asset_id: asset.id,
          character_asset_version_id: asset.current_version_id,
          role: "PARTICIPANT",
          ordinal: 0,
        },
      ]
    : [];
}

function defaultPropRef(): Array<Record<string, unknown>> {
  const asset = propAssets.value[0];
  return asset
    ? [
        {
          prop_asset_id: asset.id,
          asset_version_id: asset.current_version_id,
          role: "PRIMARY",
          ordinal: 0,
        },
      ]
    : [];
}

function defaultScriptSceneRef(): Array<Record<string, unknown>> {
  return currentStructured.value && scriptScenes.value[0]
    ? [
        {
          structured_script_version_id: currentStructured.value.id,
          script_scene_id: scriptScenes.value[0].id,
          ordinal: 0,
        },
      ]
    : [];
}

function defaultLineRef(): Array<Record<string, unknown>> {
  return currentStructured.value && scriptLines.value[0]
    ? [
        {
          structured_script_version_id: currentStructured.value.id,
          script_line_id: scriptLines.value[0].id,
          role: "SOURCE",
          ordinal: 0,
        },
      ]
    : [];
}

function versionJson(value: unknown): string {
  return JSON.stringify(value ?? [], null, 2);
}

function openVersion(stable: StableItem, kind: WorkspaceItemKind) {
  versionStable.value = stable;
  versionKind.value = kind;
  for (const key of Object.keys(versionForm)) delete versionForm[key];
  if (kind === "scene") {
    versionForm.scene_order = stable.item_order ?? 0;
    versionForm.title = stable.name;
    versionForm.dramatic_purpose = "";
    versionForm.summary = "";
    versionForm.location_text = "";
    versionForm.interior_exterior = "UNSPECIFIED";
    versionForm.scene_assets_json = versionJson(defaultSceneAssetRef());
    versionForm.characters_json = versionJson(defaultCharacterRef());
    versionForm.props_json = versionJson(defaultPropRef());
    versionForm.script_scenes_json = versionJson(defaultScriptSceneRef());
  } else if (kind === "event") {
    versionForm.scene_id = stable.scene_id ?? "";
    versionForm.title = stable.name;
    versionForm.event_type = "REVELATION";
    versionForm.summary = "";
    versionForm.trigger_reason = "";
    versionForm.outcome = "";
    versionForm.hook = "";
    versionForm.participants_json = versionJson(defaultCharacterRef());
    versionForm.script_lines_json = versionJson(defaultLineRef());
  } else if (kind === "shot") {
    versionForm.shot_size = "中景";
    versionForm.angle = "平视";
    versionForm.camera_position = "";
    versionForm.movement = "";
    versionForm.duration_ms = 1000;
    versionForm.visual_action = "";
    versionForm.dialogue_summary = "";
    versionForm.sound_design = "";
    versionForm.transition = "";
    versionForm.production_notes = "";
    versionForm.action_source_note = "";
    versionForm.asset_refs_json = versionJson(
      defaultCharacterRef().map((row) => ({
        asset_id: row.character_asset_id,
        asset_version_id: row.character_asset_version_id,
        role: "SUBJECT",
        ordinal: row.ordinal,
      })),
    );
    versionForm.script_lines_json = versionJson(defaultLineRef());
    versionForm.continuity_refs_json = "[]";
  } else if (kind === "storyboard") {
    versionForm.title = stable.name;
    versionForm.aspect_ratio = "9:16";
    versionForm.layout_template = "SINGLE_COLUMN";
    versionForm.range_start_ms = 0;
    versionForm.range_end_ms = 5000;
    versionForm.summary = "";
    versionForm.panels_json = versionJson([
      {
        panel_order: 0,
        shot_version_id: null,
        composition: "",
        action_description: "",
        dialogue_hint: "",
        sound_hint: "",
        transition_hint: "",
        duration_ms: 1000,
        rhythm_hint: "",
        media: [],
      },
    ]);
  } else {
    versionForm.title = stable.name;
    versionForm.reading_order = "LEFT_TO_RIGHT";
    versionForm.section_summary = "";
    const firstPanel = motionPanels.value[0];
    const firstVersion = firstPanel ? versions[firstPanel.id]?.[0] : null;
    versionForm.panels_json = versionJson(
      firstPanel && firstVersion
        ? [
            {
              panel_id: firstPanel.id,
              panel_version_id: firstVersion.id,
              shot_version_id: null,
              panel_order: 0,
              reading_note: "",
            },
          ]
        : [],
    );
  }
  versionOpen.value = true;
}

async function loadWorkspace() {
  if (!selectedEpisodeId.value) return;
  structuredVersions.value = await storyApi.listStructuredScriptVersions(
    projectId.value,
    selectedEpisodeId.value,
  );
  await Promise.all(
    kinds.value.map(async (kind) => {
      collections[kind] = await storyboardApi.list(projectId.value, selectedEpisodeId.value, kind);
      await Promise.all(
        collections[kind].map(async (stable) => {
          versions[stable.id] = await storyboardApi.listVersions(projectId.value, kind, stable.id);
        }),
      );
    }),
  );
  if (profile.value?.production_type === "MOTION_COMIC") {
    const panelResponse = await fetch(
      `${API_BASE_URL}/projects/${projectId.value}/professional/motion-comic/panels`,
    );
    motionPanels.value = panelResponse.ok ? await panelResponse.json() : [];
    await Promise.all(
      motionPanels.value.map(async (panel) => {
        const response = await fetch(
          `${API_BASE_URL}/projects/${projectId.value}/professional/motion-comic/panels/${panel.id}/versions`,
        );
        motionPanelVersions.value[panel.id] = response.ok ? await response.json() : [];
        versions[panel.id] = motionPanelVersions.value[panel.id] ?? [];
      }),
    );
  }
}

async function load() {
  loading.value = true;
  error.value = "";
  try {
    const [profileResponse, episodeResponse, mediaResponse] = await Promise.all([
      fetch(`${API_BASE_URL}/projects/${projectId.value}/production-profile`),
      studioApi.listEpisodes(projectId.value),
      studioApi.listMedia(projectId.value),
    ]);
    if (!profileResponse.ok) throw new Error(`制作配置读取失败（${profileResponse.status}）`);
    profile.value = (await profileResponse.json()) as ProductionProfile;
    episodes.value = episodeResponse.items;
    media.value = mediaResponse.items;
    const assetResponses = await Promise.all(
      (["character", "scene", "prop"] as const).map((type) =>
        studioApi.listAssets(projectId.value, type),
      ),
    );
    assets.value = assetResponses.flatMap((response) => response.items);
    selectedEpisodeId.value = episodes.value[0]?.id ?? "";
    await loadWorkspace();
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    loading.value = false;
  }
}

function openCreate(kind: WorkspaceItemKind) {
  createKind.value = kind;
  createForm.name = "";
  createForm.order = collections[kind].length;
  createForm.scene_id = kind === "event" || kind === "shot" ? (collections.scene[0]?.id ?? "") : "";
  createOpen.value = true;
}

async function createStable() {
  if (!selectedEpisode.value) return;
  if (!createForm.name.trim()) {
    error.value = "名称不能为空";
    return;
  }
  if ((createKind.value === "event" || createKind.value === "shot") && !createForm.scene_id) {
    error.value = "事件或 Shot 必须先选择戏剧 Scene";
    return;
  }
  saving.value = true;
  error.value = "";
  try {
    const payload: Record<string, unknown> = {
      episode_id: selectedEpisode.value.id,
      name: createForm.name.trim(),
    };
    if (createKind.value === "scene") payload.scene_order = createForm.order;
    if (createKind.value === "event") {
      payload.event_order = createForm.order;
      payload.scene_id = createForm.scene_id;
    }
    if (createKind.value === "shot") {
      payload.shot_order = createForm.order;
      payload.scene_id = createForm.scene_id;
    }
    const created = await storyboardApi.create(projectId.value, createKind.value, payload);
    collections[createKind.value].push(created);
    versions[created.id] = [];
    createOpen.value = false;
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

function parseArray(key: string): unknown[] {
  const value = versionForm[key];
  if (typeof value !== "string") return Array.isArray(value) ? value : [];
  const parsed = JSON.parse(value || "[]") as unknown;
  if (!Array.isArray(parsed)) throw new Error(`${key} 必须是 JSON 数组`);
  return parsed;
}

function buildVersionPayload(): Record<string, unknown> {
  if (!versionStable.value) throw new Error("未选择资料");
  const base = {
    make_current: true,
    base_revision: versionStable.value.revision,
    expected_current_version_id: versionStable.value.current_version_id,
  };
  const kind = versionKind.value;
  if (kind === "scene") {
    return {
      ...base,
      scene_order: Number(versionForm.scene_order),
      title: String(versionForm.title ?? ""),
      dramatic_purpose: String(versionForm.dramatic_purpose ?? ""),
      summary: String(versionForm.summary ?? ""),
      location_text: String(versionForm.location_text ?? ""),
      interior_exterior: String(versionForm.interior_exterior ?? "UNSPECIFIED"),
      scene_assets: parseArray("scene_assets_json"),
      characters: parseArray("characters_json"),
      props: parseArray("props_json"),
      script_scenes: parseArray("script_scenes_json"),
    };
  }
  if (kind === "event") {
    return {
      ...base,
      scene_id: versionForm.scene_id || null,
      title: String(versionForm.title ?? ""),
      event_type: String(versionForm.event_type ?? ""),
      summary: String(versionForm.summary ?? ""),
      trigger_reason: String(versionForm.trigger_reason ?? ""),
      outcome: String(versionForm.outcome ?? ""),
      hook: String(versionForm.hook ?? ""),
      participants: parseArray("participants_json"),
      script_lines: parseArray("script_lines_json"),
    };
  }
  if (kind === "shot") {
    return {
      ...base,
      shot_size: String(versionForm.shot_size ?? ""),
      angle: String(versionForm.angle ?? ""),
      camera_position: String(versionForm.camera_position ?? ""),
      movement: String(versionForm.movement ?? ""),
      duration_ms: Number(versionForm.duration_ms ?? 0),
      visual_action: String(versionForm.visual_action ?? ""),
      dialogue_summary: String(versionForm.dialogue_summary ?? ""),
      sound_design: String(versionForm.sound_design ?? ""),
      transition: String(versionForm.transition ?? ""),
      production_notes: String(versionForm.production_notes ?? ""),
      action_source_note: String(versionForm.action_source_note ?? ""),
      asset_refs: parseArray("asset_refs_json"),
      script_lines: parseArray("script_lines_json"),
      continuity_refs: parseArray("continuity_refs_json"),
    };
  }
  if (kind === "storyboard") {
    return {
      ...base,
      title: String(versionForm.title ?? ""),
      aspect_ratio: String(versionForm.aspect_ratio ?? "9:16"),
      layout_template: String(versionForm.layout_template ?? ""),
      range_start_ms: Number(versionForm.range_start_ms ?? 0),
      range_end_ms: Number(versionForm.range_end_ms ?? 0),
      summary: String(versionForm.summary ?? ""),
      panels: parseArray("panels_json"),
    };
  }
  return {
    ...base,
    title: String(versionForm.title ?? ""),
    reading_order: String(versionForm.reading_order ?? "LEFT_TO_RIGHT"),
    section_summary: String(versionForm.section_summary ?? ""),
    panels: parseArray("panels_json"),
  };
}

async function saveVersion() {
  if (!versionStable.value) return;
  saving.value = true;
  error.value = "";
  try {
    const created = await storyboardApi.createVersion(
      projectId.value,
      versionKind.value,
      versionStable.value.id,
      buildVersionPayload(),
    );
    versions[versionStable.value.id] = [
      created,
      ...(versions[versionStable.value.id] ?? []).filter((row) => row.id !== created.id),
    ];
    versionStable.value.current_version_id = String(created.id);
    versionStable.value.revision += 1;
    versionStable.value.status = "ACTIVE";
    versionOpen.value = false;
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function activate(kind: WorkspaceItemKind, stable: StableItem, versionId: string) {
  saving.value = true;
  try {
    await storyboardApi.activateVersion(
      projectId.value,
      kind,
      stable.id,
      versionId,
      stable.revision,
      stable.current_version_id,
    );
    stable.current_version_id = versionId;
    stable.revision += 1;
    stable.status = "ACTIVE";
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function copyShot(stable: StableItem) {
  saving.value = true;
  error.value = "";
  try {
    await storyboardApi.copyShot(projectId.value, stable.id);
    await loadWorkspace();
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

function openSplit(stable: StableItem) {
  splitTarget.value = stable;
  splitAtMs.value = Math.max(100, Math.floor(shotDuration(stable) / 2));
  splitOpen.value = true;
}

async function confirmSplit() {
  const stable = splitTarget.value;
  if (!stable) return;
  saving.value = true;
  error.value = "";
  try {
    await storyboardApi.splitShot(
      projectId.value,
      stable.id,
      splitAtMs.value,
      stable.revision,
      stable.current_version_id,
    );
    splitOpen.value = false;
    await loadWorkspace();
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

function openMerge(stable: StableItem) {
  mergeTarget.value = stable;
  mergeOtherId.value = mergeCandidates(stable)[0]?.id ?? "";
  mergeOpen.value = true;
}

async function confirmMerge() {
  const stable = mergeTarget.value;
  if (!stable || !mergeOtherId.value) return;
  saving.value = true;
  error.value = "";
  try {
    await storyboardApi.mergeShots(
      projectId.value,
      stable.id,
      mergeOtherId.value,
      stable.revision,
      stable.current_version_id,
    );
    mergeOpen.value = false;
    await loadWorkspace();
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

function openMotionEditor(panel: StableItem) {
  const existing = currentVersion(panel) ?? {};
  motionEditTarget.value = panel;
  for (const key of Object.keys(motionEditForm)) delete motionEditForm[key];
  motionEditForm.composition = String(existing.composition ?? "");
  motionEditForm.reading_rhythm = String(existing.reading_rhythm ?? "");
  motionEditForm.enter_direction = String(existing.enter_direction ?? "");
  motionEditForm.exit_direction = String(existing.exit_direction ?? "");
  motionEditForm.sound_hint = String(existing.sound_hint ?? "");
  motionEditForm.crop_x = Number(existing.crop_x ?? 0);
  motionEditForm.crop_y = Number(existing.crop_y ?? 0);
  motionEditForm.crop_width = Number(existing.crop_width ?? 800);
  motionEditForm.crop_height = Number(existing.crop_height ?? 1200);
  motionEditForm.transition = String(existing.transition ?? "");
  motionEditForm.dialogues_json = versionJson(existing.dialogues ?? []);
  motionEditForm.layers_json = versionJson(existing.layers ?? []);
  motionEditForm.motions_json = versionJson(existing.motions ?? []);
  motionEditorOpen.value = true;
}

async function saveMotionPanelVersion() {
  const panel = motionEditTarget.value;
  if (!panel) return;
  saving.value = true;
  error.value = "";
  try {
    const readArray = (field: string) => {
      const raw = motionEditForm[field];
      const parsed = JSON.parse(String(raw ?? "[]")) as unknown;
      if (!Array.isArray(parsed)) throw new Error(`${field} 必须是 JSON 数组`);
      return parsed;
    };
    const created = await professionalApi.createVersion(projectId.value, "motion-panel", panel.id, {
      composition: String(motionEditForm.composition ?? ""),
      reading_rhythm: String(motionEditForm.reading_rhythm ?? ""),
      enter_direction: String(motionEditForm.enter_direction ?? ""),
      exit_direction: String(motionEditForm.exit_direction ?? ""),
      sound_hint: String(motionEditForm.sound_hint ?? ""),
      crop_x: Number(motionEditForm.crop_x ?? 0),
      crop_y: Number(motionEditForm.crop_y ?? 0),
      crop_width: Number(motionEditForm.crop_width ?? 0) || null,
      crop_height: Number(motionEditForm.crop_height ?? 0) || null,
      transition: String(motionEditForm.transition ?? ""),
      dialogues: readArray("dialogues_json"),
      layers: readArray("layers_json"),
      motions: readArray("motions_json"),
      make_current: true,
      base_revision: panel.revision,
      expected_current_version_id: panel.current_version_id,
    });
    motionPanelVersions.value[panel.id] = [
      created,
      ...(motionPanelVersions.value[panel.id] ?? []).filter((row) => row.id !== created.id),
    ];
    versions[panel.id] = motionPanelVersions.value[panel.id]!;
    panel.current_version_id = String(created.id);
    panel.revision += 1;
    motionEditorOpen.value = false;
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function move(kind: WorkspaceItemKind, index: number, delta: number) {
  if (kind === "storyboard" || kind === "sequence") return;
  const list = [...collections[kind]];
  const target = index + delta;
  if (target < 0 || target >= list.length) return;
  [list[index], list[target]] = [list[target]!, list[index]!];
  saving.value = true;
  try {
    collections[kind] = await storyboardApi.reorder(
      projectId.value,
      selectedEpisodeId.value,
      kind,
      list.map((item) => item.id),
    );
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

function requestDelete(kind: WorkspaceItemKind, stable: StableItem) {
  deleteTarget.value = { kind, stable };
  deleteOpen.value = true;
}

async function deleteStable() {
  if (!deleteTarget.value) return;
  saving.value = true;
  try {
    await storyboardApi.archive(
      projectId.value,
      deleteTarget.value.kind,
      deleteTarget.value.stable.id,
    );
    deleteOpen.value = false;
    await loadWorkspace();
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function uploadMedia(event: Event) {
  const file = (event.target as HTMLInputElement).files?.[0];
  if (!file) return;
  saving.value = true;
  try {
    const form = new FormData();
    form.append("file", file);
    form.append("display_name", file.name.replace(/\.[^.]+$/, ""));
    const uploaded = await studioApi.uploadMedia(projectId.value, form);
    media.value.unshift(uploaded);
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

function addMediaToFirstPanel(mediaId: string) {
  if (!mediaId) return;
  const current = versionForm.panels_json;
  if (typeof current !== "string") return;
  try {
    const panels = JSON.parse(current) as Array<Record<string, unknown>>;
    if (!panels.length) return;
    const firstPanel = panels[0]!;
    const existing = Array.isArray(firstPanel.media) ? firstPanel.media : [];
    firstPanel.media = [
      ...existing,
      { media_id: mediaId, role: "REFERENCE", ordinal: existing.length },
    ];
    versionForm.panels_json = versionJson(panels);
  } catch {
    error.value = "Panel JSON 格式无效";
  }
}

watch(selectedEpisodeId, async (value, previous) => {
  if (value && value !== previous && !loading.value) {
    loading.value = true;
    try {
      await loadWorkspace();
    } catch (cause) {
      error.value = errorMessage(cause);
    } finally {
      loading.value = false;
    }
  }
});

onMounted(load);
</script>

<template>
  <section class="storyboard-page">
    <div class="breadcrumb-row">
      <RouterLink :to="{ name: 'project-detail', params: { projectId } }"> ← 项目概览 </RouterLink>
      <ProjectTabs :project-id="projectId" />
    </div>

    <StudioPageHeader
      eyebrow="Scene · Event · Shot · Storyboard"
      title="分镜工作台"
      description="从结构化剧本、资产版本和连续性状态构建可追溯的戏剧场景、事件、镜头与分镜。这里不执行图片、视频或实时动画生成。"
    >
      <template #actions>
        <select v-model="selectedEpisodeId" aria-label="选择分集">
          <option v-for="episode in episodes" :key="episode.id" :value="episode.id">
            EP{{ episode.episode_no }} · {{ episode.title }}
          </option>
        </select>
      </template>
    </StudioPageHeader>

    <div v-if="error" class="inline-alert inline-alert--error" role="alert">
      <span>{{ error }}</span>
      <button type="button" @click="error = ''">关闭</button>
    </div>
    <StatePanel v-if="loading" kind="loading" title="正在读取分镜编排数据" />
    <StatePanel
      v-else-if="!kinds.length"
      title="尚未启用正式制作类型"
      message="请先明确选择 LIVE_ACTION、ANIME_2D 或 MOTION_COMIC，并完成生成路线配置。"
    />
    <StatePanel
      v-else-if="!selectedEpisode"
      title="还没有可编排的分集"
      message="先在分集管理中创建分集和结构化剧本。"
    />

    <template v-else>
      <div class="storyboard-context">
        <span class="status-pill" data-status="active">{{ profile?.production_type }}</span>
        <span>{{ profile?.generation_route }}</span>
        <span>{{
          currentStructured ? `结构化剧本 v${currentStructured.version_no}` : "尚未创建结构化剧本"
        }}</span>
        <div class="view-switch" role="group" aria-label="分镜视图切换">
          <button
            type="button"
            :class="{ active: viewMode === 'storyboard' }"
            @click="viewMode = 'storyboard'"
          >
            故事板
          </button>
          <button
            type="button"
            :class="{ active: viewMode === 'table' }"
            @click="viewMode = 'table'"
          >
            表格
          </button>
        </div>
      </div>

      <section
        v-if="profile?.production_type === 'MOTION_COMIC'"
        class="storyboard-section motion-editor"
      >
        <div class="storyboard-section__heading">
          <div>
            <p class="eyebrow">MOTION COMIC PANELS</p>
            <h2>动态漫面板结构</h2>
            <p>对白气泡、裁切、分层、局部动作、运镜和转场使用独立可查询字段。</p>
          </div>
        </div>
        <StatePanel
          v-if="!motionPanels.length"
          title="暂无动态漫面板"
          message="先在动态漫专业资料中创建 Panel。"
        />
        <div v-else class="storyboard-cards">
          <article v-for="panel in motionPanels" :key="panel.id" class="storyboard-card">
            <header>
              <div>
                <p class="eyebrow">R{{ panel.revision }} · {{ panel.status }}</p>
                <h3>{{ panel.name }}</h3>
              </div>
              <span class="status-pill" data-status="active">
                v{{ currentVersion(panel)?.version_no ?? "—" }}
              </span>
            </header>
            <template v-if="currentVersion(panel)">
              <p>{{ String(currentVersion(panel)?.composition ?? "未填写构图") }}</p>
              <p class="storyboard-digest">
                裁切 {{ currentVersion(panel)?.crop_x }},{{ currentVersion(panel)?.crop_y }} ·
                {{ currentVersion(panel)?.crop_width }}×{{ currentVersion(panel)?.crop_height }} ·
                转场 {{ currentVersion(panel)?.transition || "未设置" }}
              </p>
              <div class="motion-structure">
                <span>对白 {{ versionItems(panel, "dialogues").length }}</span>
                <span>图层 {{ versionItems(panel, "layers").length }}</span>
                <span>动作 {{ versionItems(panel, "motions").length }}</span>
              </div>
              <div
                v-for="dialogue in versionItems(panel, 'dialogues')"
                :key="`d-${String(dialogue.ordinal)}`"
                class="motion-detail"
              >
                气泡 · {{ dialogue.bubble_type }} · {{ dialogue.text }}
              </div>
              <div
                v-for="layer in versionItems(panel, 'layers')"
                :key="`l-${String(layer.ordinal)}`"
                class="motion-detail"
              >
                图层 · {{ layer.layer_type }} · {{ layer.note }}
              </div>
              <div
                v-for="motion in versionItems(panel, 'motions')"
                :key="`m-${String(motion.ordinal)}`"
                class="motion-detail"
              >
                动作 · {{ motion.motion_type }} · {{ motion.start_ms }}–{{ motion.end_ms }}ms ·
                {{ motion.note }}
              </div>
            </template>
            <footer>
              <button class="button-secondary" type="button" @click="openMotionEditor(panel)">
                编辑面板版本
              </button>
            </footer>
          </article>
        </div>
      </section>

      <section v-for="kind in kinds" :key="kind" class="storyboard-section">
        <div class="storyboard-section__heading">
          <div>
            <p class="eyebrow">{{ kind.toUpperCase() }}</p>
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
          :message="`创建${labels[kind]}并保存不可变版本。`"
        />
        <template v-else-if="viewMode === 'storyboard'">
          <div class="storyboard-cards">
            <article
              v-for="(stable, index) in collections[kind]"
              :key="stable.id"
              class="storyboard-card"
            >
              <header>
                <div>
                  <p class="eyebrow">R{{ stable.revision }} · {{ stable.status }}</p>
                  <h3>{{ stable.name }}</h3>
                </div>
                <span v-if="stable.current_version_id" class="status-pill" data-status="active">
                  v{{
                    versions[stable.id]?.find((row) => row.id === stable.current_version_id)
                      ?.version_no
                  }}
                </span>
              </header>
              <p class="storyboard-digest">
                {{
                  versions[stable.id]?.find((row) => row.id === stable.current_version_id)
                    ?.content_digest ?? "尚无当前版本"
                }}
              </p>
              <div class="storyboard-version-list">
                <div v-for="version in versions[stable.id] ?? []" :key="String(version.id)">
                  <span>v{{ version.version_no }}</span>
                  <small>{{ String(version.title ?? "") }}</small>
                  <button
                    v-if="stable.current_version_id !== String(version.id)"
                    class="text-button"
                    type="button"
                    @click="activate(kind, stable, String(version.id))"
                  >
                    激活
                  </button>
                  <span v-else class="status-pill" data-status="active">当前</span>
                </div>
              </div>
              <footer>
                <button class="button-secondary" type="button" @click="openVersion(stable, kind)">
                  保存新版本
                </button>
                <div v-if="kind === 'shot'" class="shot-actions">
                  <button class="text-button" type="button" @click="copyShot(stable)">复制</button>
                  <button class="text-button" type="button" @click="openSplit(stable)">拆分</button>
                  <button
                    class="text-button"
                    type="button"
                    :disabled="!mergeCandidates(stable).length"
                    @click="openMerge(stable)"
                  >
                    合并
                  </button>
                </div>
                <div v-if="kind === 'scene' || kind === 'event' || kind === 'shot'">
                  <button
                    class="text-button"
                    type="button"
                    :disabled="index === 0"
                    @click="move(kind, index, -1)"
                  >
                    ↑
                  </button>
                  <button
                    class="text-button"
                    type="button"
                    :disabled="index === collections[kind].length - 1"
                    @click="move(kind, index, 1)"
                  >
                    ↓
                  </button>
                </div>
                <button
                  class="button-danger-ghost"
                  type="button"
                  @click="requestDelete(kind, stable)"
                >
                  归档
                </button>
              </footer>
            </article>
          </div>
        </template>
        <div v-else class="storyboard-table-wrap">
          <table class="storyboard-table">
            <thead>
              <tr>
                <th>顺序</th>
                <th>名称</th>
                <th>状态</th>
                <th>当前版本</th>
                <th>内容摘要</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(stable, index) in collections[kind]" :key="stable.id">
                <td>{{ stable.item_order ?? "—" }}</td>
                <td>{{ stable.name }}</td>
                <td>{{ stable.status }}</td>
                <td>{{ currentVersion(stable)?.version_no ?? "—" }}</td>
                <td class="digest-cell">
                  {{ currentVersion(stable)?.content_digest ?? "尚无当前版本" }}
                </td>
                <td>
                  <div class="table-actions">
                    <button class="text-button" type="button" @click="openVersion(stable, kind)">
                      新版本
                    </button>
                    <template v-if="kind === 'shot'">
                      <button class="text-button" type="button" @click="copyShot(stable)">
                        复制
                      </button>
                      <button class="text-button" type="button" @click="openSplit(stable)">
                        拆分
                      </button>
                      <button
                        class="text-button"
                        type="button"
                        :disabled="!mergeCandidates(stable).length"
                        @click="openMerge(stable)"
                      >
                        合并
                      </button>
                    </template>
                    <button
                      v-if="kind === 'scene' || kind === 'event' || kind === 'shot'"
                      class="text-button"
                      type="button"
                      :disabled="index === 0"
                      @click="move(kind, index, -1)"
                    >
                      ↑
                    </button>
                    <button
                      v-if="kind === 'scene' || kind === 'event' || kind === 'shot'"
                      class="text-button"
                      type="button"
                      :disabled="index === collections[kind].length - 1"
                      @click="move(kind, index, 1)"
                    >
                      ↓
                    </button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>

    <AppDialog
      :open="createOpen"
      :title="`新增${labels[createKind]}`"
      description="稳定身份保存顺序和 current，内容通过不可变版本维护。"
      @close="createOpen = false"
    >
      <form class="studio-form" @submit.prevent="createStable">
        <label class="field field--full">
          <span>名称 *</span>
          <input v-model="createForm.name" required maxlength="160" />
        </label>
        <label v-if="createKind === 'event' || createKind === 'shot'" class="field">
          <span>戏剧 Scene *</span>
          <select v-model="createForm.scene_id" required>
            <option value="">请选择</option>
            <option v-for="scene in collections.scene" :key="scene.id" :value="scene.id">
              {{ scene.name }}
            </option>
          </select>
        </label>
        <label
          v-if="createKind === 'scene' || createKind === 'event' || createKind === 'shot'"
          class="field"
        >
          <span>顺序</span>
          <input v-model.number="createForm.order" type="number" min="0" />
        </label>
        <div class="form-actions field--full">
          <button class="button-secondary" type="button" @click="createOpen = false">取消</button>
          <button class="button-primary" type="submit" :disabled="saving">创建</button>
        </div>
      </form>
    </AppDialog>

    <AppDialog
      :open="versionOpen"
      :title="`${labels[versionKind]} · 保存新版本`"
      :wide="true"
      @close="versionOpen = false"
    >
      <form class="studio-form" @submit.prevent="saveVersion">
        <template v-if="versionKind === 'scene'">
          <label class="field"
            ><span>顺序</span><input v-model.number="versionForm.scene_order" type="number" min="0"
          /></label>
          <label class="field"
            ><span>标题 *</span><input v-model="versionForm.title" required
          /></label>
          <label class="field field--full"
            ><span>戏剧目的</span><textarea v-model="versionForm.dramatic_purpose" rows="3" />
          </label>
          <label class="field field--full"
            ><span>摘要</span><textarea v-model="versionForm.summary" rows="3" />
          </label>
          <label class="field"
            ><span>地点</span><input v-model="versionForm.location_text"
          /></label>
          <label class="field"
            ><span>内外景</span
            ><select v-model="versionForm.interior_exterior">
              <option>INTERIOR</option>
              <option>EXTERIOR</option>
              <option>MIXED</option>
              <option>UNSPECIFIED</option>
            </select></label
          >
          <label class="field field--full"
            ><span>场景资产引用 JSON</span
            ><textarea v-model="versionForm.scene_assets_json" rows="4" />
          </label>
          <label class="field field--full"
            ><span>角色/状态引用 JSON</span
            ><textarea v-model="versionForm.characters_json" rows="4" />
          </label>
          <label class="field field--full"
            ><span>道具引用 JSON</span><textarea v-model="versionForm.props_json" rows="4" />
          </label>
          <label class="field field--full"
            ><span>结构化剧本 Scene 引用 JSON</span
            ><textarea v-model="versionForm.script_scenes_json" rows="4" />
          </label>
        </template>
        <template v-else-if="versionKind === 'event'">
          <label class="field"
            ><span>标题 *</span><input v-model="versionForm.title" required
          /></label>
          <label class="field"
            ><span>事件类型</span><input v-model="versionForm.event_type"
          /></label>
          <label class="field field--full"
            ><span>摘要</span><textarea v-model="versionForm.summary" rows="3" />
          </label>
          <label class="field"
            ><span>触发原因</span><textarea v-model="versionForm.trigger_reason" rows="3" />
          </label>
          <label class="field"
            ><span>结果</span><textarea v-model="versionForm.outcome" rows="3" />
          </label>
          <label class="field field--full"
            ><span>钩子</span><textarea v-model="versionForm.hook" rows="2" />
          </label>
          <label class="field field--full"
            ><span>参与者与知情状态 JSON</span
            ><textarea v-model="versionForm.participants_json" rows="5" />
          </label>
          <label class="field field--full"
            ><span>ScriptLine 引用 JSON</span
            ><textarea v-model="versionForm.script_lines_json" rows="4" />
          </label>
        </template>
        <template v-else-if="versionKind === 'shot'">
          <label class="field"><span>景别</span><input v-model="versionForm.shot_size" /></label>
          <label class="field"><span>角度</span><input v-model="versionForm.angle" /></label>
          <label class="field"
            ><span>时长（毫秒）</span
            ><input v-model.number="versionForm.duration_ms" type="number" min="0"
          /></label>
          <label class="field"
            ><span>机位</span><textarea v-model="versionForm.camera_position" rows="2" />
          </label>
          <label class="field"
            ><span>运动</span><textarea v-model="versionForm.movement" rows="2" />
          </label>
          <label class="field field--full"
            ><span>画面动作</span><textarea v-model="versionForm.visual_action" rows="3" />
          </label>
          <label class="field field--full"
            ><span>无台词动作来源（与 ScriptLine 二选一）</span
            ><textarea v-model="versionForm.action_source_note" rows="2" />
          </label>
          <label class="field field--full"
            ><span>资产引用 JSON</span><textarea v-model="versionForm.asset_refs_json" rows="5" />
          </label>
          <label class="field field--full"
            ><span>ScriptLine 引用 JSON</span
            ><textarea v-model="versionForm.script_lines_json" rows="4" />
          </label>
          <label class="field field--full"
            ><span>连续性引用 JSON</span
            ><textarea v-model="versionForm.continuity_refs_json" rows="3" />
          </label>
        </template>
        <template v-else-if="versionKind === 'storyboard'">
          <label class="field"
            ><span>标题 *</span><input v-model="versionForm.title" required
          /></label>
          <label class="field"><span>画幅</span><input v-model="versionForm.aspect_ratio" /></label>
          <label class="field"
            ><span>开始毫秒</span
            ><input v-model.number="versionForm.range_start_ms" type="number" min="0"
          /></label>
          <label class="field"
            ><span>结束毫秒</span
            ><input v-model.number="versionForm.range_end_ms" type="number" min="0"
          /></label>
          <label class="field field--full"
            ><span>摘要</span><textarea v-model="versionForm.summary" rows="3" />
          </label>
          <label class="field field--full">
            <span>上传 Panel 参考图</span>
            <input type="file" :disabled="saving" @change="uploadMedia" />
          </label>
          <label class="field field--full">
            <span>把已选媒体加入首个 Panel</span>
            <select @change="addMediaToFirstPanel(($event.target as HTMLSelectElement).value)">
              <option value="">请选择媒体</option>
              <option v-for="item in media" :key="item.id" :value="item.id">
                {{ item.display_name }}
              </option>
            </select>
          </label>
          <label class="field field--full"
            ><span>Panel 编排 JSON</span><textarea v-model="versionForm.panels_json" rows="8" />
          </label>
        </template>
        <template v-else>
          <label class="field"
            ><span>标题 *</span><input v-model="versionForm.title" required
          /></label>
          <label class="field"
            ><span>阅读顺序</span
            ><select v-model="versionForm.reading_order">
              <option>LEFT_TO_RIGHT</option>
              <option>RIGHT_TO_LEFT</option>
              <option>TOP_TO_BOTTOM</option>
              <option>BOTTOM_TO_TOP</option>
              <option>CUSTOM</option>
            </select></label
          >
          <label class="field field--full"
            ><span>段落摘要</span><textarea v-model="versionForm.section_summary" rows="3" />
          </label>
          <label class="field field--full"
            ><span>PanelVersion 编排 JSON</span
            ><textarea v-model="versionForm.panels_json" rows="7" />
          </label>
        </template>
        <div class="form-actions field--full">
          <button class="button-secondary" type="button" @click="versionOpen = false">取消</button>
          <button class="button-primary" type="submit" :disabled="saving">保存并激活</button>
        </div>
      </form>
    </AppDialog>

    <AppDialog
      :open="splitOpen"
      :title="`拆分 ${splitTarget?.name ?? 'Shot'}`"
      description="创建新的稳定 Shot 和不可变版本，来源 ScriptLine 与资产引用会保留。"
      @close="splitOpen = false"
    >
      <form class="studio-form" @submit.prevent="confirmSplit">
        <label class="field field--full">
          <span>拆分时间点（毫秒）*</span>
          <input v-model.number="splitAtMs" type="number" min="100" required />
        </label>
        <p class="field--full">
          原镜头 {{ splitTarget ? shotDuration(splitTarget) : 0 }}ms，后半段时长为
          {{ Math.max(100, (splitTarget ? shotDuration(splitTarget) : 0) - splitAtMs) }}ms。
        </p>
        <div class="form-actions field--full">
          <button class="button-secondary" type="button" @click="splitOpen = false">取消</button>
          <button class="button-primary" type="submit" :disabled="saving">确认拆分</button>
        </div>
      </form>
    </AppDialog>

    <AppDialog
      :open="mergeOpen"
      :title="`合并 ${mergeTarget?.name ?? 'Shot'}`"
      description="只能合并同场景镜头；新镜头继承来源引用并保留原镜头历史。"
      @close="mergeOpen = false"
    >
      <form class="studio-form" @submit.prevent="confirmMerge">
        <label class="field field--full">
          <span>合并对象 *</span>
          <select v-model="mergeOtherId" required>
            <option value="">请选择同场景 Shot</option>
            <option
              v-for="candidate in mergeTarget ? mergeCandidates(mergeTarget) : []"
              :key="candidate.id"
              :value="candidate.id"
            >
              {{ candidate.name }}
            </option>
          </select>
        </label>
        <div class="form-actions field--full">
          <button class="button-secondary" type="button" @click="mergeOpen = false">取消</button>
          <button class="button-primary" type="submit" :disabled="saving || !mergeOtherId">
            确认合并
          </button>
        </div>
      </form>
    </AppDialog>

    <AppDialog
      :open="motionEditorOpen"
      :title="`编辑 ${motionEditTarget?.name ?? '动态漫面板'}`"
      :wide="true"
      description="保存新的不可变 PanelVersion；对白、图层和动作分别持久化到独立表。"
      @close="motionEditorOpen = false"
    >
      <form class="studio-form" @submit.prevent="saveMotionPanelVersion">
        <label class="field field--full"
          ><span>画面构图</span><textarea v-model="motionEditForm.composition" rows="2" />
        </label>
        <label class="field"
          ><span>阅读节奏</span><input v-model="motionEditForm.reading_rhythm"
        /></label>
        <label class="field"><span>转场</span><input v-model="motionEditForm.transition" /></label>
        <label class="field"
          ><span>入画方向</span><input v-model="motionEditForm.enter_direction"
        /></label>
        <label class="field"
          ><span>离场方向</span><input v-model="motionEditForm.exit_direction"
        /></label>
        <label class="field field--full"
          ><span>声音提示</span><input v-model="motionEditForm.sound_hint"
        /></label>
        <label class="field"
          ><span>裁切 X</span><input v-model.number="motionEditForm.crop_x" type="number" min="0"
        /></label>
        <label class="field"
          ><span>裁切 Y</span><input v-model.number="motionEditForm.crop_y" type="number" min="0"
        /></label>
        <label class="field"
          ><span>裁切宽</span
          ><input v-model.number="motionEditForm.crop_width" type="number" min="1"
        /></label>
        <label class="field"
          ><span>裁切高</span
          ><input v-model.number="motionEditForm.crop_height" type="number" min="1"
        /></label>
        <label class="field field--full"
          ><span>对白气泡 JSON</span><textarea v-model="motionEditForm.dialogues_json" rows="4" />
        </label>
        <label class="field field--full"
          ><span>角色/背景/前景/特效层 JSON</span
          ><textarea v-model="motionEditForm.layers_json" rows="4" />
        </label>
        <label class="field field--full"
          ><span>局部动作、表情、平移、推拉 JSON</span
          ><textarea v-model="motionEditForm.motions_json" rows="5" />
        </label>
        <div class="form-actions field--full">
          <button class="button-secondary" type="button" @click="motionEditorOpen = false">
            取消
          </button>
          <button class="button-primary" type="submit" :disabled="saving">保存并激活</button>
        </div>
      </form>
    </AppDialog>

    <AppDialog :open="deleteOpen" title="归档编排资料？" @close="deleteOpen = false">
      <div class="danger-confirm">
        <p>
          确认归档 <strong>{{ deleteTarget?.stable.name }}</strong>？存在 Shot、Storyboard
          或媒体引用时服务端会拒绝。
        </p>
        <div class="form-actions">
          <button class="button-secondary" type="button" @click="deleteOpen = false">取消</button>
          <button class="button-danger" type="button" :disabled="saving" @click="deleteStable">
            确认归档
          </button>
        </div>
      </div>
    </AppDialog>
  </section>
</template>

<style scoped>
.storyboard-page {
  display: grid;
  min-width: 0;
  gap: 24px;
}

.storyboard-context,
.storyboard-section {
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  background: var(--color-surface-raised);
}

.storyboard-context {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  padding: 16px 20px;
}

.view-switch {
  display: inline-flex;
  gap: 3px;
  margin-left: auto;
  padding: 3px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  background: var(--color-bg-deep);
}

.view-switch button {
  min-height: 32px;
  padding: 4px 12px;
  border: 0;
  border-radius: var(--radius-sm);
  color: var(--color-text-secondary);
  background: transparent;
  cursor: pointer;
}

.view-switch button.active {
  color: var(--color-text-primary);
  background: var(--color-action-soft-strong);
}

.storyboard-section {
  min-width: 0;
  padding: 22px;
}

.storyboard-section__heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 20px;
  margin-bottom: 18px;
}

.storyboard-section__heading p,
.storyboard-digest {
  color: var(--color-text-secondary);
}

.storyboard-cards {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 340px), 1fr));
  gap: 16px;
}

.storyboard-card {
  display: grid;
  gap: 14px;
  padding: 18px;
  min-width: 0;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  background: var(--color-bg-deep);
}

.storyboard-card header,
.storyboard-card footer,
.storyboard-version-list > div,
.form-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.storyboard-card h3,
.storyboard-section h2 {
  margin: 0;
}

.storyboard-digest {
  overflow-wrap: anywhere;
  font-family: monospace;
  font-size: 0.78rem;
}

.storyboard-version-list {
  display: grid;
  gap: 6px;
}

.shot-actions,
.table-actions,
.motion-structure {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.motion-structure,
.motion-detail {
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
}

.motion-detail {
  padding: 6px 8px;
  border-left: 2px solid var(--color-action-soft-strong);
  background: var(--color-bg-deep);
}

.storyboard-table-wrap {
  width: 100%;
  min-width: 0;
  max-width: 100%;
  overflow-x: auto;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
}

.storyboard-table {
  width: 100%;
  min-width: 780px;
  border-collapse: collapse;
}

.storyboard-table th,
.storyboard-table td {
  padding: 10px 12px;
  border-bottom: 1px solid var(--color-border-subtle);
  text-align: left;
  vertical-align: top;
}

.storyboard-table th {
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
  background: var(--color-bg-deep);
}

.digest-cell {
  max-width: 320px;
  overflow-wrap: anywhere;
  font-family: monospace;
  font-size: 0.72rem;
}

@media (max-width: 700px) {
  .storyboard-section {
    padding: 16px;
  }

  .storyboard-section__heading {
    flex-direction: column;
    align-items: stretch;
  }

  .view-switch {
    width: 100%;
    margin-left: 0;
  }

  .view-switch button {
    flex: 1;
  }
}
</style>
