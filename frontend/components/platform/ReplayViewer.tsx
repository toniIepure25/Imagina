"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import AppShell from "@/components/layout/AppShell";
import { platformApi, type SessionReplay } from "@/lib/platformApi";

export default function ReplayViewer({ sessionId }: { sessionId: string }) {
  const [replay, setReplay] = useState<SessionReplay | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [cursor, setCursor] = useState(0);

  useEffect(() => {
    let active = true;
    platformApi
      .sessionReplay(sessionId)
      .then((value) => {
        if (active) setReplay(value);
      })
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof Error ? cause.message : "Could not load replay");
      });
    return () => {
      active = false;
    };
  }, [sessionId]);

  const visible = replay ? replay.steps.slice(0, cursor + 1) : [];
  const current = visible[visible.length - 1];

  return (
    <AppShell>
      <div className="mx-auto w-full max-w-5xl px-5 py-12 sm:px-8">
        <Link href="/platform/progress" className="text-sm text-foreground/50 hover:text-foreground">
          ← Personal progress
        </Link>
        <header className="mt-8 border-b border-surface-border pb-8">
          <p className="text-xs uppercase tracking-[0.2em] text-accent">Observatory</p>
          <h1 className="mt-3 font-display text-4xl tracking-tight sm:text-5xl">Event replay</h1>
          <p className="mt-4 max-w-2xl text-sm leading-relaxed text-foreground/60">
            A state timeline reconstructed from the append-only local event log. It reproduces what
            the system recorded, not audiovisual output or the participant&apos;s subjective experience.
          </p>
        </header>

        {error ? (
          <p role="alert" className="mt-6 rounded-lg border border-danger/30 bg-danger/10 p-4 text-sm text-danger">
            {error}
          </p>
        ) : null}

        {replay ? (
          <>
            <dl className="mt-6 grid grid-cols-2 gap-4 sm:grid-cols-4">
              {[
                ["Events", replay.event_count],
                ["Contiguous", replay.contiguous ? "yes" : "no"],
                ["Status", replay.session_status],
                ["Deterministic", replay.deterministic ? "yes" : "no"],
              ].map(([label, value]) => (
                <div key={String(label)} className="rounded-xl border border-surface-border p-3">
                  <dt className="text-[11px] uppercase tracking-[0.15em] text-foreground/60">{label}</dt>
                  <dd className="mt-1 font-mono text-sm">{String(value)}</dd>
                </div>
              ))}
            </dl>

            <div className="mt-6 rounded-xl border border-surface-border bg-surface/20 p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="text-xs text-foreground/60">
                  Step {visible.length} of {replay.steps.length}
                </p>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => setCursor(0)}
                    className="min-h-9 rounded-lg border border-surface-border px-3 text-xs"
                  >
                    Restart
                  </button>
                  <button
                    type="button"
                    onClick={() => setCursor((value) => Math.max(0, value - 1))}
                    disabled={cursor === 0}
                    className="min-h-9 rounded-lg border border-surface-border px-3 text-xs disabled:opacity-40"
                  >
                    Back
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      setCursor((value) => Math.min(replay.steps.length - 1, value + 1))
                    }
                    disabled={cursor >= replay.steps.length - 1}
                    className="min-h-9 rounded-lg bg-accent-strong px-3 text-xs text-white disabled:opacity-40"
                  >
                    Next
                  </button>
                  <button
                    type="button"
                    onClick={() => setCursor(replay.steps.length - 1)}
                    className="min-h-9 rounded-lg border border-surface-border px-3 text-xs"
                  >
                    End
                  </button>
                </div>
              </div>
              {current ? (
                <div className="mt-4">
                  <p className="font-mono text-[11px] text-foreground/60">
                    #{current.seq} · {current.phase} · {current.at}
                  </p>
                  <p className="mt-1 font-display text-xl">{current.summary}</p>
                </div>
              ) : null}
            </div>

            <ol className="mt-6 space-y-1" aria-label="Recorded events">
              {visible.map((step) => (
                <li
                  key={step.seq}
                  className="flex gap-3 rounded-lg px-3 py-2 text-xs odd:bg-surface/10"
                >
                  <span className="w-8 shrink-0 font-mono text-foreground/60">{step.seq}</span>
                  <span className="w-40 shrink-0 font-mono text-foreground/60">{step.type}</span>
                  <span className="min-w-0 break-words text-foreground/70">{step.summary}</span>
                </li>
              ))}
            </ol>

            <p className="mt-6 break-all font-mono text-[10px] text-foreground/60">
              SHA-256 {replay.digest_sha256}
            </p>
            <p className="mt-2 text-[11px] leading-5 text-foreground/60">
              {replay.digest_note} {replay.replay_note}
              {replay.unrecognized_types.length
                ? ` Unrecognised event types: ${replay.unrecognized_types.join(", ")}.`
                : ""}
            </p>
          </>
        ) : !error ? (
          <p className="mt-8 text-sm text-foreground/60">Loading event timeline…</p>
        ) : null}
      </div>
    </AppShell>
  );
}
