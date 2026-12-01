<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";

import {
  UiButton,
  UiEmptyState,
  UiErrorState,
  UiLoadingState,
  UiStatusBadge,
} from "../../../design-system";
import { errorMessage } from "../../studio/format";
import { PRODUCTION_TYPE_LABELS, type ProductionType } from "../../studio/types";
import { styleCatalogApi } from "../api";
import {
  STYLE_DIMENSION_LABELS,
  STYLE_MEDIA_ROLE_LABELS,
  deterministicBadges,
  styleSampleNotice,
} from "../catalog";
import type { StyleCatalogItem, StyleCatalogResponse } from "../types";

const props = withDefaults(
  defineProps<{
    productionType: ProductionType;
    selectedStyleId?: string | null;
    selectedGenreKey?: string | null;
    disabled?: boolean;
  }>(),
  {
    selectedStyleId: null,
    selectedGenreKey: null,
    disabled: false,
  },
);

const emit = defineEmits<{
  select: [style: StyleCatalogItem, genreKey: string];
}>();

const catalog = ref<StyleCatalogResponse | null>(null);
const loading = ref(true);
const loadError = ref("");
const genreFilter = ref(props.selectedGenreKey ?? "");
const tagFilter = ref("");
const previewed = ref<StyleCatalogItem | null>(null);
const advancedFiltersOpen = ref(false);

const selectedGenreLabel = computed(
  () => catalog.value?.genres.find((genre) => genre.genre_key === genreFilter.value)?.label ?? "",
);
const tagsByDimension = computed(() => {
  const grouped = new Map<string, { key: string; label: string }[]>();
  for (const tag of catalog.value?.tags ?? []) {
    const rows = grouped.get(tag.dimension) ?? [];
    if (!rows.some((row) => row.key === tag.tag_key)) {
      rows.push({ key: tag.tag_key, label: tag.label });
    }
    grouped.set(tag.dimension, rows);
  }
  return [...grouped.entries()].map(([dimension, rows]) => ({
    dimension,
    label: STYLE_DIMENSION_LABELS[dimension] ?? dimension,
    rows,
  }));
});

function isSelected(item: StyleCatalogItem, genreKey = genreFilter.value) {
  return (
    item.style_id === props.selectedStyleId &&
    (!props.selectedGenreKey || props.selectedGenreKey === genreKey)
  );
}

function selectStyle(item: StyleCatalogItem, genreKey = genreFilter.value) {
  if (props.disabled || isSelected(item) || !genreKey) return;
  emit("select", item, genreKey);
}

async function loadCatalog() {
  loading.value = true;
  loadError.value = "";
  previewed.value = null;
  try {
    catalog.value = await styleCatalogApi.listCatalog({
      production_type: props.productionType,
      genre: genreFilter.value || undefined,
      tag: tagFilter.value || undefined,
    });
  } catch (cause) {
    loadError.value = errorMessage(cause);
  } finally {
    loading.value = false;
  }
}

watch(
  () => props.productionType,
  () => {
    genreFilter.value = "";
    tagFilter.value = "";
    void loadCatalog();
  },
);
watch([genreFilter, tagFilter], () => {
  void loadCatalog();
});

onMounted(loadCatalog);
</script>

