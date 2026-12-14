"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSingleFlight } from "@/lib/useSingleFlight";
import Link from "next/link";
import { useRouter } from "next/navigation";
import AppShell from "@/components/layout/AppShell";
import AsyncState from "@/components/platform/AsyncState";
import BreathingPacer from "@/components/platform/BreathingPacer";
import BoundaryNote from "@/components/platform/BoundaryNote";
import NarrationPlayer from "@/components/platform/NarrationPlayer";
import StageTimer from "@/components/platform/StageTimer";
import WorldStage from "@/components/platform/WorldStage";
import {
  type AnswerResult,
  type OpenTrial,
  type RetentionTask,
  type ParallelFormResult,
  type SessionAudit,
  type SessionSnapshot,
  type TrialSummary,
  PlatformApiError,
  platformApi,
} from "@/lib/platformApi";

const PHASE_ORDER = ["baseline", "preparation", "experience", "training", "reflection", "followup", "complete"];

function asString(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function asStringList(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
}

function asNumberList(value: unknown): number[] {
  return Array.isArray(value) ? value.filter((item): item is number => typeof item === "number") : [];
}

function asPegs(value: unknown): { name: string; blocks: string[] }[] {
  if (!value || typeof value !== "object" || Array.isArray(value)) return [];
  return Object.entries(value as Record<string, unknown>).map(([name, blocks]) => ({
    name: name.replaceAll("_", " "),
    blocks: asStringList(blocks),
  }));
}

function RoundButton({
  children,
  onClick,
  disabled,
  tone = "primary",
}: {
  children: React.ReactNode;
  onClick: () => void;
  disabled?: boolean;
  tone?: "primary" | "quiet" | "danger";
}) {
  const styles =
    tone === "primary"
      ? "bg-accent-strong text-white hover:bg-accent-glow hover:text-background"
      : tone === "danger"
        ? "border border-danger/40 text-danger hover:bg-danger/10"
        : "border border-surface-border text-foreground/75 hover:border-accent/50 hover:bg-surface";
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={`inline-flex min-h-10 items-center justify-center rounded-lg px-4 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${styles}`}
    >
      {children}
    </button>
  );
}

function Slider({
  label,
  value,
  onChange,
  hint,
}: {
  label: string;
  value: number;
  onChange: (value: number) => void;
  hint?: string;
}) {
  return (
    <label className="block">
      <span className="flex items-baseline justify-between text-xs text-foreground/60">
        <span>{label}</span>
        <span className="font-mono text-foreground/60">{value}</span>
      </span>
      <input
        type="range"
        min={0}
        max={10}
        step={1}
        value={value}
        onChange={(event) => onChange(Number(event.target.value))}
        className="mt-1.5 h-1 w-full cursor-pointer appearance-none rounded bg-surface-border accent-accent"
      />
      {hint ? <span className="mt-1 block text-[11px] text-foreground/60">{hint}</span> : null}
    </label>
  );
}

