import { defineStore } from "pinia";

import { getSystemHealth, type SystemHealth } from "./api";

type SystemState = {
  health: SystemHealth | null;
  loading: boolean;
  error: string | null;
  lastCheckedAt: Date | null;
};

export const useSystemStatusStore = defineStore("system-status", {
  state: (): SystemState => ({
    health: null,
    loading: false,
    error: null,
    lastCheckedAt: null,
  }),
  actions: {
    async refresh() {
      if (this.loading) {
        return;
      }
      this.loading = true;
      this.error = null;
      try {
        this.health = await getSystemHealth();
        this.lastCheckedAt = new Date();
      } catch (error) {
        this.health = null;
        this.error = error instanceof Error ? error.message : "未知请求错误";
      } finally {
        this.loading = false;
      }
    },
  },
});
