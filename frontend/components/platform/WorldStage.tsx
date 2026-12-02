"use client";

import type { World } from "@/lib/platformApi";

export default function WorldStage({ world, active }: { world: World; active?: string | null }) {
  const palette = world.palette.length >= 4 ? world.palette : ["#0b1020", "#1b2a4a", "#e8d9b0", "#7f8fa6"];
  const points = world.objects.map((object) => ({
    ...object,
    x: 50 + object.position[0] * 9,
    y: 52 + object.position[2] * 8,
  }));

  return (
    <figure className="overflow-hidden rounded-xl border border-surface-border bg-background/60">
      <div
        className="relative h-56 w-full sm:h-72"
        style={{
          background: `radial-gradient(ellipse at 50% 0%, ${palette[3]}33, transparent 60%), linear-gradient(180deg, ${palette[0]} 0%, ${palette[1]} 100%)`,
        }}
        aria-hidden="true"
      >
        <svg viewBox="0 0 100 100" className="absolute inset-0 h-full w-full" preserveAspectRatio="none">
          <defs>
            <linearGradient id="floor" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={palette[1]} stopOpacity="0.15" />
              <stop offset="100%" stopColor={palette[0]} stopOpacity="0.9" />
            </linearGradient>
          </defs>
          <rect x="0" y="45" width="100" height="55" fill="url(#floor)" />
          {Array.from({ length: 9 }).map((_, index) => (
            <line
              key={`h-${index}`}
              x1="0"
              y1={50 + index * 7}
              x2="100"
              y2={50 + index * 7}
              stroke={palette[3]}
              strokeOpacity={0.08}
            />
          ))}
          {points.map((object) => {
            const highlight = active && object.label.toLowerCase().includes(active);
            const rotation = ((object.rotation_deg ?? 0) * Math.PI) / 180;
            const scale = object.scale ?? 1;
            const radius = (object.kind === "light" ? 2.4 : 1.4) * scale;
            return (
              <g key={object.object_id}>
                <line
                  x1={object.x}
                  y1={object.y}
                  x2={object.x}
                  y2={object.y - 8}
                  stroke={palette[2]}
                  strokeOpacity={highlight ? 0.9 : 0.4}
                  strokeWidth={highlight ? 0.8 : 0.4}
                />
                <circle
                  cx={object.x}
                  cy={object.y}
                  r={radius}
                  fill={highlight ? palette[2] : palette[3]}
                  fillOpacity={highlight ? 0.95 : 0.6}
                />
                <line
                  x1={object.x}
                  y1={object.y}
                  x2={object.x + Math.cos(rotation) * radius * 1.8}
                  y2={object.y + Math.sin(rotation) * radius * 1.8}
                  stroke={palette[2]}
                  strokeOpacity={highlight ? 0.9 : 0.45}
                  strokeWidth={0.45}
                />
                <text x={object.x + 1.8} y={object.y + 1} fontSize="2.2" fill={palette[2]} fillOpacity={0.7}>
                  {object.label}
                </text>
              </g>
            );
          })}
        </svg>
        <div className="absolute left-3 top-3 rounded bg-background/60 px-2 py-1 text-[10px] uppercase tracking-[0.18em] text-foreground/60">
          procedural spec · {world.provider}
        </div>
      </div>
      <figcaption className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-xs text-foreground/50">
        <span>
          {world.name} · seed {world.seed} · {world.time_of_day}
        </span>
        <span className="text-foreground/35">{world.audio.status.replaceAll("_", " ")}</span>
      </figcaption>
    </figure>
  );
}
