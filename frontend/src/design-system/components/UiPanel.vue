<script setup lang="ts">
withDefaults(
  defineProps<{
    title?: string;
    description?: string;
    eyebrow?: string;
    padded?: boolean;
  }>(),
  { title: "", description: "", eyebrow: "", padded: true },
);
</script>

<template>
  <section :class="['ui-panel', padded ? 'ui-panel--padded' : 'ui-panel--plain']">
    <header v-if="title || eyebrow || $slots.header" class="ui-panel__header">
      <div>
        <p v-if="eyebrow" class="ui-panel__eyebrow">{{ eyebrow }}</p>
        <h2 v-if="title" class="ui-panel__title">{{ title }}</h2>
        <p v-if="description" class="ui-panel__description">{{ description }}</p>
      </div>
      <slot name="header" />
    </header>
    <div class="ui-panel__body">
      <slot />
    </div>
  </section>
</template>
