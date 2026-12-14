"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import AppShell from "@/components/layout/AppShell";
import AsyncState from "@/components/platform/AsyncState";
import BoundaryNote from "@/components/platform/BoundaryNote";
import { type ProgressReport, getLocalUserId, platformApi } from "@/lib/platformApi";

function percent(value: number) {
  return `${Math.round(value * 100)}%`;
}

export default function PlatformProgress() {
  const userId = useMemo(() => getLocalUserId(), []);
  const [report, setReport] = useState<ProgressReport | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    platformApi
      .progress(userId)
      .then((data) => {
        if (active) setReport(data);
      })
      .catch((cause: Error) => {
        if (active) setError(cause.message);
      });
    return () => {
      active = false;
    };
  }, [userId]);

  return (
    <AppShell>
      <div className="border-b border-surface-border bg-surface/15">
        <div className="mx-auto w-full max-w-5xl px-4 py-10">
          <Link href="/platform" className="mono-label text-foreground/60 hover:text-foreground/70">
            ← IMAGINA
          </Link>
          <h1 className="mt-3 font-display text-4xl">Personal progress</h1>
          <p className="mt-3 max-w-2xl text-sm leading-7 text-foreground/60">
            Each dimension is reported separately with a posterior interval. There is no composite imagination
            score, because none has been validated. Practice gains are task-specific unless an independent transfer
            test says otherwise.
          </p>
        </div>
      </div>

      <div className="mx-auto w-full max-w-5xl space-y-6 px-4 py-8">
        {error ? (
          <AsyncState
            kind="error"
            title="Progress is unavailable"
            body={`${error}. The local backend must be running.`}
          />
        ) : null}

        {!report && !error ? (
          <AsyncState kind="loading" title="Reading the local ledger" body="Aggregating scored trials." />
        ) : null}

        {report ? (
          <>
            <div className="flex flex-wrap gap-3 text-xs text-foreground/50">
              <span className="rounded-full border border-surface-border px-3 py-1">
                {report.total_observations} scored observations
              </span>
              <span className="rounded-full border border-surface-border px-3 py-1">
                {report.sessions.length} sessions
              </span>
              <span className="rounded-full border border-surface-border px-3 py-1">
                ceiling {report.claim_ceiling}
              </span>
              <span className="rounded-full border border-surface-border px-3 py-1">composite: none</span>
            </div>

            <div className="grid gap-3">
              {report.dimensions.map((dimension) => {
                const low = dimension.interval_95[0];
                const high = dimension.interval_95[1];
                const width = Math.max(2, high - low);
                return (
                  <div key={dimension.dimension} className="rounded-xl border border-surface-border bg-surface/20 p-4">
                    <div className="flex flex-wrap items-baseline justify-between gap-2">
                      <div>
                        <div className="text-sm font-medium capitalize">
                          {dimension.dimension.replaceAll("_", " ")}
                        </div>
                        <div className="text-[11px] text-foreground/60">
                          {dimension.observations} observations · {dimension.status.replaceAll("_", " ")}
                        </div>
                      </div>
                      <div className="font-mono text-sm text-foreground/75">
                        {dimension.observations ? percent(dimension.posterior_mean) : "—"}
                        {dimension.observations ? (
                          <span className="ml-2 text-[11px] text-foreground/60">
                            [{percent(low)}, {percent(high)}]
                          </span>
                        ) : null}
                      </div>
                    </div>
                    <div
                      className="relative mt-3 h-2 rounded-full bg-surface-border/60"
                      role="img"
                      aria-label={
                        dimension.observations
                          ? `${dimension.dimension.replaceAll("_", " ")}: mean ${percent(dimension.posterior_mean)}, 95% interval ${percent(low)} to ${percent(high)}`
                          : `${dimension.dimension.replaceAll("_", " ")}: no observations yet`
                      }
                    >
                      <div
                        className="absolute inset-y-0 rounded-full bg-accent/50"
                        style={{ left: `${low * 100}%`, width: `${width * 100}%` }}
                      />
                      {dimension.observations ? (
                        <div
                          className="absolute -top-1 h-4 w-0.5 bg-accent-glow"
                          style={{ left: `${dimension.posterior_mean * 100}%` }}
                        />
                      ) : null}
                    </div>
                    <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-foreground/60">
                      <span title={dimension.chance_level_note ?? undefined}>
                        {dimension.chance_level === null
                          ? "chance not defined"
                          : `chance ${percent(dimension.chance_level)}`}
                      </span>
                      {dimension.brier !== null ? (
                        <span title="Confidence against binary trial correctness">
                          brier (binary) {dimension.brier.toFixed(3)}
                        </span>
                      ) : null}
                      {dimension.trend_recent_minus_early !== null ? (
                        <span>recent − early {dimension.trend_recent_minus_early >= 0 ? "+" : ""}{percent(dimension.trend_recent_minus_early)}</span>
                      ) : null}
                    </div>
                  </div>
                );
              })}
            </div>

            {report.followups_due.length ? (
              <section className="rounded-xl border border-lock/25 bg-lock/[0.04] p-4">
                <h2 className="font-display text-xl">Follow-ups due</h2>
                <ul className="mt-2 space-y-2 text-sm">
                  {report.followups_due.map((item) => (
                    <li key={item.followup_id} className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-foreground/65">{item.goal}</span>
                      <Link
                        href={`/platform/session/${item.session_id}`}
                        className="text-xs text-accent-glow/80 hover:text-accent-glow"
                      >
                        Complete follow-up →
                      </Link>
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}

            <p className="text-xs leading-6 text-foreground/60">{report.interpretation}</p>
            <BoundaryNote>{report.composite_note}</BoundaryNote>
          </>
        ) : null}
      </div>
    </AppShell>
  );
}
