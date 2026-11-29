<script setup lang="ts">
withDefaults(
  defineProps<{
    label: string;
    type?: "button" | "submit" | "reset";
    disabled?: boolean;
    title?: string;
  }>(),
  { type: "button", disabled: false, title: undefined },
);
</script>

<template>
  <button
    v-bind="$attrs"
    :type="type"
    class="ui-icon-button"
    :disabled="disabled"
    :aria-label="label"
    :title="title ?? label"
  >
    <slot />
  </button>
</template>
