<script setup lang="ts">
withDefaults(
  defineProps<{
    kind?: "loading" | "empty" | "error";
    title?: string;
    message?: string;
  }>(),
  { kind: "empty", title: "这里还没有内容", message: "" },
);
</script>

<template>
  <section :class="['state-panel', `state-panel--${kind}`]">
    <span class="state-panel__mark" aria-hidden="true">
      {{ kind === "error" ? "!" : kind === "loading" ? "…" : "＋" }}
    </span>
    <div>
      <h3>{{ title }}</h3>
      <p v-if="message">{{ message }}</p>
      <slot />
    </div>
  </section>
</template>