function TrialPanel({
  trial,
  onAnswer,
  busy,
}: {
  trial: OpenTrial;
  onAnswer: (answer: Record<string, unknown>, confidence: number, latency: number) => void;
  busy: boolean;
}) {
  const started = useRef(0);
  const promptHeading = useRef<HTMLHeadingElement>(null);
  const [confidence, setConfidence] = useState(6);
  const [relation, setRelation] = useState("");
  const [cell, setCell] = useState({ column: "", row: "" });
  const [sceneText, setSceneText] = useState("");
  const [sceneHidden, setSceneHidden] = useState(false);
  const [sequenceHidden, setSequenceHidden] = useState(false);
  const [source, setSource] = useState("");
  const [sourceHidden, setSourceHidden] = useState(false);
  const [sequence, setSequence] = useState("");
  const [choice, setChoice] = useState("");
  const item = trial.item;
  const task = asString(item.task);
  const prompt = asString(item.prompt);

  useEffect(() => {
    const assigned = Date.parse(trial.assigned_at);
    started.current = Number.isFinite(assigned) && assigned <= Date.now() ? assigned : Date.now();
    promptHeading.current?.focus();
  }, [trial.trial_id, trial.assigned_at]);

  const validCell = (value: string) =>
    /^\d+$/.test(value.trim()) && Number(value) >= 0 && Number(value) <= 4;

  const ready =
    task === "rotation"
      ? Boolean(relation)
      : task === "navigation"
        ? validCell(cell.column) && validCell(cell.row)
        : task === "scene"
          ? sceneText.trim().length > 0
          : task === "source"
            ? Boolean(source)
            : task === "choice"
              ? Boolean(choice)
              : sequence.trim().length > 0;

  function submit() {
    let answer: Record<string, unknown> = {};
    if (task === "rotation") answer = { relation };
    if (task === "navigation") answer = { cell: [Number(cell.column), Number(cell.row)] };
    if (task === "source") answer = { source };
    if (task === "choice") answer = { choice };
    if (task === "sequence") answer = { sequence: sequence.split(/[\s,]+/).filter(Boolean) };
    if (task === "scene") {
      answer = {
        objects: sceneText
          .split("\n")
          .map((line) => line.trim())
          .filter(Boolean)
          .map((line) => {
            const parts = line.split(/[:,-]/).map((part) => part.trim());
            return { object: parts[0] ?? "", attribute: parts[1] ?? "" };
          }),
      };
    }
    onAnswer(
      answer,
      confidence,
      Math.max(0, Math.min(Date.now() - started.current, 600000)),
    );
  }

  return (
    <div className="glass p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <div className="mono-label text-accent-glow/70">{trial.exercise_id.replaceAll("-", " ")}</div>
          <h3 ref={promptHeading} tabIndex={-1} className="mt-1 font-display text-2xl outline-none">
            {prompt || "Exercise"}
          </h3>
        </div>
        <div className="text-right text-[11px] text-foreground/60">
          <div>{trial.dimension.replaceAll("_", " ")}</div>
          <div>difficulty {Math.round(trial.difficulty * 100)}%</div>
        </div>
      </div>

      <div className="mt-5">
        {task === "rotation" ? (
          <div className="grid gap-4 sm:grid-cols-[1fr_auto_1fr] sm:items-center">
            <Grid values={asStringList(item.left)} />
            <span className="hidden text-center font-display text-2xl text-foreground/60 sm:block">→</span>
            <Grid values={asStringList(item.right)} />
            <div className="sm:col-span-3 flex gap-2">
              {["rotated", "mirrored"].map((option) => (
                <button
                  key={option}
                  type="button"
                  onClick={() => setRelation(option)}
                  aria-pressed={relation === option}
                  className={`rounded-lg border px-4 py-2 text-sm capitalize ${
                    relation === option
                      ? "border-accent/70 bg-accent/15 text-foreground"
                      : "border-surface-border text-foreground/60 hover:bg-surface"
                  }`}
                >
                  {option}
                </button>
              ))}
            </div>
          </div>
        ) : null}

        {task === "navigation" ? (
          <div>
            <ol className="grid gap-1.5 rounded-lg border border-surface-border bg-background/40 p-4 text-sm text-foreground/75 sm:grid-cols-2">
              {asStringList(item.moves).map((move, index) => (
                <li key={`${move}-${index}`} className="font-mono text-xs">
                  {String(index + 1).padStart(2, "0")} · {move}
                </li>
              ))}
            </ol>
            <div className="mt-4 flex items-center gap-3">
              <label className="text-xs text-foreground/60">
                Column (0–4)
                <input
                  type="number"
                  inputMode="numeric"
                  min={0}
                  max={4}
                  step={1}
                  value={cell.column}
                  onChange={(event) => setCell((current) => ({ ...current, column: event.target.value }))}
                  className="ml-2 w-16 rounded border border-surface-border bg-background/40 px-2 py-1 font-mono text-sm"
                />
              </label>
              <label className="text-xs text-foreground/60">
                Row (0–4)
                <input
                  type="number"
                  inputMode="numeric"
                  min={0}
                  max={4}
                  step={1}
                  value={cell.row}
                  onChange={(event) => setCell((current) => ({ ...current, row: event.target.value }))}
                  className="ml-2 w-16 rounded border border-surface-border bg-background/40 px-2 py-1 font-mono text-sm"
                />
              </label>
            </div>
          </div>
        ) : null}

        {task === "scene" ? (
          <div>
            {item.scaffold_visible !== true && !sceneHidden ? (
              <div className="rounded-lg border border-surface-border bg-background/40 p-4">
                <blockquote className="text-sm leading-7 text-foreground/80">
                  {asString(item.scene)}
                </blockquote>
                <button
                  type="button"
                  onClick={() => setSceneHidden(true)}
                  className="mt-3 rounded-lg border border-accent/40 px-4 py-2 text-sm text-foreground/80 hover:bg-accent/10"
                >
                  Hide scene and reconstruct
                </button>
              </div>
            ) : (
              <>
                {item.scaffold_visible === true ? (
                  <blockquote className="rounded-lg border border-surface-border bg-background/40 p-4 text-sm leading-7 text-foreground/80">
                    {asString(item.scene)}
                  </blockquote>
                ) : (
                  <p className="text-xs text-foreground/60">
                    Scene hidden. Reconstruct from memory; the description is not shown while you
                    answer.
                  </p>
                )}
                <label className="mt-3 block text-xs text-foreground/55" htmlFor="reconstruction">
                  Reconstruct the scene, one item per line: <span className="font-mono">object: attribute</span>
                </label>
                <textarea
                  id="reconstruction"
                  rows={4}
                  value={sceneText}
                  onChange={(event) => setSceneText(event.target.value)}
                  className="mt-1.5 w-full rounded-lg border border-surface-border bg-background/40 px-3 py-2 text-sm"
                  placeholder="lantern: brass"
                />
              </>
            )}
          </div>
        ) : null}

        {task === "source" ? (
          <div>
            {!sourceHidden ? (
              <div>
                <div className="flex flex-wrap gap-2">
                  {asStringList(item.study).map((word) => (
                    <span key={word} className="rounded-full border border-surface-border px-3 py-1 text-sm">
                      {word}
                    </span>
                  ))}
                </div>
                <button
                  type="button"
                  onClick={() => setSourceHidden(true)}
                  className="mt-4 rounded-lg border border-accent/40 px-4 py-2 text-sm text-foreground/80 hover:bg-accent/10"
                >
                  Hide study list and show probe
                </button>
              </div>
            ) : (
              <>
                <p className="text-xs leading-5 text-foreground/60">
                  Study list hidden. Judge the probe from memory; the list is not shown while you
                  answer.
                </p>
                <div className="mt-4 rounded-lg border border-accent/30 bg-accent/5 p-4">
                  <span className="mono-label text-foreground/60">Probe</span>
                  <div className="mt-1 font-display text-3xl">{asString(item.probe)}</div>
                </div>
                <div className="mt-4 flex gap-2">
                  {["seen", "new"].map((option) => (
                    <button
                      key={option}
                      type="button"
                      onClick={() => setSource(option)}
                      aria-pressed={source === option}
                      className={`rounded-lg border px-4 py-2 text-sm capitalize ${
                        source === option
                          ? "border-accent/70 bg-accent/15 text-foreground"
                          : "border-surface-border text-foreground/60 hover:bg-surface"
                      }`}
                    >
                      {option}
                    </button>
                  ))}
                </div>
              </>
            )}
          </div>
        ) : null}

        {task === "choice" ? (
          <div>
            {asPegs(item.initial).length ? (
              <div className="grid gap-2 sm:grid-cols-2">
                {asPegs(item.initial).map((peg) => (
                  <div
                    key={peg.name}
                    className="rounded-lg border border-surface-border bg-background/40 p-3"
                  >
                    <div className="mono-label text-foreground/60">{peg.name}</div>
                    <div className="mt-1 font-mono text-sm text-foreground/75">
                      {peg.blocks.length ? peg.blocks.join(" · ") : "—"}
                    </div>
                  </div>
                ))}
              </div>
            ) : null}
            {asStringList(item.folds).length ? (
              <>
                <ol className="grid gap-1.5 rounded-lg border border-surface-border bg-background/40 p-4 text-sm text-foreground/75">
                  {asStringList(item.folds).map((fold, index) => (
                    <li key={`${fold}-${index}`} className="font-mono text-xs">
                      {String(index + 1).padStart(2, "0")} · {fold}
                    </li>
                  ))}
                </ol>
                <p className="mt-3 text-xs text-foreground/50">
                  One hole is punched at cell ({asNumberList(item.punch).join(", ")}).
                </p>
              </>
            ) : null}
            {asStringList(item.moves).length ? (
              <ol className="grid gap-1.5 rounded-lg border border-surface-border bg-background/40 p-4 text-sm text-foreground/75">
                {asStringList(item.moves).map((move, index) => (
                  <li key={`${move}-${index}`} className="font-mono text-xs">
                    {String(index + 1).padStart(2, "0")} · {move}
                  </li>
                ))}
              </ol>
            ) : null}
            <div className="mt-3 grid gap-2">
              {asStringList(item.options).map((option) => (
                <button
                  key={option}
                  type="button"
                  onClick={() => setChoice(option)}
                  aria-pressed={choice === option}
                  className={`rounded-lg border px-3 py-2 text-left font-mono text-xs ${
                    choice === option
                      ? "border-accent/70 bg-accent/15 text-foreground"
                      : "border-surface-border text-foreground/60 hover:bg-surface"
                  }`}
                >
                  {option}
                </button>
              ))}
            </div>
          </div>
        ) : null}

        {task === "sequence" ? (
          <div>
            {!sequenceHidden ? (
              <div className="rounded-lg border border-surface-border bg-background/40 p-4">
                <div className="flex flex-wrap gap-3 text-3xl">
                  {asStringList(item.sequence).map((symbol, index) => (
                    <span key={`${symbol}-${index}`}>{symbol}</span>
                  ))}
                </div>
                <button
                  type="button"
                  onClick={() => setSequenceHidden(true)}
                  className="mt-3 rounded-lg border border-accent/40 px-4 py-2 text-sm text-foreground/80 hover:bg-accent/10"
                >
                  Hide sequence and reconstruct
                </button>
              </div>
            ) : (
              <>
                <p className="text-xs text-foreground/60">
                  Sequence hidden. Reconstruct it from memory; the symbols are not shown while you
                  answer.
                </p>
                <label className="mt-3 block text-xs text-foreground/55" htmlFor="sequence-answer">
                  Reconstruct the order, separated by spaces or commas.
                </label>
                <input
                  id="sequence-answer"
                  value={sequence}
                  onChange={(event) => setSequence(event.target.value)}
                  className="mt-1.5 w-full rounded-lg border border-surface-border bg-background/40 px-3 py-2 text-sm"
                />
              </>
            )}
          </div>
        ) : null}
      </div>

      <div className="mt-5 border-t border-surface-border pt-4">
        <Slider
          label="Confidence in this answer"
          value={confidence}
          onChange={setConfidence}
          hint="Confidence is scored separately from correctness; it is not an ability estimate."
        />
        <div className="mt-4 flex justify-end">
          <RoundButton onClick={submit} disabled={busy || !ready}>
            {busy ? "Scoring…" : "Submit trial"}
          </RoundButton>
        </div>
      </div>
    </div>
  );
}

