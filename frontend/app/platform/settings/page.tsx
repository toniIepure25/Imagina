"use client";

import Link from "next/link";
import { useEffect, useState, useSyncExternalStore } from "react";

import AppShell from "@/components/layout/AppShell";
import { encryptExport } from "@/lib/encryptedExport";
import { platformApi, type DataIntegrity, type DataSummary, type LocalExport } from "@/lib/platformApi";
import { DEFAULT_PREFERENCES, type PlatformPreferences } from "@/lib/preferences";
import {
  getPreferences,
  setPreference,
  subscribePreferences,
} from "@/lib/preferencesStore";

function download(value: LocalExport) {
  const blob = new Blob([JSON.stringify(value, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `imagina-local-export-${new Date().toISOString().slice(0, 10)}.json`;
  anchor.click();
  URL.revokeObjectURL(url);
}

function downloadText(content: string, filename: string, type: string) {
  const blob = new Blob([content], { type });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(url);
}

export default function DataSettingsPage() {
  const [summary, setSummary] = useState<DataSummary | null>(null);
  const [confirmation, setConfirmation] = useState("");
  const [eraseUser, setEraseUser] = useState("");
  const [userConfirmation, setUserConfirmation] = useState("");
  const [userStatus, setUserStatus] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [digest, setDigest] = useState<string | null>(null);
  const [integrity, setIntegrity] = useState<DataIntegrity | null>(null);
  const [integrityBusy, setIntegrityBusy] = useState(false);
  const [csvUser, setCsvUser] = useState("");
  const [csvBusy, setCsvBusy] = useState(false);
  const [csvStatus, setCsvStatus] = useState<string | null>(null);
  const [passphrase, setPassphrase] = useState("");
  const [confirmPassphrase, setConfirmPassphrase] = useState("");
  const [encryptedBusy, setEncryptedBusy] = useState(false);
  const [encryptedStatus, setEncryptedStatus] = useState<string | null>(null);
  const preferences = useSyncExternalStore(
    subscribePreferences,
    getPreferences,
    () => DEFAULT_PREFERENCES,
  );

  function updatePreference(key: keyof PlatformPreferences, value: boolean) {
    setPreference(key, value);
  }

  async function refresh() {
    setSummary(await platformApi.dataSummary());
  }

  useEffect(() => {
    let active = true;
    platformApi
      .dataSummary()
      .then((value) => {
        if (active) setSummary(value);
      })
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof Error ? cause.message : "Could not read local data");
      });
    return () => {
      active = false;
    };
  }, []);

  async function exportAll() {
    setBusy(true);
    setError(null);
    setStatus(null);
    try {
      const value = await platformApi.exportAllData();
      download(value);
      setDigest(value.integrity.digest);
      setStatus("Local export downloaded. Session answer keys are not included.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not export local data");
    } finally {
      setBusy(false);
    }
  }

  async function exportEncrypted() {
    setEncryptedBusy(true);
    setError(null);
    setEncryptedStatus(null);
    try {
      if (passphrase.length < 12) {
        throw new Error("Passphrase must be at least 12 characters.");
      }
      if (passphrase !== confirmPassphrase) {
        throw new Error("Passphrases do not match.");
      }
      const value = await platformApi.exportAllData();
      const envelope = await encryptExport(value, passphrase);
      downloadText(
        JSON.stringify(envelope, null, 2),
        `imagina-local-export-${new Date().toISOString().slice(0, 10)}.imagina-enc.json`,
        "application/json",
      );
      setDigest(value.integrity.digest);
      setPassphrase("");
      setConfirmPassphrase("");
      setEncryptedStatus(
        "Encrypted export downloaded. The passphrase is not stored and cannot be recovered.",
      );
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not encrypt local data");
    } finally {
      setEncryptedBusy(false);
    }
  }

  async function exportTrials() {
    if (!csvUser.trim()) return;
    setCsvBusy(true);
    setError(null);
    setCsvStatus(null);
    try {
      const result = await platformApi.exportTrialsCsv(csvUser.trim());
      downloadText(
        result.content,
        `imagina-trials-${new Date().toISOString().slice(0, 10)}.csv`,
        "text/csv;charset=utf-8",
      );
      setCsvStatus(`${result.rowCount} trial row${result.rowCount === 1 ? "" : "s"} exported.`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not export trials");
    } finally {
      setCsvBusy(false);
    }
  }

  async function checkIntegrity() {
    setIntegrityBusy(true);
    setError(null);
    try {
      setIntegrity(await platformApi.dataIntegrity());
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not check local integrity");
    } finally {
      setIntegrityBusy(false);
    }
  }

  async function erasePseudonym() {
    setBusy(true);
    setError(null);
    setUserStatus(null);
    try {
      const result = await platformApi.deleteUserData(eraseUser.trim(), userConfirmation);
      setUserConfirmation("");
      await refresh();
      setUserStatus(
        `Erased ${result.user_id}: ${result.counts.sessions} sessions, ${result.counts.saved_worlds} worlds, ${result.counts.custom_scenarios} authored scenarios. ${result.scope}`,
      );
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not erase the pseudonym");
    } finally {
      setBusy(false);
    }
  }

  async function eraseAll() {
    setBusy(true);
    setError(null);
    setStatus(null);
    try {
      const result = await platformApi.deleteAllData(confirmation);
      setConfirmation("");
      await refresh();
      setStatus(`All local platform records were deleted. ${result.scope}`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not delete local data");
    } finally {
      setBusy(false);
    }
  }

  const counts = summary?.counts ?? {};
  const canErase = confirmation === "DELETE LOCAL DATA" && !busy;

  return (
    <AppShell>
      <div className="mx-auto w-full max-w-5xl px-5 py-12 sm:px-8">
        <Link href="/platform" className="text-sm text-foreground/50 hover:text-foreground">
          ← IMAGINA
        </Link>

        <header className="mt-8 border-b border-surface-border pb-8">
          <p className="text-xs uppercase tracking-[0.2em] text-accent">Settings</p>
          <h1 className="mt-3 font-display text-4xl tracking-tight sm:text-5xl">Data &amp; privacy</h1>
          <p className="mt-4 max-w-3xl text-sm leading-relaxed text-foreground/60">
            IMAGINA stores platform sessions, trials, observations, and research records in a local
            SQLite database. There is no account, cloud sync, or telemetry. Export or erase them here.
          </p>
        </header>

        {error ? (
          <p role="alert" className="mt-6 rounded-lg border border-danger/30 bg-danger/10 p-4 text-sm text-danger">
            {error}
          </p>
        ) : null}
        {status ? (
          <p role="status" className="mt-6 rounded-lg border border-accent/30 bg-accent/5 p-4 text-sm text-foreground/75">
            {status}
          </p>
        ) : null}

        <section className="mt-8 grid gap-4 sm:grid-cols-3">
          {[
            ["Storage", summary?.storage?.replace("_", " ") ?? "reading"],
            ["Network sync", summary ? (summary.network_sync ? "enabled" : "off") : "reading"],
            ["Telemetry", summary ? (summary.telemetry ? "enabled" : "off") : "reading"],
          ].map(([label, value]) => (
            <div key={label} className="rounded-xl border border-surface-border bg-surface/20 p-4">
              <p className="text-xs uppercase tracking-[0.16em] text-foreground/60">{label}</p>
              <p className="mt-1 font-display text-xl">{value}</p>
            </div>
          ))}
        </section>

        <section className="mt-8 rounded-2xl border border-surface-border bg-surface/20 p-6">
          <h2 className="font-display text-2xl">Local records</h2>
          <dl className="mt-4 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
            {[
              ["Sessions", counts.sessions],
              ["Trials", counts.trials],
              ["Observations", counts.observations],
              ["Events", counts.events],
              ["Follow-ups", counts.followups],
              ["APIT enrollments", counts.apit_enrollments],
              ["APIT assessments", counts.apit_assessments],
              ["APIT trials", counts.apit_trials],
              ["Authored scenarios", counts.custom_scenarios],
            ].map(([label, value]) => (
              <div key={String(label)} className="rounded-lg border border-surface-border/70 px-3 py-2">
                <dt className="text-[11px] text-foreground/60">{label}</dt>
                <dd className="font-mono text-lg text-foreground/80">{value ?? "—"}</dd>
              </div>
            ))}
          </dl>
          <button
            type="button"
            onClick={exportAll}
            disabled={busy}
            className="mt-5 min-h-10 rounded-lg bg-accent-strong px-4 text-sm font-medium text-white disabled:opacity-40"
          >
            {busy ? "Working…" : "Export all local data"}
          </button>
          <p className="mt-2 text-xs text-foreground/60">
            JSON only. Session and APIT answer keys are withheld. The bundle includes a SHA-256
            manifest; verify it offline with{" "}
            <code className="font-mono text-foreground/60">python scripts/verify_export.py &lt;file&gt;</code>.
          </p>
          {digest ? (
            <p className="mt-2 break-all font-mono text-[10px] text-foreground/60">
              SHA-256 {digest}
            </p>
          ) : null}
        </section>

        <section className="mt-8 rounded-2xl border border-surface-border bg-surface/20 p-6">
          <h2 className="font-display text-2xl">Encrypted portable export</h2>
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-foreground/55">
            Encrypt the same local export with AES-256-GCM and a PBKDF2-SHA256 key derived from a
            passphrase. The passphrase never leaves this browser and is never stored. This protects
            the downloaded file; the local SQLite database itself is not encrypted.
          </p>
          <div className="mt-4 grid max-w-2xl gap-3 sm:grid-cols-2">
            <label className="text-xs text-foreground/60" htmlFor="export-passphrase">
              Passphrase (12+ characters)
              <input
                id="export-passphrase"
                type="password"
                value={passphrase}
                onChange={(event) => setPassphrase(event.target.value)}
                autoComplete="new-password"
                minLength={12}
                className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
              />
            </label>
            <label className="text-xs text-foreground/60" htmlFor="export-passphrase-confirm">
              Confirm passphrase
              <input
                id="export-passphrase-confirm"
                type="password"
                value={confirmPassphrase}
                onChange={(event) => setConfirmPassphrase(event.target.value)}
                autoComplete="new-password"
                minLength={12}
                className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
              />
            </label>
          </div>
          <button
            type="button"
            onClick={() => void exportEncrypted()}
            disabled={encryptedBusy || !passphrase || !confirmPassphrase}
            className="mt-4 min-h-10 rounded-lg border border-surface-border px-4 text-sm text-foreground/70 hover:bg-background disabled:opacity-40"
          >
            {encryptedBusy ? "Encrypting…" : "Download encrypted export"}
          </button>
          <p className="mt-2 text-xs text-foreground/60">
            Decrypt offline with{" "}
            <code className="font-mono text-foreground/60">
              python scripts/decrypt_export.py &lt;file&gt;
            </code>
            . Losing the passphrase makes the file unrecoverable.
          </p>
          {encryptedStatus ? (
            <p role="status" className="mt-2 text-xs text-accent-glow">
              {encryptedStatus}
            </p>
          ) : null}
        </section>

        <section className="mt-8 rounded-2xl border border-surface-border bg-surface/20 p-6">
          <h2 className="font-display text-2xl">Behavioural trial export</h2>
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-foreground/55">
            One CSV row per assigned trial for a single pseudonym, including phase, exercise,
            dimension, difficulty, status, score, confidence, latency, and timestamps. Unanswered
            trials remain as rows with empty outcome fields.
          </p>
          <div className="mt-4 flex max-w-xl flex-col gap-2 sm:flex-row sm:items-end">
            <label className="flex-1 text-xs text-foreground/60" htmlFor="csv-user">
              Pseudonym for trial export
              <input
                id="csv-user"
                value={csvUser}
                onChange={(event) => setCsvUser(event.target.value)}
                placeholder="e.g. local-001"
                autoComplete="off"
                className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
              />
            </label>
            <button
              type="button"
              onClick={() => void exportTrials()}
              disabled={!csvUser.trim() || csvBusy || busy}
              className="min-h-10 rounded-lg border border-surface-border px-4 text-sm text-foreground/70 hover:bg-background disabled:opacity-40"
            >
              {csvBusy ? "Exporting…" : "Download trials CSV"}
            </button>
          </div>
          {csvStatus ? (
            <p role="status" className="mt-2 text-xs text-accent-glow">
              {csvStatus}
            </p>
          ) : null}
        </section>

        <section className="mt-8 rounded-2xl border border-surface-border bg-surface/20 p-6">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <h2 className="font-display text-2xl">Local integrity</h2>
              <p className="mt-2 max-w-2xl text-sm leading-relaxed text-foreground/55">
                A read-only check for orphaned records, foreign-key violations, invalid phases, and
                content-digest mismatches. It never repairs or deletes data.
              </p>
            </div>
            <button
              type="button"
              onClick={() => void checkIntegrity()}
              disabled={integrityBusy || busy}
              className="min-h-10 rounded-lg border border-surface-border px-4 text-sm text-foreground/70 hover:bg-background disabled:opacity-40"
            >
              {integrityBusy ? "Checking…" : "Check local integrity"}
            </button>
          </div>
          {integrity ? (
            <div
              role="status"
              className={`mt-4 rounded-xl border p-4 text-sm ${
                integrity.ok
                  ? "border-accent/25 bg-accent/5 text-foreground/75"
                  : "border-danger/30 bg-danger/10 text-danger"
              }`}
            >
              <p className="font-medium">
                {integrity.ok
                  ? "No structural issues detected."
                  : `${integrity.issues.length} issue group${integrity.issues.length === 1 ? "" : "s"} and ${integrity.foreign_key_violations.length} foreign-key violation${integrity.foreign_key_violations.length === 1 ? "" : "s"} detected.`}
              </p>
              {integrity.issues.length > 0 ? (
                <ul className="mt-2 list-disc space-y-1 pl-5 text-xs">
                  {integrity.issues.map((issue) => (
                    <li key={issue.code}>
                      {issue.label}: {issue.count}
                    </li>
                  ))}
                </ul>
              ) : null}
              <p className="mt-2 text-[11px] text-foreground/60">
                {integrity.note} Checked {new Date(integrity.checked_at).toLocaleString()}.
              </p>
            </div>
          ) : null}
        </section>

        <section className="mt-8 rounded-2xl border border-surface-border bg-surface/20 p-6">
          <h2 className="font-display text-2xl">Interface access</h2>
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-foreground/55">
            These preferences are stored only in this browser. They supplement, and never override,
            your operating-system motion and text settings.
          </p>
          <div className="mt-4 space-y-3">
            <label className="flex items-start gap-3 text-sm text-foreground/70">
              <input
                type="checkbox"
                checked={preferences.reduceMotion}
                onChange={(event) => updatePreference("reduceMotion", event.target.checked)}
                className="mt-1"
              />
              <span>
                Reduce interface motion
                <span className="mt-0.5 block text-xs leading-5 text-foreground/60">
                  Removes smooth scrolling and shortens animations and transitions on every platform
                  page.
                </span>
              </span>
            </label>
            <label className="flex items-start gap-3 text-sm text-foreground/70">
              <input
                type="checkbox"
                checked={preferences.largeText}
                onChange={(event) => updatePreference("largeText", event.target.checked)}
                className="mt-1"
              />
              <span>
                Larger interface text
                <span className="mt-0.5 block text-xs leading-5 text-foreground/60">
                  Raises the base text size from 16 to 18 pixels; layout still reflows at each
                  breakpoint.
                </span>
              </span>
            </label>
          </div>
          <p className="mt-4 text-xs text-foreground/60">
            Not a substitute for a screen-reader or independent accessibility audit. The current
            verification is an automated browser baseline.
          </p>
        </section>

        <section className="mt-8 rounded-2xl border border-danger/25 bg-danger/[0.04] p-6">
          <h2 className="font-display text-2xl text-danger">Erase one pseudonym</h2>
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-foreground/55">
            Deletes every platform session and its events, observations, trials, and follow-ups,
            saved worlds and revision history, authored scenarios, registered N-of-1 designs and their
            session attachments, plus protocol reviews and preparation authorization decisions recorded
            under exactly one local pseudonym. Authored preparation protocols have no pseudonym
            owner and remain until full local erase. Other pseudonyms and APIT records, which use a
            separate participant identifier, are left untouched. This cannot be undone.
          </p>
          <label className="mt-4 block text-sm">
            <span className="text-foreground/60">Local pseudonym</span>
            <input
              value={eraseUser}
              onChange={(event) => setEraseUser(event.target.value)}
              aria-label="Pseudonym to erase"
              autoComplete="off"
              className="mt-1 w-full max-w-md rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
            />
          </label>
          <label className="mt-3 block text-sm">
            <span className="text-foreground/60">
              Type <code className="font-mono text-danger">ERASE USER</code> to confirm
            </span>
            <input
              value={userConfirmation}
              onChange={(event) => setUserConfirmation(event.target.value)}
              aria-label="Pseudonym erase confirmation phrase"
              autoComplete="off"
              className="mt-1 w-full max-w-md rounded-lg border border-surface-border bg-background px-3 py-2 font-mono text-sm"
            />
          </label>
          <button
            type="button"
            onClick={() => void erasePseudonym()}
            disabled={!eraseUser.trim() || userConfirmation !== "ERASE USER" || busy}
            className="mt-4 min-h-10 rounded-lg border border-danger/40 px-4 text-sm font-medium text-danger disabled:opacity-30"
          >
            {busy ? "Deleting…" : "Erase this pseudonym"}
          </button>
          {userStatus ? (
            <p role="status" className="mt-3 text-xs text-foreground/55">
              {userStatus}
            </p>
          ) : null}
        </section>

        <section className="mt-8 rounded-2xl border border-danger/25 bg-danger/[0.04] p-6">
          <h2 className="font-display text-2xl text-danger">Erase local data</h2>
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-foreground/55">
            This deletes every platform session, event, observation, trial, follow-up, saved world and
            revision, scenario, registered N-of-1 design, authored preparation protocol, protocol review,
            preparation authorization, and APIT record on this machine. It cannot be undone. Export
            first if you need a copy.
          </p>
          <label className="mt-4 block text-sm">
            <span className="text-foreground/60">
              Type <code className="font-mono text-danger">DELETE LOCAL DATA</code> to confirm
            </span>
            <input
              value={confirmation}
              onChange={(event) => setConfirmation(event.target.value)}
              aria-label="Deletion confirmation phrase"
              autoComplete="off"
              className="mt-1 w-full max-w-md rounded-lg border border-surface-border bg-background px-3 py-2 font-mono text-sm"
            />
          </label>
          <button
            type="button"
            onClick={eraseAll}
            disabled={!canErase}
            className="mt-4 min-h-10 rounded-lg border border-danger/40 px-4 text-sm font-medium text-danger disabled:opacity-30"
          >
            {busy ? "Deleting…" : "Delete all local platform data"}
          </button>
        </section>

        <p className="mt-8 text-xs leading-6 text-foreground/60">
          Claim ceiling {summary?.claim_ceiling ?? "L1_BEHAVIORAL_ASSISTED"}. Local deletion does not
          remove legacy ANIMUS Studio or research data outside the platform tables; those have their own
          surfaces.
        </p>
      </div>
    </AppShell>
  );
}
