"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { useSingleFlight } from "@/lib/useSingleFlight";

import AppShell from "@/components/layout/AppShell";
import { dimensionLabel, IMPLEMENTED_DIMENSIONS } from "@/lib/dimensions";
import { platformApi, type Catalog } from "@/lib/platformApi";

const CONSENTS = [
  { key: "local_processing" as const, label: "This session is stored only on this machine." },
  {
    key: "non_clinical_acknowledgement" as const,
    label: "This is cognitive practice, not diagnosis or treatment.",
  },
  { key: "stop_control_acknowledgement" as const, label: "I can stop at any time." },
];

export default function ImaginationLabPage() {
  const router = useRouter();
  const runSingleFlight = useSingleFlight();
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [participant, setParticipant] = useState("");
  const [goal, setGoal] = useState("Build steadier control of my mental images");
  const [ceiling, setCeiling] = useState(0.7);
  const [consent, setConsent] = useState({
    local_processing: false,
    non_clinical_acknowledgement: false,
    stop_control_acknowledgement: false,
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const requested = new URLSearchParams(window.location.search).get("dimension");
    if (!requested || !(IMPLEMENTED_DIMENSIONS as readonly string[]).includes(requested)) return;
    const frame = requestAnimationFrame(() => {
      setSelected((current) => (current.length > 0 ? current : [requested]));
    });
    return () => cancelAnimationFrame(frame);
  }, []);

  useEffect(() => {
    let active = true;
    platformApi
      .catalog()
      .then((value) => {
        if (active) setCatalog(value);
      })
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof Error ? cause.message : "Could not load exercises");
      });
    return () => {
      active = false;
    };
  }, []);

  const dimensions = Array.from(new Set((catalog?.exercises ?? []).map((item) => item.dimension)));
  const canStart =
    selected.length > 0 &&
    participant.trim().length > 0 &&
    goal.trim().length >= 3 &&
    consent.local_processing &&
    consent.non_clinical_acknowledgement &&
    consent.stop_control_acknowledgement &&
    !busy;

  function toggle(dimension: string) {
    setSelected((current) =>
      current.includes(dimension)
        ? current.filter((item) => item !== dimension)
        : current.length >= 3
          ? current
          : [...current, dimension],
    );
  }

  async function start() {
    if (!canStart) return;
    await runSingleFlight(async () => {
      setBusy(true);
      setError(null);
      try {
        const snapshot = await platformApi.createSession({
          user_id: participant.trim(),
          workflow_id: "imagination_training",
          goal: goal.trim(),
          consent: { ...consent, optional_sensors: false },
          goal_dimensions: selected,
          difficulty_cap: ceiling,
        });
        router.push(`/platform/session/${snapshot.session.session_id}`);
      } catch (cause) {
        setError(cause instanceof Error ? cause.message : "Could not start training");
        setBusy(false);
      }
    });
  }

  return (
    <AppShell>
      <div className="mx-auto w-full max-w-6xl px-5 py-12 sm:px-8">
        <Link href="/platform" className="text-sm text-foreground/50 hover:text-foreground">
          ← IMAGINA
        </Link>

        <header className="mt-8 border-b border-surface-border pb-8">
          <p className="text-xs uppercase tracking-[0.2em] text-accent">Imagination lab</p>
          <h1 className="mt-3 font-display text-4xl tracking-tight sm:text-5xl">
            Train one dimension at a time.
          </h1>
          <p className="mt-4 max-w-3xl text-sm leading-relaxed text-foreground/60">
            Choose the constructs you want to practise. The session starts with a fixed baseline,
            then adapts within your goals using coverage and posterior uncertainty. Every dimension
            keeps its own estimate.
          </p>
        </header>

        {error ? (
          <p role="alert" className="mt-6 rounded-lg border border-danger/30 bg-danger/10 p-4 text-sm text-danger">
            {error}
          </p>
        ) : null}

        <div className="mt-8 grid gap-8 lg:grid-cols-[1.35fr_1fr]">
          <section aria-labelledby="focus-heading">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 id="focus-heading" className="font-display text-2xl">
                Choose focus
              </h2>
              <span className="font-mono text-[10px] uppercase tracking-wide text-foreground/60">
                {selected.length}/3 selected
              </span>
            </div>
            <div className="mt-4 space-y-2">
              {dimensions.map((dimension) => {
                const exercise = catalog?.exercises.find((item) => item.dimension === dimension);
                const active = selected.includes(dimension);
                return (
                  <button
                    key={dimension}
                    type="button"
                    onClick={() => toggle(dimension)}
                    aria-pressed={active}
                    className={`w-full rounded-xl border p-4 text-left transition-colors ${
                      active
                        ? "border-accent/50 bg-accent/5"
                        : "border-surface-border bg-surface/20 hover:border-foreground/20"
                    }`}
                  >
                    <div className="flex items-baseline justify-between gap-2">
                      <span className="font-display text-lg">{dimensionLabel(dimension)}</span>
                      <span className="font-mono text-[10px] text-foreground/60">
                        {exercise?.exercise_id ?? dimension}
                      </span>
                    </div>
                    <p className="mt-1 text-xs leading-5 text-foreground/50">
                      {exercise?.instructions ?? "Task instructions load with the catalogue."}
                    </p>
                  </button>
                );
              })}
              {!catalog ? (
                <p role="status" className="text-sm text-foreground/60">
                  Loading exercise catalogue…
                </p>
              ) : null}
            </div>

            <div className="mt-6 rounded-xl border border-surface-border p-5 text-xs leading-5 text-foreground/60">
              <h3 className="font-display text-lg text-foreground/80">How adaptation works</h3>
              <p className="mt-2">
                <strong className="text-foreground/70">Coverage first.</strong> A dimension with fewer
                than two observations is sampled before goal fit, so estimates are not built from a
                single trial.
              </p>
              <p className="mt-1">
                <strong className="text-foreground/70">Then goal fit.</strong> Within your selected
                dimensions, the policy chooses the largest uncertainty-weighted posterior. Selection
                never optimizes time spent, return frequency, or compliance.
              </p>
              <p className="mt-1">
                No composite score is computed.{" "}
                <Link href="/platform/progress" className="text-accent underline-offset-4 hover:underline">
                  View personal progress
                </Link>
                .
              </p>
            </div>
          </section>

          <section className="self-start rounded-2xl border border-surface-border bg-surface/20 p-6" aria-labelledby="train-heading">
            <h2 id="train-heading" className="font-display text-2xl">
              Start a session
            </h2>
            <label htmlFor="lab-participant" className="mt-4 block text-xs text-foreground/60">
              Local pseudonym
            </label>
            <input
              id="lab-participant"
              value={participant}
              onChange={(event) => setParticipant(event.target.value)}
              placeholder="e.g. local-001"
              autoComplete="off"
              className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
            />
            <label htmlFor="lab-goal" className="mt-3 block text-xs text-foreground/60">
              Your goal
            </label>
            <input
              id="lab-goal"
              value={goal}
              onChange={(event) => setGoal(event.target.value)}
              maxLength={300}
              className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
            />
            <p className="mt-2 text-[11px] leading-5 text-foreground/60">
              Selected:{" "}
              {selected.length
                ? selected.map((item) => dimensionLabel(item)).join(", ")
                : "choose at least one dimension"}
            </p>

            <fieldset className="mt-4">
              <legend className="text-xs text-foreground/60">Difficulty ceiling</legend>
              <div className="mt-2 grid grid-cols-3 gap-2">
                {[
                  { value: 0.4, label: "Gentle" },
                  { value: 0.7, label: "Balanced" },
                  { value: 1, label: "Challenge" },
                ].map((option) => (
                  <label
                    key={option.value}
                    className={`cursor-pointer rounded-lg border px-2 py-2 text-center text-[11px] ${
                      ceiling === option.value
                        ? "border-accent/60 bg-accent/10 text-foreground"
                        : "border-surface-border text-foreground/55"
                    }`}
                  >
                    <input
                      type="radio"
                      name="difficulty-ceiling"
                      value={option.value}
                      checked={ceiling === option.value}
                      onChange={() => setCeiling(option.value)}
                      className="sr-only"
                    />
                    {option.label}
                  </label>
                ))}
              </div>
              <p className="mt-2 text-[11px] leading-5 text-foreground/60">
                A hard ceiling on generated difficulty. Adaptation still follows your performance;
                it cannot exceed this value. Change it by starting a new session.
              </p>
            </fieldset>

            <div className="mt-4 space-y-2">
              {CONSENTS.map((field) => (
                <label key={field.key} className="flex items-start gap-2 text-xs leading-5 text-foreground/65">
                  <input
                    type="checkbox"
                    checked={consent[field.key]}
                    onChange={(event) =>
                      setConsent((current) => ({ ...current, [field.key]: event.target.checked }))
                    }
                    className="mt-0.5"
                  />
                  <span>{field.label}</span>
                </label>
              ))}
            </div>

            <button
              type="button"
              onClick={start}
              disabled={!canStart}
              className="mt-5 min-h-10 w-full rounded-lg bg-accent-strong px-4 text-sm font-medium text-white disabled:opacity-40"
            >
              {busy ? "Starting…" : "Begin baseline"}
            </button>
            <p className="mt-3 text-[11px] leading-5 text-foreground/60">
              One fixed baseline trial, then adaptive practice in your selected dimensions.
            </p>
          </section>
        </div>
      </div>
    </AppShell>
  );
}
