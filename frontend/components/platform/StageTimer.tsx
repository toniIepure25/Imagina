"use client";

import { useEffect, useRef, useState } from "react";

function clock(seconds: number): string {
  const minutes = Math.floor(seconds / 60);
  return `${minutes}:${String(seconds % 60).padStart(2, "0")}`;
}

export default function StageTimer({
  targetSeconds,
  onChange,
  storageKey,
}: {
  targetSeconds: number;
  onChange: (seconds: number) => void;
  storageKey?: string;
}) {
  const [elapsed, setElapsed] = useState(0);
  const [running, setRunning] = useState(false);
  const onChangeRef = useRef(onChange);

  useEffect(() => {
    onChangeRef.current = onChange;
  }, [onChange]);

  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => setElapsed((current) => current + 1), 1000);
    return () => window.clearInterval(timer);
  }, [running]);

  useEffect(() => {
    if (!storageKey) return;
    const saved = Number(window.sessionStorage.getItem(`imagina-stage-${storageKey}`));
    if (!Number.isFinite(saved) || saved < 0) return;
    const handle = window.setTimeout(() => {
      setElapsed(saved);
      onChangeRef.current(saved);
    }, 0);
    return () => window.clearTimeout(handle);
  }, [storageKey]);

  useEffect(() => {
    onChangeRef.current(elapsed);
    if (storageKey) {
      window.sessionStorage.setItem(`imagina-stage-${storageKey}`, String(elapsed));
    }
  }, [elapsed, storageKey]);

  const remaining = targetSeconds - elapsed;
  return (
    <div className="mt-3 rounded-xl border border-surface-border bg-surface/20 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-foreground/55">
          <span className="font-mono text-foreground/85">{clock(elapsed)}</span> elapsed ·{" "}
          {remaining >= 0 ? `${clock(remaining)} to suggested` : `${clock(-remaining)} past suggested`}
        </p>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => setRunning((current) => !current)}
            className="min-h-7 rounded-lg border border-surface-border px-2.5 text-[11px] text-foreground/65"
          >
            {running ? "Pause timer" : "Start timer"}
          </button>
          <button
            type="button"
            onClick={() => {
              setRunning(false);
              setElapsed(0);
            }}
            className="min-h-7 rounded-lg border border-surface-border px-2.5 text-[11px] text-foreground/60"
          >
            Reset timer
          </button>
        </div>
      </div>
      <div className="mt-2 h-1 overflow-hidden rounded-full bg-background/60" aria-hidden="true">
        <div
          className={remaining >= 0 ? "h-full bg-accent/60" : "h-full bg-signal/60"}
          style={{ width: `${Math.min(100, (elapsed / Math.max(1, targetSeconds)) * 100)}%` }}
        />
      </div>
      <p className="mt-1 text-[10px] text-foreground/60">
        Suggested {clock(targetSeconds)}. The timer never advances or ends a stage for you.
      </p>
    </div>
  );
}
