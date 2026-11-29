<script setup lang="ts">
import { useId } from "vue";

const model = defineModel<boolean>({ default: false });
withDefaults(
  defineProps<{
    label: string;
    description?: string;
    disabled?: boolean;
  }>(),
  { description: "", disabled: false },
);

const generatedId = useId();
</script>

<template>
  <button
    :id="`ui-switch-${generatedId}`"
    type="button"
    class="ui-switch"
    role="switch"
    :aria-checked="model"
    :disabled="disabled"
    @click="model = !model"
  >
    <span class="ui-switch__track" aria-hidden="true">
      <span class="ui-switch__thumb" />
    </span>
    <span class="ui-switch__copy">
      <strong>{{ label }}</strong>
      <small v-if="description">{{ description }}</small>
    </span>
  </button>
</template>
