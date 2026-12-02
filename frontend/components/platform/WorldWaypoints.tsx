"use client";

import { useEffect, useState } from "react";

import { addWaypoint, parseWaypoints, type Waypoint } from "@/lib/waypoints";

type Pose = { x: number; z: number };

export default function WorldWaypoints({ worldId }: { worldId: string }) {
  const key = `imagina:waypoints:${worldId}`;
  const [waypoints, setWaypoints] = useState<Waypoint[]>(() =>
    typeof window === "undefined" ? [] : parseWaypoints(window.localStorage.getItem(key)),
  );
  const [pose, setPose] = useState<Pose | null>(null);

  useEffect(() => {
    const onPose = (event: Event) => {
      const detail = (event as CustomEvent<{ x: number; z: number }>).detail;
      setPose({ x: detail.x, z: detail.z });
    };
    window.addEventListener("imagina:listener", onPose);
    return () => window.removeEventListener("imagina:listener", onPose);
  }, []);

  useEffect(() => {
    window.localStorage.setItem(key, JSON.stringify(waypoints));
  }, [key, waypoints]);

  function save() {
    if (!pose) return;
    const next = addWaypoint(waypoints, pose.x, pose.z, `wp-${Date.now()}`);
    setWaypoints(next);
  }

  function jump(item: Waypoint) {
    window.dispatchEvent(
      new CustomEvent("imagina:teleport", { detail: { x: item.x, z: item.z } }),
    );
  }

  return (
    <div className="mt-3 space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={save}
          disabled={!pose || waypoints.length >= 6}
          className="min-h-8 rounded-lg border border-surface-border px-3 text-xs text-foreground/65 disabled:opacity-40"
        >
          Save location
        </button>
        <span className="text-[11px] text-foreground/35">
          {waypoints.length}/6 locally saved viewpoints for this world
        </span>
      </div>
      {waypoints.length ? (
        <ul className="flex flex-wrap gap-1.5">
          {waypoints.map((item) => (
            <li key={item.id} className="flex items-center overflow-hidden rounded-lg border border-surface-border">
              <button
                type="button"
                onClick={() => jump(item)}
                aria-label={`Go to ${item.name}`}
                className="min-h-7 px-2 text-[11px] text-foreground/60 hover:text-foreground"
              >
                {item.name}
              </button>
              <button
                type="button"
                onClick={() => setWaypoints((current) => current.filter((entry) => entry.id !== item.id))}
                aria-label={`Delete ${item.name}`}
                className="min-h-7 border-l border-surface-border px-2 text-[11px] text-foreground/35 hover:text-red-300"
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-[11px] text-foreground/35">
          Move, then save a viewpoint to return to it during rehearsal.
        </p>
      )}
    </div>
  );
}