<template>
  <section class="style-library" aria-label="视觉风格库">
    <section class="style-step" aria-labelledby="style-genre-title">
      <div class="style-step__heading">
        <span>01</span>
        <div>
          <p class="eyebrow">STORY GENRE</p>
          <h3 id="style-genre-title">先确定故事题材</h3>
          <p>
            当前作品类型：{{ PRODUCTION_TYPE_LABELS[productionType] }}。题材决定故事类型，
            它和后面的画面风格不是同一维度。
          </p>
        </div>
      </div>
      <div class="genre-choice-grid">
        <button
          v-for="genre in catalog?.genres ?? []"
          :key="genre.genre_key"
          type="button"
          :class="{ active: genre.genre_key === genreFilter }"
          :aria-pressed="genre.genre_key === genreFilter"
          :disabled="loading || disabled"
          @click="genreFilter = genre.genre_key"
        >
          {{ genre.label }}
        </button>
      </div>
    </section>

    <section class="style-step" aria-labelledby="style-visual-title">
      <div class="style-step__heading">
        <span>02</span>
        <div>
          <p class="eyebrow">VISUAL DIRECTION</p>
          <h3 id="style-visual-title">
            {{
              genreFilter ? `适合「${selectedGenreLabel}」的画面方向` : "先选题材，再选择画面方向"
            }}
          </h3>
          <p>同一题材可以对应不同色彩、光线、材质和镜头语言。</p>
        </div>
        <UiButton
          variant="ghost"
          size="sm"
          :aria-expanded="advancedFiltersOpen"
          @click="advancedFiltersOpen = !advancedFiltersOpen"
        >
          {{ advancedFiltersOpen ? "收起筛选" : "更多筛选" }}
        </UiButton>
      </div>

      <div v-if="advancedFiltersOpen" class="style-advanced-filter">
        <label>
          <span>按画面特征进一步筛选</span>
          <select v-model="tagFilter" :disabled="loading || disabled">
            <option value="">全部特征</option>
            <optgroup v-for="group in tagsByDimension" :key="group.dimension" :label="group.label">
              <option v-for="tag in group.rows" :key="tag.key" :value="tag.key">
                {{ tag.label }}
              </option>
            </optgroup>
          </select>
        </label>
        <p>
          {{
            genreFilter
              ? "卡片会按题材和画面特征筛选；选中的风格会保存为稳定版本。"
              : "不选题材也可以浏览样例，但选择按钮会保持关闭。"
          }}
        </p>
      </div>
    </section>

    <UiLoadingState
      v-if="loading"
      title="正在读取视觉风格"
      description="从服务端读取当前作品类型的风格版本、样例和授权状态。"
    />
    <UiErrorState v-else-if="loadError" title="风格库加载失败" :description="loadError">
      <UiButton variant="secondary" @click="loadCatalog">重新加载</UiButton>
    </UiErrorState>
    <UiEmptyState
      v-else-if="!catalog?.items.length"
      title="当前筛选下没有风格"
      description="可以更换故事题材或风格特征。不会展示随机推荐或伪造样例。"
    >
      <UiButton v-if="tagFilter" variant="secondary" @click="tagFilter = ''">
        清除特征筛选
      </UiButton>
    </UiEmptyState>

    <template v-else>
      <section v-if="previewed" class="style-preview" aria-label="风格完整样例预览">
        <div class="style-preview__gallery">
          <img
            class="style-preview__hero"
            :src="previewed.cover.preview_url"
            :alt="previewed.cover.alt_text"
          />
          <div class="style-preview__references">
            <figure v-for="media in previewed.references" :key="media.id">
              <img :src="media.content_url" :alt="media.alt_text" loading="lazy" />
              <figcaption>{{ STYLE_MEDIA_ROLE_LABELS[media.media_role] }}</figcaption>
            </figure>
          </div>
        </div>

        <div class="style-preview__details">
          <div class="style-preview__topline">
            <div>
              <p class="eyebrow">FULL SAMPLE / V{{ previewed.version_no }}</p>
              <h4>{{ previewed.name }}</h4>
            </div>
            <UiButton variant="ghost" size="sm" @click="previewed = null">关闭预览</UiButton>
          </div>
          <p>{{ previewed.one_line_description }}</p>
          <p class="style-preview__notice">{{ styleSampleNotice(previewed) }}</p>

          <dl class="style-spec-grid">
            <div>
              <dt>色彩</dt>
              <dd>{{ previewed.color_palette }}</dd>
            </div>
            <div>
              <dt>光线</dt>
              <dd>{{ previewed.lighting }}</dd>
            </div>
            <div>
              <dt>材质</dt>
              <dd>{{ previewed.materials }}</dd>
            </div>
            <div>
              <dt>人物比例</dt>
              <dd>{{ previewed.character_proportion }}</dd>
            </div>
            <div>
              <dt>镜头语言</dt>
              <dd>{{ previewed.camera_language }}</dd>
            </div>
            <div>
              <dt>渲染特征</dt>
              <dd>{{ previewed.render_features }}</dd>
            </div>
          </dl>

          <div class="style-preview__genres">
            <span>适用题材</span>
            <div>
              <button
                v-for="genre in previewed.genres"
                :key="genre.genre_key"
                type="button"
                :class="{ active: genre.genre_key === genreFilter }"
                @click="genreFilter = genre.genre_key"
              >
                {{ genre.label }}
              </button>
            </div>
          </div>

          <div class="style-preview__rights">
            <strong>素材与授权边界</strong>
            <span>{{ previewed.sample_verification_note }}</span>
            <span>{{ previewed.cover.usage_note }}</span>
          </div>

          <div class="style-preview__actions">
            <UiButton
              :disabled="!genreFilter || disabled || isSelected(previewed)"
              @click="selectStyle(previewed)"
            >
              {{ isSelected(previewed) ? "已选择这种风格" : "选择这种风格" }}
            </UiButton>
            <span v-if="!genreFilter">先在左侧或卡片上方选择故事题材</span>
          </div>
        </div>
      </section>

      <div v-if="!previewed" class="style-card-grid">
        <article
          v-for="item in catalog.items"
          :key="item.style_id"
          class="style-card"
          :class="{ selected: isSelected(item), disabled }"
        >
          <button
            type="button"
            class="style-card__cover"
            :aria-label="`查看 ${item.name} 完整样例`"
            @click="previewed = item"
          >
            <img :src="item.cover.content_url" :alt="item.cover.alt_text" loading="lazy" />
            <span>查看完整样例</span>
          </button>
          <div class="style-card__body">
            <div class="style-card__badges">
              <span v-if="isSelected(item)" class="selected-badge">✓ 已选</span>
              <UiStatusBadge
                v-for="badge in deterministicBadges(item)"
                :key="badge"
                tone="info"
                :label="badge"
              />
            </div>
            <h4>{{ item.name }}</h4>
            <p>{{ item.one_line_description }}</p>
            <div class="style-card__tags" aria-label="风格特征">
              <span v-for="tag in item.tags" :key="`${tag.dimension}-${tag.tag_key}`">
                {{ tag.label }}
              </span>
            </div>
            <div class="style-card__genres">
              <span v-for="genre in item.genres" :key="genre.genre_key">{{ genre.label }}</span>
            </div>
          </div>
          <footer class="style-card__footer">
            <UiButton variant="ghost" size="sm" @click="previewed = item">完整样例</UiButton>
            <UiButton
              size="sm"
              :disabled="!genreFilter || disabled || isSelected(item)"
              @click="selectStyle(item)"
            >
              {{ isSelected(item) ? "已选择" : genreFilter ? "选择这种风格" : "先选题材" }}
            </UiButton>
          </footer>
        </article>
      </div>

      <p class="style-library__disclaimer">
        所有样例均为用户提供的开发期原型素材，状态为
        <code>USER_PROVIDED_PROTOTYPE_COMMERCIAL_CLEARANCE_PENDING</code
        >。商用前必须替换或完成来源与授权复核；AI 标识由服务端固定字段生成，不随机变化。
      </p>
    </template>
  </section>
