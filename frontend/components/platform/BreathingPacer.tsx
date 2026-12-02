"use client";

import { useEffect, useState } from "react";

import { breathingFrame, EXHALE_MS, INHALE_MS } from "@/lib/breathing";

export default function BreathingPacer() {
  const [elapsed, setElapsed] = useState(0);
  const [running, setRunning] = useState(false);

  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => setElapsed((current) => current + 100), 100);
    return () => window.clearInterval(timer);
  }, [running]);

  const frame = breathingFrame(elapsed);
  const phaseLabel = frame.phase === "in" ? "Breathe in" : "Breathe out";
  const scale = frame.phase === "in" ? 0.82 + frame.fraction * 0.3 : 1.12 - frame.fraction * 0.3;

  return (
    <div className="mt-3 rounded-lg border border-surface-border bg-background/30 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-foreground/55">Optional breathing pacer · 4s in, 6s out</p>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => setRunning((current) => !current)}
            className="min-h-7 rounded-lg border border-surface-border px-2.5 text-[11px] text-foreground/65"
          >
            {running ? "Pause pacer" : "Start pacer"}
          </button>
          <button
            type="button"
            onClick={() => {
              setRunning(false);
              setElapsed(0);
            }}
            className="min-h-7 rounded-lg border border-surface-border px-2.5 text-[11px] text-foreground/45"
          >
            Reset pacer
          </button>
        </div>
      </div>
      <div className="mt-3 flex items-center gap-4">
        <div className="relative flex h-20 w-20 items-center justify-center">
          <div
            className="absolute h-16 w-16 rounded-full border border-accent/40 bg-accent/10"
            style={{ transform: `scale(${running ? scale : 1})` }}
            aria-hidden="true"
          />
          <span className="relative font-mono text-[10px] text-foreground/50">
            {running ? `${Math.ceil((frame.phaseDurationMs - frame.phaseElapsedMs) / 1000)}s` : "ready"}
          </span>
        </div>
        <div>
          <p role="status" className="text-sm text-foreground/80">
            {running ? phaseLabel : "Pacer stopped"}
          </p>
          <p className="text-[11px] text-foreground/35">
            {frame.cycles} full {frame.cycles === 1 ? "cycle" : "cycles"} · stop whenever you prefer
          </p>
        </div>
      </div>
      <p className="mt-2 text-[10px] leading-4 text-foreground/30">
        A visual pacing aid, not a physiological measurement. Suggested durations are {INHALE_MS / 1000}s
        and {EXHALE_MS / 1000}s; breathe comfortably rather than forcing the count.
      </p>
    </div>
  );
}
