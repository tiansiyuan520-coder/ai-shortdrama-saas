<script setup lang="ts">
import { ref } from "vue";

const props = withDefaults(
  defineProps<{
    tone?: "error" | "warning" | "info" | "success";
    title?: string;
    message?: string;
    closable?: boolean;
  }>(),
  { tone: "info", title: "", message: "", closable: false },
);

const emit = defineEmits<{ close: [] }>();
const visible = ref(true);

function close() {
  visible.value = false;
  emit("close");
}
</script>

<template>
  <div
    v-if="visible"
    :class="['ui-alert', `ui-alert--${tone}`]"
    :role="props.tone === 'error' || props.tone === 'warning' ? 'alert' : 'status'"
  >
    <span class="ui-alert__mark" aria-hidden="true">
      {{ tone === "error" || tone === "warning" ? "!" : tone === "success" ? "✓" : "i" }}
    </span>
    <div>
      <h3 v-if="title" class="ui-alert__title">{{ title }}</h3>
      <p v-if="message" class="ui-alert__message">{{ message }}</p>
      <slot />
    </div>
    <button
      v-if="closable"
      class="ui-alert__close"
      type="button"
      aria-label="关闭提示"
      @click="close"
    >
      <span aria-hidden="true">×</span>
    </button>
  </div>
</template>
