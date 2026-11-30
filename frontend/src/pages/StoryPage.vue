<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { useRoute } from "vue-router";

import ProjectTabs from "../features/studio/components/ProjectTabs.vue";
import StatePanel from "../features/studio/components/StatePanel.vue";
import StudioPageHeader from "../features/studio/components/StudioPageHeader.vue";
import { studioApi } from "../features/studio/api";
import { errorMessage, formatDate } from "../features/studio/format";
import type { Project, StudioAsset } from "../features/studio/types";
import { storyApi } from "../features/story/api";
import type {
  CharacterBible,
  CharacterBibleVersion,
  CharacterRelationship,
  CharacterRelationshipVersion,
  SourceAnchor,
  SourceDocument,
  SourceKind,
  SourceVersion,
  StoryBible,
  StoryBibleVersion,
} from "../features/story/types";

type StoryTab = "source" | "bible" | "characters";

const route = useRoute();
const projectId = computed(() => String(route.params.projectId ?? ""));
const activeTab = ref<StoryTab>("source");
const loading = ref(true);
const saving = ref(false);
const error = ref("");
const project = ref<Project | null>(null);
const characters = ref<StudioAsset[]>([]);
const sourceDocuments = ref<SourceDocument[]>([]);
const selectedSourceId = ref<string | null>(null);
const sourceVersions = ref<SourceVersion[]>([]);
const sourceAnchors = ref<SourceAnchor[]>([]);
const selectedSourceVersionId = ref<string | null>(null);
const storyBible = ref<StoryBible | null>(null);
const storyVersions = ref<StoryBibleVersion[]>([]);
const characterBibles = ref<CharacterBible[]>([]);
const selectedCharacterBibleId = ref<string | null>(null);
const characterVersions = ref<CharacterBibleVersion[]>([]);
const relationships = ref<CharacterRelationship[]>([]);
const selectedRelationshipId = ref<string | null>(null);
const relationshipVersions = ref<CharacterRelationshipVersion[]>([]);

const sourceForm = reactive({
  title: "",
  source_kind: "IDEA" as SourceKind,
  text_content: "",
  display_language: "zh-CN",
});
const sourceVersionText = ref("");
const storyForm = reactive({
  premise: "",
  theme: "",
  logline: "",
  worldview: "",
  core_conflict: "",
  narrative_voice: "",
  tone: "",
  visual_premise: "",
  source_version_id: "",
  rule_type: "NARRATIVE",
  rulesText: "",
});
const characterBibleAssetId = ref("");
const characterForm = reactive({
  role_function: "",
  public_identity: "",
  private_identity: "",
  age_context: "",
  goal: "",
  motivation: "",
  flaw: "",
  growth_arc: "",
  key_experience: "",
  secret: "",
  knowledge_rule: "",
  restriction_rule: "",
});
const relationshipForm = reactive({
  from_character_asset_id: "",
  to_character_asset_id: "",
  relation_key: "",
  direction_type: "BIDIRECTIONAL" as "DIRECTED" | "BIDIRECTIONAL",
});
const relationshipVersionForm = reactive({
  relation_type: "",
  summary: "",
  public_summary: "",
  private_truth: "",
  intensity: 50,
  start_event_ref: "",
  end_event_ref: "",
});

const selectedSource = computed(
  () => sourceDocuments.value.find((item) => item.id === selectedSourceId.value) ?? null,
);
const selectedSourceVersion = computed(
  () => sourceVersions.value.find((item) => item.id === selectedSourceVersionId.value) ?? null,
);
const selectedCharacterBible = computed(
  () => characterBibles.value.find((item) => item.id === selectedCharacterBibleId.value) ?? null,
);
const selectedRelationship = computed(
  () => relationships.value.find((item) => item.id === selectedRelationshipId.value) ?? null,
);
const characterName = (assetId: string) =>
  characters.value.find((item) => item.id === assetId)?.name ?? "未知角色";
