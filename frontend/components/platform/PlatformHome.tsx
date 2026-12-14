"use client";

import { useEffect, useMemo, useState } from "react";
import { useSingleFlight } from "@/lib/useSingleFlight";
import Link from "next/link";
import { useRouter } from "next/navigation";
import AppShell from "@/components/layout/AppShell";
import AsyncState from "@/components/platform/AsyncState";
import BoundaryNote from "@/components/platform/BoundaryNote";
import {
  type Capabilities,
  type Catalog,
  type Consent,
  type SessionListItem,
  type PracticePlan,
  type Workflow,
  getLocalUserId,
  platformApi,
} from "@/lib/platformApi";

const ENGINE_COPY = [
  {
    id: "hyperion",
    name: "HYPERION",
    role: "Imagination training",
    line: "Seven deterministic exercise families, server-scored, with a coverage-first adaptive policy. Separate dimensions, no composite.",
  },
  {
    id: "eidolon",
    name: "EIDOLON",
    role: "Experiential worlds",
    line: "Seed-reproducible procedural rooms and scripted rehearsal scenarios. A world specification, not a rendered photograph.",
  },
  {
    id: "hypnos",
    name: "HYPNOS",
    role: "Mental preparation",
    line: "Consent-gated, non-clinical guided preparation with visible stop control. Experimental hypnosis remains disabled.",
  },
];

const PHASE_LABELS: Record<string, string> = {
  baseline: "Baseline",
  preparation: "Preparation",
  experience: "Experience",
  training: "Practice",
  reflection: "Reflection",
  followup: "Follow-up",
  complete: "Complete",
};

