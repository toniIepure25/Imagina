"use client";

import { useEffect, useState, type ReactNode } from "react";

type Pose = { x: number; z: number };

function ControlButton({
  label,
  action,
  children,
}: {
  label: string;
  action: string;
  children: ReactNode;
}) {
  function press(pressed: boolean) {
    window.dispatchEvent(
      new CustomEvent("imagina:virtual-key", { detail: { action, pressed } }),
    );
  }
  return (
    <button
      type="button"
      aria-label={label}
      onPointerDown={(event) => {
        event.currentTarget.setPointerCapture(event.pointerId);
        press(true);
      }}
      onPointerUp={() => press(false)}
      onPointerCancel={() => press(false)}
      onPointerLeave={() => press(false)}
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          press(true);
        }
      }}
      onKeyUp={(event) => {
        if (event.key === "Enter" || event.key === " ") press(false);
      }}
      className="min-h-9 min-w-9 touch-none select-none rounded-lg border border-surface-border bg-background/70 text-sm text-foreground/70 active:border-accent/50 active:text-foreground"
    >
      {children}
    </button>
  );
}

export default function WorldWalkControls() {
  const [pose, setPose] = useState<Pose | null>(null);

  useEffect(() => {
    const onPose = (event: Event) => {
      const detail = (event as CustomEvent<Pose>).detail;
      setPose({ x: detail.x, z: detail.z });
    };
    window.addEventListener("imagina:listener", onPose);
    return () => window.removeEventListener("imagina:listener", onPose);
  }, []);

  return (
    <div className="mt-3 flex flex-wrap items-end justify-between gap-4">
      <div className="flex items-end gap-4">
        <div>
          <p className="mb-1 text-[10px] uppercase tracking-wide text-foreground/35">Move</p>
          <div className="grid grid-cols-3 gap-1">
            <span />
            <ControlButton label="Move forward" action="w">
              ↑
            </ControlButton>
            <span />
            <ControlButton label="Strafe left" action="a">
              ←
            </ControlButton>
            <ControlButton label="Move backward" action="s">
              ↓
            </ControlButton>
            <ControlButton label="Strafe right" action="d">
              →
            </ControlButton>
          </div>
        </div>
        <div>
          <p className="mb-1 text-[10px] uppercase tracking-wide text-foreground/35">Look</p>
          <div className="grid grid-cols-3 gap-1">
            <span />
            <ControlButton label="Look up" action="lookup">
              ⌃
            </ControlButton>
            <span />
            <ControlButton label="Look left" action="lookleft">
              ↺
            </ControlButton>
            <ControlButton label="Look down" action="lookdown">
              ⌄
            </ControlButton>
            <ControlButton label="Look right" action="lookright">
              ↻
            </ControlButton>
          </div>
        </div>
      </div>
      <p className="text-[10px] text-foreground/35" aria-live="polite">
        {pose ? `Position ${pose.x.toFixed(1)}, ${pose.z.toFixed(1)}` : "Waiting for the scene"}
      </p>
    </div>
  );
}