const bibleCharacters = computed(() =>
  characters.value.filter(
    (character) => !characterBibles.value.some((bible) => bible.asset_id === character.id),
  ),
);

async function loadAll() {
  loading.value = true;
  error.value = "";
  try {
    const [
      projectData,
      sourceData,
      characterData,
      bible,
      storyVersionData,
      bibleData,
      relationshipData,
    ] = await Promise.all([
      studioApi.getProject(projectId.value),
      storyApi.listSourceDocuments(projectId.value),
      studioApi.listAssets(projectId.value, "character"),
      storyApi.getStoryBible(projectId.value),
      storyApi.listStoryBibleVersions(projectId.value),
      storyApi.listCharacterBibles(projectId.value),
      storyApi.listCharacterRelationships(projectId.value),
    ]);
    project.value = projectData;
    sourceDocuments.value = sourceData.items;
    characters.value = characterData.items;
    storyBible.value = bible;
    storyVersions.value = storyVersionData;
    characterBibles.value = bibleData.items;
    relationships.value = relationshipData.items;
    if (!selectedSourceId.value && sourceDocuments.value[0]) {
      await selectSource(sourceDocuments.value[0]);
    }
    if (!selectedCharacterBibleId.value && characterBibles.value[0]) {
      await selectCharacterBible(characterBibles.value[0]);
    }
    if (!selectedRelationshipId.value && relationships.value[0]) {
      await selectRelationship(relationships.value[0]);
    }
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    loading.value = false;
  }
}