</template>

<style scoped>
.style-library {
  display: grid;
  min-width: 0;
  gap: var(--space-lg);
}

.style-step {
  display: grid;
  gap: var(--space-md);
  padding: var(--space-lg);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  background: var(--color-surface-panel);
}

.style-step__heading {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: start;
  gap: var(--space-md);
}

.style-step__heading > span {
  display: grid;
  width: 34px;
  height: 34px;
  place-items: center;
  border: 1px solid var(--color-selection-border);
  border-radius: 50%;
  color: var(--color-text-primary);
  background: var(--color-selection-soft);
  font-family: var(--font-code);
  font-size: var(--text-xs);
}

.style-step__heading h3 {
  margin: 4px 0;
  font-family: var(--font-editorial);
  font-size: var(--text-xl);
  letter-spacing: -0.03em;
}

.style-step__heading p:not(.eyebrow) {
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
  line-height: var(--leading-sm);
}

.genre-choice-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(92px, 1fr));
  gap: var(--space-sm);
}

.genre-choice-grid button {
  min-height: 42px;
  padding: 0 var(--space-md);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  color: var(--color-text-secondary);
  background: var(--color-bg-deep);
  font: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
}

.genre-choice-grid button:hover {
  color: var(--color-text-primary);
  border-color: var(--color-border-strong);
}

