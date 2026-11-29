<script setup lang="ts">
import { computed, useId } from "vue";

const model = defineModel<string>({ default: "" });
const props = withDefaults(
  defineProps<{
    label: string;
    id?: string;
    hint?: string;
    error?: string;
    required?: boolean;
    disabled?: boolean;
    rows?: number;
    placeholder?: string;
    maxLength?: number;
  }>(),
  {
    id: undefined,
    hint: "",
    error: "",
    required: false,
    disabled: false,
    rows: 4,
    placeholder: "",
    maxLength: undefined,
  },
);

const generatedId = useId();
const textareaId = computed(() => props.id ?? `ui-textarea-${generatedId}`);
const hintId = computed(() => `${textareaId.value}-hint`);
const errorId = computed(() => `${textareaId.value}-error`);
const describedBy = computed(() => {
  const ids = [props.hint ? hintId.value : "", props.error ? errorId.value : ""].filter(Boolean);
  return ids.length ? ids.join(" ") : undefined;
});
</script>

<template>
  <label :for="textareaId" :class="['ui-field', { 'ui-field--error': Boolean(error) }]">
    <span class="ui-field__label">
      {{ label }}
      <span v-if="required" class="ui-field__required" aria-hidden="true">*</span>
    </span>
    <textarea
      :id="textareaId"
      v-model="model"
      class="ui-field-control ui-textarea"
      :rows="rows"
      :required="required"
      :disabled="disabled"
      :placeholder="placeholder"
      :maxlength="maxLength"
      :aria-invalid="Boolean(error)"
      :aria-describedby="describedBy"
    />
    <span v-if="error" :id="errorId" class="ui-field__message ui-field__message--error">
      <span aria-hidden="true">!</span>{{ error }}
    </span>
    <span v-if="hint" :id="hintId" class="ui-field__message">{{ hint }}</span>
  </label>
</template>