export default function PlatformHome() {
  const router = useRouter();
  const runSingleFlight = useSingleFlight();
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null);
  const [recent, setRecent] = useState<SessionListItem[]>([]);
  const [nextPractice, setNextPractice] = useState<PracticePlan["next_practice"] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [goal, setGoal] = useState("Rehearse a five-minute project update for a small audience");
  const [workflowId, setWorkflowId] = useState("public_speaking_rehearsal");
  const [consent, setConsent] = useState<Consent>({
    local_processing: false,
    non_clinical_acknowledgement: false,
    stop_control_acknowledgement: false,
    optional_sensors: false,
  });
  const userId = useMemo(() => getLocalUserId(), []);
  const selected = catalog?.workflows.find((item) => item.workflow_id === workflowId) ?? null;

  useEffect(() => {
    let active = true;
    platformApi
      .catalog()
      .then((data) => {
        if (!active) return;
        setCatalog(data);
        const flagship = data.workflows.find((item) => item.flagship);
        if (flagship) setWorkflowId(flagship.workflow_id);
      })
      .catch((error: Error) => {
        if (active) setLoadError(error.message);
      });
    platformApi
      .capabilities()
      .then((data) => {
        if (active) setCapabilities(data);
      })
      .catch(() => undefined);
    platformApi
      .listSessions(userId, 8)
      .then((data) => {
        if (active) setRecent(data.sessions);
      })
      .catch(() => undefined);
    platformApi
      .progress(userId)
      .then((data) => {
        if (active) setNextPractice(data.practice_plan.next_practice);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [userId]);

  const consentComplete =
    consent.local_processing &&
    consent.non_clinical_acknowledgement &&
    consent.stop_control_acknowledgement;
  const canStart = consentComplete && goal.trim().length >= 3 && !busy;

  async function start() {
    if (!canStart) return;
    await runSingleFlight(async () => {
      setBusy(true);
      setLoadError(null);
      try {
        const snapshot = await platformApi.createSession({
          user_id: userId,
          workflow_id: workflowId,
          goal: goal.trim(),
          consent,
          seed: Date.now() % 2 ** 31,
        });
        router.push(`/platform/session/${snapshot.session.session_id}`);
      } catch (error) {
        setLoadError(error instanceof Error ? error.message : "Could not start the session");
        setBusy(false);
      }
    });
  }

  return (
    <AppShell>
      <div className="relative overflow-hidden border-b border-surface-border">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_15%_0%,rgba(121,232,255,0.14),transparent_55%),radial-gradient(ellipse_at_85%_30%,rgba(91,108,255,0.18),transparent_50%)]"
        />
        <div className="relative mx-auto grid w-full max-w-[1400px] gap-10 px-4 py-14 md:px-8 lg:grid-cols-[minmax(0,1.1fr)_minmax(380px,0.8fr)] lg:py-20">
          <div className="max-w-3xl">
            <div className="flex flex-wrap items-center gap-2">
              <span className="mono-label text-accent-glow/80">IMAGINA / Human Imagination Technologies</span>
              <span className="rounded-full border border-surface-border px-2.5 py-0.5 text-[11px] text-foreground/50">
                {capabilities ? `Ceiling ${capabilities.operating_ceiling}` : "Local-first"}
              </span>
            </div>
            <h1 className="mt-6 text-balance font-display text-5xl leading-[0.98] tracking-tight sm:text-6xl lg:text-7xl">
              Train your mind.
              <span className="block text-accent-glow">Experience the imagined.</span>
              <span className="block text-foreground/55">Shape your future.</span>
            </h1>
            <p className="mt-6 max-w-2xl text-base leading-8 text-foreground/65">
              One session, three engines: adaptive behavioural practice, a persistent procedural world, and
              non-clinical guided preparation. The platform measures task performance honestly and labels what it
              cannot yet claim.
            </p>
            <div className="mt-8 grid gap-3 sm:grid-cols-3">
              {ENGINE_COPY.map((engine) => (
                <div key={engine.id} className="rounded-xl border border-surface-border bg-surface/25 p-4">
                  <div className="mono-label text-accent-glow/70">{engine.name}</div>
                  <div className="mt-1 text-sm font-medium">{engine.role}</div>
                  <p className="mt-2 text-xs leading-5 text-foreground/50">{engine.line}</p>
                </div>
              ))}
            </div>
          </div>

          <section className="glass self-start p-5 md:p-6" aria-labelledby="start-heading">
            <div className="flex items-center justify-between">
              <div>
                <div className="mono-label text-foreground/60">Flagship workflow</div>
                <h2 id="start-heading" className="mt-1 font-display text-2xl">
                  Begin a session
                </h2>
              </div>
              <span className="rounded-full bg-signal/10 px-2.5 py-1 text-[11px] text-signal">local only</span>
            </div>

            {loadError ? (
              <div className="mt-4">
                <AsyncState
                  kind="error"
                  title="The backend is not reachable"
                  body={`${loadError}. Start it with: cd backend && uvicorn app.main:app --port 8000`}
                />
              </div>
            ) : null}

            <label className="mt-5 block text-xs text-foreground/60" htmlFor="goal">
              What are you preparing for?
            </label>
            <textarea
              id="goal"
              value={goal}
              onChange={(event) => setGoal(event.target.value)}
              rows={3}
              maxLength={300}
              className="mt-2 w-full resize-none rounded-lg border border-surface-border bg-background/40 px-3 py-2 text-sm outline-none focus:border-accent/60"
            />

            <label className="mt-4 block text-xs text-foreground/60" htmlFor="workflow">
              Workflow
            </label>
            <select
              id="workflow"
              value={workflowId}
              onChange={(event) => setWorkflowId(event.target.value)}
              className="mt-2 w-full rounded-lg border border-surface-border bg-background/40 px-3 py-2 text-sm outline-none focus:border-accent/60"
            >
              {(catalog?.workflows ?? []).map((workflow: Workflow) => (
                <option key={workflow.workflow_id} value={workflow.workflow_id}>
                  {workflow.title}
                  {workflow.flagship ? " — flagship" : ""}
                </option>
              ))}
            </select>

            {selected ? (
              <ol className="mt-3 flex flex-wrap gap-1.5 text-[11px] text-foreground/60">
                {selected.phases.map((phase, index) => (
                  <li key={phase.phase} className="rounded border border-surface-border/70 px-2 py-0.5">
                    {index + 1}. {phase.title}
                  </li>
                ))}
              </ol>
            ) : null}

            <fieldset className="mt-4 space-y-2">
              <legend className="text-xs text-foreground/60">Consent, required</legend>
              {[
                ["local_processing", "Session data stays in the local database."],
                ["non_clinical_acknowledgement", "This is non-clinical preparation, not treatment or hypnosis."],
                ["stop_control_acknowledgement", "I can pause or stop at any time without explanation."],
              ].map(([key, label]) => (
                <label key={key} className="flex items-start gap-2 text-xs leading-5 text-foreground/65">
                  <input
                    type="checkbox"
                    checked={consent[key as keyof Consent]}
                    onChange={(event) =>
                      setConsent((current) => ({ ...current, [key]: event.target.checked }))
                    }
                    className="mt-0.5 accent-accent"
                  />
                  <span>{label}</span>
                </label>
              ))}
            </fieldset>

            <button
              type="button"
              onClick={start}
              disabled={!canStart}
              className="mt-5 inline-flex min-h-11 w-full items-center justify-center rounded-lg bg-accent-strong px-5 text-sm font-semibold text-white transition-colors hover:bg-accent-glow hover:text-background disabled:cursor-not-allowed disabled:opacity-40"
            >
              {busy ? "Starting…" : "Start local session"}
            </button>
            <p className="mt-3 text-[11px] leading-5 text-foreground/60">
              No account, no telemetry, no external generation. The backend must run on this machine.
            </p>
          </section>
        </div>
      </div>

      <div className="mx-auto w-full max-w-[1400px] px-4 py-10 md:px-8">
        <div className="grid gap-8 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,0.8fr)]">
          <section aria-labelledby="recent-heading">
            <div className="flex items-baseline justify-between">
              <h2 id="recent-heading" className="font-display text-2xl">
                Continue
              </h2>
              <Link href="/platform/progress" className="text-xs text-accent-glow/80 hover:text-accent-glow">
                Personal progress →
              </Link>
            </div>
            {recent.length === 0 ? (
              <div className="mt-4">
                <AsyncState
                  kind="empty"
                  title="No sessions yet"
                  body="Start the flagship rehearsal or the shorter imagination training. Each session persists its phases, trials, and reflections locally."
                />
              </div>
            ) : (
              <ul className="mt-4 divide-y divide-surface-border rounded-xl border border-surface-border bg-surface/20">
                {recent.map((session) => (
                  <li key={session.session_id}>
                    <Link
                      href={`/platform/session/${session.session_id}`}
                      className="flex min-h-16 items-center justify-between gap-4 px-4 py-3 transition-colors hover:bg-surface/40"
                    >
                      <span className="min-w-0">
                        <span className="block truncate text-sm text-foreground/85">{session.goal}</span>
                        <span className="mt-1 block text-[11px] text-foreground/60">
                          {session.workflow_id.replaceAll("_", " ")} · {new Date(session.updated_at).toLocaleString()}
                        </span>
                      </span>
                      <span className="shrink-0 rounded-full border border-surface-border px-2.5 py-1 text-[11px] text-foreground/55">
                        {PHASE_LABELS[session.phase] ?? session.phase}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
            {nextPractice?.exercise_title ? (
              <div className="mt-4 rounded-xl border border-accent/20 bg-accent/5 p-4">
                <div className="mono-label text-accent-glow">Recommended next practice</div>
                <div className="mt-2 flex flex-wrap items-baseline justify-between gap-2">
                  <span className="font-display text-lg">{nextPractice.exercise_title}</span>
                  <span className="rounded-full border border-surface-border px-2.5 py-1 text-[11px] text-foreground/55">
                    {nextPractice.status.replaceAll("_", " ")}
                  </span>
                </div>
                <p className="mt-1 text-xs leading-5 text-foreground/50">
                  {nextPractice.dimension.replaceAll("_", " ")} · suggested difficulty{" "}
                  {nextPractice.suggested_difficulty.toFixed(2)}
                  {nextPractice.next_due_at
                    ? ` · next due ${new Date(nextPractice.next_due_at).toLocaleDateString()}`
                    : ""}
                </p>
                <p className="mt-1 text-[11px] leading-5 text-foreground/60">
                  Selected by the spacing and coverage policy from prior task evidence. It is a
                  practice suggestion, not a claim of improvement.
                </p>
                <a
                  href={`/platform/lab?dimension=${encodeURIComponent(nextPractice.dimension)}`}
                  className="mt-3 inline-flex min-h-9 items-center rounded-lg border border-surface-border px-3 text-xs text-foreground/70 hover:border-accent/40 hover:text-foreground"
                >
                  Open Imagination Lab
                </a>
              </div>
            ) : null}
          </section>

          <aside className="space-y-4">
            <div className="rounded-xl border border-surface-border bg-surface/20 p-4">
              <div className="mono-label text-foreground/60">Capability boundary</div>
              <p className="mt-2 text-xs leading-6 text-foreground/60">
                {capabilities?.engines.hypnos.status === "non_clinical_enabled_hypnosis_gated"
                  ? "Three non-clinical preparation protocols are enabled. Experimental hypnosis and clinical content are disabled pending expert review."
                  : "Capability status is reported by the local backend."}
              </p>
              <Link href="/science" className="mt-3 inline-block text-xs text-accent-glow/80 hover:text-accent-glow">
                Read the scientific boundaries
              </Link>
              <Link
                href="/platform/research"
                className="mt-2 block text-xs text-accent-glow/80 hover:text-accent-glow"
              >
                APIT research protocol
              </Link>
            </div>
            <BoundaryNote>
              IMAGINA does not decode thoughts or dreams, does not measure hypnotic depth, and does not establish
              imagery enhancement. Task improvements are practice-specific unless an independent transfer test says
              otherwise.
            </BoundaryNote>
          </aside>
        </div>
      </div>
    </AppShell>
  );
}
