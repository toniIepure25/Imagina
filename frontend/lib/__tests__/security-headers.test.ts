import { describe, expect, it } from "vitest";

import nextConfig from "../../next.config";

describe("frontend security headers", () => {
  it("applies the documented baseline headers to every route", async () => {
    const rules = (await nextConfig.headers?.()) ?? [];
    expect(rules).toHaveLength(1);
    const rule = rules[0];
    expect(rule.source).toBe("/(.*)");
    const headers = Object.fromEntries(
      (rule.headers ?? []).map(({ key, value }) => [key.toLowerCase(), value]),
    );
    expect(headers["x-content-type-options"]).toBe("nosniff");
    expect(headers["referrer-policy"]).toBe("no-referrer");
    expect(headers["x-frame-options"]).toBe("DENY");
    expect(headers["permissions-policy"]).toBe("camera=(), microphone=(), geolocation=()");
    expect(headers["cross-origin-opener-policy"]).toBe("same-origin");
    expect(headers["cross-origin-resource-policy"]).toBe("same-origin");
    expect(headers["x-permitted-cross-domain-policies"]).toBe("none");
  });
});
