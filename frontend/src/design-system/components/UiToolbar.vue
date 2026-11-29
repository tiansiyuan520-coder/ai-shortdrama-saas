<script setup lang="ts">
withDefaults(defineProps<{ ariaLabel?: string }>(), { ariaLabel: "工作区工具栏" });
</script>

<template>
  <div class="ui-toolbar" role="toolbar" :aria-label="ariaLabel">
    <div class="ui-toolbar__start">
      <slot name="start" />
    </div>
    <div class="ui-toolbar__center">
      <slot name="center" />
    </div>
    <div class="ui-toolbar__end">
      <slot name="end" />
    </div>
  </div>
</template>
