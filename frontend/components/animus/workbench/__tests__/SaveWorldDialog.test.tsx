import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import SaveWorldDialog from "../SaveWorldDialog";

describe("SaveWorldDialog", () => {
  it("traps focus in the dialog and restores the trigger on close", () => {
    const trigger = document.createElement("button");
    trigger.textContent = "save world";
    document.body.append(trigger);
    trigger.focus();

    const close = vi.fn();
    const { unmount } = render(
      <SaveWorldDialog
        open
        defaultName="Harbour at dusk"
        busy={false}
        onClose={close}
        onSave={vi.fn().mockResolvedValue(true)}
      />,
    );

    const name = screen.getByLabelText("Name");
    expect(document.activeElement).toBe(name);

    const save = screen.getByRole("button", { name: "Save locally" });
    save.focus();
    fireEvent.keyDown(document, { key: "Tab" });
    expect(document.activeElement).toBe(name);

    fireEvent.keyDown(document, { key: "Escape" });
    expect(close).toHaveBeenCalledTimes(1);

    unmount();
    expect(document.activeElement).toBe(trigger);
    trigger.remove();
  });
});
