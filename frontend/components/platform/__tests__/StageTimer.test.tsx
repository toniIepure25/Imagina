import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import StageTimer from "../StageTimer";

afterEach(() => {
  window.sessionStorage.clear();
});

describe("StageTimer", () => {
  it("restores elapsed time for the same stage after a reload", async () => {
    window.sessionStorage.setItem("imagina-stage-session-1:stage-a", "75");
    render(<StageTimer storageKey="session-1:stage-a" targetSeconds={120} onChange={() => {}} />);
    expect(await screen.findByText("1:15")).toBeTruthy();
  });

  it("persists a reset instead of restoring the old elapsed time", async () => {
    window.sessionStorage.setItem("imagina-stage-session-1:stage-a", "75");
    render(<StageTimer storageKey="session-1:stage-a" targetSeconds={120} onChange={() => {}} />);
    await screen.findByText("1:15");
    fireEvent.click(screen.getByRole("button", { name: "Reset timer" }));
    expect(window.sessionStorage.getItem("imagina-stage-session-1:stage-a")).toBe("0");
  });
});
