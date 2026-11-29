<script setup lang="ts">
import { computed, useId } from "vue";

type SelectOption = {
  label: string;
  value: string | number;
  disabled?: boolean;
};

const model = defineModel<string | number | null>({ default: null });
withDefaults(
  defineProps<{
    label: string;
    options: SelectOption[];
    id?: string;
    hint?: string;
    error?: string;
    required?: boolean;
    disabled?: boolean;
    placeholder?: string;
  }>(),
  {
    id: undefined,
    hint: "",
    error: "",
    required: false,
    disabled: false,
    placeholder: "请选择",
  },
);

const generatedId = useId();
const selectId = computed(() => `ui-select-${generatedId}`);
</script>

<template>
  <label :for="id ?? selectId" :class="['ui-field', { 'ui-field--error': Boolean(error) }]">
    <span class="ui-field__label">
      {{ label }}
      <span v-if="required" class="ui-field__required" aria-hidden="true">*</span>
    </span>
    <select
      :id="id ?? selectId"
      v-model="model"
      class="ui-field-control"
      :required="required"
      :disabled="disabled"
      :aria-invalid="Boolean(error)"
    >
      <option :value="null" disabled>{{ placeholder }}</option>
      <option
        v-for="option in options"
        :key="option.value"
        :value="option.value"
        :disabled="option.disabled"
      >
        {{ option.label }}
      </option>
    </select>
    <span v-if="error" class="ui-field__message ui-field__message--error">
      <span aria-hidden="true">!</span>{{ error }}
    </span>
    <span v-if="hint" class="ui-field__message">{{ hint }}</span>
  </label>
</template>
