<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref, useId, watch } from "vue";

import UiIconButton from "./UiIconButton.vue";

const props = withDefaults(
  defineProps<{
    open: boolean;
    title: string;
    description?: string;
    eyebrow?: string;
    size?: "sm" | "md" | "lg";
    closeOnBackdrop?: boolean;
  }>(),
  {
    description: "",
    eyebrow: "Creative workspace",
    size: "md",
    closeOnBackdrop: true,
  },
);

const emit = defineEmits<{ close: [] }>();
const titleId = `ui-dialog-title-${useId()}`;
const descriptionId = `ui-dialog-description-${useId()}`;
const panel = ref<HTMLElement | null>(null);
let previousFocus: HTMLElement | null = null;

const focusableSelector = [
  "a[href]",
  "button:not([disabled])",
  "textarea:not([disabled])",
  "input:not([disabled])",
  "select:not([disabled])",
  '[tabindex]:not([tabindex="-1"])',
].join(",");

function close() {
  emit("close");
}

function focusableElements() {
  return panel.value
    ? [...panel.value.querySelectorAll<HTMLElement>(focusableSelector)].filter(
        (element) => !element.hidden && element.getAttribute("aria-hidden") !== "true",
      )
    : [];
}

function onDocumentKeydown(event: KeyboardEvent) {
  if (!props.open) return;
  if (event.key === "Escape") {
    event.preventDefault();
    close();
    return;
  }
  if (event.key !== "Tab" || !panel.value) return;
  const elements = focusableElements();
  const first = elements[0];
  const last = elements[elements.length - 1];
  if (!first || !last) {
    event.preventDefault();
    panel.value.focus();
    return;
  }
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
  }
}

watch(
  () => props.open,
  async (open) => {
    document.body.classList.toggle("ui-dialog-open", open);
    if (open) {
      previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      await nextTick();
      (focusableElements()[0] ?? panel.value)?.focus();
    } else {
      previousFocus?.focus();
      previousFocus = null;
    }
  },
  { immediate: true, flush: "post" },
);

document.addEventListener("keydown", onDocumentKeydown);
onBeforeUnmount(() => {
  document.removeEventListener("keydown", onDocumentKeydown);
  document.body.classList.remove("ui-dialog-open");
});
</script>

<template>
  <Teleport to="body">
    <Transition name="ui-dialog-fade">
      <div
        v-if="open"
        class="ui-dialog-backdrop"
        role="presentation"
        @mousedown.self="closeOnBackdrop && close()"
      >
        <section
          ref="panel"
          :class="['ui-dialog', `ui-dialog--${size}`]"
          role="dialog"
          aria-modal="true"
          :aria-labelledby="titleId"
          :aria-describedby="description ? descriptionId : undefined"
          tabindex="-1"
        >
          <header class="ui-dialog__header">
            <div>
              <p v-if="eyebrow" class="ui-dialog__eyebrow">{{ eyebrow }}</p>
              <h2 :id="titleId" class="ui-dialog__title">{{ title }}</h2>
              <p v-if="description" :id="descriptionId" class="ui-dialog__description">
                {{ description }}
              </p>
            </div>
            <UiIconButton label="关闭弹窗" @click="close">
              <span aria-hidden="true">×</span>
            </UiIconButton>
          </header>
          <div class="ui-dialog__body">
            <slot />
          </div>
        </section>
      </div>
    </Transition>
  </Teleport>
</template>
