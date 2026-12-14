import { describe, expect, it } from "vitest";

import { formatBootstrapInterval } from "../bootstrapInterval";

describe("formatBootstrapInterval", () => {
  it("returns nothing without an interval", () => {
    expect(formatBootstrapInterval(null)).toBe("");
    expect(formatBootstrapInterval([])).toBe("");
  });

  it("labels a degenerate note instead of a numeric range", () => {
    expect(formatBootstrapInterval([0.4, 0.4], "zero within-arm variability")).toBe(
      " (point interval; uncertainty not estimated)",
    );
  });

  it("does not print sub-millimetre widths as an ordinary range", () => {
    expect(formatBootstrapInterval([0.3996, 0.4004])).toBe(
      " (95% bootstrap interval <0.001 wide)",
    );
  });

  it("prints an ordinary interval to three decimals", () => {
    expect(formatBootstrapInterval([0.1333, 0.4667])).toBe(
      " (95% bootstrap 0.133 to 0.467)",
    );
  });
});
