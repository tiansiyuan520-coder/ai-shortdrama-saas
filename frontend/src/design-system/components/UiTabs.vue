<script setup lang="ts">
import { nextTick, ref } from "vue";

type TabItem = {
  id: string;
  label: string;
  disabled?: boolean;
};

const model = defineModel<string>({ default: "" });
const props = withDefaults(
  defineProps<{
    tabs: TabItem[];
    ariaLabel?: string;
  }>(),
  { ariaLabel: "标签页" },
);

const tabButtons = ref<HTMLButtonElement[]>([]);

function selectTab(tab: TabItem, focus = false) {
  if (tab.disabled) return;
  model.value = tab.id;
  if (focus) {
    const index = props.tabs.findIndex((item) => item.id === tab.id);
    void nextTick(() => tabButtons.value[index]?.focus());
  }
}

function onKeydown(event: KeyboardEvent, currentIndex: number) {
  const current = props.tabs[currentIndex];
  if (!current) return;
  let targetIndex: number;
  if (event.key === "ArrowRight") {
    targetIndex = (currentIndex + 1) % props.tabs.length;
  } else if (event.key === "ArrowLeft") {
    targetIndex = (currentIndex - 1 + props.tabs.length) % props.tabs.length;
  } else if (event.key === "Home") {
    targetIndex = 0;
  } else if (event.key === "End") {
    targetIndex = props.tabs.length - 1;
  } else {
    return;
  }
  event.preventDefault();
  for (let offset = 0; offset < props.tabs.length; offset += 1) {
    const candidate =
      event.key === "ArrowLeft"
        ? props.tabs[(targetIndex - offset + props.tabs.length) % props.tabs.length]
        : props.tabs[(targetIndex + offset) % props.tabs.length];
    if (candidate && !candidate.disabled) {
      selectTab(candidate, true);
      return;
    }
  }
}

function setTabRef(element: unknown, index: number) {
  if (element instanceof HTMLButtonElement) {
    tabButtons.value[index] = element;
  }
}
</script>

<template>
  <div class="ui-tabs-group">
    <div class="ui-tabs" role="tablist" :aria-label="ariaLabel">
      <button
        v-for="(tab, index) in tabs"
        :key="tab.id"
        :ref="(element) => setTabRef(element, index)"
        type="button"
        role="tab"
        class="ui-tab"
        :aria-selected="model === tab.id"
        :tabindex="model === tab.id ? 0 : -1"
        :disabled="tab.disabled"
        @click="selectTab(tab)"
        @keydown="onKeydown($event, index)"
      >
        {{ tab.label }}
      </button>
    </div>
    <slot :active-tab="model" />
  </div>
</template>
