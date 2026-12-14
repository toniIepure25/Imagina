import { renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { useSingleFlight } from "../useSingleFlight";

describe("useSingleFlight", () => {
  it("ignores a second call while the first is pending", async () => {
    let resolveFirst!: (value: string) => void;
    const task = vi.fn(
      () =>
        new Promise<string>((resolve) => {
          resolveFirst = resolve;
        }),
    );
    const { result } = renderHook(() => useSingleFlight());

    const first = result.current(task);
    const second = result.current(task);

    await expect(second).resolves.toBeUndefined();
    expect(task).toHaveBeenCalledTimes(1);

    resolveFirst("first result");
    await expect(first).resolves.toBe("first result");
  });

  it("releases the guard after success and failure", async () => {
    const { result } = renderHook(() => useSingleFlight());

    await expect(result.current(async () => "next")).resolves.toBe("next");
    await expect(
      result.current(async () => {
        throw new Error("failed");
      }),
    ).rejects.toThrow("failed");
    await expect(result.current(async () => "after failure")).resolves.toBe(
      "after failure",
    );
  });
});