function Grid({ values }: { values: string[] }) {
  const filled = values.flatMap((row, y) =>
    row
      .split("")
      .map((cell, x) => (cell === "■" ? `row ${y + 1}, column ${x + 1}` : null))
      .filter((item): item is string => item !== null),
  );
  return (
    <div
      role="img"
      aria-label={`3 by 3 grid. Filled cells: ${filled.length ? filled.join("; ") : "none"}.`}
      className="grid w-fit grid-cols-3 gap-1 rounded-lg border border-surface-border bg-background/40 p-2"
    >
      {values.flatMap((row, y) =>
        row.split("").map((cell, x) => (
          <span
            key={`${x}-${y}`}
            aria-hidden="true"
            className={`grid h-9 w-9 place-items-center rounded-sm border text-lg ${
              cell === "■"
                ? "border-accent/50 bg-accent/25 text-accent-glow"
                : "border-surface-border/50 bg-surface/20 text-foreground/60"
            }`}
          >
            {cell}
          </span>
        )),
      )}
    </div>
  );
}

export default function PlatformSessionRunner({ sessionId }: { sessionId: string }) {
  const router = useRouter();
  const runSingleFlight = useSingleFlight();
  const [snapshot, setSnapshot] = useState<SessionSnapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [audit, setAudit] = useState<SessionAudit | null>(null);
  const [signedExport, setSignedExport] = useState<{ keyId: string } | null>(null);
  const [phaseExport, setPhaseExport] = useState<{ rowCount: number } | null>(null);
  const phaseHeading = useRef<HTMLHeadingElement>(null);
  const firstPhase = useRef(true);
  const [result, setResult] = useState<AnswerResult | null>(null);
  const [reflection, setReflection] = useState({ vividness: 6, control: 6, comfort: 7, agency: 7, note: "" });
  const [decision, setDecision] = useState("");
  const [comfortNow, setComfortNow] = useState(7);
  const [stageNote, setStageNote] = useState("");
  const [retention, setRetention] = useState<RetentionTask | null>(null);
  const [retentionText, setRetentionText] = useState("");
  const [retentionScore, setRetentionScore] = useState<number | null>(null);
  const [retentionHidden, setRetentionHidden] = useState(false);
  const [retentionConfidence, setRetentionConfidence] = useState(6);
  const [retentionTwo, setRetentionTwo] = useState<RetentionTask | null>(null);
  const [retentionTwoText, setRetentionTwoText] = useState("");
  const [retentionTwoScore, setRetentionTwoScore] = useState<number | null>(null);
  const [retentionTwoHidden, setRetentionTwoHidden] = useState(false);
  const [retentionTwoConfidence, setRetentionTwoConfidence] = useState(6);
  const [parallel, setParallel] = useState<ParallelFormResult | null>(null);
  const [revealObjective, setRevealObjective] = useState(false);
  const elapsedRef = useRef(0);
  const retentionStarted = useRef(0);
  const retentionTwoStarted = useRef(0);
  const loadSeq = useRef(0);

  const load = useCallback(async () => {
    const seq = ++loadSeq.current;
    try {
      const next = await platformApi.getSession(sessionId);
      if (seq !== loadSeq.current) return null;
      setSnapshot(next);
      setError(null);
      return next;
    } catch (cause) {
      if (seq !== loadSeq.current) return null;
      setError(cause instanceof Error ? cause.message : "Could not load the session");
      return null;
    }
  }, [sessionId]);

  useEffect(() => {
    let active = true;
    const seq = ++loadSeq.current;
    platformApi
      .getSession(sessionId)
      .then((next) => {
        if (!active || seq !== loadSeq.current) return;
        setSnapshot(next);
        setError(null);
      })
      .catch((cause: Error) => {
        if (active && seq === loadSeq.current) setError(cause.message);
      });
    return () => {
      active = false;
    };
  }, [sessionId]);

  useEffect(() => {
    const refresh = () => {
      if (document.visibilityState === "visible") void load();
    };
    document.addEventListener("visibilitychange", refresh);
    window.addEventListener("focus", refresh);
    return () => {
      document.removeEventListener("visibilitychange", refresh);
      window.removeEventListener("focus", refresh);
    };
  }, [load]);

  const phase = snapshot?.session.phase ?? "baseline";
  const phaseIndex = PHASE_ORDER.indexOf(phase);

  useEffect(() => {
    if (firstPhase.current) {
      firstPhase.current = false;
      return;
    }
    phaseHeading.current?.focus();
  }, [phase]);
  const answered = useMemo(
    () => (snapshot?.trials ?? []).filter((trial) => trial.status === "answered"),
    [snapshot],
  );

  async function advance(payload: Record<string, unknown> = {}, notes = "") {
    await runSingleFlight(async () => {
      setBusy(true);
      setError(null);
      try {
        const next = await platformApi.advance(sessionId, {
          payload,
          notes,
          from_phase: phase,
        });
        setSnapshot(next);
        setResult(null);
        setDecision("");
      } catch (cause) {
        if (cause instanceof PlatformApiError && cause.status === 409) {
          await load();
          setError(
            cause.message ||
              "This session changed in another tab. The latest state is shown.",
          );
        } else {
          setError(cause instanceof Error ? cause.message : "Could not advance");
        }
      } finally {
        setBusy(false);
      }
    });
  }

  async function answer(trial: OpenTrial, payload: Record<string, unknown>, confidence: number, latency: number) {
    await runSingleFlight(async () => {
      setBusy(true);
      setError(null);
      try {
        const next = await platformApi.answer(sessionId, {
          trial_id: trial.trial_id,
          answer: payload,
          confidence,
          latency_ms: latency,
        });
        setResult(next);
        setSnapshot((current) => {
          if (!current) return current;
          const answeredTrial: TrialSummary = {
            ...next.trial,
            phase: current.session.phase,
            trial_index: trial.trial_index,
            status: "answered",
          };
          return {
            ...current,
            open_trial: next.next_trial,
            trials: [...current.trials.filter((item) => item.trial_id !== trial.trial_id), answeredTrial],
          };
        });
      } catch (cause) {
        if (cause instanceof PlatformApiError && cause.status === 409) {
          await load();
          setError(
            /already answered/i.test(cause.message)
              ? "This trial was already answered. The latest state is shown."
              : cause.message,
          );
        } else {
          setError(cause instanceof Error ? cause.message : "Could not score the trial");
        }
      } finally {
        setBusy(false);
      }
    });
  }

  async function completeStage() {
    const stage = currentStage;
    if (!stage) return;
    await runSingleFlight(async () => {
      setBusy(true);
      try {
        await platformApi.completeStage(
          sessionId,
          stage.stage_id,
          decision || null,
          elapsedRef.current,
          stageNote.trim(),
        );
        setDecision("");
        setStageNote("");
        setRevealObjective(false);
        await load();
      } catch (cause) {
        if (cause instanceof PlatformApiError && cause.status === 409) {
          await load();
          setError(
            cause.message.includes("already completed")
              ? "This stage was already completed. The latest state is shown."
              : cause.message,
          );
        } else {
          setError(cause instanceof Error ? cause.message : "Could not record the stage");
        }
      } finally {
        setBusy(false);
      }
    });
  }

  async function startNextTrial() {
    await runSingleFlight(async () => {
      setBusy(true);
      setError(null);
      try {
        await platformApi.nextTrial(sessionId);
        await load();
      } catch (cause) {
        if (cause instanceof PlatformApiError && cause.status === 409) {
          await load();
        }
        setError(cause instanceof Error ? cause.message : "Could not start the next trial");
      } finally {
        setBusy(false);
      }
    });
  }

  async function completeStep() {
    const protocol = snapshot?.preparation?.protocol;
    const completed = new Set(snapshot?.preparation?.completed_steps ?? []);
    const next = protocol?.steps.find((step) => !completed.has(step.index));
    if (!next) return;
    await runSingleFlight(async () => {
      setBusy(true);
      try {
        await platformApi.completeStep(sessionId, next.index, comfortNow);
        await load();
      } catch (cause) {
        if (cause instanceof PlatformApiError && cause.status === 409) {
          await load();
          setError(
            cause.message.includes("already completed")
              ? "This step was already completed. The latest state is shown."
              : cause.message,
          );
        } else {
          setError(cause instanceof Error ? cause.message : "Could not record the step");
        }
      } finally {
        setBusy(false);
      }
    });
  }

  async function submitReflection() {
    setBusy(true);
    try {
      await platformApi.reflection(sessionId, reflection);
    } catch (cause) {
      if (!(cause instanceof PlatformApiError) || cause.status !== 409) {
        setError(cause instanceof Error ? cause.message : "Could not record the reflection");
        setBusy(false);
        return;
      }
      if (!/already recorded/i.test(cause.message)) {
        setError(cause.message);
        setBusy(false);
        return;
      }
    }
    await advance({}, "reflection recorded");
  }

  async function loadRetention(followupId: string, form = 1) {
    setBusy(true);
    setError(null);
    try {
      const task = await platformApi.retentionTask(sessionId, followupId, form);
      if (form === 2) {
        setRetentionTwo(task);
        setRetentionTwoText("");
        setRetentionTwoHidden(task.status === "answered");
        setRetentionTwoScore(task.status === "answered" ? task.score : null);
        if (task.status !== "answered") retentionTwoStarted.current = Date.now();
      } else {
        setRetention(task);
        setRetentionText("");
        setRetentionHidden(task.status === "answered");
        setRetentionScore(task.status === "answered" ? task.score : null);
        if (task.status !== "answered") retentionStarted.current = Date.now();
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load the retention task");
    } finally {
      setBusy(false);
    }
  }

  function reconstruction(text: string) {
    return text
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean)
      .map((line) => {
        const parts = line.split(/[:,-]/).map((part) => part.trim());
        return { object: parts[0] ?? "", attribute: parts[1] ?? "" };
      });
  }

  async function submitRetention(followupId: string, form = 1) {
    const task = form === 2 ? retentionTwo : retention;
    const text = form === 2 ? retentionTwoText : retentionText;
    if (!task) return;
    setBusy(true);
    setError(null);
    try {
      const started = form === 2 ? retentionTwoStarted.current : retentionStarted.current;
      const result = await platformApi.answerRetention(
        sessionId,
        followupId,
        task.trial_id,
        { objects: reconstruction(text) },
        form === 2 ? retentionTwoConfidence : retentionConfidence,
        started ? Math.max(0, Math.min(Date.now() - started, 600000)) : 0,
      );
      if (form === 2) {
        setRetentionTwoScore(result.score);
        setRetentionTwo((current) =>
          current ? { ...current, status: "answered", score: result.score } : current,
        );
      } else {
        setRetentionScore(result.score);
        setRetention((current) =>
          current ? { ...current, status: "answered", score: result.score } : current,
        );
      }
      if (result.parallel_form) setParallel(result.parallel_form);
    } catch (cause) {
      if (cause instanceof PlatformApiError && cause.status === 409) {
        await loadRetention(followupId, form);
        setError("This retention answer was already recorded. The scored task is shown.");
      } else {
        setError(cause instanceof Error ? cause.message : "Could not submit the retention task");
      }
    } finally {
      setBusy(false);
    }
  }

  async function completeFollowup(followupId: string) {
    setBusy(true);
    try {
      const next = await platformApi.completeFollowup(sessionId, followupId, reflection);
      setSnapshot(next);
    } catch (cause) {
      if (cause instanceof PlatformApiError && cause.status === 409) {
        await load();
        setError("This follow-up was already completed. The latest state is shown.");
      } else {
        setError(cause instanceof Error ? cause.message : "Could not complete the follow-up");
      }
    } finally {
      setBusy(false);
    }
  }

  async function exportSession() {
    setBusy(true);
    setError(null);
    try {
      const bundle = await platformApi.exportSession(sessionId);
      const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `imagina-session-${sessionId}.json`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not export the session");
    } finally {
      setBusy(false);
    }
  }

  async function exportPhasesCsv() {
    setBusy(true);
    setError(null);
    try {
      const result = await platformApi.exportSessionPhasesCsv(sessionId);
      setPhaseExport({ rowCount: result.rowCount });
      const blob = new Blob([result.content], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `imagina-session-${sessionId}-phases.csv`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not export the phase summary");
    } finally {
      setBusy(false);
    }
  }

  async function exportSignedSession() {
    setBusy(true);
    setError(null);
    try {
      const bundle = await platformApi.exportSignedSession(sessionId);
      setSignedExport({ keyId: bundle.signature.key_id });
      const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `imagina-session-${sessionId}-signed.json`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not export a signed session");
    } finally {
      setBusy(false);
    }
  }

  async function loadAudit() {
    setBusy(true);
    setError(null);
    try {
      setAudit(await platformApi.sessionAudit(sessionId));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load the audit trail");
    } finally {
      setBusy(false);
    }
  }

  async function deleteSession() {
    if (!window.confirm("Delete this session and every event, trial, and reflection in it? This cannot be undone.")) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await platformApi.deleteSession(sessionId);
      router.push("/platform");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not delete the session");
      setBusy(false);
    }
  }

  if (error && !snapshot) {
    return (
      <AppShell>
        <div className="mx-auto w-full max-w-3xl px-4 py-16">
          <AsyncState
            kind="error"
            title="This session is unavailable"
            body={error}
            action={
              <Link href="/platform" className="text-sm text-accent-glow">
                Back to IMAGINA
              </Link>
            }
          />
        </div>
      </AppShell>
    );
  }

  if (!snapshot) {
    return (
      <AppShell>
        <div className="mx-auto w-full max-w-3xl px-4 py-16">
          <AsyncState kind="loading" title="Opening the session" body="Reading local session state." />
        </div>
      </AppShell>
    );
  }

  const { session, workflow, experience, preparation } = snapshot;
  const scenario = experience.scenario;
  const characterTurns = experience.character_turns ?? [];
  const completedStages = new Set(experience.completed_stages);
  const currentStage = scenario?.stages.find((stage) => !completedStages.has(stage.stage_id)) ?? null;
  const openTrial = snapshot.open_trial;
  const protocol = preparation?.protocol ?? null;
  const completedSteps = new Set(preparation?.completed_steps ?? []);
  const currentStep = protocol?.steps.find((step) => !completedSteps.has(step.index)) ?? null;
  const scheduledFollowup = session.followups.find((item) => item.status === "scheduled") ?? null;
  const followupEarly = scheduledFollowup ? new Date(scheduledFollowup.due_at) > new Date() : false;
  const targetTrials = Number(snapshot.current_phase?.config?.trials ?? 0);
  const phaseTrialCount = answered.filter((trial) => trial.phase === phase).length;

  return (
    <AppShell>
      <div className="border-b border-surface-border bg-surface/15">
        <div className="mx-auto w-full max-w-5xl px-4 py-6">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <Link href="/platform" className="mono-label text-foreground/60 hover:text-foreground/70">
                ← IMAGINA
              </Link>
              <h1 className="mt-2 max-w-2xl font-display text-3xl leading-tight">{session.goal}</h1>
              <div className="mt-2 text-xs text-foreground/60">
                {workflow.title} · {snapshot.claims.operating_ceiling} · {session.status}
              </div>
            </div>
            <div className="flex gap-2">
              {session.status === "active" || session.status === "paused" ? (
                <RoundButton
                  tone="danger"
                  onClick={async () => {
                    if (!window.confirm("End this session now? The current script stops and remaining phases are not completed.")) {
                      return;
                    }
                    setBusy(true);
                    try {
                      await platformApi.cancel(sessionId);
                      router.push("/platform");
                    } catch (cause) {
                      setError(cause instanceof Error ? cause.message : "Could not end the session");
                    } finally {
                      setBusy(false);
                    }
                  }}
                  disabled={busy}
                >
                  End session
                </RoundButton>
              ) : null}
              {session.status === "active" ? (
                <RoundButton
                  tone="quiet"
                  onClick={async () => {
                    setBusy(true);
                    try {
                      const next = await platformApi.pause(sessionId);
                      setSnapshot(next);
                      setError(null);
                    } catch (cause) {
                      await load();
                      setError(cause instanceof Error ? cause.message : "Could not pause the session");
                    } finally {
                      setBusy(false);
                    }
                  }}
                  disabled={busy}
                >
                  Pause
                </RoundButton>
              ) : null}
              {session.status === "paused" ? (
                <RoundButton
                  onClick={async () => {
                    setBusy(true);
                    try {
                      const next = await platformApi.resume(sessionId);
                      setSnapshot(next);
                      setError(null);
                    } catch (cause) {
                      await load();
                      setError(cause instanceof Error ? cause.message : "Could not resume the session");
                    } finally {
                      setBusy(false);
                    }
                  }}
                  disabled={busy}
                >
                  Resume
                </RoundButton>
              ) : null}
            </div>
          </div>

          <ol className="mt-6 grid grid-cols-3 gap-1.5 sm:grid-cols-7">
            {PHASE_ORDER.filter((item) => item !== "complete").map((item, index) => {
              const inWorkflow = workflow.phases.some((entry) => entry.phase === item);
              const active = phase === item;
              const done = phaseIndex > index;
              return (
                <li
                  key={item}
                  className={`rounded border px-2 py-1.5 text-center text-[10px] uppercase tracking-wider ${
                    active
                      ? "border-accent/60 bg-accent/10 text-foreground"
                      : done && inWorkflow
                        ? "border-signal/25 text-signal/80"
                        : "border-surface-border/60 text-foreground/60"
                  }`}
                >
                  {item}
                </li>
              );
            })}
          </ol>
        </div>
      </div>

      <div className="mx-auto grid w-full max-w-5xl gap-6 px-4 py-8 lg:grid-cols-[minmax(0,1fr)_280px]">
        <div className="space-y-4">
          {error ? (
            <div className="rounded-lg border border-danger/30 bg-danger/5 px-4 py-3 text-sm text-danger" role="alert">
              {error}
            </div>
          ) : null}

          <section className="rounded-xl border border-surface-border bg-surface/15 p-5" aria-live="polite">
            <div className="mono-label text-accent-glow/70">{snapshot.current_phase?.engine ?? "core"}</div>
            <h2
              ref={phaseHeading}
              tabIndex={-1}
              className="mt-1 font-display text-2xl outline-none"
            >
              {snapshot.current_phase?.title ?? "Session"}
            </h2>
            <p className="mt-2 text-sm leading-6 text-foreground/55">{snapshot.current_phase?.instructions}</p>
          </section>

          {(phase === "baseline" || phase === "training") && openTrial && snapshot.session.status === "active" ? (
            <TrialPanel
              key={openTrial.trial_id}
              trial={openTrial}
              busy={busy}
              onAnswer={(payload, confidence, latency) => answer(openTrial, payload, confidence, latency)}
            />
          ) : null}

          {(phase === "baseline" || phase === "training") &&
          openTrial &&
          snapshot.session.status !== "active" ? (
            <p role="status" className="rounded-xl border border-surface-border p-4 text-sm text-foreground/65">
              This session is {snapshot.session.status}. Resume it to answer the open trial.
            </p>
          ) : null}

          {result && (phase === "baseline" || phase === "training") ? (
            <div
              className={`rounded-xl border p-4 text-sm ${
                result.correct ? "border-signal/30 bg-signal/5" : "border-lock/30 bg-lock/5"
              }`}
              role="status"
            >
              <div className="flex items-center justify-between">
                <span className="font-medium">
                  Score {Math.round(result.score * 100)}% · {result.correct ? "correct" : "recorded"}
                </span>
                <span className="text-xs text-foreground/60">
                  confidence {result.confidence}/10 · next difficulty {Math.round(result.next_difficulty * 100)}%
                </span>
              </div>
              <p className="mt-1 text-foreground/60">{result.feedback}</p>
              {result.phase_complete ? (
                <div className="mt-3">
                  <RoundButton onClick={() => advance({}, "phase complete")} disabled={busy}>
                    Continue to {workflow.phases[PHASE_ORDER.indexOf(phase) + 1]?.title ?? "reflection"}
                  </RoundButton>
                </div>
              ) : null}
            </div>
          ) : null}

          {(phase === "baseline" || phase === "training") && !openTrial && !result ? (
            <AsyncState
              kind="empty"
              title="No open trial"
              body={`Answered ${phaseTrialCount} of ${targetTrials} trials in this phase.`}
              action={
                phaseTrialCount < targetTrials ? (
                  <RoundButton onClick={() => void startNextTrial()} disabled={busy}>
                    Start next trial
                  </RoundButton>
                ) : phaseTrialCount > 0 ? (
                  <RoundButton onClick={() => advance({}, "phase complete")} disabled={busy}>
                    Continue
                  </RoundButton>
                ) : undefined
              }
            />
          ) : null}

          {phase === "preparation" && protocol ? (
            <div className="glass p-5">
              <div className="flex items-center justify-between">
                <div>
                  <div className="mono-label text-accent-glow/70">{protocol.content_class.replaceAll("_", " ")}</div>
                  <h3 className="mt-1 font-display text-2xl">{protocol.title}</h3>
                </div>
                <span className="rounded-full border border-surface-border px-2.5 py-1 text-[11px] text-foreground/50">
                  {completedSteps.size}/{protocol.steps.length} steps
                </span>
              </div>
              {currentStep ? (
                <div className="mt-4 rounded-lg border border-surface-border bg-background/40 p-4">
                  <div className="mono-label text-foreground/60">
                    Step {currentStep.index + 1} · {currentStep.title}
                  </div>
                  <p className="mt-2 text-sm leading-7 text-foreground/80">{currentStep.narration}</p>
                  <NarrationPlayer
                    key={currentStep.index}
                    text={`${currentStep.title}. ${currentStep.narration}`}
                  />
                  <BreathingPacer />
                  <div className="mt-3 max-w-xs">
                    <Slider label="Comfort now" value={comfortNow} onChange={setComfortNow} />
                  </div>
                  <div className="mt-3 text-[11px] text-foreground/60">
                    Suggested {Math.round(currentStep.duration_seconds / 10) * 10}s · {protocol.controls.join(" / ")}
                  </div>
                </div>
              ) : (
                <p className="mt-4 text-sm text-signal/80">All steps complete. Continue when ready.</p>
              )}
              <p className="mt-3 text-[11px] leading-5 text-foreground/60">{protocol.stop_instruction}</p>
              <div className="mt-4 flex flex-wrap gap-2">
                {currentStep ? (
                  <RoundButton onClick={completeStep} disabled={busy}>
                    Mark step complete
                  </RoundButton>
                ) : (
                  <RoundButton onClick={() => advance({ comfort_after: comfortNow })} disabled={busy}>
                    Continue to experience
                  </RoundButton>
                )}
                <RoundButton tone="quiet" onClick={() => advance({ stopped: true })} disabled={busy}>
                  Skip preparation
                </RoundButton>
              </div>
            </div>
          ) : null}

          {phase === "preparation" && !protocol ? (
            <AsyncState
              kind="empty"
              title="Preparation is unavailable"
              body="No enabled protocol is attached to this session. Skip it and continue."
              action={
                <RoundButton
                  onClick={() => advance({ skipped: true, reason: "no protocol available" })}
                  disabled={busy}
                >
                  Skip preparation
                </RoundButton>
              }
            />
          ) : null}

          {phase === "experience" && scenario ? (
            <div className="space-y-4">
              {experience.world ? <WorldStage world={experience.world} active={currentStage?.title ?? null} /> : null}
              <div className="glass p-5">
                <div className="flex items-center justify-between">
                  <div>
                    <div className="mono-label text-accent-glow/70">simulation · scripted</div>
                    <h3 className="mt-1 font-display text-2xl">{scenario.title}</h3>
                  </div>
                  <span className="text-[11px] text-foreground/60">
                    {completedStages.size}/{scenario.stages.length} stages
                  </span>
                </div>
                <p className="mt-2 text-xs leading-5 text-foreground/60">{scenario.simulation_disclosure}</p>
                {scenario.characters.length ? (
                  <div className="mt-3 rounded-lg border border-surface-border bg-background/30 p-3">
                    <div className="mono-label text-foreground/60">Cast · scripted reactions</div>
                    <ul className="mt-2 space-y-1">
                      {scenario.characters.map((character) => (
                        <li key={character.character_id} className="text-xs leading-5 text-foreground/60">
                          <span className="text-foreground/85">{character.name}</span> · {character.role}
                          {character.objective ? (
                            <span className="block text-foreground/60">{character.objective}</span>
                          ) : null}
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
                {characterTurns.length ? (
                  <div className="mt-3 rounded-lg border border-accent/20 bg-accent/5 p-3">
                    <div className="mono-label text-accent/70">Dialogue history</div>
                    <ol className="mt-2 space-y-2">
                      {characterTurns.map((turn) => (
                        <li key={`${turn.stage_id}-${turn.at}`} className="text-xs leading-5 text-foreground/70">
                          <span className="text-foreground/90">{turn.character_name}</span>{" "}
                          <span className="text-foreground/60">after “{turn.decision}”</span>
                          <span className="block">{turn.line}</span>
                          {turn.alternatives?.length ? (
                            <details className="mt-1 text-foreground/60">
                              <summary className="cursor-pointer text-[11px] text-foreground/60">
                                Other path not taken
                              </summary>
                              <ul className="mt-1 space-y-1 border-l border-surface-border pl-2">
                                {turn.alternatives.map((alternative) => (
                                  <li key={`${turn.stage_id}-${alternative.option}`}>
                                    <span className="text-foreground/55">
                                      {alternative.character_name} if “{alternative.option}”:
                                    </span>{" "}
                                    {alternative.line}
                                  </li>
                                ))}
                              </ul>
                            </details>
                          ) : null}
                        </li>
                      ))}
                    </ol>
                  </div>
                ) : null}
                {currentStage ? (
                  <div className="mt-4 rounded-lg border border-surface-border bg-background/40 p-4">
                    <div className="mono-label text-foreground/60">
                      Stage {completedStages.size + 1} · {currentStage.title}
                    </div>
                    <p className="mt-2 text-sm leading-7 text-foreground/80">{currentStage.prompt}</p>
                    {experience.scaffolding?.objective_visible || revealObjective ? (
                      <p className="mt-1 text-xs text-foreground/60">{currentStage.objective}</p>
                    ) : (
                      <div className="mt-1">
                        <button
                          type="button"
                          onClick={() => setRevealObjective(true)}
                          className="text-[11px] text-accent-glow/80 underline-offset-4 hover:underline"
                        >
                          Reveal stage objective
                        </button>
                        <p className="mt-1 text-[11px] leading-5 text-foreground/60">
                          {experience.scaffolding?.support_note}
                        </p>
                      </div>
                    )}
                <StageTimer
                  key={currentStage.stage_id}
                  storageKey={`${sessionId}:${currentStage.stage_id}`}
                  targetSeconds={currentStage.duration_seconds}
                  onChange={(seconds) => {
                    elapsedRef.current = seconds;
                  }}
                />
                    {currentStage.decision_points.map((point) => (
                      <fieldset key={point.decision_id} className="mt-3">
                        <legend className="text-xs text-foreground/55">{point.prompt}</legend>
                        <div className="mt-2 flex flex-wrap gap-2">
                          {point.options.map((option) => (
                            <button
                              key={option}
                              type="button"
                              onClick={() => setDecision(option)}
                              aria-pressed={decision === option}
                              className={`rounded-lg border px-3 py-1.5 text-xs capitalize ${
                                decision === option
                                  ? "border-accent/70 bg-accent/15"
                                  : "border-surface-border text-foreground/60"
                              }`}
                            >
                              {option}
                            </button>
                          ))}
                        </div>
                      </fieldset>
                    ))}
                    <label className="mt-3 block text-xs text-foreground/60" htmlFor="stage-note">
                      Optional note
                    </label>
                    <input
                      id="stage-note"
                      value={stageNote}
                      onChange={(event) => setStageNote(event.target.value)}
                      maxLength={2000}
                      className="mt-1 w-full rounded border border-surface-border bg-background/40 px-2 py-1.5 text-sm"
                    />
                    <div className="mt-3">
                      <RoundButton onClick={completeStage} disabled={busy}>
                        Complete stage
                      </RoundButton>
                    </div>
                  </div>
                ) : (
                  <div className="mt-4">
                    <p className="text-sm text-signal/80">All stages complete.</p>
                    <div className="mt-3">
                      <RoundButton onClick={() => advance({}, "scenario complete")} disabled={busy}>
                        Continue to practice
                      </RoundButton>
                    </div>
                  </div>
                )}
              </div>
            </div>
          ) : null}

          {phase === "reflection" ? (
            <div className="glass space-y-4 p-5">
              <h3 className="font-display text-2xl">Reflect separately</h3>
              <p className="text-xs leading-5 text-foreground/60">
                These are four separate self-reports, not an ability score. Vividness is subjective; control and
                agency are about your experience in this session.
              </p>
              <Slider label="Vividness" value={reflection.vividness} onChange={(value) => setReflection((r) => ({ ...r, vividness: value }))} />
              <Slider label="Control" value={reflection.control} onChange={(value) => setReflection((r) => ({ ...r, control: value }))} />
              <Slider label="Comfort" value={reflection.comfort} onChange={(value) => setReflection((r) => ({ ...r, comfort: value }))} />
              <Slider label="Agency" value={reflection.agency} onChange={(value) => setReflection((r) => ({ ...r, agency: value }))} />
              <label className="block text-xs text-foreground/55" htmlFor="reflection-note">
                Note
              </label>
              <textarea
                id="reflection-note"
                rows={3}
                value={reflection.note}
                onChange={(event) => setReflection((r) => ({ ...r, note: event.target.value }))}
                className="w-full rounded-lg border border-surface-border bg-background/40 px-3 py-2 text-sm"
              />
              <RoundButton onClick={submitReflection} disabled={busy}>
                Save reflection and continue
              </RoundButton>
            </div>
          ) : null}

          {phase === "followup" ? (
            <div className="glass space-y-4 p-5">
              <h3 className="font-display text-2xl">Delayed follow-up</h3>
              {scheduledFollowup ? (
                <>
                  <p className="text-sm text-foreground/60">
                    Scheduled for {new Date(scheduledFollowup.due_at).toLocaleString()}. This is an unpractised
                    retention check, not a practice score.
                  </p>
                  {followupEarly ? (
                    <p className="text-xs leading-5 text-amber-200/80">
                      Completing now is recorded as an early follow-up. It is still saved, but it is not a
                      valid delayed-retention observation.
                    </p>
                  ) : null}
                  <div className="rounded-xl border border-surface-border bg-surface/20 p-4">
                    <h4 className="font-display text-lg">Held-out reconstruction</h4>
                    <p className="mt-1 text-xs leading-5 text-foreground/50">
                      One novel scene, scored objectively and stored separately from the self-report.
                    </p>
                    {!retention ? (
                      <RoundButton
                        onClick={() => void loadRetention(scheduledFollowup.followup_id)}
                        disabled={busy}
                      >
                        Load retention scene
                      </RoundButton>
                    ) : (
                      <>
                        {!retentionHidden ? (
                          <div className="mt-3">
                            <blockquote className="border-l-2 border-accent/40 pl-3 text-sm leading-6 text-foreground/70">
                              {retention.task.scene}
                            </blockquote>
                            <button
                              type="button"
                              onClick={() => setRetentionHidden(true)}
                              className="mt-3 rounded-lg border border-accent/40 px-4 py-2 text-sm text-foreground/80 hover:bg-accent/10"
                            >
                              Hide scene and reconstruct
                            </button>
                          </div>
                        ) : (
                          <>
                            {retention.status === "answered" ? (
                              <blockquote className="mt-3 border-l-2 border-accent/40 pl-3 text-sm leading-6 text-foreground/70">
                                {retention.task.scene}
                              </blockquote>
                            ) : (
                              <p className="mt-3 text-xs leading-5 text-foreground/60">
                                Scene hidden. Reconstruct it from memory; the description is not shown
                                while you answer.
                              </p>
                            )}
                            <label
                              htmlFor="retention-reconstruction"
                              className="mt-3 block text-xs text-foreground/55"
                            >
                              Reconstruct the scene, one item per line:{" "}
                              <span className="font-mono">object: attribute</span>
                            </label>
                            <textarea
                              id="retention-reconstruction"
                              rows={4}
                              value={retentionText}
                              onChange={(event) => setRetentionText(event.target.value)}
                              disabled={retention.status === "answered"}
                              className="mt-1.5 w-full rounded-lg border border-surface-border bg-background/40 px-3 py-2 text-sm disabled:opacity-50"
                            />
                            <div className="mt-3">
                              <Slider
                                label="How confident are you in this reconstruction?"
                                value={retentionConfidence}
                                onChange={setRetentionConfidence}
                                hint="0 = guessed, 10 = certain. Recorded as self-report, separate from the objective score."
                              />
                            </div>
                          </>
                        )}
                        {retentionScore === null ? (
                          <RoundButton
                            onClick={() => void submitRetention(scheduledFollowup.followup_id)}
                            disabled={busy || !retentionText.trim()}
                          >
                            Submit retention reconstruction
                          </RoundButton>
                        ) : (
                          <div className="mt-2 space-y-2">
                            <p role="status" className="text-sm text-signal">
                              Objective reconstruction score: {Math.round(retentionScore * 100)}% (held out,
                              unpractised scene).
                            </p>
                            {!retentionTwo ? (
                              <button
                                type="button"
                                onClick={() =>
                                  void loadRetention(scheduledFollowup.followup_id, 2)
                                }
                                disabled={busy}
                                className="text-xs text-accent-glow/80 underline-offset-4 hover:underline disabled:opacity-50"
                              >
                                Add an optional parallel form (descriptive consistency check)
                              </button>
                            ) : null}
                          </div>
                        )}
                      </>
                    )}
                    {retentionTwo ? (
                      <div className="mt-4 border-t border-surface-border pt-4">
                        <h5 className="font-display text-base">Parallel form</h5>
                        <p className="mt-1 text-xs leading-5 text-foreground/50">
                          A different scene at the same fixed difficulty. The two scores describe
                          form-to-form consistency at one occasion; they are not a reliability
                          coefficient and not evidence of improvement.
                        </p>
                        {!retentionTwoHidden ? (
                          <div className="mt-3">
                            <blockquote className="border-l-2 border-accent/40 pl-3 text-sm leading-6 text-foreground/70">
                              {retentionTwo.task.scene}
                            </blockquote>
                            <button
                              type="button"
                              onClick={() => setRetentionTwoHidden(true)}
                              className="mt-3 rounded-lg border border-accent/40 px-4 py-2 text-sm text-foreground/80 hover:bg-accent/10"
                            >
                              Hide second scene and reconstruct
                            </button>
                          </div>
                        ) : (
                          <>
                            {retentionTwo.status === "answered" ? (
                              <blockquote className="mt-3 border-l-2 border-accent/40 pl-3 text-sm leading-6 text-foreground/70">
                                {retentionTwo.task.scene}
                              </blockquote>
                            ) : (
                              <p className="mt-3 text-xs leading-5 text-foreground/60">
                                Second scene hidden. Reconstruct it from memory without consulting the
                                first form.
                              </p>
                            )}
                            <label
                              htmlFor="retention-two-reconstruction"
                              className="mt-3 block text-xs text-foreground/55"
                            >
                              Reconstruct the second scene, one item per line:{" "}
                              <span className="font-mono">object: attribute</span>
                            </label>
                            <textarea
                              id="retention-two-reconstruction"
                              rows={4}
                              value={retentionTwoText}
                              onChange={(event) => setRetentionTwoText(event.target.value)}
                              disabled={retentionTwo.status === "answered"}
                              className="mt-1.5 w-full rounded-lg border border-surface-border bg-background/40 px-3 py-2 text-sm disabled:opacity-50"
                            />
                            <div className="mt-3">
                              <Slider
                                label="How confident are you in this second reconstruction?"
                                value={retentionTwoConfidence}
                                onChange={setRetentionTwoConfidence}
                                hint="Recorded as self-report, separate from the objective score."
                              />
                            </div>
                          </>
                        )}
                        {retentionTwoScore === null ? (
                          <RoundButton
                            onClick={() => void submitRetention(scheduledFollowup.followup_id, 2)}
                            disabled={busy || !retentionTwoText.trim()}
                          >
                            Submit parallel reconstruction
                          </RoundButton>
                        ) : (
                          <p role="status" className="mt-2 text-sm text-signal">
                            Parallel form score: {Math.round(retentionTwoScore * 100)}%.
                          </p>
                        )}
                      </div>
                    ) : null}
                    {parallel ? (
                      <div className="mt-3 rounded-lg border border-surface-border bg-background/40 p-3 text-xs leading-5 text-foreground/55">
                        <span className="font-mono text-[10px] text-foreground/60">
                          {parallel.label}
                        </span>
                        <p className="mt-1">
                          Mean {Math.round(parallel.mean * 100)}% · absolute difference{" "}
                          {Math.round(parallel.absolute_difference * 100)} points.
                        </p>
                        <p className="mt-1 text-foreground/60">{parallel.note}</p>
                      </div>
                    ) : null}
                  </div>
                  <Slider label="Vividness now" value={reflection.vividness} onChange={(value) => setReflection((r) => ({ ...r, vividness: value }))} />
                  <Slider label="Control now" value={reflection.control} onChange={(value) => setReflection((r) => ({ ...r, control: value }))} />
                  <Slider label="Comfort now" value={reflection.comfort} onChange={(value) => setReflection((r) => ({ ...r, comfort: value }))} />
                  <Slider label="Agency now" value={reflection.agency} onChange={(value) => setReflection((r) => ({ ...r, agency: value }))} />
                  <RoundButton onClick={() => completeFollowup(scheduledFollowup.followup_id)} disabled={busy}>
                    Complete follow-up
                  </RoundButton>
                </>
              ) : (
                <p className="text-sm text-foreground/60">No follow-up is scheduled for this workflow.</p>
              )}
            </div>
          ) : null}

          {phase === "complete" ? (
            <div className="glass p-6">
              <div className="mono-label text-signal/80">session complete</div>
              <h3 className="mt-2 font-display text-3xl">What happened is recorded.</h3>
              <p className="mt-3 max-w-xl text-sm leading-7 text-foreground/60">
                Trials, observations, stage decisions, and reflections are stored locally. The progress view reports
                each dimension separately with uncertainty; it does not compute a composite imagination score.
              </p>
              <div className="mt-5 flex flex-wrap gap-2">
                <Link
                  href="/platform/progress"
                  className="inline-flex min-h-10 items-center rounded-lg bg-accent-strong px-4 text-sm font-medium text-white"
                >
                  Personal progress
                </Link>
                <button
                  type="button"
                  onClick={exportSession}
                  disabled={busy}
                  className="inline-flex min-h-10 items-center rounded-lg border border-surface-border px-4 text-sm text-foreground/70 hover:bg-surface disabled:opacity-40"
                >
                  Export session JSON
                </button>
                <button
                  type="button"
                  onClick={exportPhasesCsv}
                  disabled={busy}
                  className="inline-flex min-h-10 items-center rounded-lg border border-surface-border px-4 text-sm text-foreground/70 hover:bg-surface disabled:opacity-40"
                >
                  Export phase summary CSV
                </button>
                <button
                  type="button"
                  onClick={exportSignedSession}
                  disabled={busy}
                  className="inline-flex min-h-10 items-center rounded-lg border border-surface-border px-4 text-sm text-foreground/70 hover:bg-surface disabled:opacity-40"
                >
                  Export signed bundle
                </button>
                <button
                  type="button"
                  onClick={loadAudit}
                  disabled={busy}
                  className="inline-flex min-h-10 items-center rounded-lg border border-surface-border px-4 text-sm text-foreground/70 hover:bg-surface disabled:opacity-40"
                >
                  Audit trail
                </button>
                <button
                  type="button"
                  onClick={deleteSession}
                  disabled={busy}
                  className="inline-flex min-h-10 items-center rounded-lg border border-danger/30 px-4 text-sm text-danger/80 hover:bg-danger/10 disabled:opacity-40"
                >
                  Delete session
                </button>
                <Link
                  href="/platform"
                  className="inline-flex min-h-10 items-center rounded-lg border border-surface-border px-4 text-sm text-foreground/70"
                >
                  New session
                </Link>
              </div>
              {phaseExport ? (
                <p role="status" className="mt-4 text-xs leading-5 text-foreground/60">
                  Phase summary downloaded · {phaseExport.rowCount} row
                  {phaseExport.rowCount === 1 ? "" : "s"} · descriptive only, not an efficacy or
                  transfer estimate.
                </p>
              ) : null}
              {signedExport ? (
                <div role="status" className="mt-4 rounded-lg border border-surface-border bg-background/30 p-4 text-xs leading-5 text-foreground/50">
                  <p className="text-foreground/70">Signed bundle downloaded.</p>
                  <p className="mt-1">
                    Key fingerprint <code className="break-all font-mono text-[11px] text-foreground/65">{signedExport.keyId}</code>
                  </p>
                  <p className="mt-2">Verify it offline from the repository root:</p>
                  <pre className="mt-1 overflow-x-auto whitespace-pre-wrap break-all rounded bg-background/60 p-2 font-mono text-[11px] text-foreground/55">
{`python scripts/verify_signed_export.py <bundle-file> --expected-fingerprint ${signedExport.keyId}`}
                  </pre>
                  <p className="mt-2 text-foreground/60">
                    This proves the bundle matches this local key. It does not prove who signed it, when, or that
                    any external body approved the session. Obtain the fingerprint through a separate channel before
                    pinning it.
                  </p>
                </div>
              ) : null}
            </div>
          ) : null}

          {audit ? (
            <div className="glass p-6">
              <div className="mono-label text-foreground/60">Audit trail</div>
              <h3 className="mt-2 font-display text-2xl">Every recorded event, in order.</h3>
              <p className="mt-2 max-w-2xl text-sm leading-6 text-foreground/55">
                {audit.event_count} events · sequence {audit.contiguous ? "intact" : "has a gap"} ·{" "}
                <span className="font-mono text-xs">{audit.digest_sha256.slice(0, 16)}…</span>
              </p>
              <p className="mt-1 text-xs leading-5 text-foreground/60">{audit.digest_note}</p>
              <ol className="mt-4 max-h-96 space-y-1 overflow-y-auto pr-2">
                {audit.events.map((event) => (
                  <li key={event.seq} className="rounded-lg border border-surface-border/70 px-3 py-2 text-sm">
                    <details>
                      <summary className="cursor-pointer text-foreground/65">
                        <span className="font-mono text-xs text-foreground/60">#{event.seq}</span>{" "}
                        {event.type} <span className="text-foreground/60">· {event.phase}</span>
                      </summary>
                      <p className="mt-1 font-mono text-[11px] text-foreground/60">{event.created_at}</p>
                      <pre className="mt-2 overflow-x-auto whitespace-pre-wrap break-all rounded bg-background/60 p-2 font-mono text-[11px] text-foreground/55">
                        {JSON.stringify(event.payload, null, 2)}
                      </pre>
                    </details>
                  </li>
                ))}
              </ol>
            </div>
          ) : null}

          <BoundaryNote>{snapshot.claims.statement}</BoundaryNote>
        </div>

        <aside className="space-y-4">
          <div className="rounded-xl border border-surface-border bg-surface/20 p-4">
            <div className="mono-label text-foreground/60">Evidence trail</div>
            <dl className="mt-3 space-y-2 text-xs">
              <div className="flex justify-between">
                <dt className="text-foreground/60">Trials answered</dt>
                <dd className="font-mono text-foreground/75">{answered.length}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-foreground/60">This phase</dt>
                <dd className="font-mono text-foreground/75">
                  {targetTrials > 0 ? `${phaseTrialCount}/${targetTrials}` : "-"}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-foreground/60">Policy</dt>
                <dd className="font-mono text-foreground/75">{snapshot.policy.version}</dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-foreground/60">Goal focus</dt>
                <dd className="text-right font-mono text-[11px] text-foreground/75">
                  {(snapshot.policy.selected_goal_dimensions?.length
                    ? snapshot.policy.selected_goal_dimensions
                    : snapshot.policy.goal_dimensions
                  )
                    .map((dimension) => dimension.replaceAll("_", " "))
                    .join(", ") || "workflow default"}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-foreground/60">Difficulty ceiling</dt>
                <dd className="font-mono text-foreground/75">
                  {snapshot.policy.difficulty_cap != null
                    ? snapshot.policy.difficulty_cap.toFixed(2)
                    : "policy default"}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-foreground/60">Composite</dt>
                <dd className="font-mono text-foreground/75">none</dd>
              </div>
            </dl>
            {openTrial?.policy ? (
              <p className="mt-3 border-t border-surface-border pt-3 text-[11px] leading-5 text-foreground/60">
                {openTrial.policy.rationale}
              </p>
            ) : null}
          </div>
          <div className="rounded-xl border border-surface-border bg-surface/20 p-4">
            <div className="mono-label text-foreground/60">World</div>
            <p className="mt-2 text-xs leading-5 text-foreground/55">
              {experience.world
                ? `${experience.world.name}. Seed ${experience.world.seed}. Procedural specification, not a rendered scan.`
                : "This workflow has no world phase."}
            </p>
          </div>
          <div className="rounded-xl border border-surface-border bg-surface/20 p-4">
            <div className="mono-label text-foreground/60">Session</div>
            <p className="mt-2 break-all font-mono text-[10px] leading-5 text-foreground/60">
              {session.session_id}
            </p>
            <p className="mt-2 text-[11px] leading-5 text-foreground/60">
              Local database only. Pause, resume, and reopen at any time.
            </p>
          </div>
        </aside>
      </div>
    </AppShell>
  );
}