.genre-choice-grid button.active {
  border-color: var(--color-selection-border);
  color: var(--color-text-primary);
  background: var(--color-selection-soft);
}

.style-advanced-filter {
  display: grid;
  grid-template-columns: minmax(220px, 280px) minmax(0, 1fr);
  align-items: end;
  gap: var(--space-md);
  padding-top: var(--space-md);
  border-top: 1px solid var(--color-border-subtle);
}

.style-advanced-filter label {
  display: grid;
  gap: var(--space-xs);
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.style-advanced-filter select {
  min-height: var(--control-md);
  padding: 0 var(--space-sm);
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-md);
  color: var(--color-text-primary);
  background: var(--color-surface-raised);
}

.style-advanced-filter p {
  margin: 0 0 var(--space-sm);
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
  line-height: var(--leading-sm);
}

.style-library__header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-lg);
  padding: var(--space-lg);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  background:
    radial-gradient(circle at 90% 0, rgb(238 176 104 / 10%), transparent 40%),
    var(--color-surface-panel);
}

.style-library__header h3 {
  margin: var(--space-xs) 0;
  font-family: var(--font-editorial);
  font-size: var(--text-xl);
}

.style-library__header p {
  max-width: 720px;
  margin: 0;
  color: var(--color-text-secondary);
  line-height: var(--leading-md);
}

.style-library__filters {
  display: grid;
  grid-template-columns: minmax(180px, 220px) minmax(180px, 220px) minmax(0, 1fr);
  align-items: end;
  gap: var(--space-md);
}

.style-library__filters label {
  display: grid;
  gap: var(--space-xs);
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

.style-library__filters select {
  width: 100%;
  min-height: var(--control-md);
  padding: 0 var(--space-sm);
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-md);
  color: var(--color-text-primary);
  background: var(--color-surface-raised);
}

.style-library__filter-note {
  display: grid;
  gap: 3px;
  padding: 10px var(--space-md);
  border-left: 2px solid var(--color-action-primary);
  color: var(--color-text-secondary);
  background: var(--color-bg-deep);
}

.style-library__filter-note strong {
  color: var(--color-text-primary);
}

.style-library__filter-note span {
  font-size: var(--text-xs);
  line-height: var(--leading-sm);
}

.style-preview {
  display: grid;
  grid-template-columns: minmax(0, 1.3fr) minmax(320px, 0.7fr);
  gap: var(--space-lg);
  padding: var(--space-lg);
  border: 1px solid var(--color-action-soft-strong);
  border-radius: var(--radius-xl);
  background: var(--color-surface-editor);
}

.style-preview__gallery {
  display: grid;
  min-width: 0;
  gap: var(--space-sm);
}

.style-preview__hero {
  width: 100%;
  aspect-ratio: 3 / 2;
  object-fit: cover;
  border-radius: var(--radius-lg);
  background: var(--color-bg-deep);
}

.style-preview__references {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-sm);
}

.style-preview__references figure {
  min-width: 0;
  margin: 0;
}

.style-preview__references img {
  width: 100%;
  aspect-ratio: 1;
  object-fit: cover;
  border-radius: var(--radius-md);
}

.style-preview__references figcaption {
  padding-top: 4px;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.style-preview__details {
  display: grid;
  align-content: start;
  min-width: 0;
  gap: var(--space-md);
}

.style-preview__topline {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-sm);
}

.style-preview__topline h4 {
  margin: var(--space-xs) 0 0;
  font-family: var(--font-editorial);
  font-size: var(--text-xl);
}

.style-preview__notice {
  padding: var(--space-sm);
  border: 1px solid var(--color-status-warning);
  border-radius: var(--radius-md);
  color: var(--color-status-warning);
  background: var(--color-warning-background);
}

.style-spec-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1px;
  overflow: hidden;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  background: var(--color-border-subtle);
}

.style-spec-grid div {
  min-width: 0;
  padding: var(--space-sm);
  background: var(--color-surface-panel);
}

