<script setup lang="ts">
withDefaults(
  defineProps<{
    ariaLabel?: string;
  }>(),
  { ariaLabel: "拆分工作区" },
);
</script>

<template>
  <div
    :class="['ui-split-workspace', { 'ui-split-workspace--no-sidebar': !$slots.sidebar }]"
    :aria-label="ariaLabel"
  >
    <aside v-if="$slots.sidebar" class="ui-split-workspace__sidebar">
      <slot name="sidebar" />
    </aside>
    <main class="ui-split-workspace__main">
      <slot />
    </main>
    <aside class="ui-split-workspace__inspector">
      <slot name="inspector" />
    </aside>
  </div>
</template>
