import { defineStore } from "pinia";
import { computed, ref } from "vue";

import { studioApi } from "../features/studio/api";
import type {
  ProjectWorkspaceState,
  ProjectWorkspaceStateUpdate,
  WorkspaceMode,
} from "../features/studio/types";

export const useProjectWorkspaceStore = defineStore("project-workspace", () => {
  const projectId = ref("");
  const state = ref<ProjectWorkspaceState | null>(null);
  const loading = ref(false);
  const saving = ref(false);
  const error = ref("");
  let sequence = 0;
  let pendingPatch: ProjectWorkspaceStateUpdate = {};
  let savePromise: Promise<boolean> | null = null;

  const workspaceMode = computed<WorkspaceMode>(
    () => state.value?.workspace_mode ?? "STANDARD_WORKBENCH",
  );

  async function load(nextProjectId: string, force = false) {
    if (!nextProjectId) {
      projectId.value = "";
      state.value = null;
      error.value = "";
      return;
    }
    if (!force && projectId.value === nextProjectId && state.value) return;
    const currentSequence = ++sequence;
    if (projectId.value !== nextProjectId) state.value = null;
    projectId.value = nextProjectId;
    loading.value = true;
    error.value = "";
    try {
      const result = await studioApi.getProjectWorkspaceState(nextProjectId);
      if (currentSequence !== sequence) return;
      state.value = result;
    } catch (cause) {
      if (currentSequence !== sequence) return;
      error.value = cause instanceof Error ? cause.message : "创作位置加载失败";
    } finally {
      if (currentSequence === sequence) loading.value = false;
    }
  }

  async function update(patch: ProjectWorkspaceStateUpdate): Promise<boolean> {
    if (!projectId.value) return false;
    pendingPatch = { ...pendingPatch, ...patch };
    if (savePromise) return savePromise;
    let successful = true;
    savePromise = (async (): Promise<boolean> => {
      while (Object.keys(pendingPatch).length) {
        const currentProjectId = projectId.value;
        const request = pendingPatch;
        pendingPatch = {};
        saving.value = true;
        error.value = "";
        try {
          const result = await studioApi.updateProjectWorkspaceState(currentProjectId, request);
          if (projectId.value === currentProjectId) state.value = result;
        } catch (cause) {
          successful = false;
          error.value = cause instanceof Error ? cause.message : "创作位置保存失败";
        } finally {
          saving.value = false;
        }
      }
      return successful;
    })().finally(() => {
      savePromise = null;
    });
    return savePromise;
  }

  function clearError() {
    error.value = "";
  }

  return {
    projectId,
    state,
    loading,
    saving,
    error,
    workspaceMode,
    load,
    update,
    clearError,
  };
});