async function createSource() {
  if (!sourceForm.title.trim() || !sourceForm.text_content.trim()) {
    error.value = "源文标题和正文不能为空";
    return;
  }
  saving.value = true;
  error.value = "";
  try {
    const document = await storyApi.createSourceDocument(projectId.value, {
      title: sourceForm.title,
      source_kind: sourceForm.source_kind,
      display_language: sourceForm.display_language,
      text_content: sourceForm.text_content,
    });
    sourceDocuments.value.unshift(document);
    Object.assign(sourceForm, {
      title: "",
      source_kind: "IDEA",
      text_content: "",
      display_language: "zh-CN",
    });
    await selectSource(document);
    await loadStoryVersions();
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function selectSource(source: SourceDocument) {
  selectedSourceId.value = source.id;
  sourceVersionText.value = "";
  const versions = await storyApi.listSourceVersions(projectId.value, source.id);
  sourceVersions.value = versions;
  const version = versions.find((item) => item.id === source.current_version_id) ?? versions[0];
  if (version) {
    selectedSourceVersionId.value = version.id;
    sourceAnchors.value = await storyApi.listSourceAnchors(projectId.value, version.id);
  } else {
    selectedSourceVersionId.value = null;
    sourceAnchors.value = [];
  }
}

async function selectSourceVersion(version: SourceVersion) {
  selectedSourceVersionId.value = version.id;
  sourceAnchors.value = await storyApi.listSourceAnchors(projectId.value, version.id);
}

async function createSourceVersion() {
  const source = selectedSource.value;
  if (!source || !sourceVersionText.value.trim()) {
    error.value = "请输入新版本源文";
    return;
  }
  saving.value = true;
  error.value = "";
  try {
    await storyApi.createSourceVersion(projectId.value, source.id, {
      title: source.title,
      text_content: sourceVersionText.value,
      make_current: true,
      base_revision: source.revision,
      expected_current_version_id: source.current_version_id,
    });
    const refreshed = await storyApi.getSourceDocument(projectId.value, source.id);
    const index = sourceDocuments.value.findIndex((item) => item.id === refreshed.id);
    if (index >= 0) sourceDocuments.value[index] = refreshed;
    sourceVersionText.value = "";
    await selectSource(refreshed);
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function loadStoryVersions() {
  storyBible.value = await storyApi.getStoryBible(projectId.value);
  storyVersions.value = await storyApi.listStoryBibleVersions(projectId.value);
}

async function saveStoryBible() {
  if (!storyBible.value || !storyForm.premise.trim()) {
    error.value = "故事前提不能为空";
    return;
  }
  saving.value = true;
  error.value = "";
  try {
    const rules = storyForm.rulesText
      .split("\n")
      .map((text) => text.trim())
      .filter(Boolean)
      .map((text, ordinal) => ({
        rule_type: storyForm.rule_type,
        ordinal,
        text,
      }));
    await storyApi.createStoryBibleVersion(projectId.value, {
      premise: storyForm.premise,
      theme: storyForm.theme,
      logline: storyForm.logline,
      worldview: storyForm.worldview,
      core_conflict: storyForm.core_conflict,
      narrative_voice: storyForm.narrative_voice,
      tone: storyForm.tone,
      visual_premise: storyForm.visual_premise,
      source_version_id: storyForm.source_version_id || null,
      rules,
      make_current: true,
      base_revision: storyBible.value.revision,
      expected_current_version_id: storyBible.value.current_version_id,
    });
    await loadStoryVersions();
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function activateStoryVersion(version: StoryBibleVersion) {
  if (!storyBible.value) return;
  try {
    await storyApi.activateStoryBibleVersion(
      projectId.value,
      version.id,
      storyBible.value.revision,
      storyBible.value.current_version_id,
    );
    await loadStoryVersions();
  } catch (cause) {
    error.value = errorMessage(cause);
  }
}

async function createCharacterBible() {
  if (!characterBibleAssetId.value) {
    error.value = "请选择角色资产";
    return;
  }
  saving.value = true;
  error.value = "";
  try {
    const bible = await storyApi.createCharacterBible(projectId.value, characterBibleAssetId.value);
    characterBibles.value.push(bible);
    characterBibleAssetId.value = "";
    await selectCharacterBible(bible);
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function selectCharacterBible(bible: CharacterBible) {
  selectedCharacterBibleId.value = bible.id;
  characterVersions.value = await storyApi.listCharacterBibleVersions(projectId.value, bible.id);
}

async function saveCharacterBibleVersion() {
  const bible = selectedCharacterBible.value;
  if (!bible || !characterForm.role_function.trim()) {
    error.value = "角色功能和目标不能为空";
    return;
  }
  saving.value = true;
  error.value = "";
  try {
    await storyApi.createCharacterBibleVersion(projectId.value, bible.id, {
      ...characterForm,
      make_current: true,
      base_revision: bible.revision,
      expected_current_version_id: bible.current_version_id,
    });
    const refreshed = await storyApi.listCharacterBibles(projectId.value);
    characterBibles.value = refreshed.items;
    const current = characterBibles.value.find((item) => item.id === bible.id);
    if (current) await selectCharacterBible(current);
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function activateCharacterVersion(version: CharacterBibleVersion) {
  const bible = selectedCharacterBible.value;
  if (!bible) return;
  try {
    await storyApi.activateCharacterBibleVersion(
      projectId.value,
      version.id,
      bible.revision,
      bible.current_version_id,
    );
    await loadAll();
  } catch (cause) {
    error.value = errorMessage(cause);
  }
}

async function createRelationship() {
  if (
    !relationshipForm.from_character_asset_id ||
    !relationshipForm.to_character_asset_id ||
    !relationshipForm.relation_key.trim()
  ) {
    error.value = "关系双方和关系键不能为空";
    return;
  }
  saving.value = true;
  error.value = "";
  try {
    const relationship = await storyApi.createCharacterRelationship(
      projectId.value,
      relationshipForm,
    );
    relationships.value.push(relationship);
    Object.assign(relationshipForm, {
      from_character_asset_id: "",
      to_character_asset_id: "",
      relation_key: "",
      direction_type: "BIDIRECTIONAL",
    });
    await selectRelationship(relationship);
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function selectRelationship(relationship: CharacterRelationship) {
  selectedRelationshipId.value = relationship.id;
  relationshipVersions.value = await storyApi.listCharacterRelationshipVersions(
    projectId.value,
    relationship.id,
  );
}

async function saveRelationshipVersion() {
  const relationship = selectedRelationship.value;
  if (!relationship || !relationshipVersionForm.relation_type.trim()) {
    error.value = "关系类型不能为空";
    return;
  }
  saving.value = true;
  error.value = "";
  try {
    await storyApi.createCharacterRelationshipVersion(projectId.value, relationship.id, {
      ...relationshipVersionForm,
      make_current: true,
      base_revision: relationship.revision,
      expected_current_version_id: relationship.current_version_id,
    });
    const refreshed = await storyApi.listCharacterRelationships(projectId.value);
    relationships.value = refreshed.items;
    const current = relationships.value.find((item) => item.id === relationship.id);
    if (current) await selectRelationship(current);
  } catch (cause) {
    error.value = errorMessage(cause);
  } finally {
    saving.value = false;
  }
}

async function activateRelationshipVersion(version: CharacterRelationshipVersion) {
  const relationship = selectedRelationship.value;
  if (!relationship) return;
  try {
    await storyApi.activateCharacterRelationshipVersion(
      projectId.value,
      version.id,
      relationship.revision,
      relationship.current_version_id,
    );
    await loadAll();
  } catch (cause) {
    error.value = errorMessage(cause);
  }
}

onMounted(loadAll);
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
      eyebrow="Story foundation"
      title="故事"
      description="保存创意与源文，建立不可变故事版本、角色 Bible 和人物关系。"
    />

    <div v-if="error" class="inline-alert inline-alert--error" role="alert">
      <span>{{ error }}</span>
      <button type="button" @click="error = ''">关闭</button>
    </div>
    <StatePanel v-if="loading" kind="loading" title="正在读取故事资料" />

    <template v-else>
      <nav class="story-tabs" role="tablist" aria-label="故事资料分类">
        <button
          v-for="tab in [
            { key: 'source', label: '源文与创意' },
            { key: 'bible', label: 'Story Bible' },
            { key: 'characters', label: '角色 Bible 与关系' },
          ]"
          :key="tab.key"
          :id="`story-tab-${tab.key}`"
          type="button"
          role="tab"
          :aria-selected="activeTab === tab.key"
          :aria-controls="`story-panel-${tab.key}`"
          :tabindex="activeTab === tab.key ? 0 : -1"
          :class="{ active: activeTab === tab.key }"
          @click="activeTab = tab.key as StoryTab"
        >
          {{ tab.label }}
        </button>
      </nav>

      <div
        v-if="activeTab === 'source'"
        id="story-panel-source"
        class="story-grid"
        role="tabpanel"
        aria-labelledby="story-tab-source"
      >
        <section class="story-panel">
          <header>
            <h2>新建源文</h2>
            <span>IDEA / 纯文本 / Markdown</span>
          </header>
          <form class="studio-form" @submit.prevent="createSource">
            <label class="field">
              <span>标题 *</span>
              <input v-model="sourceForm.title" maxlength="180" required />
            </label>
            <label class="field">
              <span>类型</span>
              <select v-model="sourceForm.source_kind">
                <option value="IDEA">故事创意</option>
                <option value="PLAIN_TEXT">纯文本</option>
                <option value="MARKDOWN">Markdown</option>
              </select>
            </label>
            <label class="field field--full">
              <span>正文 *</span>
              <textarea v-model="sourceForm.text_content" rows="10" required />
            </label>
            <div class="form-actions">
              <button class="button-primary" type="submit" :disabled="saving">保存源文</button>
            </div>
          </form>
        </section>

        <section class="story-panel">
          <header>
            <h2>源文版本</h2>
            <span>{{ sourceDocuments.length }} 份源文</span>
          </header>
          <div v-if="!sourceDocuments.length" class="empty-copy">还没有源文。</div>
          <div v-else class="version-list">
            <button
              v-for="source in sourceDocuments"
              :key="source.id"
              type="button"
              :class="{ active: selectedSourceId === source.id }"
              @click="selectSource(source)"
            >
              <strong>{{ source.title }}</strong>
              <small>{{ source.source_kind }} · 第 {{ source.revision }} 修订</small>
            </button>
          </div>
          <div v-if="selectedSource" class="version-detail">
            <h3>{{ selectedSource.title }}</h3>
            <div class="stack">
              <button
                v-for="version in sourceVersions"
                :key="version.id"
                type="button"
                :class="{ active: selectedSourceVersionId === version.id }"
                @click="selectSourceVersion(version)"
              >
                v{{ version.version_no }}
                <span>
                  {{ selectedSource.current_version_id === version.id ? "当前" : "历史" }}
                </span>
              </button>
            </div>
            <textarea
              v-if="selectedSourceVersion"
              class="readonly-source"
              readonly
              :value="selectedSourceVersion.text_content"
              rows="10"
            />
            <label class="field field--full">
              <span>保存新版本</span>
              <textarea v-model="sourceVersionText" rows="6" />
            </label>
            <button
              class="button-secondary"
              type="button"
              :disabled="saving"
              @click="createSourceVersion"
            >
              保存为新当前版本
            </button>
          </div>
        </section>

        <section class="story-panel story-panel--wide">
          <header>
            <h2>段落锚点</h2>
            <span>{{ sourceAnchors.length }} 个锚点</span>
          </header>
          <div v-if="!sourceAnchors.length" class="empty-copy">选择版本后显示锚点。</div>
          <ol v-else class="anchor-list">
            <li v-for="anchor in sourceAnchors" :key="anchor.id">
              <strong>{{ anchor.paragraph_path }}</strong>
              <span>{{ anchor.start_codepoint }}–{{ anchor.end_codepoint }}</span>
              <p>{{ anchor.snippet }}</p>
              <code>{{ anchor.anchor_digest.slice(0, 12) }}</code>
            </li>
          </ol>
        </section>
      </div>

      <div
        v-else-if="activeTab === 'bible'"
        id="story-panel-bible"
        class="story-grid"
        role="tabpanel"
        aria-labelledby="story-tab-bible"
      >
        <section class="story-panel">
          <header>
            <h2>Story Bible</h2>
            <span>保存生成新版本</span>
          </header>
          <form class="studio-form" @submit.prevent="saveStoryBible">
            <label class="field field--full"
              ><span>故事前提 *</span><textarea v-model="storyForm.premise" rows="3" />
            </label>
            <label class="field"><span>主题</span><input v-model="storyForm.theme" /></label>
            <label class="field"
              ><span>一句话故事</span><input v-model="storyForm.logline"
            /></label>
            <label class="field field--full"
              ><span>世界观</span><textarea v-model="storyForm.worldview" rows="3" />
            </label>
            <label class="field"
              ><span>核心冲突</span><textarea v-model="storyForm.core_conflict" rows="3" />
            </label>
            <label class="field"
              ><span>叙事视角</span><textarea v-model="storyForm.narrative_voice" rows="3" />
            </label>
            <label class="field"><span>基调</span><input v-model="storyForm.tone" /></label>
            <label class="field"
              ><span>视觉前提</span><input v-model="storyForm.visual_premise"
            /></label>
            <label class="field field--full">
              <span>来源版本</span>
              <select v-model="storyForm.source_version_id">
                <option value="">不绑定源文</option>
                <option v-for="version in sourceVersions" :key="version.id" :value="version.id">
                  {{ selectedSource?.title }} · v{{ version.version_no }}
                </option>
              </select>
            </label>
            <label class="field">
              <span>规则类型</span>
              <select v-model="storyForm.rule_type">
                <option value="WORLD">世界规则</option>
                <option value="NARRATIVE">叙事规则</option>
                <option value="TONE">基调规则</option>
                <option value="CONTINUITY">连续性规则</option>
                <option value="LEGAL">合规规则</option>
              </select>
            </label>
            <label class="field field--full"
              ><span>规则（每行一条）</span><textarea v-model="storyForm.rulesText" rows="5" />
            </label>
            <div class="form-actions">
              <button class="button-primary" type="submit" :disabled="saving">
                保存新版本并激活
              </button>
            </div>
          </form>
        </section>
        <section class="story-panel">
          <header>
            <h2>版本历史</h2>
            <span>当前修订 {{ storyBible?.revision ?? 1 }}</span>
          </header>
          <article v-for="version in storyVersions" :key="version.id" class="version-card">
            <div class="version-card__head">
              <strong
                >v{{ version.version_no }} ·
                {{ version.logline || version.theme || "未命名" }}</strong
              >
              <span>{{ storyBible?.current_version_id === version.id ? "当前" : "历史" }}</span>
            </div>
            <p>{{ version.premise }}</p>
            <ul>
              <li v-for="rule in version.rules" :key="`${version.id}-${rule.ordinal}`">
                {{ rule.text }}
              </li>
            </ul>
            <button
              v-if="storyBible?.current_version_id !== version.id"
              class="button-secondary"
              type="button"
              @click="activateStoryVersion(version)"
            >
              激活
            </button>
            <small>{{ formatDate(version.created_at) }}</small>
          </article>
          <div v-if="!storyVersions.length" class="empty-copy">还没有 Story Bible 版本。</div>
        </section>
      </div>

      <div
        v-else
        id="story-panel-characters"
        class="story-grid"
        role="tabpanel"
        aria-labelledby="story-tab-characters"
      >
        <section class="story-panel">
          <header>
            <h2>创建 Character Bible</h2>
            <span>绑定真实角色资产</span>
          </header>
          <div class="inline-form">
            <select v-model="characterBibleAssetId">
              <option value="">选择角色</option>
              <option
                v-for="character in bibleCharacters"
                :key="character.id"
                :value="character.id"
              >
                {{ character.name }}
              </option>
            </select>
            <button
              class="button-primary"
              type="button"
              :disabled="saving"
              @click="createCharacterBible"
            >
              创建
            </button>
          </div>
          <div class="version-list">
            <button
              v-for="bible in characterBibles"
              :key="bible.id"
              type="button"
              :class="{ active: selectedCharacterBibleId === bible.id }"
              @click="selectCharacterBible(bible)"
            >
              <strong>{{ characterName(bible.asset_id) }}</strong>
              <small>{{ bible.current_version_id ? "已有当前版本" : "尚无版本" }}</small>
            </button>
          </div>
        </section>

        <section class="story-panel">
          <header>
            <h2>角色版本</h2>
            <span>{{
              selectedCharacterBible ? `修订 ${selectedCharacterBible.revision}` : "未选择"
            }}</span>
          </header>
          <form
            v-if="selectedCharacterBible"
            class="studio-form"
            @submit.prevent="saveCharacterBibleVersion"
          >
            <label class="field"
              ><span>角色功能 *</span><input v-model="characterForm.role_function"
            /></label>
            <label class="field"
              ><span>公开身份</span><input v-model="characterForm.public_identity"
            /></label>
            <label class="field"
              ><span>私密身份</span><input v-model="characterForm.private_identity"
            /></label>
            <label class="field"
              ><span>年龄语境</span><input v-model="characterForm.age_context"
            /></label>
            <label class="field"
              ><span>目标</span><textarea v-model="characterForm.goal" rows="2" />
            </label>
            <label class="field"
              ><span>动机</span><textarea v-model="characterForm.motivation" rows="2" />
            </label>
            <label class="field"
              ><span>缺陷</span><textarea v-model="characterForm.flaw" rows="2" />
            </label>
            <label class="field"
              ><span>成长弧</span><textarea v-model="characterForm.growth_arc" rows="2" />
            </label>
            <label class="field field--full"
              ><span>关键经历</span><textarea v-model="characterForm.key_experience" rows="2" />
            </label>
            <label class="field"
              ><span>秘密</span><textarea v-model="characterForm.secret" rows="2" />
            </label>
            <label class="field"
              ><span>知情规则</span><textarea v-model="characterForm.knowledge_rule" rows="2" />
            </label>
            <label class="field"
              ><span>限制规则</span><textarea v-model="characterForm.restriction_rule" rows="2" />
            </label>
            <div class="form-actions">
              <button class="button-primary" type="submit" :disabled="saving">保存并激活</button>
            </div>
          </form>
          <div class="version-list compact">
            <button v-for="version in characterVersions" :key="version.id" type="button">
              v{{ version.version_no }} · {{ version.role_function }}
              <span>{{
                selectedCharacterBible?.current_version_id === version.id ? "当前" : "历史"
              }}</span>
              <span
                v-if="selectedCharacterBible?.current_version_id !== version.id"
                @click.stop="activateCharacterVersion(version)"
                >激活</span
              >
            </button>
          </div>
        </section>

        <section class="story-panel story-panel--wide">
          <header>
            <h2>角色关系</h2>
            <span>稳定对象 + 不可变版本</span>
          </header>
          <form class="studio-form inline-form" @submit.prevent="createRelationship">
            <select v-model="relationshipForm.from_character_asset_id" required>
              <option value="">起始角色</option>
              <option v-for="character in characters" :key="character.id" :value="character.id">
                {{ character.name }}
              </option>
            </select>
            <select v-model="relationshipForm.to_character_asset_id" required>
              <option value="">目标角色</option>
              <option v-for="character in characters" :key="character.id" :value="character.id">
                {{ character.name }}
              </option>
            </select>
            <input v-model="relationshipForm.relation_key" placeholder="关系键" required />
            <select v-model="relationshipForm.direction_type">
              <option value="BIDIRECTIONAL">双向</option>
              <option value="DIRECTED">单向</option>
            </select>
            <button class="button-secondary" type="submit" :disabled="saving">创建关系</button>
          </form>
          <div class="relationship-layout">
            <div class="version-list">
              <button
                v-for="relationship in relationships"
                :key="relationship.id"
                type="button"
                :class="{ active: selectedRelationshipId === relationship.id }"
                @click="selectRelationship(relationship)"
              >
                <strong
                  >{{ characterName(relationship.from_character_asset_id) }} ↔
                  {{ characterName(relationship.to_character_asset_id) }}</strong
                >
                <small>{{ relationship.relation_key }} · {{ relationship.direction_type }}</small>
              </button>
            </div>
            <form
              v-if="selectedRelationship"
              class="studio-form"
              @submit.prevent="saveRelationshipVersion"
            >
              <label class="field"
                ><span>关系类型 *</span><input v-model="relationshipVersionForm.relation_type"
              /></label>
              <label class="field"
                ><span>强度 0–100</span
                ><input
                  v-model.number="relationshipVersionForm.intensity"
                  type="number"
                  min="0"
                  max="100"
              /></label>
              <label class="field field--full"
                ><span>公开摘要</span
                ><textarea v-model="relationshipVersionForm.public_summary" rows="2" />
              </label>
              <label class="field field--full"
                ><span>内部摘要</span
                ><textarea v-model="relationshipVersionForm.summary" rows="2" />
              </label>
              <label class="field field--full"
                ><span>私密真相</span
                ><textarea v-model="relationshipVersionForm.private_truth" rows="2" />
              </label>
              <label class="field"
                ><span>起始事件引用</span><input v-model="relationshipVersionForm.start_event_ref"
              /></label>
              <label class="field"
                ><span>结束事件引用</span><input v-model="relationshipVersionForm.end_event_ref"
              /></label>
              <div class="form-actions">
                <button class="button-primary" type="submit" :disabled="saving">保存并激活</button>
              </div>
            </form>
          </div>
          <div class="version-list compact">
            <button v-for="version in relationshipVersions" :key="version.id" type="button">
              v{{ version.version_no }} · {{ version.relation_type }}
              <span>{{
                selectedRelationship?.current_version_id === version.id ? "当前" : "历史"
              }}</span>
              <span
                v-if="selectedRelationship?.current_version_id !== version.id"
                @click.stop="activateRelationshipVersion(version)"
                >激活</span
              >
            </button>
          </div>
        </section>
      </div>
    </template>
  </section>
</template>

<style scoped>
.story-tabs {
  display: flex;
  gap: 4px;
  margin-bottom: 18px;
  overflow-x: auto;
}
.story-tabs button {
  min-height: 38px;
  padding: 0 14px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-full);
  color: var(--color-text-secondary);
  background: var(--color-surface-raised);
  white-space: nowrap;
}
.story-tabs button.active {
  border-color: var(--color-action-soft-strong);
  color: var(--color-action-primary-hover);
  background: var(--color-action-soft);
}
.story-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(320px, 0.9fr);
  gap: 16px;
}
.story-panel {
  min-width: 0;
  padding: 18px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  background: var(--color-surface-raised);
}
.story-panel--wide {
  grid-column: 1 / -1;
}
.story-panel > header,
.version-card__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.story-panel h2,
.story-panel h3 {
  margin: 0 0 12px;
  font-size: 1rem;
}
.story-panel header {
  margin-bottom: 14px;
}
.story-panel header span,
.story-panel small {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}
.version-list {
  display: grid;
  gap: 6px;
}
.version-list button {
  display: flex;
  min-width: 0;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  text-align: left;
  background: var(--color-bg-deep);
}
.version-list button.active {
  border-color: var(--color-action-primary);
}
.version-list button strong {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.version-list.compact {
  margin-top: 10px;
}
.version-detail {
  margin-top: 16px;
  display: grid;
  gap: 10px;
}
.stack {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}
.stack button {
  padding: 6px 10px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
}
.stack button.active {
  border-color: var(--color-action-primary);
  color: var(--color-action-primary);
}
.readonly-source {
  width: 100%;
  min-height: 150px;
  opacity: 0.9;
}
.anchor-list {
  display: grid;
  gap: 8px;
  margin: 0;
  padding-left: 28px;
}
.anchor-list li {
  padding: 8px 10px;
  border-left: 2px solid var(--color-action-soft-strong);
}
.anchor-list p {
  margin: 4px 0;
}
.anchor-list code {
  color: var(--color-text-tertiary);
}
.empty-copy {
  color: var(--color-text-tertiary);
}
.version-card {
  display: grid;
  gap: 8px;
  padding: 12px 0;
  border-bottom: 1px solid var(--color-border-subtle);
}
.version-card p {
  margin: 0;
  white-space: pre-wrap;
}
.version-card ul {
  margin: 0;
  padding-left: 20px;
}
.inline-form {
  display: flex;
  align-items: end;
  gap: 8px;
  flex-wrap: wrap;
}
.inline-form select,
.inline-form input {
  min-width: 140px;
  flex: 1 1 150px;
}
.relationship-layout {
  display: grid;
  grid-template-columns: minmax(220px, 0.8fr) minmax(0, 1fr);
  gap: 16px;
  margin-top: 14px;
}
@media (max-width: 960px) {
  .story-grid,
  .relationship-layout {
    grid-template-columns: 1fr;
  }
  .story-panel--wide {
    grid-column: auto;
  }
}
</style>
