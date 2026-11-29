<script setup lang="ts">
withDefaults(
  defineProps<{
    title?: string;
    description?: string;
  }>(),
  {
    title: "这里还没有内容",
    description: "创建第一项内容后，这里会显示真实数据。",
  },
);
</script>

<template>
  <section class="ui-state ui-state--empty">
    <span class="ui-state__mark" aria-hidden="true">＋</span>
    <div>
      <h2 class="ui-state__title">{{ title }}</h2>
      <p class="ui-state__description">{{ description }}</p>
      <div v-if="$slots.default" class="ui-state__content"><slot /></div>
    </div>
  </section>
</template>
