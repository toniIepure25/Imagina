import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useLiveNeuroadaptiveDemo } from "../useLiveNeuroadaptiveDemo";

function jsonResponse(body: unknown) {
  return {
    ok: true,
    json: async () => body,
  } as Response;
}

describe("useLiveNeuroadaptiveDemo auto-poll", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    vi.useFakeTimers();
    fetchMock.mockReset();
    fetchMock.mockImplementation(async (url: string) =>
      jsonResponse(
        url.includes("/events/") ? { events: [] } : { frames: [], live_session_id: null },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("does not poll while disabled", async () => {
    renderHook(() => useLiveNeuroadaptiveDemo("poll-user"));
    await act(async () => {
      await vi.advanceTimersByTimeAsync(8000);
    });
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("refreshes every four seconds and stops on unmount", async () => {
    const { result, unmount } = renderHook(() =>
      useLiveNeuroadaptiveDemo("poll-user"),
    );

    act(() => result.current.setAutoPoll(true));
    await act(async () => {
      await vi.advanceTimersByTimeAsync(4000);
    });

    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(fetchMock.mock.calls[0][0]).toContain("/api/imagina/live/summary/poll-user");
    expect(fetchMock.mock.calls[1][0]).toContain("/api/imagina/live/events/poll-user");

    unmount();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(8000);
    });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});
