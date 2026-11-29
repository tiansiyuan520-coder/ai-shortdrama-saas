<script setup lang="ts">
import { computed } from "vue";

const props = withDefaults(
  defineProps<{
    tone?: "neutral" | "success" | "warning" | "danger" | "info";
    label: string;
  }>(),
  { tone: "neutral" },
);

const mark = computed(
  () =>
    ({
      neutral: "•",
      success: "✓",
      warning: "!",
      danger: "×",
      info: "i",
    })[props.tone],
);
</script>

<template>
  <span :class="['ui-badge', `ui-badge--${tone}`]">
    <span class="ui-badge__mark" aria-hidden="true">{{ mark }}</span>
    {{ label }}
  </span>
</template>
