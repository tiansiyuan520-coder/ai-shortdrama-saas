import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { useSystemStatusStore } from "./store";

describe("system status store", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
  });

  it("loads a degraded readiness response", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            status: "degraded",
            service: "AI Short Drama SaaS",
            version: "0.1.0",
            environment: "test",
            timestamp: "2026-11-28T00:00:00Z",
            dependencies: {
              database: { status: "up", latency_ms: 1.2 },
              cache: { status: "down", latency_ms: null },
            },
          }),
          { status: 503, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    const store = useSystemStatusStore();
    await store.refresh();

    expect(store.health?.status).toBe("degraded");
    expect(store.health?.dependencies.cache?.status).toBe("down");
    expect(store.error).toBeNull();
    expect(store.loading).toBe(false);
  });

  it("preserves a readable error when the API is unavailable", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            error: { code: "INTERNAL_ERROR", message: "An unexpected error occurred" },
          }),
          { status: 500, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    const store = useSystemStatusStore();
    await store.refresh();

    expect(store.health).toBeNull();
    expect(store.error).toContain("unexpected");
  });
});