.style-spec-grid dt {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.style-spec-grid dd {
  margin: 3px 0 0;
  color: var(--color-text-primary);
  font-size: var(--text-sm);
}

.style-preview__genres {
  display: grid;
  gap: var(--space-xs);
}

.style-preview__genres > span,
.style-preview__rights strong {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.style-preview__genres div {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.style-preview__genres button {
  padding: 4px 9px;
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-full);
  color: var(--color-text-secondary);
  background: var(--color-bg-deep);
  cursor: pointer;
}

.style-preview__genres button.active {
  border-color: var(--color-action-primary);
  color: var(--color-action-primary-hover);
}

.style-preview__rights {
  display: grid;
  gap: 3px;
  padding: var(--space-sm);
  border-radius: var(--radius-md);
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
  background: var(--color-bg-deep);
}

.style-preview__actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-sm);
}

.style-preview__actions span {
  color: var(--color-status-warning);
  font-size: var(--text-xs);
}

.style-card-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
  gap: var(--space-md);
}

.style-card {
  display: flex;
  min-width: 0;
  overflow: hidden;
  flex-direction: column;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  background: var(--color-surface-panel);
}

.style-card.selected {
  border-color: var(--color-action-primary);
  box-shadow: 0 0 0 1px var(--color-action-primary);
}

.style-card.disabled {
  opacity: 0.72;
}

.style-card__cover {
  position: relative;
  display: block;
  padding: 0;
  overflow: hidden;
  border: 0;
  color: var(--color-text-primary);
  background: var(--color-bg-deep);
  cursor: pointer;
}

.style-card__cover img {
  width: 100%;
  aspect-ratio: 3 / 2;
  display: block;
  object-fit: cover;
  transition: transform var(--motion-standard);
}

.style-card__cover:hover img {
  transform: scale(1.025);
}

.style-card__cover span {
  position: absolute;
  right: 10px;
  bottom: 10px;
  padding: 5px 9px;
  border-radius: var(--radius-full);
  color: var(--color-text-on-accent);
  font-size: var(--text-xs);
  font-weight: var(--weight-semibold);
  background: var(--color-action-primary);
}

.style-card__body {
  display: grid;
  align-content: start;
  flex: 1;
  gap: var(--space-sm);
  padding: var(--space-md);
}

.style-card__badges {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  min-height: 24px;
  gap: 5px;
}

.selected-badge {
  padding: 3px 7px;
  border: 1px solid var(--color-status-success);
  border-radius: var(--radius-full);
  color: var(--color-status-success);
  font-size: var(--text-xs);
  background: var(--color-success-background);
}

.style-card h4 {
  margin: 0;
  font-family: var(--font-editorial);
  font-size: var(--text-lg);
}

.style-card p {
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
  line-height: var(--leading-md);
}

.style-card__tags,
.style-card__genres {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.style-card__tags span {
  padding: 3px 7px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-full);
  color: var(--color-text-secondary);
  font-size: 0.68rem;
  background: var(--color-bg-deep);
}

.style-card__genres span {
  color: var(--color-action-primary);
  font-size: var(--text-xs);
}

.style-card__footer {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 6px;
  padding: var(--space-sm) var(--space-md) var(--space-md);
}

.style-card__footer .ui-button {
  width: 100%;
}

.style-library__disclaimer {
  margin: 0;
  padding: var(--space-md);
  border: 1px dashed var(--color-border-strong);
  border-radius: var(--radius-md);
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
  line-height: var(--leading-md);
}

.style-library__disclaimer code {
  color: var(--color-text-secondary);
}

@media (max-width: 1100px) {
  .style-preview {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (max-width: 720px) {
  .style-step {
    padding: var(--space-md);
  }

  .style-step__heading {
    grid-template-columns: auto minmax(0, 1fr);
  }

  .style-step__heading > :last-child {
    grid-column: 2;
    justify-self: start;
  }

  .style-advanced-filter {
    grid-template-columns: minmax(0, 1fr);
  }

  .style-library__header {
    flex-direction: column;
  }

  .style-library__filters,
  .style-card-grid,
  .style-spec-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .style-card__footer {
    align-items: stretch;
    flex-direction: column;
  }
}

@media (prefers-reduced-motion: reduce) {
  .style-card__cover img {
    transition: none;
  }
}
</style>
