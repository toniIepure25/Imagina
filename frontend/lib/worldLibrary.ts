import type { SavedWorld } from "./platformApi";

export type WorldSort = "recent" | "name";

export function filterWorlds(
  worlds: SavedWorld[],
  query: string,
  sort: WorldSort,
): SavedWorld[] {
  const needle = query.trim().toLowerCase();
  const filtered = needle
    ? worlds.filter((world) =>
        [world.name, world.template_id, world.time_of_day, world.weather]
          .join(" ")
          .toLowerCase()
          .includes(needle),
      )
    : worlds.slice();
  if (sort === "name") {
    filtered.sort((a, b) => a.name.localeCompare(b.name));
  } else {
    filtered.sort((a, b) => worldTime(b.updated_at) - worldTime(a.updated_at));
  }
  return filtered;
}


function worldTime(value: string): number {
  const normalized = value.includes("T") ? value : `${value.replace(" ", "T")}Z`;
  const parsed = Date.parse(normalized);
  return Number.isNaN(parsed) ? 0 : parsed;
}
