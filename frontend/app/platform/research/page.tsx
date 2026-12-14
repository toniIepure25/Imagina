"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { formatBootstrapInterval } from "@/lib/bootstrapInterval";
import {
  PlatformApiError,
  getLocalUserId,
  platformApi,
  type ApitAnalysis,
  type ApitAnalysisPlan,
  type ApitAnalysisRegistration,
  type ApitEnrollment,
  type ApitProtocol,
  type ApitTrial,
  type ApitTrialResult,
  type ProtocolDetail,
  type ProtocolRegistration,
  type ProtocolTemplates,
  type SigningKeyInfo,
} from "@/lib/platformApi";

const consentFields = [
  {
    key: "voluntary_participation" as const,
    label: "I participate voluntarily and may withdraw at any time.",
  },
  {
    key: "local_data_processing" as const,
    label: "I understand my responses are stored only on this machine.",
  },
  {
    key: "withdrawal_acknowledged" as const,
    label: "I understand this is research infrastructure, not a treatment.",
  },
];

export default function ApitResearchPage() {
  const [protocol, setProtocol] = useState<ApitProtocol | null>(null);
  const [apitRegistrations, setApitRegistrations] = useState<ApitAnalysisRegistration[]>([]);
  const [apitLockBusy, setApitLockBusy] = useState(false);
  const [apitLockError, setApitLockError] = useState<string | null>(null);
  const latestRegistration = apitRegistrations[0] ?? null;
  const lockedPlan: ApitAnalysisPlan | null = (() => {
    if (!latestRegistration) return null;
    try {
      return JSON.parse(latestRegistration.plan_json) as ApitAnalysisPlan;
    } catch {
      return null;
    }
  })();
  const [enrollment, setEnrollment] = useState<ApitEnrollment | null>(null);
  const [participantId, setParticipantId] = useState("");
  const [expectation, setExpectation] = useState(4);
  const [consent, setConsent] = useState({
    voluntary_participation: false,
    local_data_processing: false,
    withdrawal_acknowledged: false,
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [stage, setStage] = useState("baseline");
  const [apitSessionId, setApitSessionId] = useState("");
  const [trial, setTrial] = useState<ApitTrial | null>(null);
  const [sceneHidden, setSceneHidden] = useState(false);
  const [sequenceHidden, setSequenceHidden] = useState(false);
  const [responseText, setResponseText] = useState("");
  const [confidence, setConfidence] = useState(0.6);
  const [trialResult, setTrialResult] = useState<ApitTrialResult | null>(null);
  const [recorded, setRecorded] = useState<number | null>(null);
  const [analysis, setAnalysis] = useState<ApitAnalysis | null>(null);
  const analysisRequest = useRef(0);
  const [recovery, setRecovery] = useState<
    Awaited<ReturnType<typeof platformApi.apitModelRecovery>> | null
  >(null);
  const [withdrawText, setWithdrawText] = useState("");
  const [withdrawn, setWithdrawn] = useState<string | null>(null);
  const [templates, setTemplates] = useState<ProtocolTemplates | null>(null);
  const [registrations, setRegistrations] = useState<ProtocolRegistration[]>([]);
  const [contrast, setContrast] = useState("guided_vs_rehearsal");
  const [dimension, setDimension] = useState("scene_reconstruction");
  const [sessionsPerArm, setSessionsPerArm] = useState(4);
  const [retentionDays, setRetentionDays] = useState(14);
  const [planError, setPlanError] = useState<string | null>(null);
  const [planBusy, setPlanBusy] = useState(false);
  const [planDetails, setPlanDetails] = useState<Record<string, ProtocolDetail>>({});
  const [planDetailBusy, setPlanDetailBusy] = useState<string | null>(null);
  const [attachChoice, setAttachChoice] = useState<Record<string, string>>({});
  const [planActionError, setPlanActionError] = useState<Record<string, string>>({});
  const [registered, setRegistered] = useState<string | null>(null);
  const [signingKey, setSigningKey] = useState<SigningKeyInfo | null>(null);
  const [signingBusy, setSigningBusy] = useState(false);
  const [signedNote, setSignedNote] = useState<string | null>(null);
  const [plannedPerArm, setPlannedPerArm] = useState("12");
  const [interimLooks, setInterimLooks] = useState("3, 6, 9");

  useEffect(() => {
    let cancelled = false;
    Promise.allSettled([
      platformApi.apitProtocol(),
      platformApi.apitRegistrations(),
      platformApi.signingKey(),
    ]).then(([protocolResult, registrationResult, keyResult]) => {
      if (cancelled) return;
      if (protocolResult.status === "fulfilled") {
        setProtocol(protocolResult.value);
      } else {
        setError(
          protocolResult.reason instanceof Error
            ? protocolResult.reason.message
            : "Could not load the protocol",
        );
      }
      if (registrationResult.status === "fulfilled") {
        setApitRegistrations(registrationResult.value);
      }
      if (keyResult.status === "fulfilled") {
        setSigningKey(keyResult.value);
      } else {
        setSigningKey(null);
      }
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const lockAnalysisPlan = async () => {
    if (!protocol?.protocol_digest) return;
    const planned = plannedPerArm.trim() ? Number(plannedPerArm) : null;
    const looks = interimLooks
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean)
      .map(Number);
    if (planned !== null && (!Number.isInteger(planned) || planned < 3 || planned > 500)) {
      setApitLockError("Planned sample per arm must be a whole number from 3 to 500, or blank.");
      return;
    }
    if (
      looks.some((look) => !Number.isInteger(look) || look < 1) ||
      looks.some((look, index) => index > 0 && look <= looks[index - 1]) ||
      (looks.length > 0 && planned === null) ||
      (planned !== null && looks.some((look) => look >= planned))
    ) {
      setApitLockError(
        "Interim looks must be increasing whole numbers below the planned sample, or blank.",
      );
      return;
    }
    setApitLockBusy(true);
    setApitLockError(null);
    try {
      const result = await platformApi.apitRegisterAnalysis({
        protocol_version: protocol.protocol_version,
        protocol_digest: protocol.protocol_digest,
        analysis_plan: {
          primary_contrast: "adaptive_scaffold vs active_control",
          primary_stage: "transfer",
          secondary_outcomes: [
            "delayed retention",
            "confidence-accuracy calibration",
            "stage coverage",
          ],
          missing_data: "Report stage coverage; do not impute a completed stage.",
          multiplicity: "No p-values; intervals and exploratory labels only.",
          exclusions: "No post-enrollment exclusions; report every withdrawal.",
          planned_sample_per_arm: planned,
          interim_looks: looks,
        },
        note: "Locked from the local research page before any participant data.",
      });
      setApitRegistrations((current) => [result.registration, ...current]);
    } catch (cause: unknown) {
      setApitLockError(cause instanceof Error ? cause.message : "Could not lock the plan");
    } finally {
      setApitLockBusy(false);
    }
  };

  useEffect(() => {
    let cancelled = false;
    const userId = getLocalUserId();
    Promise.allSettled([platformApi.protocolTemplates(), platformApi.protocols(userId)]).then(
      ([templateResult, listResult]) => {
        if (cancelled) return;
        if (templateResult.status === "fulfilled") {
          const templateValue = templateResult.value;
          setTemplates(templateValue);
          if (
            templateValue.dimensions.length > 0 &&
            !templateValue.dimensions.includes("scene_reconstruction")
          ) {
            setDimension(templateValue.dimensions[0]);
          }
        } else {
          setPlanError(
            templateResult.reason instanceof Error
              ? templateResult.reason.message
              : "Could not load N-of-1 design templates",
          );
        }
        if (listResult.status === "fulfilled") {
          setRegistrations(listResult.value.registrations);
        }
      },
    );
    return () => {
      cancelled = true;
    };
  }, []);

  async function registerPlan() {
    setPlanBusy(true);
    setPlanError(null);
    setRegistered(null);
    try {
      const value = await platformApi.registerProtocol({
        user_id: getLocalUserId(),
        contrast,
        primary_dimension: dimension,
        sessions_per_arm: sessionsPerArm,
        retention_days: retentionDays,
        seed: 20261126,
      });
      setRegistrations((current) => [value, ...current]);
      setRegistered(value.registration_id);
    } catch (cause) {
      setPlanError(cause instanceof Error ? cause.message : "Could not register the design");
    } finally {
      setPlanBusy(false);
    }
  }

  async function withdrawPlan(registrationId: string) {
    setPlanBusy(true);
    setPlanError(null);
    try {
      await platformApi.withdrawProtocol(registrationId, getLocalUserId());
      setRegistrations((current) =>
        current.filter((item) => item.registration_id !== registrationId),
      );
      setPlanDetails((current) => {
        const next = { ...current };
        delete next[registrationId];
        return next;
      });
      if (registered === registrationId) setRegistered(null);
    } catch (cause) {
      setPlanError(cause instanceof Error ? cause.message : "Could not withdraw the design");
    } finally {
      setPlanBusy(false);
    }
  }

  async function loadPlanDetail(registrationId: string) {
    setPlanDetailBusy(registrationId);
    setPlanActionError((current) => ({ ...current, [registrationId]: "" }));
    try {
      const detail = await platformApi.protocolAnalysis(
        registrationId,
        getLocalUserId(),
      );
      setPlanDetails((current) => ({ ...current, [registrationId]: detail }));
    } catch (cause) {
      setPlanActionError((current) => ({
        ...current,
        [registrationId]:
          cause instanceof Error ? cause.message : "Could not load attached sessions",
      }));
    } finally {
      setPlanDetailBusy(null);
    }
  }

  async function attachPlanSession(registrationId: string) {
    const sessionId = attachChoice[registrationId];
    if (!sessionId) return;
    setPlanDetailBusy(registrationId);
    setPlanActionError((current) => ({ ...current, [registrationId]: "" }));
    try {
      const detail = await platformApi.attachProtocolSession(registrationId, {
        user_id: getLocalUserId(),
        session_id: sessionId,
      });
      setPlanDetails((current) => ({ ...current, [registrationId]: detail }));
      setAttachChoice((current) => ({ ...current, [registrationId]: "" }));
      setRegistrations((current) =>
        current.map((item) =>
          item.registration_id === registrationId
            ? {
                ...item,
                attached_sessions: detail.attached_sessions,
                next_slot: detail.next_slot,
              }
            : item,
        ),
      );
    } catch (cause) {
      setPlanActionError((current) => ({
        ...current,
        [registrationId]:
          cause instanceof Error ? cause.message : "Could not attach the session",
      }));
    } finally {
      setPlanDetailBusy(null);
    }
  }

  async function detachPlanSession(registrationId: string) {
    setPlanDetailBusy(registrationId);
    setPlanActionError((current) => ({ ...current, [registrationId]: "" }));
    try {
      const detail = await platformApi.detachProtocolSession(
        registrationId,
        getLocalUserId(),
      );
      setPlanDetails((current) => ({ ...current, [registrationId]: detail }));
      setRegistrations((current) =>
        current.map((item) =>
          item.registration_id === registrationId
            ? {
                ...item,
                attached_sessions: detail.attached_sessions,
                next_slot: detail.next_slot,
              }
            : item,
        ),
      );
    } catch (cause) {
      setPlanActionError((current) => ({
        ...current,
        [registrationId]:
          cause instanceof Error ? cause.message : "Could not detach the session",
      }));
    } finally {
      setPlanDetailBusy(null);
    }
  }

  function downloadPlan(registration: ProtocolRegistration) {
    const blob = new Blob([JSON.stringify(registration.plan, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `${registration.registration_id}.json`;
    anchor.click();
    URL.revokeObjectURL(url);
  }

  function resetParticipantRunner() {
    setTrial(null);
    setTrialResult(null);
    setRecorded(null);
    setResponseText("");
    setSceneHidden(false);
    setSequenceHidden(false);
    setStage("baseline");
    setApitSessionId("");
  }

  async function enroll() {
    setBusy(true);
    setError(null);
    try {
      setEnrollment(
        await platformApi.apitEnroll(participantId.trim(), consent, expectation),
      );
      resetParticipantRunner();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not enroll");
    } finally {
      setBusy(false);
    }
  }

  async function withdrawParticipant() {
    if (!enrollment) return;
    setBusy(true);
    setError(null);
    try {
      const result = await platformApi.apitWithdraw(
        enrollment.enrollment.participant_id,
        withdrawText.trim(),
      );
      setWithdrawn(
        `Withdrawn. Deleted ${result.deleted.enrollment} enrollment, ${result.deleted.assessments} assessment(s), and ${result.deleted.trials} trial(s). Platform sessions remain.`,
      );
      setEnrollment(null);
      setAnalysis(null);
      setWithdrawText("");
      resetParticipantRunner();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not withdraw");
    } finally {
      setBusy(false);
    }
  }

  async function loadAnalysis(protocolVersion?: string) {
    const request = analysisRequest.current + 1;
    analysisRequest.current = request;
    setBusy(true);
    setError(null);
    try {
      const next = await platformApi.apitAnalysis(protocolVersion);
      if (analysisRequest.current === request) {
        setAnalysis(next);
      }
    } catch (cause) {
      if (analysisRequest.current === request) {
        setError(cause instanceof Error ? cause.message : "Could not load analysis");
      }
    } finally {
      if (analysisRequest.current === request) {
        setBusy(false);
      }
    }
  }

  async function runRecovery() {
    setBusy(true);
    setError(null);
    try {
      setRecovery(await platformApi.apitModelRecovery(0.0, 8, 50));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not run model recovery");
    } finally {
      setBusy(false);
    }
  }

  async function downloadExport() {
    setBusy(true);
    setError(null);
    try {
      const bundle = await platformApi.apitExport();
      const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "imagina-apit-export.json";
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not export");
    } finally {
      setBusy(false);
    }
  }

  async function downloadTrialCsv() {
    setBusy(true);
    setError(null);
    try {
      const { content } = await platformApi.apitTrialCsv();
      const blob = new Blob([content], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "imagina-apit-trials.csv";
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not export trial rows");
    } finally {
      setBusy(false);
    }
  }

  async function downloadManifest() {
    setBusy(true);
    setError(null);
    try {
      const manifest = await platformApi.apitExportManifest();
      const blob = new Blob([JSON.stringify(manifest, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "imagina-apit-manifest.json";
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not export the manifest");
    } finally {
      setBusy(false);
    }
  }

  async function createSigningKey() {
    setSigningBusy(true);
    setError(null);
    setSignedNote(null);
    try {
      const key = await platformApi.createSigningKey(false);
      setSigningKey(key);
      setSignedNote(
        key.created
          ? `Created local signing key ${key.key_id}. Back it up if you need to verify past exports.`
          : `A signing key already exists: ${key.key_id}.`,
      );
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not create the signing key");
    } finally {
      setSigningBusy(false);
    }
  }

  async function downloadSignedManifest() {
    setSigningBusy(true);
    setError(null);
    setSignedNote(null);
    try {
      const manifest = await platformApi.apitSignedManifest();
      const blob = new Blob([JSON.stringify(manifest, null, 2)], {
        type: "application/json",
      });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "imagina-apit-manifest-signed.json";
      anchor.click();
      URL.revokeObjectURL(url);
      setSignedNote(
        `Signed with key ${manifest.signature.key_id}. Verify offline: python scripts/verify_signed_export.py <file>.`,
      );
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not sign the manifest");
    } finally {
      setSigningBusy(false);
    }
  }

  async function startTrial() {
    if (!enrollment) return;
    setBusy(true);
    setError(null);
    setTrialResult(null);
    setRecorded(null);
    try {
      setTrial(
        await platformApi.apitStartTrial(
          enrollment.enrollment.participant_id,
          stage,
          apitSessionId,
        ),
      );
      setResponseText("");
      setSceneHidden(false);
      setSequenceHidden(false);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not start the trial");
    } finally {
      setBusy(false);
    }
  }

  async function submitTrial() {
    if (!enrollment || !trial) return;
    setBusy(true);
    setError(null);
    try {
      let response: Record<string, unknown>;
      if (trial.item.task === "scene") {
        const objects = responseText
          .split("\n")
          .map((line) => line.split(":"))
          .filter((parts) => parts.length >= 2)
          .map((parts) => ({ object: parts[0].trim(), attribute: parts.slice(1).join(":").trim() }));
        response = { objects };
      } else if (trial.item.task === "navigation") {
        const cells = responseText.match(/\d+/g)?.map(Number) ?? [];
        response = { cell: cells.slice(0, 2) };
      } else {
        response = {
          sequence: responseText
            .split(/[\s,]+/)
            .map((item) => item.trim())
            .filter(Boolean),
        };
      }
      const result = await platformApi.apitAnswerTrial(
        enrollment.enrollment.participant_id,
        trial.trial_id,
        response,
        confidence,
      );
      setTrialResult(result);
      setTrial(null);
    } catch (cause) {
      if (cause instanceof PlatformApiError && cause.status === 409) {
        setTrial(null);
        setTrialResult(null);
        setRecorded(null);
        await startTrial();
      } else {
        setError(cause instanceof Error ? cause.message : "Could not submit the trial");
      }
    } finally {
      setBusy(false);
    }
  }

  async function recordStage() {
    if (!enrollment) return;
    setBusy(true);
    setError(null);
    try {
      const assessment = await platformApi.apitCompleteStage(
        enrollment.enrollment.participant_id,
        stage,
      );
      setRecorded(Number(assessment.score));
      setTrialResult(null);
    } catch (cause) {
      if (cause instanceof PlatformApiError && cause.status === 409) {
        setTrial(null);
        setTrialResult(null);
        setRecorded(null);
        await startTrial();
      } else {
        setError(cause instanceof Error ? cause.message : "Could not record the stage");
      }
    } finally {
      setBusy(false);
    }
  }

  const canEnroll =
    participantId.trim().length > 0 &&
    consent.voluntary_participation &&
    consent.local_data_processing &&
    consent.withdrawal_acknowledged &&
    enrollment === null &&
    !busy;

  return (
    <main className="min-h-screen bg-background text-foreground">
      <div className="mx-auto max-w-5xl px-5 py-12 sm:px-8">
        <Link href="/platform" className="text-sm text-foreground/50 hover:text-foreground">
          ← IMAGINA
        </Link>

        <header className="mt-8 border-b border-surface-border pb-8">
          <p className="text-xs uppercase tracking-[0.2em] text-accent">Research observatory</p>
          <h1 className="mt-3 font-display text-4xl tracking-tight sm:text-5xl">
            {protocol?.title ?? "Adaptive Perception-to-Imagination Transfer"}
          </h1>
          <p className="mt-4 max-w-3xl text-sm leading-relaxed text-foreground/60">
            {protocol?.design ??
              "Loading the versioned protocol. APIT tests whether perceptual scaffolding changes independently measured imagery performance; it does not assume that it does."}
          </p>
          {protocol ? (
            <p className="mt-3 font-mono text-xs text-foreground/60">
              {protocol.protocol_version} · {protocol.stages.length} stages · {protocol.conditions.length}{" "}
              balanced conditions
            </p>
          ) : null}
          <Link
            href="/platform/sensors"
            className="mt-4 inline-flex min-h-9 items-center rounded-lg border border-surface-border px-3 text-xs text-foreground/60 hover:bg-surface"
          >
            Sensor replay lab →
          </Link>
        </header>

        {error ? (
          <p role="alert" className="mt-6 rounded-lg border border-danger/30 bg-danger/10 p-4 text-sm text-danger">
            {error}
          </p>
        ) : null}

        {protocol ? (
          <>
            <section className="mt-10 grid gap-6 lg:grid-cols-[1.4fr_1fr]">
              <div>
                <h2 className="text-xs uppercase tracking-[0.18em] text-foreground/60">Stages</h2>
                <ol className="mt-4 space-y-3">
                  {protocol.stages.map((stage, index) => (
                    <li key={stage.stage} className="rounded-xl border border-surface-border bg-surface p-4">
                      <div className="flex items-center justify-between gap-3">
                        <p className="font-medium">
                          {index + 1}. {stage.title}
                        </p>
                        {stage.held_out ? (
                          <span className="rounded-full border border-accent/30 px-2 py-0.5 text-[10px] uppercase tracking-wider text-accent-glow">
                            held out
                          </span>
                        ) : null}
                      </div>
                      <p className="mt-1.5 text-sm text-foreground/55">{stage.purpose}</p>
                      <p className="mt-2 font-mono text-[11px] text-foreground/60">
                        seeds: {stage.seed_strategy}
                      </p>
                    </li>
                  ))}
                </ol>
              </div>

              <div>
                <h2 className="text-xs uppercase tracking-[0.18em] text-foreground/60">
                  Conditions
                </h2>
                <ul className="mt-4 space-y-3">
                  {protocol.conditions.map((condition) => (
                    <li key={condition.condition_id} className="rounded-xl border border-surface-border p-4">
                      <p className="text-sm font-medium">{condition.label}</p>
                      <p className="mt-1 text-xs leading-relaxed text-foreground/50">
                        {condition.scaffold}
                      </p>
                      {condition.adaptive ? (
                        <p className="mt-2 text-[10px] uppercase tracking-wider text-accent">adaptive</p>
                      ) : null}
                    </li>
                  ))}
                </ul>
                {protocol.condition_delivery ? (
                  <div className="mt-4 rounded-lg border border-surface-border/70 p-3">
                    <p className="text-[11px] uppercase tracking-[0.14em] text-foreground/60">
                      Not offered
                    </p>
                    <ul className="mt-2 space-y-2 text-xs leading-relaxed text-foreground/60">
                      {Object.entries(protocol.condition_delivery.not_offered).map(
                        ([condition, reason]) => (
                          <li key={condition}>
                            <span className="font-mono text-foreground/60">{condition}</span>:{" "}
                            {reason}
                          </li>
                        ),
                      )}
                    </ul>
                    <p className="mt-2 text-[11px] leading-relaxed text-foreground/60">
                      Only implemented procedures are assignable. Planned conditions are not
                      included in the balanced blocks.
                    </p>
                  </div>
                ) : null}
              </div>
            </section>

            <section className="mt-10 rounded-2xl border border-surface-border bg-surface p-6">
              <h2 className="font-display text-2xl">Pre-analysis registration</h2>
              <p className="mt-2 max-w-2xl text-sm text-foreground/55">
                Lock the displayed contrast, stage, and missing-data rules to the exact protocol
                digest before collecting data. This is a local audit record, not external
                preregistration or ethics approval.
              </p>
              {latestRegistration ? (
                <div className="mt-5 rounded-xl border border-accent/25 p-4">
                  <p className="text-[11px] uppercase tracking-[0.16em] text-accent-glow">
                    Locked before data
                  </p>
                  <dl className="mt-3 grid gap-2 text-xs text-foreground/55 sm:grid-cols-2">
                    <div>
                      <dt className="text-foreground/60">Created</dt>
                      <dd className="font-mono">{latestRegistration.created_at}</dd>
                    </div>
                    <div>
                      <dt className="text-foreground/60">Protocol</dt>
                      <dd className="font-mono">
                        {latestRegistration.protocol_version} ·{" "}
                        {latestRegistration.protocol_digest.slice(0, 16)}…
                      </dd>
                    </div>
                    <div>
                      <dt className="text-foreground/60">Plan digest</dt>
                      <dd className="font-mono">{latestRegistration.plan_digest.slice(0, 24)}…</dd>
                    </div>
                    <div>
                      <dt className="text-foreground/60">Plan version</dt>
                      <dd className="font-mono">{latestRegistration.plan_version}</dd>
                    </div>
                  </dl>
                  {lockedPlan ? (
                    <div className="mt-4 space-y-2 text-sm leading-relaxed text-foreground/60">
                      <p>
                        <span className="text-foreground/60">Primary:</span>{" "}
                        {lockedPlan.primary_contrast} on {lockedPlan.primary_stage}
                      </p>
                      <p>
                        <span className="text-foreground/60">Secondary:</span>{" "}
                        {lockedPlan.secondary_outcomes.join("; ")}
                      </p>
                      <p>
                        <span className="text-foreground/60">Missing data:</span>{" "}
                        {lockedPlan.missing_data}
                      </p>
                      <p>
                        <span className="text-foreground/60">Multiplicity:</span>{" "}
                        {lockedPlan.multiplicity}
                      </p>
                      <p>
                        <span className="text-foreground/60">Exclusions:</span>{" "}
                        {lockedPlan.exclusions}
                      </p>
                      <p>
                        <span className="text-foreground/60">Planned sample:</span>{" "}
                        {lockedPlan.planned_sample_per_arm
                          ? `${lockedPlan.planned_sample_per_arm} complete per arm`
                          : "not specified"}
                      </p>
                      <p>
                        <span className="text-foreground/60">Interim looks:</span>{" "}
                        {lockedPlan.interim_looks?.length
                          ? `${lockedPlan.interim_looks.join(", ")} complete per arm`
                          : "none"}
                      </p>
                    </div>
                  ) : null}
                  <p className="mt-3 text-xs text-foreground/60">
                    Immutable for this protocol version. A protocol revision requires a new
                    registration.
                  </p>
                </div>
              ) : (
                <div className="mt-5">
                  <p className="text-sm text-foreground/50">
                    No analysis plan is locked for {protocol?.protocol_version ?? "this protocol"}.
                    Enrollment is still available, but a locked plan is required for a credible
                    confirmatory analysis.
                  </p>
                  <div className="mt-4 grid gap-3 sm:grid-cols-2">
                    <label className="text-sm">
                      <span className="text-foreground/60">Planned complete per arm</span>
                      <input
                        aria-label="Planned sample per arm"
                        type="number"
                        min={3}
                        max={500}
                        value={plannedPerArm}
                        onChange={(event) => setPlannedPerArm(event.target.value)}
                        placeholder="e.g. 12"
                        className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
                      />
                    </label>
                    <label className="text-sm">
                      <span className="text-foreground/60">Interim looks (completed per arm)</span>
                      <input
                        aria-label="Interim looks"
                        value={interimLooks}
                        onChange={(event) => setInterimLooks(event.target.value)}
                        placeholder="e.g. 3, 6, 9"
                        className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
                      />
                    </label>
                  </div>
                  <p className="mt-2 text-xs leading-5 text-foreground/60">
                    Looks are descriptive checkpoints only. This lock does not implement alpha
                    spending, stopping boundaries, or external oversight.
                  </p>
                  <button
                    type="button"
                    onClick={lockAnalysisPlan}
                    disabled={apitLockBusy || !protocol?.protocol_digest}
                    className="mt-4 min-h-11 rounded-lg border border-accent/40 px-5 text-sm font-medium hover:bg-accent/10 disabled:opacity-40"
                  >
                    {apitLockBusy ? "Locking…" : "Lock analysis plan"}
                  </button>
                  {apitLockError ? (
                    <p className="mt-3 text-xs text-red-300">{apitLockError}</p>
                  ) : null}
                </div>
              )}
            </section>

            <section className="mt-10 rounded-2xl border border-surface-border bg-surface p-6">
              <h2 className="font-display text-2xl">Enroll a local pseudonym</h2>
              <p className="mt-2 max-w-2xl text-sm text-foreground/55">
                Assignment uses permuted blocks of {protocol.conditions.length}. Use a pseudonym, not a
                real name. Enrollment does not create a score or an effect estimate.
              </p>

              <div className="mt-5 grid gap-5 lg:grid-cols-[300px_1fr]">
                <label className="block text-sm">
                  <span className="text-foreground/60">Participant pseudonym</span>
                  <input
                    value={participantId}
                    onChange={(event) => setParticipantId(event.target.value)}
                    maxLength={100}
                    placeholder="e.g. pilot-001"
                    className="mt-2 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm outline-none focus:border-accent"
                  />
                </label>

                <label className="mt-4 block text-sm">
                  <span className="text-foreground/60">
                    Expected improvement before assignment
                  </span>
                  <select
                    aria-label="Expected improvement before assignment"
                    value={expectation}
                    onChange={(event) => setExpectation(Number(event.target.value))}
                    className="mt-2 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
                  >
                    <option value={1}>1 — none</option>
                    <option value={2}>2</option>
                    <option value={3}>3</option>
                    <option value={4}>4 — uncertain</option>
                    <option value={5}>5</option>
                    <option value={6}>6</option>
                    <option value={7}>7 — a great deal</option>
                  </select>
                  <span className="mt-1 block text-[11px] leading-5 text-foreground/60">
                    Recorded before the condition is revealed. It is a self-report covariate, not an
                    outcome or a prediction.
                  </span>
                </label>

                <fieldset className="space-y-2">
                  <legend className="text-sm text-foreground/60">Consent</legend>
                  {consentFields.map((field) => (
                    <label key={field.key} className="flex items-start gap-3 text-sm text-foreground/65">
                      <input
                        type="checkbox"
                        checked={consent[field.key]}
                        onChange={(event) =>
                          setConsent((current) => ({ ...current, [field.key]: event.target.checked }))
                        }
                        className="mt-1"
                      />
                      <span>{field.label}</span>
                    </label>
                  ))}
                </fieldset>
              </div>

              <div className="mt-5 flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={enroll}
                  disabled={!canEnroll}
                  className="min-h-10 rounded-lg bg-accent-strong px-4 text-sm font-medium text-white disabled:opacity-40"
                >
                  {enrollment ? "Enrolled" : busy ? "Working…" : "Enroll and reveal condition"}
                </button>
                <button
                  type="button"
                  onClick={downloadExport}
                  disabled={busy}
                  className="min-h-10 rounded-lg border border-surface-border px-4 text-sm text-foreground/70 hover:bg-background disabled:opacity-40"
                >
                  Export analysis-ready JSON
                </button>
                <button
                  type="button"
                  onClick={downloadTrialCsv}
                  disabled={busy}
                  className="min-h-10 rounded-lg border border-surface-border px-4 text-sm text-foreground/70 hover:bg-background disabled:opacity-40"
                >
                  Download trial-level CSV
                </button>
                <button
                  type="button"
                  onClick={downloadManifest}
                  disabled={busy}
                  className="min-h-10 rounded-lg border border-surface-border px-4 text-sm text-foreground/70 hover:bg-background disabled:opacity-40"
                >
                  Download integrity manifest
                </button>
                <button
                  type="button"
                  onClick={() => loadAnalysis()}
                  disabled={busy}
                  className="min-h-10 rounded-lg border border-surface-border px-4 text-sm text-foreground/70 hover:bg-background disabled:opacity-40"
                >
                  Check analysis readiness
                </button>
                <button
                  type="button"
                  onClick={runRecovery}
                  disabled={busy}
                  className="min-h-10 rounded-lg border border-surface-border px-4 text-sm text-foreground/70 hover:bg-background disabled:opacity-40"
                >
                  Run simulated recovery
                </button>
              </div>
              <p className="mt-3 text-xs leading-relaxed text-foreground/60">
                The manifest records protocol and export SHA-256 digests. It detects content changes,
                but it is not a signature and does not prove who produced the file. The trial CSV
                contains presented items, responses, difficulty, and scores, but no answer keys.
              </p>
              <div className="mt-4 rounded-xl border border-surface-border bg-surface/10 p-4">
                <p className="text-xs uppercase tracking-[0.16em] text-foreground/60">
                  Local export signature
                </p>
                <p className="mt-2 text-xs leading-5 text-foreground/55">
                  An Ed25519 signature proves a manifest is byte-identical to what this installation
                  signed with its public key. The key is self-generated and is not a trusted identity,
                  timestamp, or external registration.
                </p>
                <div className="mt-3 flex flex-wrap items-center gap-2">
                  {signingKey?.exists ? (
                    <button
                      type="button"
                      onClick={downloadSignedManifest}
                      disabled={signingBusy}
                      className="min-h-9 rounded-lg border border-surface-border px-3 text-xs text-foreground/70 hover:bg-background disabled:opacity-40"
                    >
                      {signingBusy ? "Signing…" : "Download signed manifest"}
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={createSigningKey}
                      disabled={signingBusy}
                      className="min-h-9 rounded-lg border border-surface-border px-3 text-xs text-foreground/70 hover:bg-background disabled:opacity-40"
                    >
                      {signingBusy ? "Creating…" : "Create local signing key"}
                    </button>
                  )}
                  <span className="font-mono text-[10px] text-foreground/60">
                    {signingKey?.exists ? `key ${signingKey.key_id}` : "no key"}
                  </span>
                </div>
                {signedNote ? (
                  <p role="status" className="mt-2 text-[11px] leading-5 text-foreground/50">
                    {signedNote}
                  </p>
                ) : null}
              </div>

              {analysis ? (
                <div className="mt-5 rounded-xl border border-surface-border bg-surface/20 p-4">
                  <p className="text-xs uppercase tracking-[0.16em] text-foreground/60">
                    Analysis readiness
                  </p>
                  <p className="mt-2 text-sm text-foreground/70">
                    {analysis.eligibility_reason}
                  </p>
                  <p className="mt-2 text-xs text-foreground/60">
                    {analysis.analysis_registration?.registered
                      ? `Pre-analysis plan locked: ${analysis.analysis_registration.plan_digest?.slice(0, 16)}…`
                      : "No pre-analysis plan is locked; treat this contrast as exploratory."}
                  </p>
                  {analysis.analysis_registration?.registered &&
                  analysis.analysis_registration.registered_before_data === false ? (
                    <p className="mt-1 text-xs text-amber-300/80">
                      {analysis.analysis_registration.timing_warning ??
                        "This plan was registered after data collection; it is not a preregistration."}
                    </p>
                  ) : null}
                  {analysis.sample_monitoring ? (
                    <p className="mt-1 text-xs text-foreground/60">
                      Sample position:{" "}
                      {analysis.sample_monitoring.status === "planned"
                        ? `${analysis.sample_monitoring.minimum_complete_primary_arm ?? 0} of ${analysis.sample_monitoring.planned_sample_per_arm} complete per primary arm · ${analysis.sample_monitoring.maturity.replaceAll("_", " ")}`
                        : "no planned sample size registered"}{" "}
                      <span className="text-foreground/60">
                        · descriptive only; no alpha spending or stopping authority
                      </span>
                    </p>
                  ) : null}
                  {analysis.filtered_protocol_version ? (
                    <p className="mt-1 text-xs text-accent/80">
                      Filtered to protocol {analysis.filtered_protocol_version}. Other versions are
                      excluded from these counts.
                    </p>
                  ) : null}
                  {analysis.filtered_protocol_version ? (
                    <button
                      type="button"
                      onClick={() => loadAnalysis()}
                      disabled={busy}
                      className="mt-2 min-h-9 rounded-lg border border-surface-border px-3 text-xs text-foreground/70 hover:bg-background disabled:opacity-40"
                    >
                      Show all protocol versions
                    </button>
                  ) : null}
                  {analysis.data_quality.mixed_protocol_versions ? (
                    <>
                      <p className="mt-1 text-xs text-amber-300/80">
                        Mixed protocol versions in this experiment
                        {analysis.data_quality.protocol_versions
                          ? ` (${analysis.data_quality.protocol_versions.join(", ")})`
                          : ""}
                        ; do not pool arms across versions without an explicit plan.
                      </p>
                      {protocol ? (
                        <div className="mt-2 flex flex-wrap gap-2">
                          <button
                            type="button"
                            onClick={() => loadAnalysis(protocol.protocol_version)}
                            disabled={busy}
                            className="min-h-9 rounded-lg border border-surface-border px-3 text-xs text-foreground/70 hover:bg-background disabled:opacity-40"
                          >
                            Analyze {protocol.protocol_version} only
                          </button>
                        </div>
                      ) : null}
                    </>
                  ) : null}
                  {analysis.data_quality.mixed_allocation_methods ? (
                    <p className="mt-1 text-xs text-amber-300/80">
                      Mixed allocation methods in this experiment
                      {analysis.data_quality.allocation_methods
                        ? ` (${analysis.data_quality.allocation_methods.join(", ")})`
                        : ""}
                      ; do not describe the combined assignment as one randomized sequence.
                    </p>
                  ) : null}
                  <p className="mt-2 font-mono text-[11px] text-foreground/60">
                    enrolled {analysis.data_quality.enrolled} · baseline{" "}
                    {analysis.data_quality.with_baseline} · transfer{" "}
                    {analysis.data_quality.with_transfer} · retention{" "}
                    {analysis.data_quality.with_retention}
                    {analysis.data_quality.withdrawn
                      ? ` · withdrawn ${analysis.data_quality.withdrawn}`
                      : ""}
                    {analysis.data_quality.stage_prerequisite_violations
                      ? ` · stage-order deviations ${analysis.data_quality.stage_prerequisite_violations}`
                      : ""}
                  </p>
                  {analysis.data_quality.stage_prerequisite_violations ? (
                    <p className="mt-1 text-xs text-amber-300/80">
                      {analysis.data_quality.stage_prerequisite_note}
                    </p>
                  ) : null}
                  {analysis.data_quality.withdrawn ? (
                    <p className="mt-1 text-xs text-amber-300/80">
                      {analysis.data_quality.withdrawal_note ??
                        "Withdrawn participants are excluded from arm counts; their allocation slots remain consumed."}
                    </p>
                  ) : null}
                  <p className="mt-1 font-mono text-[11px] text-foreground/60">
                    expectancy {analysis.data_quality.expectancy_recorded} recorded ·{" "}
                    {analysis.data_quality.expectancy_missing} missing
                  </p>
                  <p className="mt-1 font-mono text-[11px] text-foreground/60">
                    allocation{" "}
                    {(analysis.data_quality.allocation_methods ?? ["derived_block_v1"]).join(", ")}
                  </p>
                  <div className="mt-3 overflow-x-auto">
                    <table className="w-full min-w-[34rem] text-left text-xs">
                      <caption className="sr-only">
                        Descriptive baseline and expectancy balance by condition
                      </caption>
                      <thead className="text-foreground/60">
                        <tr>
                          <th scope="col" className="py-1 pr-3 font-normal">
                            Condition
                          </th>
                          <th scope="col" className="py-1 pr-3 font-normal">
                            n
                          </th>
                          <th scope="col" className="py-1 pr-3 font-normal">
                            Complete
                          </th>
                          <th scope="col" className="py-1 pr-3 font-normal">
                            Baseline mean
                          </th>
                          <th scope="col" className="py-1 pr-3 font-normal">
                            Baseline→transfer
                          </th>
                          <th scope="col" className="py-1 pr-3 font-normal">
                            Expectancy 1–7
                          </th>
                          <th scope="col" className="py-1 pr-3 font-normal">
                            Transfer
                          </th>
                          <th scope="col" className="py-1 font-normal">
                            Retention
                          </th>
                        </tr>
                      </thead>
                      <tbody className="text-foreground/65">
                        {analysis.arms.map((arm) => (
                          <tr key={arm.condition_id} className="border-t border-surface-border/60">
                            <th scope="row" className="py-1.5 pr-3 font-normal">
                              {arm.label}
                            </th>
                            <td className="py-1.5 pr-3 font-mono">{arm.enrolled}</td>
                            <td className="py-1.5 pr-3 font-mono">{arm.complete}</td>
                            <td className="py-1.5 pr-3 font-mono">
                              {arm.baseline_mean === null ? "—" : arm.baseline_mean.toFixed(3)}
                            </td>
                            <td className="py-1.5 pr-3 font-mono">
                              {arm.baseline_transfer_change?.mean_change === null ||
                              arm.baseline_transfer_change?.mean_change === undefined
                                ? "—"
                                : `${arm.baseline_transfer_change.mean_change.toFixed(3)} (n=${arm.baseline_transfer_change.n})`}
                            </td>
                            <td className="py-1.5 pr-3 font-mono">
                              {arm.expectancy_mean === null
                                ? "—"
                                : `${arm.expectancy_mean.toFixed(2)} (${arm.expectancy_n})`}
                            </td>
                            <td className="py-1.5 pr-3 font-mono">
                              {arm.transfer_mean === null
                                ? "—"
                                : `${arm.transfer_mean.toFixed(3)} (${arm.transfer_n})`}
                            </td>
                            <td className="py-1.5 font-mono">
                              {arm.retention_mean === null
                                ? "—"
                                : `${arm.retention_mean.toFixed(3)} (${arm.retention_n})`}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  {analysis.effect_estimate ? (
                    <div className="mt-3 border-t border-surface-border pt-3 text-sm">
                      <p>
                        Exploratory difference:{" "}
                        <span className="font-mono">
                          {analysis.effect_estimate.difference.toFixed(3)}
                        </span>
                        {formatBootstrapInterval(
                          analysis.effect_estimate.ci95,
                          analysis.effect_estimate.interval_note,
                        )}
                      </p>
                      <p className="mt-1 text-xs leading-5 text-foreground/60">
                        {analysis.effect_estimate.interpretation}
                      </p>
                      {analysis.effect_estimate.interval_note ? (
                        <p className="mt-1 text-xs leading-5 text-foreground/60">
                          {analysis.effect_estimate.interval_note}
                        </p>
                      ) : null}
                    </div>
                  ) : null}
                  {analysis.baseline_adjusted_contrast ? (
                    <div className="mt-3 border-t border-surface-border pt-3 text-sm">
                      <p>
                        Baseline-adjusted difference:{" "}
                        <span className="font-mono">
                          {analysis.baseline_adjusted_contrast.difference.toFixed(3)}
                        </span>
                        {formatBootstrapInterval(
                          analysis.baseline_adjusted_contrast.ci95,
                          analysis.baseline_adjusted_contrast.interval_note,
                        )}
                      </p>
                      <p className="mt-1 text-xs leading-5 text-foreground/60">
                        {analysis.baseline_adjusted_contrast.interpretation}
                      </p>
                      {analysis.baseline_adjusted_contrast.interval_note ? (
                        <p className="mt-1 text-xs leading-5 text-foreground/60">
                          {analysis.baseline_adjusted_contrast.interval_note}
                        </p>
                      ) : null}
                    </div>
                  ) : analysis.baseline_adjusted_note ? (
                    <p className="mt-3 border-t border-surface-border pt-3 text-xs leading-5 text-foreground/60">
                      {analysis.baseline_adjusted_note}
                    </p>
                  ) : null}
                  <p className="mt-3 text-[11px] leading-5 text-foreground/60">
                    {analysis.notes.join(" ")}
                  </p>
                </div>
              ) : null}

              {recovery ? (
                <div className="mt-5 rounded-xl border border-amber-400/30 bg-amber-400/5 p-4">
                  <p className="text-xs uppercase tracking-[0.16em] text-amber-300/80">
                    Simulated pipeline recovery
                  </p>
                  <p className="mt-2 text-sm text-foreground/70">
                    Synthetic only: {recovery.replicates} replicates, {recovery.n_per_arm} per arm,
                    true effect {recovery.true_effect.toFixed(2)}.
                  </p>
                  <dl className="mt-3 grid grid-cols-2 gap-2 font-mono text-xs text-foreground/55">
                    <div>
                      <dt className="text-foreground/60">Mean estimate</dt>
                      <dd>{recovery.mean_estimate?.toFixed(3) ?? "—"}</dd>
                    </div>
                    <div>
                      <dt className="text-foreground/60">Bias</dt>
                      <dd>{recovery.bias?.toFixed(3) ?? "—"}</dd>
                    </div>
                    <div>
                      <dt className="text-foreground/60">Intervals containing zero</dt>
                      <dd>
                        {recovery.ci_covers_zero_rate === null
                          ? "—"
                          : `${(recovery.ci_covers_zero_rate * 100).toFixed(0)}%`}
                        {recovery.ci_covers_zero_ci95 ? (
                          <span className="mt-0.5 block text-[10px] text-foreground/60">
                            Monte Carlo 95% CI{" "}
                            {recovery.ci_covers_zero_ci95
                              .map((value) => `${(value * 100).toFixed(0)}%`)
                              .join("–")}
                          </span>
                        ) : null}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-foreground/60">Mean CI width</dt>
                      <dd>{recovery.mean_ci_width?.toFixed(3) ?? "—"}</dd>
                    </div>
                  </dl>
                  {recovery.degenerate_intervals > 0 ? (
                    <p className="mt-3 text-[11px] leading-5 text-foreground/60">
                      {recovery.degenerate_intervals} point interval
                      {recovery.degenerate_intervals === 1 ? "" : "s"} with no within-arm
                      variability excluded from interval coverage and width.
                    </p>
                  ) : null}
                  <p className="mt-3 text-[11px] leading-5 text-foreground/60">
                    {recovery.warning}
                  </p>
                </div>
              ) : null}

              {enrollment ? (
                <div role="status" className="mt-5 rounded-xl border border-accent/30 bg-accent/5 p-4">
                  <p className="text-xs uppercase tracking-[0.16em] text-accent">Assigned condition</p>
                  <p className="mt-1 text-lg font-medium">{enrollment.assignment.label}</p>
                  <p className="mt-1 text-sm text-foreground/60">{enrollment.assignment.scaffold}</p>
                  <p className="mt-3 font-mono text-xs text-foreground/60">
                    block {enrollment.enrollment.block_index} · position{" "}
                    {enrollment.enrollment.block_position} · expectancy{" "}
                    {enrollment.enrollment.expectancy}/7
                  </p>
                  <div className="mt-4 border-t border-accent/20 pt-4">
                    <p className="text-xs text-foreground/55">
                      Withdrawing removes this pseudonym’s APIT enrollment, assessments, and trials.
                      Platform sessions are separate and remain until deleted from Settings.
                    </p>
                    <div className="mt-2 flex flex-wrap gap-2">
                      <label htmlFor="apit-withdraw" className="sr-only">
                        Repeat pseudonym to withdraw
                      </label>
                      <input
                        id="apit-withdraw"
                        value={withdrawText}
                        onChange={(event) => setWithdrawText(event.target.value)}
                        placeholder="repeat pseudonym to withdraw"
                        autoComplete="off"
                        className="min-h-9 rounded-lg border border-surface-border bg-background px-3 text-sm"
                      />
                      <button
                        type="button"
                        onClick={() => void withdrawParticipant()}
                        disabled={
                          busy || withdrawText.trim() !== enrollment.enrollment.participant_id
                        }
                        className="min-h-9 rounded-lg border border-danger/40 px-3 text-xs text-danger disabled:opacity-40"
                      >
                        Withdraw and delete APIT records
                      </button>
                    </div>
                  </div>
                </div>
              ) : null}

              {withdrawn ? (
                <div role="status" className="mt-4 rounded-lg border border-surface-border p-3 text-sm text-foreground/65">
                  {withdrawn}
                </div>
              ) : null}
            </section>

            {enrollment && protocol ? (
              <section className="mt-8 rounded-2xl border border-surface-border bg-surface p-6">
                <h2 className="font-display text-2xl">Assessment runner</h2>
                <p className="mt-2 max-w-2xl text-sm leading-relaxed text-foreground/55">
                  Three server-scored trials per stage. The answer key stays on the server and no
                  score can be typed in by hand. Complete all three trials, then record the stage.
                </p>

                <div className="mt-4 flex flex-wrap items-end gap-3">
                  <label className="text-sm">
                    <span className="block text-foreground/60">Stage</span>
                    <select
                      value={stage}
                      onChange={(event) => {
                        setStage(event.target.value);
                        setTrial(null);
                        setTrialResult(null);
                        setRecorded(null);
                      }}
                      className="mt-1 rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
                    >
                      {protocol.stages.map((item) => (
                        <option key={item.stage} value={item.stage}>
                          {item.title}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="text-sm">
                    <span className="block text-foreground/60">Platform session (optional)</span>
                    <input
                      value={apitSessionId}
                      onChange={(event) => setApitSessionId(event.target.value)}
                      placeholder="ps_…"
                      autoComplete="off"
                      className="mt-1 w-56 rounded-lg border border-surface-border bg-background px-3 py-2 font-mono text-sm"
                    />
                  </label>
                  <button
                    type="button"
                    onClick={startTrial}
                    disabled={busy || Boolean(trial)}
                    className="min-h-10 rounded-lg bg-accent-strong px-4 text-sm font-medium text-white disabled:opacity-40"
                  >
                    {trial ? "Trial open" : "Start trial"}
                  </button>
                </div>
                {stage === "retention" && protocol.retention_policy ? (
                  <p className="mt-2 text-xs text-foreground/60">
                    Delayed retention opens {protocol.retention_policy.minimum_delay_hours} hours
                    after independent reconstruction. The server enforces the window; an early
                    attempt is rejected.
                  </p>
                ) : null}

                {trial ? (
                  <div className="mt-5 rounded-xl border border-surface-border bg-background p-4">
                    <div className="flex items-center justify-between gap-3">
                      <p className="text-xs uppercase tracking-[0.16em] text-foreground/60">
                        Trial {trial.trial_index + 1} of {trial.trials_per_stage} ·{" "}
                        {trial.exercise_id}
                        {trial.condition ? ` · ${trial.condition}` : ""}
                        {typeof trial.difficulty === "number"
                          ? ` · difficulty ${trial.difficulty.toFixed(2)}`
                          : ""}
                      </p>
                      <p className="text-xs text-foreground/60">No answer key shown</p>
                    </div>
                    {trial.session_id ? (
                      <p className="mt-2 font-mono text-[11px] text-foreground/60">
                        Linked session {trial.session_id}
                      </p>
                    ) : null}
                    {trial.item.task === "scene" ? (
                      trial.item.scaffold_visible === false && !sceneHidden ? (
                        <div className="mt-3 rounded-lg border border-surface-border bg-surface p-4">
                          <p className="text-sm leading-7 text-foreground/70">{trial.item.scene}</p>
                          <button
                            type="button"
                            onClick={() => setSceneHidden(true)}
                            className="mt-3 min-h-10 rounded-lg border border-accent/40 px-4 text-sm text-foreground/80 hover:bg-accent/10"
                          >
                            Hide scene and reconstruct
                          </button>
                        </div>
                      ) : (
                        <>
                          {trial.item.scaffold_visible ? (
                            <p className="mt-3 text-sm text-foreground/70">{trial.item.scene}</p>
                          ) : (
                            <p className="mt-3 text-xs text-foreground/60">
                              Scene hidden. Reconstruct from memory; the description is not shown
                              while you answer.
                            </p>
                          )}
                          <label className="mt-3 block text-sm">
                            <span className="text-foreground/60">
                              One object per line as <code>object: attribute</code>
                            </span>
                            <textarea
                              value={responseText}
                              onChange={(event) => setResponseText(event.target.value)}
                              rows={4}
                              aria-label="Reconstructed objects"
                              className="mt-1 w-full rounded-lg border border-surface-border bg-surface px-3 py-2 font-mono text-sm"
                            />
                          </label>
                        </>
                      )
                    ) : trial.item.task === "navigation" ? (
                      <>
                        <p className="mt-3 text-xs uppercase tracking-[0.16em] text-foreground/60">
                          Start [0, 0], facing north. Follow the moves, then report the final cell.
                        </p>
                        <ol className="mt-2 max-h-44 list-decimal space-y-1 overflow-y-auto pl-5 font-mono text-sm text-foreground/75">
                          {trial.item.moves?.map((move, index) => (
                            <li key={`${move}-${index}`}>{move}</li>
                          ))}
                        </ol>
                        <label className="mt-3 block text-sm">
                          <span className="text-foreground/60">Final cell as column, row (0-4)</span>
                          <input
                            value={responseText}
                            onChange={(event) => setResponseText(event.target.value)}
                            aria-label="Final grid cell"
                            placeholder="2, 3"
                            className="mt-1 w-full rounded-lg border border-surface-border bg-surface px-3 py-2 font-mono text-sm"
                          />
                        </label>
                      </>
                    ) : (
                      <>
                        {!sequenceHidden ? (
                          <div className="mt-3 rounded-lg border border-surface-border bg-surface p-4">
                            <p
                              data-testid="apit-sequence"
                              className="font-mono text-lg tracking-[0.2em] text-foreground/80"
                            >
                              {trial.item.sequence?.join(" ")}
                            </p>
                            <button
                              type="button"
                              onClick={() => setSequenceHidden(true)}
                              className="mt-3 min-h-10 rounded-lg border border-accent/40 px-4 text-sm text-foreground/80 hover:bg-accent/10"
                            >
                              Hide sequence and reconstruct
                            </button>
                          </div>
                        ) : (
                          <>
                            <p className="mt-3 text-xs text-foreground/60">
                              Sequence hidden. Reconstruct it from memory; the symbols are not shown
                              while you answer.
                            </p>
                            <label className="mt-3 block text-sm">
                              <span className="text-foreground/60">
                                Reconstruct the order, separated by commas or spaces
                              </span>
                              <input
                                value={responseText}
                                onChange={(event) => setResponseText(event.target.value)}
                                aria-label="Symbol sequence"
                                className="mt-1 w-full rounded-lg border border-surface-border bg-surface px-3 py-2 font-mono text-sm"
                              />
                            </label>
                          </>
                        )}
                      </>
                    )}
                    <label className="mt-3 block text-sm">
                      <span className="text-foreground/60">Confidence: {confidence.toFixed(2)}</span>
                      <input
                        type="range"
                        min={0}
                        max={1}
                        step={0.05}
                        value={confidence}
                        onChange={(event) => setConfidence(Number(event.target.value))}
                        className="mt-1 w-full"
                      />
                    </label>
                    <button
                      type="button"
                      onClick={submitTrial}
                      disabled={busy || responseText.trim().length === 0}
                      className="mt-3 min-h-10 rounded-lg bg-accent-strong px-4 text-sm font-medium text-white disabled:opacity-40"
                    >
                      {busy ? "Scoring…" : "Submit trial"}
                    </button>
                  </div>
                ) : null}

                {trialResult ? (
                  <div role="status" aria-live="polite" className="mt-5 rounded-xl border border-accent/30 bg-accent/5 p-4">
                    <p className="text-sm font-medium">Trial score: {Math.round(trialResult.score * 100)}%</p>
                    <p className="mt-1 text-sm text-foreground/60">{trialResult.feedback}</p>
                    <p className="mt-2 text-xs text-foreground/60">
                      {trialResult.remaining === 0
                        ? "All trials answered. Record the stage result."
                        : `${trialResult.remaining} trials remaining.`}
                    </p>
                    {trialResult.ready_to_record ? (
                      <button
                        type="button"
                        onClick={recordStage}
                        disabled={busy}
                        className="mt-3 min-h-10 rounded-lg bg-accent-strong px-4 text-sm font-medium text-white disabled:opacity-40"
                      >
                        Record stage result
                      </button>
                    ) : (
                      <button
                        type="button"
                        onClick={startTrial}
                        disabled={busy}
                        className="mt-3 min-h-10 rounded-lg border border-surface-border px-4 text-sm text-foreground/70"
                      >
                        Next trial
                      </button>
                    )}
                  </div>
                ) : null}

                {recorded !== null ? (
                  <div role="status" className="mt-5 rounded-xl border border-surface-border p-4">
                    <p className="text-sm font-medium">
                      {stage.replaceAll("_", " ")} recorded at {Math.round(recorded * 100)}%.
                    </p>
                    <p className="mt-1 text-xs text-foreground/60">
                      This is one descriptive stage result. It is not a transfer conclusion.
                    </p>
                  </div>
                ) : null}
              </section>
            ) : null}

            <section className="mt-8 rounded-xl border border-surface-border p-5">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h2 className="text-sm font-medium">N-of-1 design template</h2>
                <span className="mono-label text-foreground/60">
                  design record · descriptive only
                </span>
              </div>
              <p className="mt-2 max-w-3xl text-xs leading-relaxed text-foreground/60">
                Register a repeated-measures plan with a comparator, an alternating schedule, a
                fixed analysis plan, and a delayed transfer check. Completed sessions can be attached
                in the planned order; the resulting paired summary is descriptive, single-person, and
                not evidence of an effect.
              </p>
              {templates ? (
                <>
                  <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                    <label className="text-xs text-foreground/50">
                      Comparator
                      <select
                        aria-label="N-of-1 comparator"
                        value={contrast}
                        onChange={(event) => setContrast(event.target.value)}
                        className="mt-1 block min-h-9 w-full rounded-lg border border-surface-border bg-background px-2 text-sm text-foreground/75"
                      >
                        {templates.contrasts.map((item) => (
                          <option key={item.contrast} value={item.contrast}>
                            {item.label}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="text-xs text-foreground/50">
                      Primary dimension
                      <select
                        aria-label="N-of-1 primary dimension"
                        value={dimension}
                        onChange={(event) => setDimension(event.target.value)}
                        className="mt-1 block min-h-9 w-full rounded-lg border border-surface-border bg-background px-2 text-sm text-foreground/75"
                      >
                        {templates.dimensions.map((item) => (
                          <option key={item} value={item}>
                            {item.replaceAll("_", " ")}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="text-xs text-foreground/50">
                      Sessions per arm
                      <input
                        type="number"
                        aria-label="N-of-1 sessions per arm"
                        min={templates.sessions_per_arm_range[0]}
                        max={templates.sessions_per_arm_range[1]}
                        value={sessionsPerArm}
                        onChange={(event) => setSessionsPerArm(Number(event.target.value))}
                        className="mt-1 block min-h-9 w-full rounded-lg border border-surface-border bg-background px-2 text-sm text-foreground/75"
                      />
                    </label>
                    <label className="text-xs text-foreground/50">
                      Retention check (days)
                      <input
                        type="number"
                        aria-label="N-of-1 retention days"
                        min={templates.retention_days_range[0]}
                        max={templates.retention_days_range[1]}
                        value={retentionDays}
                        onChange={(event) => setRetentionDays(Number(event.target.value))}
                        className="mt-1 block min-h-9 w-full rounded-lg border border-surface-border bg-background px-2 text-sm text-foreground/75"
                      />
                    </label>
                  </div>
                  <p className="mt-3 text-[11px] leading-5 text-foreground/60">
                    {templates.analysis_plan}
                  </p>
                  <div className="mt-3 flex flex-wrap items-center gap-3">
                    <button
                      type="button"
                      onClick={registerPlan}
                      disabled={
                        planBusy ||
                        sessionsPerArm < templates.sessions_per_arm_range[0] ||
                        sessionsPerArm > templates.sessions_per_arm_range[1] ||
                        retentionDays < templates.retention_days_range[0] ||
                        retentionDays > templates.retention_days_range[1]
                      }
                      className="min-h-9 rounded-lg bg-accent-strong px-4 text-xs font-medium text-white disabled:opacity-40"
                    >
                      {planBusy ? "Working…" : "Register design"}
                    </button>
                    {registered ? (
                      <span role="status" className="text-xs text-signal/80">
                        Registered {registered}.
                      </span>
                    ) : null}
                  </div>
                  {planError ? (
                    <p role="alert" className="mt-2 text-xs text-danger/80">
                      {planError}
                    </p>
                  ) : null}

                  <ul className="mt-5 space-y-3">
                    {registrations.map((registration) => (
                      <li
                        key={registration.registration_id}
                        className="rounded-lg border border-surface-border bg-background/30 p-4"
                      >
                        <div className="flex flex-wrap items-baseline justify-between gap-2">
                          <p className="text-sm font-medium">{registration.title}</p>
                          <span className="font-mono text-[10px] text-foreground/60">
                            {registration.content_digest.slice(0, 16)}…
                          </span>
                        </div>
                        <p className="mt-1 text-xs text-foreground/50">
                          {registration.sessions_per_arm} per arm · {registration.plan.total_sessions}{" "}
                          sessions · {registration.retention_days}-day transfer check ·{" "}
                          {registration.primary_dimension.replaceAll("_", " ")}
                        </p>
                        <div className="mt-2 flex flex-wrap gap-1.5">
                          {registration.plan.schedule.map((session) => (
                            <span
                              key={session.session_index}
                              className="rounded border border-surface-border px-1.5 py-0.5 font-mono text-[10px] text-foreground/60"
                              title={session.arm_label}
                            >
                              {session.session_index}
                              {session.arm}
                            </span>
                          ))}
                        </div>
                        <div className="mt-3 flex flex-wrap gap-2">
                          <button
                            type="button"
                            onClick={() => downloadPlan(registration)}
                            className="min-h-8 rounded-lg border border-surface-border px-3 text-[11px] text-foreground/60"
                          >
                            Download plan JSON
                          </button>
                          <button
                            type="button"
                            onClick={() => withdrawPlan(registration.registration_id)}
                            disabled={planBusy}
                            className="min-h-8 rounded-lg border border-danger/30 px-3 text-[11px] text-danger/80 disabled:opacity-40"
                          >
                            Withdraw design
                          </button>
                        </div>
                        <div className="mt-3 rounded-lg border border-surface-border/70 bg-background/20 p-3">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <p className="text-[11px] text-foreground/50">
                              Attached {registration.attached_sessions ?? 0} of{" "}
                              {registration.plan.total_sessions} planned sessions
                              {registration.next_slot
                                ? ` · next slot ${registration.next_slot}`
                                : " · plan complete"}
                            </p>
                            <button
                              type="button"
                              onClick={() => void loadPlanDetail(registration.registration_id)}
                              disabled={planDetailBusy === registration.registration_id}
                              className="min-h-8 rounded-lg border border-surface-border px-3 text-[11px] text-foreground/60 disabled:opacity-40"
                            >
                              {planDetails[registration.registration_id]
                                ? "Refresh sessions"
                                : "Sessions & analysis"}
                            </button>
                          </div>
                          {planActionError[registration.registration_id] ? (
                            <p className="mt-2 text-[11px] text-danger/80">
                              {planActionError[registration.registration_id]}
                            </p>
                          ) : null}
                          {planDetails[registration.registration_id] ? (
                            <div className="mt-3 space-y-3">
                              <p className="text-[11px] leading-5 text-foreground/60">
                                {planDetails[registration.registration_id].boundary}
                              </p>
                              {planDetails[registration.registration_id].next_slot ? (
                                <div className="flex flex-col gap-2 sm:flex-row">
                                  <label className="flex-1 text-[10px] text-foreground/60">
                                    Eligible completed session
                                    <select
                                      aria-label={`Eligible session for ${registration.registration_id}`}
                                      value={attachChoice[registration.registration_id] ?? ""}
                                      onChange={(event) =>
                                        setAttachChoice((current) => ({
                                          ...current,
                                          [registration.registration_id]: event.target.value,
                                        }))
                                      }
                                      className="mt-1 block min-h-9 w-full rounded-lg border border-surface-border bg-background px-2 text-xs text-foreground/75"
                                    >
                                      <option value="">Choose a session…</option>
                                      {planDetails[registration.registration_id].eligible_sessions.map(
                                        (session) => (
                                          <option
                                            key={session.session_id}
                                            value={session.session_id}
                                          >
                                            {session.completed_at?.slice(0, 16) ?? "completed"} ·{" "}
                                            {session.score.toFixed(2)} · {session.target_trials} target
                                            trial{session.target_trials === 1 ? "" : "s"}
                                          </option>
                                        ),
                                      )}
                                    </select>
                                  </label>
                                  <button
                                    type="button"
                                    onClick={() =>
                                      void attachPlanSession(registration.registration_id)
                                    }
                                    disabled={
                                      planDetailBusy === registration.registration_id ||
                                      !attachChoice[registration.registration_id]
                                    }
                                    className="min-h-9 self-end rounded-lg border border-signal/40 px-3 text-[11px] text-signal disabled:opacity-40"
                                  >
                                    Attach to next slot
                                  </button>
                                </div>
                              ) : null}
                              {planDetails[registration.registration_id].eligible_sessions.length ===
                              0 ? (
                                <p className="text-[11px] text-foreground/60">
                                  No unattached completed session has answered training trials in{" "}
                                  {registration.primary_dimension.replaceAll("_", " ")}.
                                </p>
                              ) : null}
                              <div>
                                <p className="text-[11px] text-foreground/60">
                                  {planDetails[registration.registration_id].analysis.status ===
                                  "descriptive_only"
                                    ? `Descriptive median difference ${planDetails[
                                        registration.registration_id
                                      ].analysis.median_difference?.toFixed(3)} (95% bootstrap ${planDetails[
                                        registration.registration_id
                                      ].analysis.bootstrap_interval
                                        ?.map((value) => value.toFixed(3))
                                        .join(" to ")})`
                                    : `${planDetails[registration.registration_id].analysis.complete_pairs} of at least ${planDetails[registration.registration_id].analysis.minimum_pairs_for_description} complete pairs attached`}
                                </p>
                                <p className="mt-1 text-[10px] leading-4 text-foreground/60">
                                  {planDetails[registration.registration_id].analysis.boundary}
                                </p>
                                <ul className="mt-2 space-y-1">
                                  {planDetails[registration.registration_id].analysis.warnings
                                    .slice(0, 3)
                                    .map((warning) => (
                                      <li
                                        key={warning}
                                        className="text-[10px] leading-4 text-foreground/60"
                                      >
                                        {warning}
                                      </li>
                                    ))}
                                </ul>
                                {planDetails[registration.registration_id].analysis.pairs.length >
                                0 ? (
                                  <ul className="mt-2 space-y-1">
                                    {planDetails[registration.registration_id].analysis.pairs.map(
                                      (pair) => (
                                        <li
                                          key={pair.pair_index}
                                          className="font-mono text-[10px] text-foreground/60"
                                        >
                                          pair {pair.pair_index}: A{" "}
                                          {pair.score_a?.toFixed(2) ?? "—"} − B{" "}
                                          {pair.score_b?.toFixed(2) ?? "—"} ={" "}
                                          {pair.difference?.toFixed(2) ?? "—"}
                                        </li>
                                      ),
                                    )}
                                  </ul>
                                ) : null}
                                {planDetails[registration.registration_id].attachments.length >
                                0 ? (
                                  <div className="mt-2 flex flex-wrap items-center gap-2">
                                    <span className="text-[10px] text-foreground/60">
                                      Detach removes the latest slot only.
                                    </span>
                                    <button
                                      type="button"
                                      onClick={() =>
                                        void detachPlanSession(registration.registration_id)
                                      }
                                      disabled={planDetailBusy === registration.registration_id}
                                      className="min-h-7 rounded border border-danger/30 px-2 text-[10px] text-danger/75 disabled:opacity-40"
                                    >
                                      Detach latest
                                    </button>
                                  </div>
                                ) : null}
                              </div>
                            </div>
                          ) : null}
                        </div>
                      </li>
                    ))}
                  </ul>
                  {registrations.length === 0 ? (
                    <p className="mt-5 text-xs text-foreground/60">
                      No designs registered for this local pseudonym.
                    </p>
                  ) : null}
                </>
              ) : planError ? (
                <p role="alert" className="mt-4 text-xs text-danger/80">
                  {planError}
                </p>
              ) : (
                <p className="mt-4 text-xs text-foreground/60">Loading templates…</p>
              )}
            </section>

            <section className="mt-8 grid gap-4 sm:grid-cols-2">
              <div className="rounded-xl border border-surface-border p-5">
                <h2 className="text-sm font-medium">What this can show</h2>
                <ul className="mt-3 space-y-2 text-sm text-foreground/55">
                  <li>Whether a condition differs from controls on held-out tasks.</li>
                  <li>Whether a change persists after a delay.</li>
                  <li>How confidence and ability diverge.</li>
                  <li>A rigorous null result, reported as null.</li>
                </ul>
              </div>
              <div className="rounded-xl border border-surface-border p-5">
                <h2 className="text-sm font-medium">What it cannot show</h2>
                <ul className="mt-3 space-y-2 text-sm text-foreground/55">
                  {protocol.prohibited_claims.map((claim) => (
                    <li key={claim}>{claim}</li>
                  ))}
                </ul>
              </div>
            </section>

            <p className="mt-8 text-xs leading-relaxed text-foreground/60">{protocol.limitations}</p>
          </>
        ) : null}
      </div>
    </main>
  );
}
