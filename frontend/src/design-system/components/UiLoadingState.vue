<script setup lang="ts">
withDefaults(
  defineProps<{
    title?: string;
    description?: string;
  }>(),
  {
    title: "正在加载",
    description: "正在从业务服务读取最新数据。",
  },
);
</script>

<template>
  <section class="ui-state ui-state--loading" role="status" aria-live="polite">
    <span class="ui-state__mark" aria-hidden="true">…</span>
    <div>
      <h2 class="ui-state__title">{{ title }}</h2>
      <p class="ui-state__description">{{ description }}</p>
      <div v-if="$slots.default" class="ui-state__content"><slot /></div>
    </div>
  </section>
</template>
