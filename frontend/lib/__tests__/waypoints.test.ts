import { describe, expect, it } from "vitest";

import { addWaypoint, parseWaypoints, type Waypoint } from "../waypoints";

describe("walkthrough waypoints", () => {
  it("rejects malformed JSON and non-array payloads", () => {
    expect(parseWaypoints("{")).toEqual([]);
    expect(parseWaypoints('{"x":1}')).toEqual([]);
    expect(parseWaypoints(null)).toEqual([]);
  });

  it("drops invalid and duplicate entries", () => {
    const raw = JSON.stringify([
      { id: "a", name: "One", x: 1, z: 2 },
      { id: "a", name: "Duplicate", x: 3, z: 4 },
      { id: "b", name: "", x: 1, z: 2 },
      { id: "c", name: "Bad", x: "1", z: 2 },
      { id: "d", name: "Inf", x: 1, z: null },
    ]);
    expect(parseWaypoints(raw)).toEqual([{ id: "a", name: "One", x: 1, z: 2 }]);
  });

  it("caps the list and numbers new locations", () => {
    let list: Waypoint[] = [];
    for (let index = 0; index < 8; index += 1) list = addWaypoint(list, index, index, `id-${index}`);
    expect(list).toHaveLength(6);
    expect(list[0].name).toBe("Location 1");
    expect(addWaypoint(list, 1, 1, "extra")).toHaveLength(6);
  });

  it("ignores non-finite positions", () => {
    expect(addWaypoint([], Number.NaN, 0, "x")).toEqual([]);
  });
});
