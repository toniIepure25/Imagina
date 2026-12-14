import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { getEvidence } from "@/lib/evidence/registry";
import { GlassBoxContext, type GlassBoxContextValue } from "../GlassBoxContext";
import EvidenceDrawer from "../EvidenceDrawer";

function value(overrides: Partial<GlassBoxContextValue> = {}): GlassBoxContextValue {
  return {
    enabled: true,
    preference: "on",
    activeEntry: null,
    setPreference: () => undefined,
    openEvidence: () => undefined,
    closeEvidence: () => undefined,
    ...overrides,
  };
}

describe("EvidenceDrawer", () => {
  it("focuses the close control and restores the trigger on close", () => {
    const trigger = document.createElement("button");
    trigger.textContent = "open provenance";
    document.body.append(trigger);
    trigger.focus();
    const closeEvidence = vi.fn();

    const { rerender } = render(
      <GlassBoxContext.Provider value={value({ closeEvidence })}>
        <EvidenceDrawer />
      </GlassBoxContext.Provider>,
    );
    expect(screen.queryByRole("dialog")).toBeNull();

    rerender(
      <GlassBoxContext.Provider
        value={value({ activeEntry: getEvidence("iqi.proxy"), closeEvidence })}
      >
        <EvidenceDrawer />
      </GlassBoxContext.Provider>,
    );
    expect(screen.getByRole("dialog")).toBeTruthy();
    expect(document.activeElement).toBe(
      screen.getByRole("button", { name: "Close evidence panel" }),
    );

    fireEvent.keyDown(document, { key: "Escape" });
    expect(closeEvidence).toHaveBeenCalledTimes(1);

    rerender(
      <GlassBoxContext.Provider value={value({ closeEvidence })}>
        <EvidenceDrawer />
      </GlassBoxContext.Provider>,
    );
    expect(document.activeElement).toBe(trigger);
    trigger.remove();
  });
});
