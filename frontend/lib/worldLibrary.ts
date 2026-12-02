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
    filtered.sort((a, b) => b.updated_at.localeCompare(a.updated_at));
  }
  return filtered;
}
