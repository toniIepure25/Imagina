import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import SignalConstellation from "@/components/imagine/SignalConstellation";
import { CONDITIONING_KEYS, type ImagineConditioning } from "@/lib/imagine/types";

const conditioning: ImagineConditioning = {
  schema: "IMAGINA-CONDITIONING-v1",
  adapter: "conditioning-v0",
  source: "demo",
  vector: Object.fromEntries(CONDITIONING_KEYS.map((key) => [key, 0.5])) as ImagineConditioning["vector"],
  vectorHash: "0123456789abcdef",
};

describe("SignalConstellation", () => {
  it("serializes computed coordinates to one decimal place", () => {
    const html = renderToStaticMarkup(<SignalConstellation conditioning={conditioning} />);
    expect(html).not.toMatch(/"-?\d+\.\d{2,}"/);
    expect(html).toContain("θ");
  });
});
