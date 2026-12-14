import { afterEach, describe, expect, it, vi } from "vitest";

import { API_TIMEOUT_MS, apiFetch } from "../api";

describe("apiFetch", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  it("keeps the JSON content type when callers add headers", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ run_id: "run-1" }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await apiFetch("/api/synthetic-runtime/studies", {
      method: "POST",
      headers: { "Idempotency-Key": "study-1" },
      body: JSON.stringify({ study_id: "study-1" }),
    });

    const request = fetchMock.mock.calls[0][1] as RequestInit;
    expect(request.headers).toMatchObject({
      "Content-Type": "application/json",
      "Idempotency-Key": "study-1",
    });
  });

  it("still throws on non-success responses", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 503,
        text: async () => "unavailable",
      }),
    );

    await expect(apiFetch("/api/health")).rejects.toThrow("API error 503: unavailable");
  });
});

  it("times out a request that never settles", async () => {
    vi.useFakeTimers();
    const fetchMock = vi.fn(
      (_url: string, init?: RequestInit) =>
        new Promise((_resolve, reject) => {
          init?.signal?.addEventListener("abort", () =>
            reject(new DOMException("Aborted", "AbortError")),
          );
        }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const request = apiFetch("/api/slow");
    const assertion = expect(request).rejects.toThrow(
      `API timeout after ${API_TIMEOUT_MS} ms`,
    );
    await vi.advanceTimersByTimeAsync(API_TIMEOUT_MS);
    await assertion;
  });
