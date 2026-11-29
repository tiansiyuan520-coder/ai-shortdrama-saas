<script setup lang="ts">
import { computed, useId } from "vue";

const model = defineModel<string | number | null>({ default: "" });
const props = withDefaults(
  defineProps<{
    label: string;
    id?: string;
    hint?: string;
    error?: string;
    required?: boolean;
    disabled?: boolean;
    inputType?: "text" | "number" | "search" | "email" | "url";
    placeholder?: string;
    autocomplete?: string;
  }>(),
  {
    id: undefined,
    hint: "",
    error: "",
    required: false,
    disabled: false,
    inputType: "text",
    placeholder: "",
    autocomplete: "off",
  },
);

const generatedId = useId();
const inputId = computed(() => props.id ?? `ui-input-${generatedId}`);
const hintId = computed(() => `${inputId.value}-hint`);
const errorId = computed(() => `${inputId.value}-error`);
const describedBy = computed(() => {
  const ids = [props.hint ? hintId.value : "", props.error ? errorId.value : ""].filter(Boolean);
  return ids.length ? ids.join(" ") : undefined;
});
</script>

<template>
  <label :for="inputId" :class="['ui-field', { 'ui-field--error': Boolean(error) }]">
    <span class="ui-field__label">
      {{ label }}
      <span v-if="required" class="ui-field__required" aria-hidden="true">*</span>
    </span>
    <input
      :id="inputId"
      v-model="model"
      :type="inputType"
      class="ui-field-control"
      :required="required"
      :disabled="disabled"
      :placeholder="placeholder"
      :autocomplete="autocomplete"
      :aria-invalid="Boolean(error)"
      :aria-describedby="describedBy"
    />
    <span v-if="error" :id="errorId" class="ui-field__message ui-field__message--error">
      <span aria-hidden="true">!</span>{{ error }}
    </span>
    <span v-if="hint" :id="hintId" class="ui-field__message">{{ hint }}</span>
  </label>
</template>
