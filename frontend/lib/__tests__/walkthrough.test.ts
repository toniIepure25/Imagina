import { describe, expect, it } from "vitest";

import { isBlocked, nearestInteractive, rotatedHalfExtents, type InteractiveProp, type WalkObstacle } from "../walkthrough";

const bench: WalkObstacle = { x: 0, z: 0, halfX: 0.8, halfZ: 0.275 };

describe("walkthrough collision", () => {
  it("blocks a point inside the padded footprint", () => {
    expect(isBlocked(0, 0, [bench])).toBe(true);
    expect(isBlocked(1.1, 0, [bench])).toBe(true);
  });

  it("allows a point beyond the player radius", () => {
    expect(isBlocked(1.25, 0, [bench])).toBe(false);
    expect(isBlocked(0, 0.7, [bench])).toBe(false);
  });

  it("ignores an empty obstacle list", () => {
    expect(isBlocked(0, 0, [])).toBe(false);
  });
});

const podium: InteractiveProp = { key: "podium-1", label: "lectern", kind: "podium", x: 0, z: 0 };
const frame: InteractiveProp = { key: "frame-1", label: "framed work", kind: "frame", x: 3, z: 0 };

describe("nearest interactive object", () => {
  it("returns the closest object inside the radius", () => {
    expect(nearestInteractive(0.5, 0.5, [podium, frame])).toBe(podium);
    expect(nearestInteractive(2.8, 0, [podium, frame])).toBe(frame);
  });

  it("returns null when every object is out of range", () => {
    expect(nearestInteractive(10, 10, [podium, frame])).toBeNull();
    expect(nearestInteractive(0, 0, [])).toBeNull();
  });

  it("honours a custom radius", () => {
    expect(nearestInteractive(1.5, 0, [podium], 1)).toBeNull();
    expect(nearestInteractive(1.5, 0, [podium], 2)).toBe(podium);
  });
});

describe("rotated obstacle extents", () => {
  it("keeps an axis-aligned footprint unchanged at zero degrees", () => {
    const zero = rotatedHalfExtents(1.6, 0.55, 0);
    const flipped = rotatedHalfExtents(1.6, 0.55, 180);
    expect(zero.halfX).toBeCloseTo(0.8, 6);
    expect(zero.halfZ).toBeCloseTo(0.275, 6);
    expect(flipped.halfX).toBeCloseTo(0.8, 6);
    expect(flipped.halfZ).toBeCloseTo(0.275, 6);
  });

  it("swaps width and depth at ninety degrees", () => {
    const extent = rotatedHalfExtents(1.6, 0.55, 90);
    expect(extent.halfX).toBeCloseTo(0.275, 6);
    expect(extent.halfZ).toBeCloseTo(0.8, 6);
  });

  it("expands to the rotated bounding box at forty-five degrees", () => {
    const extent = rotatedHalfExtents(2, 1, 45);
    expect(extent.halfX).toBeCloseTo(1.06066, 4);
    expect(extent.halfZ).toBeCloseTo(1.06066, 4);
  });

  it("scales with the authored prop", () => {
    const base = rotatedHalfExtents(1.6, 0.55, 30);
    const enlarged = rotatedHalfExtents(1.6 * 2, 0.55 * 2, 30);
    expect(enlarged.halfX).toBeCloseTo(base.halfX * 2, 6);
    expect(enlarged.halfZ).toBeCloseTo(base.halfZ * 2, 6);
  });
});
