"use client";

import { useEffect, useState } from "react";

import type { World } from "@/lib/platformApi";
import { soundRecipe } from "@/lib/worldAudio";

type ListenerDetail = { x: number; y: number; z: number; fx: number; fz: number };

export default function WorldSoundscape({ world }: { world: World }) {
  const [on, setOn] = useState(false);
  const [status, setStatus] = useState<string | null>(null);

  useEffect(() => {
    if (!on) return;
    let cancelled = false;
    let ctx: AudioContext;
    try {
      ctx = new AudioContext();
    } catch {
      queueMicrotask(() =>
        setStatus("This browser does not expose Web Audio, so ambience cannot play."),
      );
      return;
    }
    void ctx.resume().catch(() => undefined);    const master = ctx.createGain();
    master.gain.value = 0.05;
    const filter = ctx.createBiquadFilter();
    filter.type = "lowpass";
    filter.frequency.value = soundRecipe(world).filterHz;
    filter.Q.value = 0.7;
    filter.connect(master);
    master.connect(ctx.destination);
    const recipe = soundRecipe(world);
    const sources: AudioScheduledSourceNode[] = [];
    const emitters = world.objects.slice(0, 2);
    const positions = emitters.length
      ? emitters.map((object) => object.position)
      : [[0, 1.6, -2] as [number, number, number]];
    try {
      positions.forEach((position, index) => {
        const panner = ctx.createPanner();
      panner.panningModel = "HRTF";
      panner.distanceModel = "inverse";
      panner.refDistance = 1.5;
      panner.maxDistance = 18;
      panner.positionX.value = position[0];
      panner.positionY.value = Math.max(0.4, position[1]);
      panner.positionZ.value = position[2];
      panner.connect(filter);
      const oscillator = ctx.createOscillator();
      oscillator.type = index === 0 ? "sine" : "triangle";
      oscillator.frequency.value = recipe.baseHz * (recipe.ratios[index] ?? 1);
      oscillator.detune.value = (world.seed % 11) - 5;
      const gain = ctx.createGain();
      gain.gain.value = index === 0 ? 0.55 : 0.22;
      oscillator.connect(gain);
      gain.connect(panner);
        oscillator.start();
        sources.push(oscillator);
      });
    } catch {
      queueMicrotask(() =>
        setStatus(
          "Procedural ambience could not start in this browser. No audio is playing.",
        ),
      );
      void ctx.close().catch(() => undefined);
      return;
    }

    const onListener = (event: Event) => {
      const detail = (event as CustomEvent<ListenerDetail>).detail;
      const listener = ctx.listener;
      if (listener.positionX) {
        listener.positionX.value = detail.x;
        listener.positionY.value = detail.y;
        listener.positionZ.value = detail.z;
        listener.forwardX.value = detail.fx;
        listener.forwardY.value = 0;
        listener.forwardZ.value = detail.fz;
        listener.upX.value = 0;
        listener.upY.value = 1;
        listener.upZ.value = 0;
      } else {
        listener.setPosition(detail.x, detail.y, detail.z);
        listener.setOrientation(detail.fx, 0, detail.fz, 0, 1, 0);
      }
    };
    window.addEventListener("imagina:listener", onListener);
    if (!cancelled) {
      queueMicrotask(() =>
        setStatus(
          `Procedural ${recipe.label} on · ${positions.length} positioned emitter${positions.length === 1 ? "" : "s"}.`,
        ),
      );
    }

    return () => {
      cancelled = true;
      window.removeEventListener("imagina:listener", onListener);
      for (const source of sources) {
        try {
          source.stop();
        } catch {
          // already stopped
        }
      }
      void ctx.close().catch(() => undefined);
      setStatus(null);
    };
  }, [on, world]);

  return (
    <div className="mt-2 flex flex-wrap items-center gap-3 text-[11px] text-foreground/45">
      <button
        type="button"
        aria-pressed={on}
        onClick={() => setOn((value) => !value)}
        className="min-h-8 rounded-lg border border-surface-border px-3 text-xs text-foreground/70"
      >
        {on ? "Sound off" : "Sound on"}
      </button>
      <span role="status" aria-live="polite">
        {status ?? "Procedural ambience is off. No audio files are loaded or sent anywhere."}
      </span>
      <span className="text-foreground/35">
        The world specification stores an audio descriptor; the walkthrough synthesizes it locally.
      </span>
    </div>
  );
}
