import { describe, expect, it } from "vitest";

import { breathingFrame, EXHALE_MS, INHALE_MS } from "../breathing";

describe("breathing pacer", () => {
  it("starts on a full inhale", () => {
    const frame = breathingFrame(0);
    expect(frame.phase).toBe("in");
    expect(frame.fraction).toBe(0);
    expect(frame.cycles).toBe(0);
  });

  it("moves to exhale at the inhale boundary", () => {
    expect(breathingFrame(INHALE_MS - 1).phase).toBe("in");
    expect(breathingFrame(INHALE_MS).phase).toBe("out");
    expect(breathingFrame(INHALE_MS).fraction).toBe(0);
  });

  it("completes a cycle and counts it", () => {
    const frame = breathingFrame(INHALE_MS + EXHALE_MS);
    expect(frame.phase).toBe("in");
    expect(frame.cycles).toBe(1);
  });

  it("clamps invalid input", () => {
    expect(breathingFrame(Number.NaN).phaseElapsedMs).toBe(0);
    expect(breathingFrame(-500).phase).toBe("in");
  });
});
