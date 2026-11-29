<script setup lang="ts">
import { onBeforeUnmount, onMounted, watch } from "vue";

const props = withDefaults(
  defineProps<{
    open: boolean;
    title: string;
    description?: string;
    wide?: boolean;
  }>(),
  { description: "", wide: false },
);

const emit = defineEmits<{ close: [] }>();

function close() {
  emit("close");
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === "Escape" && props.open) {
    close();
  }
}

watch(
  () => props.open,
  (open) => {
    document.body.classList.toggle("dialog-open", open);
  },
);

onMounted(() => window.addEventListener("keydown", onKeydown));
onBeforeUnmount(() => {
  window.removeEventListener("keydown", onKeydown);
  document.body.classList.remove("dialog-open");
});
</script>

<template>
  <Teleport to="body">
    <Transition name="dialog">
      <div v-if="open" class="dialog-backdrop" role="presentation" @mousedown.self="close">
        <section
          :class="['app-dialog', { 'app-dialog--wide': wide }]"
          role="dialog"
          aria-modal="true"
          :aria-label="title"
        >
          <header class="app-dialog__header">
            <div>
              <p class="eyebrow">Studio workspace</p>
              <h2>{{ title }}</h2>
              <p v-if="description">{{ description }}</p>
            </div>
            <button class="icon-button" type="button" aria-label="关闭" @click="close">×</button>
          </header>
          <div class="app-dialog__body">
            <slot />
          </div>
        </section>
      </div>
    </Transition>
  </Teleport>
</template>
