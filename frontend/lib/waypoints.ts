export type Waypoint = { id: string; name: string; x: number; z: number };

const MAX = 6;

export function parseWaypoints(raw: string | null): Waypoint[] {
  if (!raw) return [];
  let value: unknown;
  try {
    value = JSON.parse(raw);
  } catch {
    return [];
  }
  if (!Array.isArray(value)) return [];
  const seen = new Set<string>();
  const out: Waypoint[] = [];
  for (const item of value) {
    if (!item || typeof item !== "object") continue;
    const record = item as Record<string, unknown>;
    if (typeof record.id !== "string" || seen.has(record.id)) continue;
    if (typeof record.name !== "string" || !record.name.trim()) continue;
    if (typeof record.x !== "number" || typeof record.z !== "number") continue;
    if (!Number.isFinite(record.x) || !Number.isFinite(record.z)) continue;
    seen.add(record.id);
    out.push({ id: record.id, name: record.name.slice(0, 40), x: record.x, z: record.z });
    if (out.length >= MAX) break;
  }
  return out;
}

export function addWaypoint(current: Waypoint[], x: number, z: number, id: string): Waypoint[] {
  if (!Number.isFinite(x) || !Number.isFinite(z)) return current;
  if (current.length >= MAX) return current;
  return [...current, { id, name: `Location ${current.length + 1}`, x, z }];
}
