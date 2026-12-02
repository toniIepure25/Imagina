import type { World } from "./platformApi";

export interface SoundRecipe {
  ambience: string;
  baseHz: number;
  filterHz: number;
  ratios: [number, number];
  label: string;
}

const RECIPES: Record<string, Omit<SoundRecipe, "ambience">> = {
  gallery_hush: { baseHz: 174, filterHz: 620, ratios: [1, 1.5], label: "gallery hush" },
  forest_air: { baseHz: 196, filterHz: 980, ratios: [1, 1.25], label: "forest air" },
  rooftop_wind: { baseHz: 220, filterHz: 1500, ratios: [1, 1.335], label: "rooftop wind" },
  hall_room_tone: { baseHz: 130.81, filterHz: 460, ratios: [1, 1.5], label: "hall room tone" },
};

export function soundRecipe(world: World): SoundRecipe {
  const known = RECIPES[world.audio.ambience];
  if (known) return { ambience: world.audio.ambience, ...known };
  const base = 130 + (world.seed % 7) * 14;
  return {
    ambience: world.audio.ambience,
    baseHz: base,
    filterHz: 520 + (world.seed % 5) * 90,
    ratios: [1, 1.5],
    label: world.audio.ambience.replaceAll("_", " "),
  };
}
