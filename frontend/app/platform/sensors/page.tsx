"use client";

import Link from "next/link";
import { useState } from "react";

import BoundaryNote from "@/components/platform/BoundaryNote";
import PageHeader from "@/components/platform/PageHeader";
import Panel from "@/components/platform/Panel";
import { platformApi } from "@/lib/platformApi";

const EXAMPLE = {
  schema_version: "imagina-sensor-replay-v1",
  modality: "oculomotor",
  source: "offline-replay.synthetic",
  authorization: "simulated",
  sample_rate_hz: 60,
  units: "normalized",
  uncertainty: 0.2,
  provenance: { fixture: "sensor-replay-demo-v1" },
  windows: [
    { start_s: 0, end_s: 1, quality: 0.9, features: { pupil: 0.41, blink_rate: 0.1 } },
    { start_s: 1, end_s: 2, quality: 0.85, features: { pupil: 0.43, blink_rate: 0.12 } },
    { start_s: 2, end_s: 3, quality: 0.8, features: { pupil: 0.4, blink_rate: 0.09 } },
  ],
};

type Observation = Awaited<ReturnType<typeof platformApi.sessionObservations>>["observations"][number];
type ReplayResult = Awaited<ReturnType<typeof platformApi.recordSensorReplay>>;

export default function SensorReplayPage() {
  const [sessionId, setSessionId] = useState("");
  const [payloadText, setPayloadText] = useState(JSON.stringify(EXAMPLE, null, 2));
  const [result, setResult] = useState<ReplayResult | null>(null);
  const [observations, setObservations] = useState<Observation[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function loadExample() {
    setPayloadText(JSON.stringify(EXAMPLE, null, 2));
    setError(null);
  }

  async function importReplay() {
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const parsed = JSON.parse(payloadText) as Record<string, unknown>;
      const response = await platformApi.recordSensorReplay(sessionId.trim(), {
        ...parsed,
        schema_version: "imagina-sensor-replay-v1",
      } as Parameters<typeof platformApi.recordSensorReplay>[1]);
      setResult(response);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not import the replay");
    } finally {
      setBusy(false);
    }
  }

  async function loadObservations() {
    setBusy(true);
    setError(null);
    try {
      const response = await platformApi.sessionObservations(sessionId.trim());
      setObservations(response.observations);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load observations");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="min-h-screen bg-background text-foreground">
      <div className="mx-auto max-w-5xl px-5 py-12 sm:px-8">
        <Link href="/platform" className="text-sm text-foreground/50 hover:text-foreground">
          ← IMAGINA
        </Link>

        <div className="mt-8">
          <PageHeader
            eyebrow="Research observatory · NeuroAI foundations"
            title="Sensor replay lab"
            description="Attach already-recorded, windowed sensor features to a local session for inspection. No live device, decoder, or neuroadaptive loop is enabled."
            meta={
              <span className="rounded-full border border-surface-border px-2.5 py-1 font-mono text-[10px] uppercase tracking-wider text-foreground/45">
                offline replay only
              </span>
            }
            actions={
              <Link
                href="/platform/research"
                className="rounded-lg border border-surface-border px-4 py-2 text-sm text-foreground/70 hover:bg-surface"
              >
                APIT observatory
              </Link>
            }
          />
        </div>

        <div className="mt-6">
          <BoundaryNote>
            Replay windows stay local and retain their source, quality, and authorization labels.
            They are not live measurements, are not validated neural measures, and never change
            progress, scores, or scientific claims.
          </BoundaryNote>
        </div>

        {error ? (
          <p role="alert" className="mt-5 rounded-lg border border-danger/30 bg-danger/10 p-4 text-sm text-danger">
            {error}
          </p>
        ) : null}

        <div className="mt-8 grid gap-6 lg:grid-cols-[0.8fr_1.2fr]">
          <Panel className="p-5">
            <h2 className="text-xs uppercase tracking-[0.18em] text-foreground/40">Session</h2>
            <div className="mt-4">
            <label htmlFor="sensor-session" className="text-xs text-foreground/55">
              Session ID
            </label>
            <input
              id="sensor-session"
              value={sessionId}
              onChange={(event) => setSessionId(event.target.value)}
              placeholder="ps_…"
              className="mt-2 w-full rounded-lg border border-surface-border bg-background px-3 py-2 font-mono text-sm outline-none focus:border-accent/60"
            />
            <p className="mt-2 text-xs leading-5 text-foreground/35">
              Copy the ID from a session URL or the session export. Replay is attached at the
              session&apos;s current phase.
            </p>
            <button
              type="button"
              onClick={loadObservations}
              disabled={busy || !sessionId.trim()}
              className="mt-4 min-h-10 w-full rounded-lg border border-surface-border px-4 text-sm text-foreground/70 hover:bg-surface disabled:opacity-40"
            >
              Load stored observations
            </button>

            <div className="mt-6 border-t border-surface-border pt-4">
              <p className="mono-label text-foreground/40">Supported modalities</p>
              <ul className="mt-2 space-y-1 text-xs leading-5 text-foreground/50">
                <li>Oculomotor → eye-tracking observation</li>
                <li>Cardiac / respiratory → physiology observation</li>
                <li>Electrophysiology / haemodynamic → neural observation</li>
              </ul>
            </div>
            </div>
          </Panel>

          <Panel className="p-5">
            <h2 className="text-xs uppercase tracking-[0.18em] text-foreground/40">Replay bundle</h2>
            <div className="mt-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs leading-5 text-foreground/45">
                One JSON object with 1–300 ordered, non-overlapping windows and 1–16 numeric features
                each.
              </p>
              <button
                type="button"
                onClick={loadExample}
                className="min-h-9 rounded-lg border border-surface-border px-3 text-xs text-foreground/70 hover:bg-background"
              >
                Load synthetic example
              </button>
            </div>
            <label htmlFor="sensor-payload" className="sr-only">
              Replay JSON
            </label>
            <textarea
              id="sensor-payload"
              value={payloadText}
              onChange={(event) => setPayloadText(event.target.value)}
              spellCheck={false}
              rows={18}
              className="mt-3 w-full rounded-lg border border-surface-border bg-background p-3 font-mono text-[11px] leading-5 outline-none focus:border-accent/60"
            />
            <button
              type="button"
              onClick={importReplay}
              disabled={busy || !sessionId.trim()}
              className="mt-3 min-h-10 rounded-lg border border-accent/40 bg-accent/10 px-4 text-sm text-accent disabled:opacity-40"
            >
              Import replay windows
            </button>

            {result ? (
              <div role="status" className="mt-4 rounded-lg border border-accent/30 bg-accent/5 p-4 text-sm">
                <p className="font-medium">{result.recorded} windows recorded</p>
                <p className="mt-1 font-mono text-xs text-foreground/50">
                  {result.kind} · {result.modality} · {result.authorization} · mean quality{" "}
                  {result.mean_quality.toFixed(2)}
                </p>
                <p className="mt-2 text-xs leading-5 text-foreground/45">{result.note}</p>
                <div className="mt-3 border-t border-accent/20 pt-3 text-xs text-foreground/50">
                  <p className="font-mono">
                    usable {Math.round(result.quality_report.usable_fraction * 100)}% · outlier
                    windows {result.quality_report.outlier_windows} · window mean{" "}
                    {result.quality_report.mean_window_seconds.toFixed(2)}s
                  </p>
                  <p className="mt-1 font-mono text-[10px]">
                    flags:{" "}
                    {result.quality_report.flags.length
                      ? result.quality_report.flags.join(", ")
                      : "none"}
                  </p>
                  <p className="mt-2 text-[11px] leading-5 text-foreground/40">
                    {result.quality_report.note}
                  </p>
                </div>
              </div>
            ) : null}
            </div>
          </Panel>
        </div>

        {observations.length ? (
          <section className="mt-8" aria-labelledby="stored-observations">
            <h2 id="stored-observations" className="text-xs uppercase tracking-[0.18em] text-foreground/40">
              Stored observations ({observations.length})
            </h2>
            <div className="mt-3 overflow-x-auto rounded-xl border border-surface-border">
              <table className="w-full min-w-[42rem] text-left text-xs">
                <thead className="bg-surface/50 text-foreground/40">
                  <tr>
                    <th scope="col" className="px-3 py-2 font-normal">Kind</th>
                    <th scope="col" className="px-3 py-2 font-normal">Modality</th>
                    <th scope="col" className="px-3 py-2 font-normal">Source</th>
                    <th scope="col" className="px-3 py-2 font-normal">Authorization</th>
                    <th scope="col" className="px-3 py-2 font-normal">Quality</th>
                    <th scope="col" className="px-3 py-2 font-normal">Features</th>
                  </tr>
                </thead>
                <tbody>
                  {observations.slice(-30).map((observation) => (
                    <tr key={observation.observation_id} className="border-t border-surface-border/60">
                      <td className="px-3 py-2 font-mono">{observation.kind}</td>
                      <td className="px-3 py-2">{observation.modality}</td>
                      <td className="px-3 py-2 font-mono text-[10px]">{observation.source}</td>
                      <td className="px-3 py-2">{observation.authorization}</td>
                      <td className="px-3 py-2 font-mono">{observation.quality.toFixed(2)}</td>
                      <td className="max-w-[16rem] truncate px-3 py-2 font-mono text-[10px] text-foreground/50">
                        {JSON.stringify(observation.value.features ?? observation.value)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        ) : null}
      </div>
    </main>
  );
}
