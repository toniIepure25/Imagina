export type BreathPhase = "in" | "out";

export type BreathFrame = {
  phase: BreathPhase;
  phaseElapsedMs: number;
  phaseDurationMs: number;
  fraction: number;
  cycles: number;
};

export const INHALE_MS = 4000;
export const EXHALE_MS = 6000;

export function breathingFrame(elapsedMs: number): BreathFrame {
  const safe = Number.isFinite(elapsedMs) ? Math.max(0, elapsedMs) : 0;
  const cycle = INHALE_MS + EXHALE_MS;
  const cycles = Math.floor(safe / cycle);
  const within = safe % cycle;
  if (within < INHALE_MS) {
    return {
      phase: "in",
      phaseElapsedMs: within,
      phaseDurationMs: INHALE_MS,
      fraction: within / INHALE_MS,
      cycles,
    };
  }
  const outElapsed = within - INHALE_MS;
  return {
    phase: "out",
    phaseElapsedMs: outElapsed,
    phaseDurationMs: EXHALE_MS,
    fraction: outElapsed / EXHALE_MS,
    cycles,
  };
}
