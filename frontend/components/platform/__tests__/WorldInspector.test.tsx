import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import WorldInspector from "../WorldInspector";

function nearby(detail: Record<string, unknown> | null) {
  act(() => {
    window.dispatchEvent(new CustomEvent("imagina:near", { detail }));
  });
}

afterEach(() => {
  nearby(null);
});

describe("WorldInspector", () => {
  it("shows the authored examination prompt for a nearby prop", async () => {
    render(<WorldInspector />);
    nearby({
      key: "authored-01",
      label: "Authored bench",
      kind: "bench",
      prompt: "Rest both hands before you begin.",
      x: 1,
      z: -1,
    });
    expect(await screen.findByText(/Nearby:/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Examine" }));
    expect(await screen.findByText("Rest both hands before you begin.")).toBeTruthy();
  });

  it("falls back to the kind prompt when no authored prompt exists", async () => {
    render(<WorldInspector />);
    nearby({ key: "frame-1", label: "framed work", kind: "frame", x: 3, z: 0 });
    expect(await screen.findByText(/Nearby:/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Examine" }));
    expect(await screen.findByText(/one shape and one colour/)).toBeTruthy();
  });
});
