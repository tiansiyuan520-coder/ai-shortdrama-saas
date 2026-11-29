<script setup lang="ts">
withDefaults(
  defineProps<{
    title?: string;
    description?: string;
  }>(),
  {
    title: "暂时无法读取内容",
    description: "请检查服务连接后重试。",
  },
);
</script>

<template>
  <section class="ui-state ui-state--error" role="alert">
    <span class="ui-state__mark" aria-hidden="true">!</span>
    <div>
      <h2 class="ui-state__title">{{ title }}</h2>
      <p class="ui-state__description">{{ description }}</p>
      <div v-if="$slots.default" class="ui-state__content"><slot /></div>
    </div>
  </section>
</template>
