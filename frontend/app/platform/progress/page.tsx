"use client";

import Link from "next/link";
import { useState } from "react";

import AppShell from "@/components/layout/AppShell";
import { dimensionLabel } from "@/lib/dimensions";
import { platformApi, type ProgressReport } from "@/lib/platformApi";
function percent(value: number) {
  return `${Math.round(value * 100)}%`;
}

export default function PersonalProgressPage() {
  const [participant, setParticipant] = useState("");
  const [report, setReport] = useState<ProgressReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    const user = participant.trim();
    if (!user) return;
    setBusy(true);
    setError(null);
    try {
      setReport(await platformApi.progress(user));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load progress");
    } finally {
      setBusy(false);
    }
  }

  const tracked = report?.dimensions.filter((dimension) => dimension.observations > 0) ?? [];
  const completed = report?.sessions.filter((session) => session.status === "completed").length ?? 0;
  const plan = report?.practice_plan;
  const planDimensions =
    plan?.dimensions.filter(
      (item, index) =>
        item.goal_selected || item.answered > 0 || (index < 3 && item.status === "new"),
    ) ?? [];
  const statusLabels: Record<string, string> = {
    new: "Not started",
    due: "Ready now",
    upcoming: "Scheduled",
    practised_today: "Practised today",
  };

  return (
    <AppShell>
      <div className="mx-auto w-full max-w-6xl px-5 py-12 sm:px-8">
        <Link href="/platform" className="text-sm text-foreground/50 hover:text-foreground">
          ← IMAGINA
        </Link>

        <header className="mt-8 border-b border-surface-border pb-8">
          <p className="text-xs uppercase tracking-[0.2em] text-accent">Personal progress</p>
          <h1 className="mt-3 font-display text-4xl tracking-tight sm:text-5xl">
            Separate measurements. Visible uncertainty.
          </h1>
          <p className="mt-4 max-w-3xl text-sm leading-relaxed text-foreground/60">
            Each dimension is estimated from your own task attempts with a 95% interval. There is no
            composite imagination score, and improvement on a practised task is not evidence of
            generalized imagery enhancement.
          </p>
        </header>

        <form
          className="mt-6 flex flex-wrap items-end gap-3"
          onSubmit={(event) => {
            event.preventDefault();
            void load();
          }}
        >
          <label htmlFor="progress-participant" className="text-xs text-foreground/60">
            Local pseudonym
            <input
              id="progress-participant"
              value={participant}
              onChange={(event) => setParticipant(event.target.value)}
              placeholder="e.g. local-001"
              autoComplete="off"
              className="mt-1 block w-64 rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
            />
          </label>
          <button
            type="submit"
            disabled={!participant.trim() || busy}
            className="min-h-10 rounded-lg bg-accent-strong px-4 text-sm font-medium text-white disabled:opacity-40"
          >
            {busy ? "Loading…" : "Load progress"}
          </button>
        </form>

        {error ? (
          <p role="alert" className="mt-6 rounded-lg border border-danger/30 bg-danger/10 p-4 text-sm text-danger">
            {error}
          </p>
        ) : null}

        {!report ? (
          <p className="mt-8 max-w-xl text-sm leading-6 text-foreground/60">
            Enter the same local pseudonym you used for a session. Progress stays on this machine and
            no account is created.
          </p>
        ) : (
          <>
            <div className="mt-8 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {[
                ["Sessions", report.sessions.length],
                ["Completed", completed],
                ["Answered trials", report.total_observations],
                ["Follow-ups due", report.followups_due.length],
              ].map(([label, value]) => (
                <div key={String(label)} className="rounded-xl border border-surface-border bg-surface/20 p-4">
                  <div className="font-mono text-[10px] uppercase tracking-wide text-foreground/60">
                    {label}
                  </div>
                  <div className="mt-1 font-display text-3xl">{value}</div>
                </div>
              ))}
            </div>

            {plan ? (
              <section aria-labelledby="rhythm-heading" className="mt-10">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <h2 id="rhythm-heading" className="font-display text-2xl">
                    Practice rhythm
                  </h2>
                  <span className="font-mono text-[10px] uppercase tracking-wide text-foreground/60">
                    {plan.policy_version} · heuristic
                  </span>
                </div>
                <div className="mt-4 grid gap-3 md:grid-cols-2">
                  <article className="rounded-xl border border-accent/25 bg-accent/5 p-5">
                    <div className="font-mono text-[10px] uppercase tracking-wide text-foreground/60">
                      Suggested next
                    </div>
                    <h3 className="mt-1 font-display text-xl">
                      {plan.next_practice.exercise_title ?? plan.next_practice.dimension}
                    </h3>
                    <p className="mt-1 text-xs text-foreground/50">
                      {statusLabels[plan.next_practice.status] ?? plan.next_practice.status}
                      {plan.next_practice.goal_selected ? " · goal-selected" : ""} · suggested
                      difficulty {Math.round(plan.next_practice.suggested_difficulty * 100)}%
                    </p>
                    <Link
                      href="/platform/lab"
                      className="mt-4 inline-flex min-h-9 items-center rounded-lg border border-accent/40 px-3 text-xs text-foreground/80"
                    >
                      Open Imagination Lab
                    </Link>
                  </article>
                  <article className="rounded-xl border border-surface-border bg-surface/20 p-5">
                    <div className="font-mono text-[10px] uppercase tracking-wide text-foreground/60">
                      Rest and control
                    </div>
                    <p className="mt-2 text-sm leading-6 text-foreground/70">
                      {plan.rest_note}
                    </p>
                    <p className="mt-2 text-xs leading-5 text-foreground/60">
                      You choose whether to practise, switch exercise, or reduce difficulty.
                    </p>
                  </article>
                </div>
                {planDimensions.length ? (
                  <ul className="mt-4 divide-y divide-surface-border rounded-xl border border-surface-border">
                    {planDimensions.map((item) => (
                      <li
                        key={item.dimension}
                        className="grid gap-1 px-4 py-3 sm:grid-cols-[1.2fr_0.8fr_1fr]"
                      >
                        <span className="text-sm text-foreground/75">
                          {dimensionLabel(item.dimension)}
                          {item.goal_selected ? (
                            <span className="ml-2 text-[10px] uppercase tracking-wide text-accent">
                              goal
                            </span>
                          ) : null}
                        </span>
                        <span className="font-mono text-[11px] text-foreground/60">
                          {statusLabels[item.status] ?? item.status}
                        </span>
                        <span className="text-[11px] text-foreground/60">
                          {item.answered} answered
                          {item.interval_days ? ` · ${item.interval_days}-day interval` : ""}
                          {item.next_due_at
                            ? ` · next ${new Date(item.next_due_at).toLocaleDateString()}`
                            : ""}
                        </span>
                      </li>
                    ))}
                  </ul>
                ) : null}
                <p className="mt-3 text-[11px] leading-5 text-foreground/60">{plan.note}</p>
              </section>
            ) : null}

            <section aria-labelledby="dimensions-heading" className="mt-10">
              <h2 id="dimensions-heading" className="font-display text-2xl">
                Dimension estimates
              </h2>
              {tracked.length ? (
                <div className="mt-4 grid gap-3 md:grid-cols-2">
                  {tracked.map((dimension) => (
                    <article
                      key={dimension.dimension}
                      className="rounded-xl border border-surface-border bg-surface/20 p-5"
                    >
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <h3 className="font-display text-xl">
                          {dimensionLabel(dimension.dimension)}
                        </h3>
                        <span className="font-mono text-[10px] text-foreground/60">
                          n={dimension.observations} · {dimension.status.replaceAll("_", " ")}
                        </span>
                      </div>
                      <div className="mt-3 text-3xl font-display">
                        {dimension.mean_score === null ? "—" : percent(dimension.mean_score)}
                        <span className="ml-2 text-xs font-sans text-foreground/60">mean task score</span>
                      </div>
                      {dimension.binary_observations === 0 ? (
                        <div className="mt-1 text-[11px] leading-5 text-foreground/60">
                          No binary correctness observations; only the mean task score is shown.
                        </div>
                      ) : (
                        <>
                          <div className="mt-1 text-[11px] leading-5 text-foreground/60">
                            Binary accuracy estimate {percent(dimension.posterior_mean)} · descriptive 95% interval{" "}
                            {percent(dimension.interval_95[0])}–{percent(dimension.interval_95[1])} · n=
                            {dimension.binary_observations}
                          </div>
                          <div className="mt-1 text-[11px] leading-5 text-foreground/45">
                            The interval assumes independent trials with a common rate; adaptive item
                            selection and item dependence can violate that assumption.
                          </div>
                          <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-background">
                            <div
                              className="h-full rounded-full bg-accent/60"
                              style={{
                                marginLeft: `${dimension.interval_95[0] * 100}%`,
                                width: `${(dimension.interval_95[1] - dimension.interval_95[0]) * 100}%`,
                              }}
                            />
                          </div>
                        </>
                      )}
                      <dl className="mt-4 grid grid-cols-3 gap-2 text-xs text-foreground/50">
                        <div>
                          <dt className="text-foreground/60">Chance</dt>
                          <dd title={dimension.chance_level_note ?? undefined}>
                            {dimension.chance_level === null
                              ? "not defined"
                              : percent(dimension.chance_level)}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-foreground/60">Trend</dt>
                          <dd>
                            {dimension.trend_recent_minus_early === null
                              ? "needs 4"
                              : `${dimension.trend_recent_minus_early > 0 ? "+" : ""}${percent(
                                  dimension.trend_recent_minus_early,
                                )}`}
                          </dd>
                        </div>
                        <div>
                          <dt
                            className="text-foreground/60"
                            title="Confidence against binary trial correctness, not the graded score."
                          >
                            Brier (binary)
                          </dt>
                          <dd>
                            {dimension.brier === null ? "—" : dimension.brier.toFixed(2)}
                            {dimension.brier === null ? "" : ` (n=${dimension.brier_observations})`}
                          </dd>
                        </div>
                      </dl>
                    </article>
                  ))}
                </div>
              ) : (
                <p className="mt-3 text-sm text-foreground/60">
                  No answered trials yet for this pseudonym. Complete a baseline or practice stage.
                </p>
              )}
            </section>

            {report.phase_contrast && report.phase_contrast.phase_summary.phases.length ? (
              <section aria-labelledby="phase-heading" className="mt-10">
                <h2 id="phase-heading" className="font-display text-2xl">
                  Phase summary
                </h2>
                <p className="mt-2 max-w-3xl text-sm leading-6 text-foreground/60">
                  {report.phase_contrast.phase_summary.note}
                </p>
                <div className="mt-4 overflow-x-auto rounded-xl border border-surface-border">
                  <table className="w-full min-w-[38rem] text-left text-sm">
                    <thead className="bg-surface/30 font-mono text-[10px] uppercase tracking-wider text-foreground/60">
                      <tr>
                        <th scope="col" className="px-4 py-3">Phase</th>
                        <th scope="col" className="px-4 py-3">Answered</th>
                        <th scope="col" className="px-4 py-3">Sessions</th>
                        <th scope="col" className="px-4 py-3">Mean score</th>
                        <th scope="col" className="px-4 py-3">Accuracy</th>
                        <th scope="col" className="px-4 py-3">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-surface-border">
                      {report.phase_contrast.phase_summary.phases.map((phase) => (
                        <tr key={phase.phase}>
                          <td className="px-4 py-3 capitalize">{phase.phase}</td>
                          <td className="px-4 py-3 font-mono text-xs">{phase.answered_trials}</td>
                          <td className="px-4 py-3 font-mono text-xs">{phase.sessions}</td>
                          <td className="px-4 py-3 font-mono text-xs">{percent(phase.mean_score)}</td>
                          <td className="px-4 py-3 font-mono text-xs">
                            {phase.accuracy === null ? "—" : percent(phase.accuracy)}
                          </td>
                          <td className="px-4 py-3 font-mono text-[10px] text-foreground/60">
                            {phase.status.replaceAll("_", " ")}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="mt-4 rounded-xl border border-surface-border p-5">
                  <h3 className="text-sm font-medium text-foreground/70">Baseline vs training</h3>
                  <p className="mt-2 text-sm leading-6 text-foreground/50">
                    {report.phase_contrast.baseline_vs_training.status === "insufficient_data"
                      ? `Needs ${report.phase_contrast.minimum_pairs} sessions with answered trials in both phases.`
                      : `${report.phase_contrast.baseline_vs_training.paired_sessions} paired sessions · mean difference ${percent(
                          report.phase_contrast.baseline_vs_training.mean_difference ?? 0,
                        )} (range ${percent(
                          report.phase_contrast.baseline_vs_training.minimum_difference ?? 0,
                        )} to ${percent(
                          report.phase_contrast.baseline_vs_training.maximum_difference ?? 0,
                        )}) · ${report.phase_contrast.baseline_vs_training.positive_sessions} higher in training, ${report.phase_contrast.baseline_vs_training.negative_sessions} lower.`}
                  </p>
                  <p className="mt-2 text-xs leading-5 text-foreground/60">
                    {report.phase_contrast.baseline_vs_training.note}
                  </p>
                  <ul className="mt-3 space-y-1 text-xs leading-5 text-foreground/60">
                    {report.phase_contrast.phase_summary.warnings.map((warning) => (
                      <li key={warning}>— {warning}</li>
                    ))}
                  </ul>
                </div>
              </section>
            ) : null}
            {report.followups_due.length ? (
              <section aria-labelledby="followups-heading" className="mt-10">
                <h2 id="followups-heading" className="font-display text-2xl">
                  Retention check due
                </h2>
                <ul className="mt-3 space-y-2">
                  {report.followups_due.map((followup) => (
                    <li
                      key={followup.followup_id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-signal/30 bg-signal/5 p-4 text-sm"
                    >
                      <span>{followup.goal}</span>
                      <Link
                        href={`/platform/session/${followup.session_id}`}
                        className="text-signal underline-offset-4 hover:underline"
                      >
                        Open session
                      </Link>
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}

            {report.retention.length ? (
              <section aria-labelledby="retention-heading" className="mt-10">
                <h2 id="retention-heading" className="font-display text-2xl">
                  Completed retention checks
                </h2>
                <p className="mt-2 max-w-3xl text-sm leading-relaxed text-foreground/55">
                  Vividness, control, comfort, and agency are self-reported at the delayed check. The
                  reconstruction column is an objective score on a novel held-out scene at that same
                  check. The parallel difference compares two different held-out forms when both were
                  taken; it is descriptive consistency at one occasion, not test-retest reliability.
                  Neither column shows that practice generalized.
                </p>
                <div className="mt-3 overflow-x-auto rounded-xl border border-surface-border">
                  <table className="w-full min-w-[38rem] text-left text-sm">
                    <thead className="bg-surface/40 text-[10px] uppercase tracking-wide text-foreground/60">
                      <tr>
                        <th className="px-3 py-2 font-medium">Completed</th>
                        <th className="px-3 py-2 font-medium">Goal</th>
                        <th className="px-3 py-2 font-medium">Vividness</th>
                        <th className="px-3 py-2 font-medium">Control</th>
                        <th className="px-3 py-2 font-medium">Comfort</th>
                        <th className="px-3 py-2 font-medium">Agency</th>
                        <th className="px-3 py-2 font-medium">Reconstruction</th>
                        <th className="px-3 py-2 font-medium">Parallel difference</th>
                      </tr>
                    </thead>
                    <tbody>
                      {report.retention.map((item) => (
                        <tr key={item.followup_id} className="border-t border-surface-border/60">
                          <td className="px-3 py-2 font-mono text-xs text-foreground/50">
                            {item.completed_at ? new Date(item.completed_at).toLocaleDateString() : "—"}
                          </td>
                          <td className="px-3 py-2">
                            <Link
                              href={`/platform/session/${item.session_id}`}
                              className="underline-offset-4 hover:underline"
                            >
                              {item.goal}
                            </Link>
                            {item.early ? (
                              <span className="ml-2 rounded-full border border-amber-300/30 px-2 py-0.5 text-[10px] uppercase tracking-wide text-amber-200/80">
                                early
                              </span>
                            ) : null}
                          </td>
                          <td className="px-3 py-2 font-mono">{item.reflection.vividness}/10</td>
                          <td className="px-3 py-2 font-mono">{item.reflection.control}/10</td>
                          <td className="px-3 py-2 font-mono">{item.reflection.comfort}/10</td>
                          <td className="px-3 py-2 font-mono">{item.reflection.agency}/10</td>
                          <td className="px-3 py-2 font-mono">
                            {typeof item.reflection.objective_score === "number"
                              ? `${Math.round(item.reflection.objective_score * 100)}%`
                              : "not taken"}
                          </td>
                          <td className="px-3 py-2 font-mono">
                            {item.reflection.parallel_form
                              ? `${Math.round(item.reflection.parallel_form.absolute_difference * 100)} pts`
                              : "one form"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            ) : null}

            <section aria-labelledby="history-heading" className="mt-10">
              <h2 id="history-heading" className="font-display text-2xl">
                Session history
              </h2>
              {report.sessions.length ? (
                <div className="mt-3 overflow-x-auto rounded-xl border border-surface-border">
                  <table className="w-full min-w-[42rem] text-left text-sm">
                    <thead className="bg-surface/40 text-[10px] uppercase tracking-wide text-foreground/60">
                      <tr>
                        <th scope="col" className="px-4 py-3 font-medium">Goal</th>
                        <th scope="col" className="px-4 py-3 font-medium">Phase</th>
                        <th scope="col" className="px-4 py-3 font-medium">Status</th>
                        <th scope="col" className="px-4 py-3 font-medium">Started</th>
                        <th scope="col" className="px-4 py-3 font-medium">Open</th>
                        <th scope="col" className="px-4 py-3 font-medium">Replay</th>
                      </tr>
                    </thead>
                    <tbody>
                      {report.sessions.map((session) => (
                        <tr key={session.session_id} className="border-t border-surface-border/70">
                          <td className="px-4 py-3">{session.goal}</td>
                          <td className="px-4 py-3 text-foreground/55">{session.phase}</td>
                          <td className="px-4 py-3 text-foreground/55">{session.status}</td>
                          <td className="px-4 py-3 text-foreground/60">
                            {new Date(session.created_at).toLocaleDateString()}
                          </td>
                          <td className="px-4 py-3">
                            <Link
                              href={`/platform/session/${session.session_id}`}
                              className="text-accent underline-offset-4 hover:underline"
                            >
                              Open
                            </Link>
                          </td>
                          <td className="px-4 py-3">
                            <Link
                              href={`/platform/replay/${session.session_id}`}
                              className="text-foreground/55 underline-offset-4 hover:text-foreground hover:underline"
                            >
                              Timeline
                            </Link>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="mt-3 text-sm text-foreground/60">No sessions for this pseudonym.</p>
              )}
            </section>

            <p className="mt-8 max-w-3xl border-t border-surface-border pt-4 text-xs leading-5 text-foreground/60">
              {report.interpretation} {report.composite_note} Claim ceiling: {report.claim_ceiling}.
            </p>
          </>
        )}
      </div>
    </AppShell>
  );
}
