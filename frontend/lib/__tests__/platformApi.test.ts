import { afterEach, describe, expect, it, vi } from "vitest";

import { platformApi } from "../platformApi";

describe("platform API errors", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  it("surfaces the first FastAPI validation message with its field", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 422,
        json: async () => ({
          detail: [
            {
              loc: ["body", "confidence"],
              msg: "Input should be between 0 and 1",
              type: "greater_than_equal",
            },
          ],
        }),
      }),
    );

    await expect(platformApi.getSession("ps_missing")).rejects.toThrow(
      "confidence: Input should be between 0 and 1",
    );
  });

  it("keeps string and object error contracts", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: false,
        status: 409,
        json: async () => ({ detail: "session is paused" }),
      })
      .mockResolvedValueOnce({
        ok: false,
        status: 403,
        json: async () => ({ detail: { code: "forbidden", message: "not your session" } }),
      });
    vi.stubGlobal("fetch", fetchMock);

    await expect(platformApi.getSession("ps_paused")).rejects.toMatchObject({
      message: "session is paused",
      code: "request_failed",
      status: 409,
    });
    await expect(platformApi.getSession("ps_other")).rejects.toMatchObject({
      message: "not your session",
      code: "forbidden",
      status: 403,
    });
  });

  it("sends the user's stage note with the completion request", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ complete: true, next_stage: null }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await platformApi.completeStage("ps_note", "stage-1", "chosen", 12, "  hesitated  ");

    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(JSON.parse(String(init.body))).toMatchObject({
      stage_id: "stage-1",
      decision: "chosen",
      note: "  hesitated  ",
      elapsed_seconds: 12,
    });
  });

  it("aborts a hung request with a timeout error", async () => {
    vi.useFakeTimers();
    vi.stubGlobal(
      "fetch",
      vi.fn(
        (_url: string, init?: RequestInit) =>
          new Promise((_resolve, reject) => {
            init?.signal?.addEventListener("abort", () =>
              reject(new DOMException("Aborted", "AbortError")),
            );
          }),
      ),
    );

    const request = platformApi.getSession("ps_hung");
    const assertion = expect(request).rejects.toMatchObject({
      message: "Request timed out after 120000 ms",
      code: "timeout",
      status: 0,
    });
    await vi.advanceTimersByTimeAsync(120_000);
    await assertion;
  });

  it("covers a stalled response body with the same timeout", async () => {
    vi.useFakeTimers();
    vi.stubGlobal(
      "fetch",
      vi.fn((_url: string, init?: RequestInit) =>
        Promise.resolve({
          ok: true,
          status: 200,
          json: () =>
            new Promise((_resolve, reject) => {
              init?.signal?.addEventListener("abort", () =>
                reject(new DOMException("Aborted", "AbortError")),
              );
            }),
        }),
      ),
    );

    const request = platformApi.getSession("ps_stalled_body");
    const assertion = expect(request).rejects.toMatchObject({
      code: "timeout",
      status: 0,
    });
    await vi.advanceTimersByTimeAsync(120_000);
    await assertion;
  });
});
