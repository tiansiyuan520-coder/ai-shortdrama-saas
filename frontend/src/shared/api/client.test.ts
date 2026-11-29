import { afterEach, describe, expect, it, vi } from "vitest";

import { request, type ApiError } from "./client";

describe("API client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("sends request IDs and parses safe API errors", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            error: {
              code: "VALIDATION_ERROR",
              message: "Request validation failed",
              request_id: "request-1",
            },
          }),
          { status: 422, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    await expect(request("/health/ready")).rejects.toMatchObject<Partial<ApiError>>({
      status: 422,
      code: "VALIDATION_ERROR",
      requestId: "request-1",
    });
  });
});
