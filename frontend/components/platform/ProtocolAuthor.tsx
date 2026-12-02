"use client";

import { useState } from "react";

import { platformApi, type AuthoredPreparationPayload } from "@/lib/platformApi";

type DraftStep = { title: string; narration: string; duration_seconds: number };

const emptyStep: DraftStep = { title: "", narration: "", duration_seconds: 30 };

const initialDraft: Omit<AuthoredPreparationPayload, "steps"> = {
  title: "",
  purpose: "",
  eligibility: "Adults who can sit comfortably and stop at any time.",
  limitations:
    "Non-clinical practice only. Not a treatment, not hypnosis, and not a validated training method.",
  content_class: "guided_imagery",
};

export default function ProtocolAuthor({ onCreated }: { onCreated: (protocolId: string) => void }) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState(initialDraft);
  const [steps, setSteps] = useState<DraftStep[]>([{ ...emptyStep }]);
  const [acknowledged, setAcknowledged] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState<{ id: string; digest: string } | null>(null);

  const totalSeconds = steps.reduce((sum, step) => sum + (Number(step.duration_seconds) || 0), 0);
  const canSubmit =
    acknowledged &&
    !busy &&
    draft.title.trim().length >= 3 &&
    draft.purpose.trim().length >= 10 &&
    steps.every(
      (step) =>
        step.title.trim().length >= 3 &&
        step.narration.trim().length >= 20 &&
        step.duration_seconds >= 10 &&
        step.duration_seconds <= 120,
    );

  function updateStep(index: number, patch: Partial<DraftStep>) {
    setSteps((current) =>
      current.map((step, position) => (position === index ? { ...step, ...patch } : step)),
    );
  }

  async function submit() {
    setBusy(true);
    setError(null);
    setCreated(null);
    try {
      const result = await platformApi.createPreparationProtocol({ ...draft, steps });
      setCreated({ id: result.protocol.protocol_id, digest: result.protocol_digest });
      onCreated(result.protocol.protocol_id);
      setOpen(false);
      setDraft(initialDraft);
      setSteps([{ ...emptyStep }]);
      setAcknowledged(false);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not store this protocol");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      className="mt-8 rounded-2xl border border-surface-border bg-surface/10 p-6"
      aria-labelledby="author-heading"
    >
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 id="author-heading" className="font-display text-2xl">
            Author a non-clinical protocol
          </h2>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-foreground/55">
            Write a deterministic sequence of short steps. The server checks narration for coercive
            suggestions and rejects clinical or hypnosis framing before anything is stored. Authored
            protocols are immutable, locally stored, and playable with the same consent, comfort, and
            stop controls.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setOpen((value) => !value)}
          aria-expanded={open}
          aria-controls="author-form"
          className="min-h-10 rounded-lg border border-surface-border px-4 text-sm hover:border-foreground/30"
        >
          {open ? "Close composer" : "Compose protocol"}
        </button>
      </div>

      {created ? (
        <p role="status" className="mt-4 rounded-lg border border-accent/30 bg-accent/5 p-3 text-xs leading-5 text-foreground/65">
          Stored <span className="font-mono">{created.id}</span> · content digest{" "}
          <span className="font-mono">{created.digest.slice(0, 16)}</span>. It is now listed as an
          authored protocol and can be selected above.
        </p>
      ) : null}

      {open ? (
        <div id="author-form" className="mt-6 border-t border-surface-border pt-6">
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="text-xs text-foreground/60">
              Title
              <input
                value={draft.title}
                onChange={(event) => setDraft({ ...draft, title: event.target.value })}
                maxLength={80}
                placeholder="e.g. Settle before a presentation"
                className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm text-foreground"
              />
            </label>
            <label className="text-xs text-foreground/60">
              Content class
              <select
                value={draft.content_class}
                onChange={(event) =>
                  setDraft({
                    ...draft,
                    content_class: event.target
                      .value as AuthoredPreparationPayload["content_class"],
                  })
                }
                className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm text-foreground"
              >
                <option value="guided_imagery">Guided imagery</option>
                <option value="general_relaxation">General relaxation</option>
                <option value="mental_rehearsal">Mental rehearsal</option>
              </select>
            </label>
            <label className="text-xs text-foreground/60 sm:col-span-2">
              Purpose
              <input
                value={draft.purpose}
                onChange={(event) => setDraft({ ...draft, purpose: event.target.value })}
                maxLength={300}
                placeholder="What this short practice is for, without outcome promises."
                className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm text-foreground"
              />
            </label>
            <label className="text-xs text-foreground/60">
              Eligibility
              <textarea
                value={draft.eligibility}
                onChange={(event) => setDraft({ ...draft, eligibility: event.target.value })}
                maxLength={300}
                rows={2}
                className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm text-foreground"
              />
            </label>
            <label className="text-xs text-foreground/60">
              Limitations
              <textarea
                value={draft.limitations}
                onChange={(event) => setDraft({ ...draft, limitations: event.target.value })}
                maxLength={400}
                rows={2}
                className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm text-foreground"
              />
            </label>
          </div>

          <fieldset className="mt-6">
            <legend className="text-sm font-medium text-foreground/75">
              Steps · {steps.length}/6 · {Math.round(totalSeconds / 60)} min total
            </legend>
            <div className="mt-3 space-y-4">
              {steps.map((step, index) => (
                <div key={index} className="rounded-xl border border-surface-border p-4">
                  <div className="flex flex-wrap items-end gap-3">
                    <label className="min-w-[12rem] flex-1 text-xs text-foreground/60">
                      Step {index + 1} title
                      <input
                        value={step.title}
                        onChange={(event) => updateStep(index, { title: event.target.value })}
                        maxLength={60}
                        className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm text-foreground"
                      />
                    </label>
                    <label className="w-28 text-xs text-foreground/60">
                      Seconds
                      <input
                        type="number"
                        min={10}
                        max={120}
                        value={step.duration_seconds}
                        onChange={(event) =>
                          updateStep(index, { duration_seconds: Number(event.target.value) })
                        }
                        className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm text-foreground"
                      />
                    </label>
                    {steps.length > 1 ? (
                      <button
                        type="button"
                        onClick={() =>
                          setSteps((current) => current.filter((_, position) => position !== index))
                        }
                        className="min-h-9 rounded-lg border border-surface-border px-3 text-xs text-foreground/60 hover:border-danger/40 hover:text-danger"
                      >
                        Remove step
                      </button>
                    ) : null}
                  </div>
                  <label className="mt-3 block text-xs text-foreground/60">
                    Narration
                    <textarea
                      value={step.narration}
                      onChange={(event) => updateStep(index, { narration: event.target.value })}
                      maxLength={600}
                      rows={3}
                      placeholder="Plain, optional guidance written in the second person."
                      className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm text-foreground"
                    />
                  </label>
                  <p className="mt-1 text-[11px] text-foreground/35">{step.narration.length}/600 characters</p>
                </div>
              ))}
            </div>
            {steps.length < 6 ? (
              <button
                type="button"
                onClick={() => setSteps((current) => [...current, { ...emptyStep }])}
                className="mt-3 min-h-9 rounded-lg border border-surface-border px-3 text-xs text-foreground/60"
              >
                Add step
              </button>
            ) : null}
          </fieldset>

          <label className="mt-5 flex items-start gap-2 text-xs leading-5 text-foreground/65">
            <input
              type="checkbox"
              checked={acknowledged}
              onChange={(event) => setAcknowledged(event.target.checked)}
              className="mt-0.5"
            />
            <span>
              I understand this is non-clinical preparation, not hypnosis or treatment, and I will
              not use it to make clinical claims.
            </span>
          </label>

          {error ? (
            <p role="alert" className="mt-3 rounded-lg border border-danger/30 bg-danger/10 p-3 text-xs text-danger">
              {error}
            </p>
          ) : null}

          <div className="mt-4 flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={submit}
              disabled={!canSubmit}
              className="min-h-10 rounded-lg bg-accent px-4 text-sm font-medium text-white disabled:opacity-40"
            >
              {busy ? "Validating…" : "Store authored protocol"}
            </button>
            <p className="text-[11px] leading-5 text-foreground/35">
              Text is validated locally. Nothing is sent to an external service.
            </p>
          </div>
        </div>
      ) : null}
    </section>
  );
}
