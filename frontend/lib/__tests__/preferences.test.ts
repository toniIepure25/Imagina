import { describe, expect, it } from "vitest";

import {
  applyPreferences,
  DEFAULT_PREFERENCES,
  parsePreferences,
  savePreferences,
  loadPreferences,
} from "../preferences";

function storage(): Storage {
  const map = new Map<string, string>();
  return {
    get length() {
      return map.size;
    },
    clear: () => map.clear(),
    getItem: (key: string) => map.get(key) ?? null,
    key: (index: number) => [...map.keys()][index] ?? null,
    removeItem: (key: string) => void map.delete(key),
    setItem: (key: string, value: string) => void map.set(key, value),
  };
}

describe("platform preferences", () => {
  it("defaults to system motion and normal text", () => {
    expect(parsePreferences(null)).toEqual(DEFAULT_PREFERENCES);
    expect(parsePreferences("not json")).toEqual(DEFAULT_PREFERENCES);
  });

  it("round-trips booleans and ignores unrelated fields", () => {
    const store = storage();
    savePreferences({ reduceMotion: true, largeText: false }, store);
    expect(loadPreferences(store)).toEqual({ reduceMotion: true, largeText: false });
    expect(JSON.parse(store.getItem("imagina.platform.preferences") ?? "{}")).toEqual({
      reduceMotion: true,
      largeText: false,
    });
  });

  it("treats non-boolean values as false", () => {
    expect(parsePreferences('{"reduceMotion":"yes","largeText":1}')).toEqual({
      reduceMotion: false,
      largeText: false,
    });
  });

  it("applies data attributes to the root element", () => {
    const root = { dataset: {} as DOMStringMap } as HTMLElement;
    applyPreferences({ reduceMotion: true, largeText: true }, root);
    expect(root.dataset.motion).toBe("reduced");
    expect(root.dataset.text).toBe("large");
    applyPreferences({ reduceMotion: false, largeText: false }, root);
    expect(root.dataset.motion).toBe("auto");
    expect(root.dataset.text).toBe("normal");
  });
});
