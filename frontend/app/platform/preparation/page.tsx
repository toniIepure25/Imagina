"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { useSingleFlight } from "@/lib/useSingleFlight";

import AppShell from "@/components/layout/AppShell";
import ProtocolAuthor from "@/components/platform/ProtocolAuthor";
import { platformApi, type PreparationHistory, type PreparationProtocolSummary } from "@/lib/platformApi";

const consentFields = [
  { key: "local_processing" as const, label: "I understand this session is stored only on this machine." },
  {
    key: "non_clinical_acknowledgement" as const,
    label: "I understand this is non-clinical preparation, not treatment or hypnosis.",
  },
  { key: "stop_control_acknowledgement" as const, label: "I can stop at any time and stay in control." },
];

export default function PreparationStudioPage() {
  const router = useRouter();
  const runSingleFlight = useSingleFlight();
  const [protocols, setProtocols] = useState<PreparationProtocolSummary[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [participant, setParticipant] = useState("");
  const [comfortBefore, setComfortBefore] = useState("5");
  const [consent, setConsent] = useState({
    local_processing: false,
    non_clinical_acknowledgement: false,
    stop_control_acknowledgement: false,
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [history, setHistory] = useState<PreparationHistory | null>(null);
  const [historyBusy, setHistoryBusy] = useState(false);

  useEffect(() => {
    let active = true;
    platformApi
      .preparationProtocols()
      .then((value) => {
        if (!active) return;
        setProtocols(value.protocols);
        setSelected(value.protocols.find((protocol) => protocol.enabled)?.protocol_id ?? null);
      })
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof Error ? cause.message : "Could not load protocols");
      });
    return () => {
      active = false;
    };
  }, []);

  const enabled = protocols.filter((protocol) => protocol.enabled);
  const disabled = protocols.filter((protocol) => !protocol.enabled);
  const selectedProtocol = enabled.find((protocol) => protocol.protocol_id === selected) ?? null;
  const canStart =
    Boolean(selectedProtocol) &&
    participant.trim().length > 0 &&
    Number.isInteger(Number(comfortBefore)) &&
    Number(comfortBefore) >= 4 &&
    Number(comfortBefore) <= 10 &&
    consent.local_processing &&
    consent.non_clinical_acknowledgement &&
    consent.stop_control_acknowledgement &&
    !busy;

  async function loadHistory() {
    if (!participant.trim()) return;
    setHistoryBusy(true);
    setError(null);
    try {
      setHistory(await platformApi.preparationHistory(participant.trim()));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load preparation history");
    } finally {
      setHistoryBusy(false);
    }
  }

  async function start() {
    if (!selectedProtocol) return;
    await runSingleFlight(async () => {
      setBusy(true);
      setError(null);
      try {
        const snapshot = await platformApi.createSession({
          user_id: participant.trim(),
          workflow_id: "guided_preparation",
          goal: `Guided preparation: ${selectedProtocol.title}`,
          consent: { ...consent, optional_sensors: false },
          experience: {
            protocol_id: selectedProtocol.protocol_id,
            comfort_before: Number(comfortBefore),
          },
        });
        router.push(`/platform/session/${snapshot.session.session_id}`);
      } catch (cause) {
        setError(cause instanceof Error ? cause.message : "Could not start preparation");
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
          <p className="text-xs uppercase tracking-[0.2em] text-accent">Mental preparation studio</p>
          <h1 className="mt-3 font-display text-4xl tracking-tight sm:text-5xl">
            Prepare attention. Rehearse calmly.
          </h1>
          <p className="mt-4 max-w-3xl text-sm leading-relaxed text-foreground/60">
            Deterministic, non-clinical protocols for attention and mental rehearsal. Every step is
            visible, optional device speech can read it aloud, and stop is always available. Nothing
            here is validated hypnosis or treatment.
          </p>
        </header>

        {error ? (
          <p role="alert" className="mt-6 rounded-lg border border-danger/30 bg-danger/10 p-4 text-sm text-danger">
            {error}
          </p>
        ) : null}

        <div className="mt-8 grid gap-6 lg:grid-cols-[1.4fr_1fr]">
          <section aria-labelledby="protocols-heading">
            <h2 id="protocols-heading" className="font-display text-2xl">
              Available protocols
            </h2>
            <div className="mt-4 space-y-3">
              {enabled.map((protocol) => (
                <button
                  key={protocol.protocol_id}
                  type="button"
                  onClick={() => setSelected(protocol.protocol_id)}
                  aria-pressed={selected === protocol.protocol_id}
                  className={`w-full rounded-xl border p-5 text-left transition-colors ${
                    selected === protocol.protocol_id
                      ? "border-accent/50 bg-accent/5"
                      : "border-surface-border bg-surface/20 hover:border-foreground/20"
                  }`}
                >
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <span className="font-display text-xl">{protocol.title}</span>
                    <span className="font-mono text-[11px] text-foreground/60">
                      {protocol.source === "authored" ? "authored · " : ""}
                      {Math.round(protocol.duration_seconds / 60)} min · {protocol.content_class.replaceAll("_", " ")}
                    </span>
                  </div>
                  <p className="mt-2 text-sm leading-6 text-foreground/60">{protocol.purpose}</p>
                  <p className="mt-2 text-xs leading-5 text-foreground/60">{protocol.limitations}</p>
                  <p className="mt-3 border-t border-surface-border pt-2 font-mono text-[10px] leading-5 text-foreground/60">
                    review: {protocol.review_status.replaceAll("_", " ")} · {protocol.review_count}{" "}
                    record{protocol.review_count === 1 ? "" : "s"} · content{" "}
                    {protocol.protocol_digest.slice(0, 12)}
                    {protocol.requires_expert_authorization
                      ? ` · authorization: ${(protocol.authorization_state ?? "not_decided").replaceAll("_", " ")}`
                      : ""}
                  </p>
                </button>
              ))}
            </div>

            {disabled.length ? (
              <div className="mt-6 rounded-xl border border-surface-border p-5">
                <h3 className="text-sm font-medium text-foreground/70">Gated until review</h3>
                <ul className="mt-2 space-y-3 text-xs leading-5 text-foreground/60">
                  {disabled.map((protocol) => (
                    <li key={protocol.protocol_id}>
                      <span className="text-foreground/55">{protocol.title}</span> — {protocol.limitations}
                      <span className="mt-1 block font-mono text-[10px] text-foreground/60">
                        review: {protocol.review_status.replaceAll("_", " ")} ·{" "}
                        {protocol.review_count} record{protocol.review_count === 1 ? "" : "s"} · content{" "}
                        {protocol.protocol_digest.slice(0, 12)}
                      </span>
                    </li>
                  ))}
                </ul>
                <p className="mt-3 text-[11px] leading-5 text-foreground/60">
                  Review records are immutable local attestations tied to this exact content digest.
                  Recording one never enables playback; authorization stays a separate code-level gate.
                </p>
              </div>
            ) : null}
          </section>

          <section className="self-start rounded-2xl border border-surface-border bg-surface/20 p-6" aria-labelledby="start-heading">
            <h2 id="start-heading" className="font-display text-2xl">
              Begin
            </h2>
            <label className="mt-4 block text-xs text-foreground/60" htmlFor="participant">
              Local pseudonym
            </label>
            <input
              id="participant"
              value={participant}
              onChange={(event) => setParticipant(event.target.value)}
              placeholder="e.g. local-001"
              autoComplete="off"
              className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
            />
            <label className="mt-3 block text-xs text-foreground/60" htmlFor="comfort-before">
              Comfort before starting (4–10)
            </label>
            <input
              id="comfort-before"
              type="number"
              min={4}
              max={10}
              step={1}
              value={comfortBefore}
              onChange={(event) => setComfortBefore(event.target.value)}
              className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
            />
            <p className="mt-1 text-[11px] leading-5 text-foreground/60">
              A single-item self-report stored with this session. It is not a validated measure.
              Values below 4 are not eligible to start; rest or choose a shorter session.
            </p>
            <div className="mt-4 space-y-2">
              {consentFields.map((field) => (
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
              {busy ? "Starting…" : "Begin guided session"}
            </button>
            <p className="mt-3 text-[11px] leading-5 text-foreground/60">
              Stop is available in every step. No autoplay; narration is optional device speech.
            </p>
          </section>
        </div>

        <section className="mt-12" aria-labelledby="history-heading">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <p className="text-[11px] uppercase tracking-[0.2em] text-foreground/60">
                Local record
              </p>
              <h2 id="history-heading" className="mt-1 font-display text-2xl">
                Session history
              </h2>
            </div>
            <button
              type="button"
              onClick={() => void loadHistory()}
              disabled={!participant.trim() || historyBusy}
              className="min-h-10 rounded-lg border border-surface-border px-4 text-sm text-foreground/70 hover:bg-background disabled:opacity-40"
            >
              {historyBusy ? "Loading…" : "Load history"}
            </button>
          </div>
          <p className="mt-2 max-w-2xl text-sm text-foreground/50">
            Guided-preparation sessions for this pseudonym, with completed steps and single-item
            comfort or reflection self-reports. These are not validated outcomes or efficacy
            measures.
          </p>
          {history ? (
            history.count === 0 ? (
              <p className="mt-4 rounded-xl border border-surface-border bg-surface/20 p-5 text-sm text-foreground/50">
                No guided-preparation sessions are stored for this pseudonym.
              </p>
            ) : (
              <div className="mt-4 space-y-3">
                {history.sessions.map((entry) => {
                  const comfort = entry.comfort_after ?? entry.comfort_checks.at(-1)?.comfort;
                  const change =
                    entry.comfort_change === null
                      ? null
                      : `${entry.comfort_change > 0 ? "+" : ""}${entry.comfort_change}`;
                  const reflectionNote =
                    typeof entry.reflection?.note === "string" ? entry.reflection.note : null;
                  const reflectionComfort =
                    typeof entry.reflection?.comfort === "number"
                      ? entry.reflection.comfort
                      : null;
                  return (
                    <article
                      key={entry.session_id}
                      className="rounded-xl border border-surface-border bg-surface/20 p-5"
                    >
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <h3 className="font-display text-lg">
                          {entry.protocol?.title ?? "Protocol unavailable"}
                        </h3>
                        <span className="font-mono text-[10px] text-foreground/60">
                          {entry.status} · {entry.phase}
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-foreground/60">
                        {new Date(entry.created_at).toLocaleString()} ·{" "}
                        {entry.completed_step_count}
                        {entry.protocol ? `/${entry.protocol.step_count}` : ""} steps completed
                        {entry.stopped ? " · stopped by participant" : ""}
                        {entry.skipped ? " · preparation skipped" : ""}
                      </p>
                      <div className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-xs text-foreground/60">
                        <span>
                          Comfort: {entry.comfort_before ?? "not recorded"} →{" "}
                          {comfort ?? "not recorded"}
                          {change ? ` (${change})` : ""}
                        </span>
                        <span>
                          Reflection comfort:{" "}
                          {reflectionComfort ?? (entry.reflection ? "not recorded" : "no reflection")}
                        </span>
                        {entry.protocol ? (
                          <span className="font-mono text-[10px] text-foreground/60">
                            {entry.protocol.content_class.replaceAll("_", " ")} ·{" "}
                            {entry.protocol.protocol_digest.slice(0, 12)}
                          </span>
                        ) : null}
                      </div>
                      {reflectionNote ? (
                        <p className="mt-2 text-sm leading-6 text-foreground/60">
                          “{reflectionNote}”
                        </p>
                      ) : null}
                      <Link
                        href={`/platform/session/${entry.session_id}`}
                        className="mt-3 inline-block text-xs text-accent underline-offset-4 hover:underline"
                      >
                        Open session
                      </Link>
                    </article>
                  );
                })}
              </div>
            )
          ) : null}
          {history ? (
            <p className="mt-2 text-[11px] leading-5 text-foreground/60">
              {history.interpretation}
            </p>
          ) : null}
        </section>

        <ProtocolAuthor
          onCreated={async (protocolId) => {
            try {
              const value = await platformApi.preparationProtocols();
              setProtocols(value.protocols);
              setSelected(protocolId);
            } catch (cause) {
              setError(cause instanceof Error ? cause.message : "Could not refresh protocols");
            }
          }}
        />
      </div>
    </AppShell>
  );
}
