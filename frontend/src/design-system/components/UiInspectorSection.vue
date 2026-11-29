<script setup lang="ts">
withDefaults(
  defineProps<{
    title: string;
    eyebrow?: string;
    description?: string;
  }>(),
  { eyebrow: "", description: "" },
);
</script>

<template>
  <section class="ui-inspector-section">
    <div class="ui-inspector-section__heading">
      <div>
        <p v-if="eyebrow" class="ui-inspector-section__eyebrow">{{ eyebrow }}</p>
        <h3 class="ui-inspector-section__title">{{ title }}</h3>
      </div>
      <slot name="actions" />
    </div>
    <p v-if="description" class="ui-inspector-section__description">{{ description }}</p>
    <div class="ui-inspector-section__body">
      <slot />
    </div>
  </section>
</template>
