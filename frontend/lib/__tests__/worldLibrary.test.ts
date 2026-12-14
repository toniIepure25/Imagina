import { describe, expect, it } from "vitest";

import type { SavedWorld } from "../platformApi";
import { filterWorlds } from "../worldLibrary";

function world(overrides: Partial<SavedWorld>): SavedWorld {
  return {
    world_id: "w",
    user_id: "u",
    name: "World",
    template_id: "gallery",
    seed: 1,
    time_of_day: "evening",
    weather: "clear",
    parent_world_id: null,
    world: { template_id: "gallery", seed: 1, time_of_day: "evening", weather: "clear" } as SavedWorld["world"],
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    ...overrides,
  };
}

const worlds = [
  world({
    world_id: "a",
    name: "Evening hall",
    template_id: "presentation_hall",
    updated_at: "2026-01-03T00:00:00Z",
  }),
  world({
    world_id: "b",
    name: "Morning gallery",
    template_id: "gallery",
    time_of_day: "day",
    updated_at: "2026-01-02T00:00:00Z",
  }),
  world({
    world_id: "c",
    name: "Fog loft",
    template_id: "studio",
    weather: "fog",
    updated_at: "2026-01-01T00:00:00Z",
  }),
];

describe("world library filter", () => {
  it("sorts by most recently updated by default", () => {
    expect(filterWorlds(worlds, "", "recent").map((item) => item.world_id)).toEqual([
      "a",
      "b",
      "c",
    ]);
  });

  it("sorts by name on request", () => {
    expect(filterWorlds(worlds, "", "name").map((item) => item.world_id)).toEqual([
      "a",
      "c",
      "b",
    ]);
  });

  it("matches name, template, time, and weather case-insensitively", () => {
    expect(filterWorlds(worlds, "GALLERY", "recent").map((item) => item.world_id)).toEqual([
      "b",
    ]);
    expect(filterWorlds(worlds, "night", "recent")).toEqual([]);
    expect(filterWorlds(worlds, "fog", "recent").map((item) => item.world_id)).toEqual(["c"]);
    expect(filterWorlds(worlds, "day", "recent").map((item) => item.world_id)).toEqual(["b"]);
  });

  it("sorts SQLite space timestamps and ISO timestamps together", () => {
    const mixed = [
      world({ world_id: "iso", updated_at: "2026-01-03T09:59:00Z" }),
      world({ world_id: "sqlite", updated_at: "2026-01-03 10:00:00" }),
    ];
    expect(filterWorlds(mixed, "", "recent").map((item) => item.world_id)).toEqual([
      "sqlite",
      "iso",
    ]);
  });

  it("does not mutate the input", () => {
    const copy = worlds.map((item) => item.world_id);
    filterWorlds(worlds, "", "name");
    expect(worlds.map((item) => item.world_id)).toEqual(copy);
  });
});
