<script setup lang="ts">
defineProps<{
  hasScripts: boolean;
  hasShots: boolean;
  hasCharactersOrScenes: boolean;
  hasMedia: boolean;
  busy?: boolean;
}>();

const emit = defineEmits<{
  placeScript: [];
  expandStoryboard: [];
  addCastAndScenes: [];
  pickMedia: [];
  createNote: [];
}>();
</script>

<template>
  <div class="canvas-empty-start" data-testid="canvas-empty-start">
    <div class="canvas-empty-start__card">
      <h3>从真实项目资料开始搭建画布</h3>
      <p>画布节点仅引用当前项目真实业务对象，不创建占位假数据。</p>
      <div class="canvas-empty-start__grid">
        <button
          type="button"
          class="canvas-empty-start__item"
          :disabled="busy || !hasScripts"
          @click="emit('placeScript')"
        >
          <strong>放入当前剧本</strong>
          <span>{{ hasScripts ? "将项目剧本放入画布" : "当前项目尚未创建剧本" }}</span>
        </button>

        <button
          type="button"
          class="canvas-empty-start__item"
          :disabled="busy || !hasShots"
          @click="emit('expandStoryboard')"
        >
          <strong>按当前分镜展开</strong>
          <span>{{ hasShots ? "放入真实分镜与镜头节点" : "当前项目尚未创建分镜/镜头" }}</span>
        </button>

        <button
          type="button"
          class="canvas-empty-start__item"
          :disabled="busy || !hasCharactersOrScenes"
          @click="emit('addCastAndScenes')"
        >
          <strong>添加角色与场景</strong>
          <span>{{
            hasCharactersOrScenes ? "选择真实角色或场景档案" : "当前项目尚未创建角色/场景"
          }}</span>
        </button>

        <button
          type="button"
          class="canvas-empty-start__item"
          :disabled="busy || !hasMedia"
          @click="emit('pickMedia')"
        >
          <strong>从素材库选择</strong>
          <span>{{ hasMedia ? "放入已上传的图片/视频素材" : "当前项目尚未上传素材" }}</span>
        </button>

        <button
          type="button"
          class="canvas-empty-start__item"
          :disabled="busy"
          @click="emit('createNote')"
        >
          <strong>新建文本笔记</strong>
          <span>在画布上记录导演备注或结构想法</span>
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.canvas-empty-start {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  pointer-events: none;
  z-index: 4;
  padding: 16px;
}

.canvas-empty-start__card {
  pointer-events: auto;
  width: min(560px, 100%);
  background: var(--color-surface-glass);
  border: 1px solid var(--color-border-strong);
  border-radius: 16px;
  padding: 20px;
  box-shadow: var(--shadow-float);
}

.canvas-empty-start__card h3 {
  margin: 0 0 4px;
  font-size: 16px;
  color: var(--color-text-primary);
}

.canvas-empty-start__card p {
  margin: 0 0 14px;
  font-size: 13px;
  color: var(--color-text-secondary);
}

.canvas-empty-start__grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: 10px;
}

.canvas-empty-start__item {
  text-align: left;
  padding: 10px 12px;
  border-radius: 10px;
  border: 1px solid var(--color-border-strong);
  background: var(--color-surface-raised);
  color: var(--color-text-primary);
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 4px;
  transition:
    border-color 0.15s ease,
    background 0.15s ease;
}

.canvas-empty-start__item:hover:not(:disabled) {
  border-color: var(--color-selection-border);
  background: var(--color-selection-soft);
}

.canvas-empty-start__item:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.canvas-empty-start__item strong {
  font-size: 13px;
  color: var(--color-text-primary);
}

.canvas-empty-start__item span {
  font-size: 11px;
  color: var(--color-text-secondary);
}
</style>
