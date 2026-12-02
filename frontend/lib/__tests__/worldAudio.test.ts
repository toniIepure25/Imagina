import { describe, expect, it } from "vitest";

import { soundRecipe } from "../worldAudio";
import type { World } from "../platformApi";

function world(overrides: Partial<World> = {}): World {
  return {
    world_id: "w",
    template_id: "gallery",
    name: "Gallery",
    summary: "",
    seed: 42,
    provider: "procedural-local",
    generation_status: "available",
    time_of_day: "day",
    weather: "clear",
    palette: ["#000", "#111", "#eee", "#888"],
    objects: [],
    audio: { ambience: "gallery_hush", spatial: false, status: "descriptor_only" },
    provenance: {},
    ...overrides,
  };
}

describe("procedural world audio", () => {
  it("maps a known ambience to its deterministic recipe", () => {
    expect(soundRecipe(world())).toMatchObject({ baseHz: 174, filterHz: 620, label: "gallery hush" });
  });

  it("falls back deterministically for an unknown ambience", () => {
    const first = soundRecipe(world({ audio: { ambience: "unknown_air", spatial: false, status: "x" } }));
    const second = soundRecipe(world({ audio: { ambience: "unknown_air", spatial: false, status: "x" } }));
    expect(first).toEqual(second);
    expect(first.baseHz).toBeGreaterThanOrEqual(130);
    expect(first.label).toBe("unknown air");
  });

  it("does not claim spatial audio from the world descriptor", () => {
    expect(soundRecipe(world()).ambience).toBe("gallery_hush");
  });
});
