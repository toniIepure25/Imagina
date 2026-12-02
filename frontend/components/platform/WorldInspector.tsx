"use client";

import { useEffect, useState } from "react";

import type { InteractiveProp } from "@/lib/walkthrough";

const PROMPTS: Record<string, string> = {
  podium: "Check your sightline to the back row. Rest both hands, then begin.",
  frame: "Name one shape and one colour in the work before you move on.",
  bench: "Notice the support beneath you and where both feet land.",
  chair: "Notice the support beneath you and where both feet land.",
  stone: "Use this as a landmark. Name what is to its left and right.",
};

export default function WorldInspector() {
  const [near, setNear] = useState<InteractiveProp | null>(null);
  const [examined, setExamined] = useState<string | null>(null);

  useEffect(() => {
    const onNear = (event: Event) => {
      const detail = (event as CustomEvent<InteractiveProp | null>).detail;
      setNear(detail);
      setExamined((current) => (current && detail?.key === current ? current : null));
    };
    window.addEventListener("imagina:near", onNear);
    return () => window.removeEventListener("imagina:near", onNear);
  }, []);

  if (!near) {
    return (
      <p className="mt-3 text-[11px] text-foreground/35">
        Approach a marked object to use it as an attention cue.
      </p>
    );
  }

  return (
    <div className="mt-3 rounded-xl border border-surface-border bg-surface/20 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-foreground/60">
          Nearby: <span className="text-foreground/85">{near.label}</span>{" "}
          <span className="font-mono text-[10px] text-foreground/35">{near.kind}</span>
        </p>
        {examined === near.key ? (
          <span className="text-[10px] uppercase tracking-wide text-signal">Examined</span>
        ) : (
          <button
            type="button"
            onClick={() => setExamined(near.key)}
            className="min-h-7 rounded-lg border border-surface-border px-2.5 text-[11px] text-foreground/65"
          >
            Examine
          </button>
        )}
      </div>
      {examined === near.key ? (
        <p role="status" className="mt-2 text-xs leading-5 text-foreground/65">
          {near.prompt?.trim() ||
            PROMPTS[near.kind] ||
            "Name its shape, its surface, and where it sits in the room."}
        </p>
      ) : null}
    </div>
  );
}
