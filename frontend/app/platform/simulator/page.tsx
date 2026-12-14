"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { useSingleFlight } from "@/lib/useSingleFlight";

import AppShell from "@/components/layout/AppShell";
import {
  platformApi,
  type CustomScenarioStageInput,
  type ScenarioSummary,
} from "@/lib/platformApi";

const WORLDS = [
  { id: "presentation_hall", label: "Presentation hall" },
  { id: "gallery", label: "Gallery" },
  { id: "forest_clearing", label: "Forest clearing" },
  { id: "rooftop", label: "Rooftop" },
];

const EMPTY_STAGE: CustomScenarioStageInput = {
  title: "",
  objective: "",
  prompt: "",
  decision_prompt: "",
  options: ["", ""],
};

const CONSENTS = [
  { key: "local_processing" as const, label: "This session is stored only on this machine." },
  {
    key: "non_clinical_acknowledgement" as const,
    label: "This is a simulation for rehearsal, not therapy or a prediction.",
  },
  { key: "stop_control_acknowledgement" as const, label: "I can stop at any time." },
];

export default function FutureSimulatorPage() {
  const router = useRouter();
  const runSingleFlight = useSingleFlight();
  const [participant, setParticipant] = useState("");
  const [savedWorld, setSavedWorld] = useState<{
    id: string;
    name: string;
    template: string;
    seed: number;
  } | null>(null);
  const [builtin, setBuiltin] = useState<ScenarioSummary[]>([]);
  const [custom, setCustom] = useState<ScenarioSummary[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [summary, setSummary] = useState("");
  const [characterName, setCharacterName] = useState("");
  const [world, setWorld] = useState(WORLDS[0].id);
  const [stages, setStages] = useState<CustomScenarioStageInput[]>([{ ...EMPTY_STAGE }]);
  const [rehearsalDifficulty, setRehearsalDifficulty] = useState<
    "guided" | "standard" | "challenging"
  >("standard");
  const [consent, setConsent] = useState({
    local_processing: false,
    non_clinical_acknowledgement: false,
    stop_control_acknowledgement: false,
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const params = new URLSearchParams(window.location.search);
    const savedId = params.get("saved_world");
    const savedSeed = Number(params.get("seed"));
    platformApi
      .scenarios()
      .then((value) => {
        if (!active) return;
        setBuiltin(value.builtin);
        if (savedId) {
          setSavedWorld({
            id: savedId,
            name: params.get("saved_name") ?? "Saved world",
            template: params.get("template") ?? WORLDS[0].id,
            seed: Number.isFinite(savedSeed) ? savedSeed : 20261125,
          });
          setWorld(params.get("template") ?? WORLDS[0].id);
        }
      })
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof Error ? cause.message : "Could not load scenarios");
      });
    return () => {
      active = false;
    };
  }, []);

  async function loadCustom() {
    if (!participant.trim()) return;
    try {
      const value = await platformApi.scenarios(participant.trim());
      setCustom(value.custom);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load saved scenarios");
    }
  }

  const available = [...builtin, ...custom];
  const selectedScenario = available.find((scenario) => scenario.scenario_id === selected) ?? null;
  const canSave =
    participant.trim().length > 0 &&
    title.trim().length >= 3 &&
    summary.trim().length >= 3 &&
    stages.every((stage) => stage.title.trim() && stage.objective.trim() && stage.prompt.trim()) &&
    !busy;
  const canStart =
    Boolean(selectedScenario) &&
    participant.trim().length > 0 &&
    consent.local_processing &&
    consent.non_clinical_acknowledgement &&
    consent.stop_control_acknowledgement &&
    !busy;

  function updateStage(index: number, key: keyof CustomScenarioStageInput, value: string) {
    setStages((current) =>
      current.map((stage, position) => (position === index ? { ...stage, [key]: value } : stage)),
    );
  }

  function updateOption(index: number, optionIndex: number, value: string) {
    setStages((current) =>
      current.map((stage, position) => {
        if (position !== index) return stage;
        const options = [...(stage.options ?? ["", ""])];
        options[optionIndex] = value;
        return { ...stage, options };
      }),
    );
  }

  async function save() {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const created = await platformApi.createCustomScenario({
        user_id: participant.trim(),
        title: title.trim(),
        summary: summary.trim(),
        default_world: world,
        character_name: characterName.trim(),
        stages: stages.map((stage) => ({
          ...stage,
          decision_prompt: stage.decision_prompt?.trim() || "",
          options: (stage.options ?? []).filter((option) => option.trim()),
          reaction_one: stage.reaction_one?.trim() || "",
          reaction_two: stage.reaction_two?.trim() || "",
        })),
      });
      setCustom((current) => [created, ...current]);
      setSelected(created.scenario_id);
      setNotice("Scenario saved locally. Review the disclosure, then start when ready.");
      setTitle("");
      setSummary("");
      setCharacterName("");
      setStages([{ ...EMPTY_STAGE }]);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not save scenario");
    } finally {
      setBusy(false);
    }
  }

  async function removeCustom(scenario: ScenarioSummary) {
    if (!participant.trim()) return;
    if (!window.confirm(`Delete "${scenario.title}"? This cannot be undone.`)) return;
    try {
      await platformApi.deleteCustomScenario(scenario.scenario_id, participant.trim());
      setCustom((current) => current.filter((item) => item.scenario_id !== scenario.scenario_id));
      if (selected === scenario.scenario_id) setSelected(null);
      setNotice("Authored scenario deleted from local storage.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not delete the scenario");
    }
  }

  async function start() {
    if (!selectedScenario) return;
    await runSingleFlight(async () => {
      setBusy(true);
      setError(null);
      try {
        const snapshot = await platformApi.createSession({
          user_id: participant.trim(),
          workflow_id: "public_speaking_rehearsal",
          goal: `Rehearse: ${selectedScenario.title}`,
          consent: { ...consent, optional_sensors: false },
          experience: savedWorld
            ? {
                scenario_id: selectedScenario.scenario_id,
                saved_world_id: savedWorld.id,
                world_template: savedWorld.template,
                rehearsal_difficulty: rehearsalDifficulty,
              }
            : {
                scenario_id: selectedScenario.scenario_id,
                rehearsal_difficulty: rehearsalDifficulty,
              },
          ...(savedWorld ? { seed: savedWorld.seed } : {}),
        });
        router.push(`/platform/session/${snapshot.session.session_id}`);
      } catch (cause) {
        setError(cause instanceof Error ? cause.message : "Could not start simulation");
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
          <p className="text-xs uppercase tracking-[0.2em] text-accent">Future simulator</p>
          <h1 className="mt-3 font-display text-4xl tracking-tight sm:text-5xl">
            Rehearse the conversation before it happens.
          </h1>
          <p className="mt-4 max-w-3xl text-sm leading-relaxed text-foreground/60">
            Author a staged simulation, walk through it in a procedural world, and review what you
            noticed. A simulation is a rehearsal aid, never a prediction of what will happen.
          </p>
        </header>

        {savedWorld ? (
          <div className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-accent/30 bg-accent/5 px-4 py-3">
            <p className="text-sm text-foreground/75">
              Rehearsing in <span className="font-medium text-foreground">{savedWorld.name}</span>{" "}
              <span className="text-foreground/60">
                · {savedWorld.template.replaceAll("_", " ")} · seed {savedWorld.seed}
              </span>
            </p>
            <Link href="/platform/worlds" className="text-xs text-accent underline-offset-4 hover:underline">
              Change world
            </Link>
          </div>
        ) : null}

        {error ? (
          <p role="alert" className="mt-6 rounded-lg border border-danger/30 bg-danger/10 p-4 text-sm text-danger">
            {error}
          </p>
        ) : null}
        {notice ? (
          <p role="status" className="mt-6 rounded-lg border border-signal/30 bg-signal/5 p-4 text-sm text-signal">
            {notice}
          </p>
        ) : null}

        <div className="mt-8 grid gap-8 lg:grid-cols-[1fr_1.1fr]">
          <section aria-labelledby="library-heading">
            <h2 id="library-heading" className="font-display text-2xl">
              Scenario library
            </h2>
            <p className="mt-1 text-xs text-foreground/60">
              Built-in simulations plus scenarios saved under your local pseudonym.
            </p>
            <div className="mt-4 space-y-2">
              {available.map((scenario) => (
                <div key={scenario.scenario_id} className="flex items-stretch gap-2">
                  <button
                    type="button"
                    onClick={() => setSelected(scenario.scenario_id)}
                    aria-pressed={selected === scenario.scenario_id}
                    className={`min-w-0 flex-1 rounded-xl border p-4 text-left transition-colors ${
                      selected === scenario.scenario_id
                        ? "border-accent/50 bg-accent/5"
                        : "border-surface-border bg-surface/20 hover:border-foreground/20"
                    }`}
                  >
                    <div className="flex flex-wrap items-baseline justify-between gap-2">
                      <span className="font-display text-lg">{scenario.title}</span>
                      <span className="font-mono text-[10px] uppercase tracking-wide text-foreground/60">
                        {scenario.source === "user_authored" ? "authored" : "built-in"} ·{" "}
                        {scenario.stages.length} stages
                      </span>
                    </div>
                    <p className="mt-1 line-clamp-2 text-xs leading-5 text-foreground/50">
                      {scenario.summary}
                    </p>
                  </button>
                  {scenario.source === "user_authored" ? (
                    <button
                      type="button"
                      aria-label={`Delete ${scenario.title}`}
                      onClick={() => void removeCustom(scenario)}
                      disabled={!participant.trim()}
                      className="rounded-xl border border-surface-border px-3 text-xs text-foreground/60 hover:border-red-400/40 hover:text-red-300 disabled:opacity-30"
                    >
                      Delete
                    </button>
                  ) : null}
                </div>
              ))}
            </div>

            <div className="mt-6 rounded-xl border border-surface-border bg-surface/20 p-5">
              <h3 className="font-display text-xl">Start selected</h3>
              <label htmlFor="sim-participant" className="mt-3 block text-xs text-foreground/60">
                Local pseudonym
              </label>
              <input
                id="sim-participant"
                value={participant}
                onChange={(event) => setParticipant(event.target.value)}
                placeholder="e.g. local-001"
                autoComplete="off"
                className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
              />
              <label htmlFor="sim-difficulty" className="mt-3 block text-xs text-foreground/60">
                Rehearsal difficulty
              </label>
              <select
                id="sim-difficulty"
                value={rehearsalDifficulty}
                onChange={(event) =>
                  setRehearsalDifficulty(
                    event.target.value as "guided" | "standard" | "challenging",
                  )
                }
                className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
              >
                <option value="guided">Guided — objective stays visible</option>
                <option value="standard">Standard — objective visible</option>
                <option value="challenging">Challenging — objective hidden</option>
              </select>
              <p className="mt-1 text-[11px] leading-5 text-foreground/60">
                Difficulty changes the scaffolding shown, not the scenario content. It is a
                product option, not a validated difficulty manipulation.
              </p>
              <button
                type="button"
                onClick={loadCustom}
                disabled={!participant.trim()}
                className="mt-2 min-h-8 rounded-lg border border-surface-border px-3 text-[11px] text-foreground/60 disabled:opacity-40"
              >
                Load my saved scenarios
              </button>
              <div className="mt-3 space-y-2">
                {CONSENTS.map((field) => (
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
                className="mt-4 min-h-10 w-full rounded-lg bg-accent-strong px-4 text-sm font-medium text-white disabled:opacity-40"
              >
                {busy ? "Starting…" : "Start simulation"}
              </button>
              {selectedScenario ? (
                <p className="mt-3 text-[11px] leading-5 text-foreground/60">
                  {selectedScenario.simulation_disclosure}
                </p>
              ) : null}
            </div>
          </section>

          <section aria-labelledby="author-heading">
            <h2 id="author-heading" className="font-display text-2xl">
              Author a scenario
            </h2>
            <p className="mt-1 text-xs text-foreground/60">
              Two to six ordered stages. Each stage is a short, visible instruction.
            </p>
            <div className="mt-4 space-y-4 rounded-xl border border-surface-border bg-surface/20 p-5">
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block text-xs text-foreground/60">
                  Title
                  <input
                    value={title}
                    onChange={(event) => setTitle(event.target.value)}
                    maxLength={100}
                    className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
                  />
                </label>
                <label className="block text-xs text-foreground/60">
                  World
                  <select
                    value={world}
                    onChange={(event) => setWorld(event.target.value)}
                    className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
                  >
                    {WORLDS.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.label}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <label className="block text-xs text-foreground/60">
                Summary
                <textarea
                  value={summary}
                  onChange={(event) => setSummary(event.target.value)}
                  maxLength={300}
                  rows={2}
                  className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
                />
              </label>
              <label className="block text-xs text-foreground/60">
                Scene partner name <span className="text-foreground/60">(optional)</span>
                <input
                  value={characterName}
                  onChange={(event) => setCharacterName(event.target.value)}
                  maxLength={40}
                  placeholder="e.g. Dana"
                  className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm sm:max-w-xs"
                />
                <span className="mt-1 block text-[11px] leading-5 text-foreground/60">
                  Adds one fixed cast member. Lines below are authored text, not generated dialogue.
                </span>
              </label>

              <div className="space-y-4">
                {stages.map((stage, index) => (
                  <fieldset key={index} className="rounded-lg border border-surface-border p-4">
                    <legend className="px-1 font-mono text-[10px] uppercase tracking-wide text-foreground/60">
                      Stage {index + 1}
                    </legend>
                    <div className="space-y-2">
                      <input
                        aria-label={`Stage ${index + 1} title`}
                        value={stage.title}
                        onChange={(event) => updateStage(index, "title", event.target.value)}
                        placeholder="Stage title"
                        maxLength={80}
                        className="w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
                      />
                      <input
                        aria-label={`Stage ${index + 1} objective`}
                        value={stage.objective}
                        onChange={(event) => updateStage(index, "objective", event.target.value)}
                        placeholder="Objective"
                        maxLength={300}
                        className="w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
                      />
                      <input
                        aria-label={`Stage ${index + 1} prompt`}
                        value={stage.prompt}
                        onChange={(event) => updateStage(index, "prompt", event.target.value)}
                        placeholder="What to do in this stage"
                        maxLength={300}
                        className="w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
                      />
                      <input
                        aria-label={`Stage ${index + 1} decision prompt`}
                        value={stage.decision_prompt ?? ""}
                        onChange={(event) => updateStage(index, "decision_prompt", event.target.value)}
                        placeholder="Optional decision prompt"
                        maxLength={200}
                        className="w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
                      />
                      {stage.decision_prompt ? (
                        <div className="grid grid-cols-2 gap-2">
                          {[0, 1].map((optionIndex) => (
                            <input
                              key={optionIndex}
                              aria-label={`Stage ${index + 1} option ${optionIndex + 1}`}
                              value={stage.options?.[optionIndex] ?? ""}
                              onChange={(event) => updateOption(index, optionIndex, event.target.value)}
                              placeholder={`Option ${optionIndex + 1}`}
                              maxLength={60}
                              className="w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-xs"
                            />
                          ))}
                        </div>
                      ) : null}
                      {stage.decision_prompt ? (
                        <div className="grid grid-cols-2 gap-2">
                          {[0, 1].map((optionIndex) => {
                            const key = optionIndex === 0 ? "reaction_one" : "reaction_two";
                            return (
                              <input
                                key={key}
                                aria-label={`Stage ${index + 1} reply after option ${optionIndex + 1}`}
                                value={stage[key] ?? ""}
                                onChange={(event) => updateStage(index, key, event.target.value)}
                                placeholder={`Reply after option ${optionIndex + 1}`}
                                maxLength={160}
                                className="w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-xs"
                              />
                            );
                          })}
                        </div>
                      ) : null}
                    </div>
                    {stages.length > 1 ? (
                      <button
                        type="button"
                        onClick={() => setStages((current) => current.filter((_, i) => i !== index))}
                        className="mt-2 text-[11px] text-danger/70"
                      >
                        Remove stage
                      </button>
                    ) : null}
                  </fieldset>
                ))}
              </div>

              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => setStages((current) => [...current, { ...EMPTY_STAGE }])}
                  disabled={stages.length >= 6}
                  className="min-h-9 rounded-lg border border-surface-border px-3 text-xs text-foreground/70 disabled:opacity-40"
                >
                  Add stage
                </button>
                <button
                  type="button"
                  onClick={save}
                  disabled={!canSave}
                  className="min-h-9 rounded-lg border border-accent/40 bg-accent/10 px-3 text-xs text-accent disabled:opacity-40"
                >
                  {busy ? "Saving…" : "Save scenario locally"}
                </button>
              </div>
              <p className="text-[11px] leading-5 text-foreground/60">
                Authored scenarios are local data, not scientific evidence. They appear in the
                library for this pseudonym and are removed by the global local-data erase.
              </p>
            </div>
          </section>
        </div>
      </div>
    </AppShell>
  );
}
