"use client";

import Link from "next/link";
import dynamic from "next/dynamic";
import { useEffect, useMemo, useRef, useState } from "react";

import AppShell from "@/components/layout/AppShell";
import WorldStage from "@/components/platform/WorldStage";
import WorldInspector from "@/components/platform/WorldInspector";
import WorldSoundscape from "@/components/platform/WorldSoundscape";
import WorldWalkControls from "@/components/platform/WorldWalkControls";
import WorldWaypoints from "@/components/platform/WorldWaypoints";
import {
  platformApi,
  type AuthoredWorldProp,
  type Catalog,
  type SavedWorld,
  type World,
  type WorldBundle,
  type WorldComparison,
  type WorldLibraryItem,
  type WorldRevisionHistory,
} from "@/lib/platformApi";
import { filterWorlds, type WorldSort } from "@/lib/worldLibrary";

const WorldWalkthrough = dynamic(() => import("@/components/platform/WorldWalkthrough"), {
  ssr: false,
});

const TIMES = ["dawn", "day", "evening", "night"];
const WEATHER = ["clear", "rain", "fog"];
const PROP_KINDS = [
  "bench",
  "chair",
  "frame",
  "light",
  "planter",
  "podium",
  "screen",
  "seat",
  "stage",
  "stone",
  "tree",
  "wall",
  "window",
];

export default function WorldLibraryPage() {
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [template, setTemplate] = useState("presentation_hall");
  const [seed, setSeed] = useState(20261125);
  const [timeOfDay, setTimeOfDay] = useState("evening");
  const [weather, setWeather] = useState("clear");
  const [authoredProps, setAuthoredProps] = useState<AuthoredWorldProp[]>([]);
  const [propKind, setPropKind] = useState("bench");
  const [propLabel, setPropLabel] = useState("Authored bench");
  const [propX, setPropX] = useState("1.5");
  const [propZ, setPropZ] = useState("-1");
  const [propRotation, setPropRotation] = useState("0");
  const [propScale, setPropScale] = useState("1");
  const [propInteraction, setPropInteraction] = useState("");
  const [preview, setPreview] = useState<World | null>(null);
  const [walk, setWalk] = useState(false);
  const [participant, setParticipant] = useState("");
  const [worldName, setWorldName] = useState("Evening presentation hall");
  const [saved, setSaved] = useState<SavedWorld[] | null>(null);
  const [worldQuery, setWorldQuery] = useState("");
  const [worldSort, setWorldSort] = useState<WorldSort>("recent");
  const [renaming, setRenaming] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const [branching, setBranching] = useState<string | null>(null);
  const [branchName, setBranchName] = useState("");
  const [branchTime, setBranchTime] = useState("day");
  const [branchWeather, setBranchWeather] = useState("clear");
  const [editing, setEditing] = useState<string | null>(null);
  const [editTime, setEditTime] = useState("day");
  const [editWeather, setEditWeather] = useState("clear");
  const [editingProps, setEditingProps] = useState<string | null>(null);
  const [editProps, setEditProps] = useState<AuthoredWorldProp[]>([]);
  const [historyFor, setHistoryFor] = useState<string | null>(null);
  const [revisionHistory, setRevisionHistory] = useState<WorldRevisionHistory | null>(null);
  const [comparison, setComparison] = useState<WorldComparison | null>(null);
  const [library, setLibrary] = useState<WorldLibraryItem[] | null>(null);
  const [busy, setBusy] = useState(false);
  const inFlight = useRef<Set<string>>(new Set());
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const displayWorld = useMemo<World | null>(() => {
    if (!preview) return null;
    if (!authoredProps.length) return preview;
    return {
      ...preview,
      objects: [
        ...preview.objects,
        ...authoredProps.map((prop, index) => ({
          object_id:
            prop.object_id ?? `authored-${String(index + 1).padStart(2, "0")}`,
          kind: prop.kind,
          label: prop.label,
          position: [prop.x, prop.y, prop.z] as [number, number, number],
          scale: prop.scale,
          rotation_deg: prop.rotation_deg,
          interactive: ["podium", "frame", "bench", "chair", "stone"].includes(prop.kind),
          interaction: prop.interaction,
        })),
      ],
    };
  }, [authoredProps, preview]);

  useEffect(() => {
    let active = true;
    platformApi
      .catalog()
      .then((value) => {
        if (!active) return;
        setCatalog(value);
        const first = value.worlds[0]?.template_id ?? "presentation_hall";
        setTemplate(first);
        return platformApi.previewWorld({ template_id: first, seed: 20261125 });
      })
      .then((world) => {
        if (active && world) setPreview(world);
      })
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof Error ? cause.message : "Could not load worlds");
      });
    return () => {
      active = false;
    };
  }, []);

  async function generate(nextSeed = seed) {
    setBusy(true);
    setError(null);
    try {
      setPreview(
        await platformApi.previewWorld({
          template_id: template,
          seed: nextSeed,
          time_of_day: timeOfDay,
          weather,
        }),
      );
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not generate the preview");
    } finally {
      setBusy(false);
    }
  }

  async function loadLibrary() {
    const user = participant.trim();
    if (!user) return;
    setError(null);
    try {
      const [history, own] = await Promise.all([
        platformApi.worldLibrary(user),
        platformApi.savedWorlds(user),
      ]);
      setLibrary(history.worlds);
      setSaved(own.worlds);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load worlds");
    }
  }

  async function addAuthoredProp() {
    const x = Number(propX);
    const z = Number(propZ);
    const rotation_deg = Number(propRotation);
    const scale = Number(propScale);
    if (!propLabel.trim()) {
      setError("Name the authored prop before adding it");
      return;
    }
    if (!Number.isFinite(x) || !Number.isFinite(z) || Math.abs(x) > 8 || Math.abs(z) > 8) {
      setError("Authored prop position must be within ±8 m");
      return;
    }
    if (!Number.isFinite(rotation_deg) || Math.abs(rotation_deg) > 180) {
      setError("Authored prop rotation must be within ±180 degrees");
      return;
    }
    if (!Number.isFinite(scale) || scale < 0.5 || scale > 2.5) {
      setError("Authored prop scale must be between 0.5 and 2.5");
      return;
    }
    const interaction = propInteraction.trim();
    if (interaction.length > 160) {
      setError("Authored prop prompt must be at most 160 characters");
      return;
    }
    if (authoredProps.length >= 8) {
      setError("At most eight authored props can be added");
      return;
    }
    setError(null);
    setAuthoredProps((current) => [
      ...current,
      { kind: propKind, label: propLabel.trim(), x, y: 0, z, rotation_deg, scale, interaction },
    ]);
  }

  async function saveCurrent() {
    const user = participant.trim();
    if (!user || !worldName.trim() || inFlight.current.has("save-current")) return;
    inFlight.current.add("save-current");
    setError(null);
    try {
      await platformApi.saveWorld({
        user_id: user,
        name: worldName.trim(),
        template_id: template,
        seed,
        time_of_day: timeOfDay,
        weather,
        authored_props: authoredProps,
      });
      await loadLibrary();
    } catch (cause) {
      await loadLibrary();
      setError(cause instanceof Error ? cause.message : "Could not save the world");
    } finally {
      inFlight.current.delete("save-current");
    }
  }

  async function saveRename(worldId: string) {
    if (!renameValue.trim() || inFlight.current.has(`rename:${worldId}`)) return;
    inFlight.current.add(`rename:${worldId}`);
    setError(null);
    try {
      await platformApi.renameWorld(
        worldId,
        participant.trim(),
        renameValue.trim(),
        saved?.find((item) => item.world_id === worldId)?.updated_at,
      );
      setRenaming(null);
      await loadLibrary();
    } catch (cause) {
      await loadLibrary();
      setError(cause instanceof Error ? cause.message : "Could not rename the world");
    } finally {
      inFlight.current.delete(`rename:${worldId}`);
    }
  }

  async function saveAtmosphere(worldId: string) {
    if (!participant.trim() || inFlight.current.has(`atmosphere:${worldId}`)) return;
    inFlight.current.add(`atmosphere:${worldId}`);
    setError(null);
    try {
      await platformApi.updateWorldAtmosphere(worldId, {
        user_id: participant.trim(),
        time_of_day: editTime,
        weather: editWeather,
        expected_updated_at: saved?.find((item) => item.world_id === worldId)?.updated_at,
      });
      setEditing(null);
      await loadLibrary();
    } catch (cause) {
      await loadLibrary();
      setError(
        cause instanceof Error ? cause.message : "Could not update the world atmosphere",
      );
    } finally {
      inFlight.current.delete(`atmosphere:${worldId}`);
    }
  }

  async function saveWorldProps(worldId: string) {
    if (!participant.trim()) return;
    setError(null);
    for (const prop of editProps) {
      if (!prop.label.trim()) {
        setError("Name every authored prop or remove it");
        return;
      }
      if (
        !Number.isFinite(prop.x) ||
        !Number.isFinite(prop.z) ||
        Math.abs(prop.x) > 8 ||
        Math.abs(prop.z) > 8
      ) {
        setError("Authored prop position must be within ±8 m");
        return;
      }
      if (!Number.isFinite(prop.rotation_deg) || Math.abs(prop.rotation_deg) > 180) {
        setError("Authored prop rotation must be within ±180 degrees");
        return;
      }
      if (!Number.isFinite(prop.scale) || prop.scale < 0.5 || prop.scale > 2.5) {
        setError("Authored prop scale must be between 0.5 and 2.5");
        return;
      }
      if (prop.interaction.trim().length > 160) {
        setError("Authored prop prompt must be at most 160 characters");
        return;
      }
    }
    if (inFlight.current.has(`props:${worldId}`)) return;
    inFlight.current.add(`props:${worldId}`);
    try {
      await platformApi.updateWorldProps(worldId, {
        user_id: participant.trim(),
        expected_updated_at: saved?.find((item) => item.world_id === worldId)?.updated_at,
        authored_props: editProps.map((prop) => ({
          ...prop,
          label: prop.label.trim(),
          interaction: prop.interaction.trim(),
        })),
      });
      setEditingProps(null);
      await loadLibrary();
    } catch (cause) {
      await loadLibrary();
      setError(cause instanceof Error ? cause.message : "Could not update the world props");
    } finally {
      inFlight.current.delete(`props:${worldId}`);
    }
  }

  async function saveBranch(worldId: string) {
    if (
      !branchName.trim() ||
      !participant.trim() ||
      inFlight.current.has(`branch:${worldId}`)
    )
      return;
    inFlight.current.add(`branch:${worldId}`);
    setError(null);
    try {
      await platformApi.branchWorld(worldId, {
        user_id: participant.trim(),
        name: branchName.trim(),
        time_of_day: branchTime,
        weather: branchWeather,
      });
      setBranching(null);
      setBranchName("");
      await loadLibrary();
    } catch (cause) {
      await loadLibrary();
      setError(cause instanceof Error ? cause.message : "Could not create the variant");
    } finally {
      inFlight.current.delete(`branch:${worldId}`);
    }
  }

  async function toggleHistory(worldId: string) {
    if (historyFor === worldId) {
      setHistoryFor(null);
      setRevisionHistory(null);
      return;
    }
    if (!participant.trim()) return;
    setError(null);
    setHistoryFor(worldId);
    setRevisionHistory(null);
    try {
      setRevisionHistory(await platformApi.worldRevisions(worldId, participant.trim()));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load the revision history");
      setHistoryFor(null);
    }
  }

  async function compareRevision(worldId: string, revision: number) {
    if (!participant.trim() || revision < 2) return;
    setBusy(true);
    setError(null);
    try {
      setComparison(
        await platformApi.compareWorldRevisions(
          participant.trim(),
          worldId,
          revision - 1,
          worldId,
          revision,
        ),
      );
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not compare the revisions");
    } finally {
      setBusy(false);
    }
  }
  async function restoreRevision(worldId: string, revision: number) {
    if (!participant.trim()) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await platformApi.restoreWorldRevision(
        worldId,
        participant.trim(),
        revision,
        saved?.find((item) => item.world_id === worldId)?.updated_at,
      );
      await loadLibrary();
      setRevisionHistory(await platformApi.worldRevisions(worldId, participant.trim()));
      setNotice(`Restored revision ${revision} as a new revision. Earlier revisions are unchanged.`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not restore the revision");
    } finally {
      setBusy(false);
    }
  }

  async function removeSaved(worldId: string, name: string) {
    if (!window.confirm(`Delete "${name}" and all of its saved revisions? This cannot be undone.`)) {
      return;
    }
    setError(null);
    try {
      await platformApi.deleteWorld(worldId, participant.trim());
      await loadLibrary();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not delete the world");
    }
  }

  function downloadBundle(world: SavedWorld, bundle: WorldBundle) {
    const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    const slug = world.name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
    anchor.href = url;
    anchor.download = `imagina-world-${slug || world.world_id}.json`;
    anchor.click();
    URL.revokeObjectURL(url);
  }

  async function exportWorld(world: SavedWorld) {
    const user = participant.trim();
    if (!user) return;
    setError(null);
    setNotice(null);
    try {
      const bundle = await platformApi.exportWorld(world.world_id, user);
      downloadBundle(world, bundle);
      setNotice(`Exported ${world.name}. The file contains the recipe, not sessions or a pseudonym.`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not export the world");
    }
  }

  async function importWorldFile(file: File) {
    const user = participant.trim();
    if (!user) return;
    setError(null);
    setNotice(null);
    try {
      const bundle = JSON.parse(await file.text()) as WorldBundle;
      const imported = await platformApi.importWorld(user, bundle);
      await loadLibrary();
      setNotice(`Imported ${imported.name} as a new local world.`);
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Could not import the world file. It must be an IMAGINA world bundle.",
      );
    }
  }

  const visibleWorlds = useMemo(
    () => filterWorlds(saved ?? [], worldQuery, worldSort),
    [saved, worldQuery, worldSort],
  );

  return (
    <AppShell>
      <div className="mx-auto w-full max-w-6xl px-5 py-12 sm:px-8">
        <Link href="/platform" className="text-sm text-foreground/50 hover:text-foreground">
          ← IMAGINA
        </Link>

        <header className="mt-8 border-b border-surface-border pb-8">
          <p className="text-xs uppercase tracking-[0.2em] text-accent">Experience studio</p>
          <h1 className="mt-3 font-display text-4xl tracking-tight sm:text-5xl">
            Persistent worlds, explicit seeds.
          </h1>
          <p className="mt-4 max-w-3xl text-sm leading-relaxed text-foreground/60">
            Build a procedural world specification, adjust atmosphere, and regenerate it from the
            same seed. These are structured scene specifications, not photographs or scans. No
            generative image or 3D model provider is called.
          </p>
        </header>

        {error ? (
          <p role="alert" className="mt-6 rounded-lg border border-danger/30 bg-danger/10 p-4 text-sm text-danger">
            {error}
          </p>
        ) : null}
        {notice ? (
          <p role="status" className="mt-6 rounded-lg border border-signal/30 bg-signal/10 p-4 text-sm text-signal">
            {notice}
          </p>
        ) : null}

        <div className="mt-8 grid gap-8 lg:grid-cols-[1.25fr_1fr]">
          <section aria-labelledby="preview-heading">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 id="preview-heading" className="font-display text-2xl">
                World preview
              </h2>
              <button
                type="button"
                aria-pressed={walk}
                onClick={() => setWalk((value) => !value)}
                className="min-h-9 rounded-lg border border-surface-border px-3 text-xs text-foreground/70"
              >
                {walk ? "Plan view" : "Walk preview"}
              </button>
            </div>
            <div className="mt-4 overflow-hidden rounded-2xl border border-surface-border">
              {displayWorld ? (
                walk ? (
                  <WorldWalkthrough world={displayWorld} />
                ) : (
                  <WorldStage world={displayWorld} />
                )
              ) : (
                <div className="flex h-72 items-center justify-center text-sm text-foreground/60">
                  {busy ? "Generating specification…" : "No preview yet"}
                </div>
              )}
            </div>
            {walk && displayWorld ? (
              <>
                <p className="mt-2 text-[11px] leading-5 text-foreground/60">
                  Browser walkthrough of the same procedural spec. Drag the scene to look around and
                  move with W/A/S/D or the arrow keys. Solid props and the stage boundary block
                  movement; windows and lights do not.
                </p>
                <WorldInspector />
                <WorldSoundscape world={displayWorld} />
                <WorldWalkControls />
                <WorldWaypoints key={displayWorld.world_id} worldId={displayWorld.world_id} />
              </>
            ) : null}

            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              <label className="block text-xs text-foreground/60">
                Template
                <select
                  value={template}
                  onChange={(event) => setTemplate(event.target.value)}
                  className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
                >
                  {(catalog?.worlds ?? []).map((world) => (
                    <option key={world.template_id} value={world.template_id}>
                      {world.title}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-xs text-foreground/60">
                Seed
                <input
                  type="number"
                  value={seed}
                  onChange={(event) => setSeed(Number(event.target.value))}
                  className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
                />
              </label>
              <label className="block text-xs text-foreground/60">
                Time of day
                <select
                  value={timeOfDay}
                  onChange={(event) => setTimeOfDay(event.target.value)}
                  className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
                >
                  {TIMES.map((item) => (
                    <option key={item} value={item}>
                      {item}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-xs text-foreground/60">
                Weather
                <select
                  value={weather}
                  onChange={(event) => setWeather(event.target.value)}
                  className="mt-1 w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
                >
                  {WEATHER.map((item) => (
                    <option key={item} value={item}>
                      {item}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <div className="mt-4 rounded-xl border border-surface-border bg-surface/20 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs uppercase tracking-[0.16em] text-foreground/60">
                  Authored props ({authoredProps.length}/8)
                </p>
                {authoredProps.length ? (
                  <button
                    type="button"
                    onClick={() => setAuthoredProps([])}
                    className="text-xs text-foreground/50 hover:text-foreground"
                  >
                    Clear authored props
                  </button>
                ) : null}
              </div>
              <p className="mt-1 text-[11px] leading-5 text-foreground/60">
                Appended to the generated specification at your chosen position. Generated objects
                are unchanged; no model invents or replaces them.
              </p>
              <div className="mt-3 grid gap-2 sm:grid-cols-[0.9fr_1.3fr_0.6fr_0.6fr_0.6fr_0.6fr_auto]">
                <label className="text-[11px] text-foreground/50">
                  Kind
                  <select
                    aria-label="Authored prop kind"
                    value={propKind}
                    onChange={(event) => setPropKind(event.target.value)}
                    className="mt-1 w-full rounded-lg border border-surface-border bg-background px-2 py-2 text-xs"
                  >
                    {PROP_KINDS.map((kind) => (
                      <option key={kind} value={kind}>
                        {kind}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="text-[11px] text-foreground/50">
                  Label
                  <input
                    aria-label="Authored prop label"
                    value={propLabel}
                    onChange={(event) => setPropLabel(event.target.value)}
                    maxLength={40}
                    className="mt-1 w-full rounded-lg border border-surface-border bg-background px-2 py-2 text-xs"
                  />
                </label>
                <label className="text-[11px] text-foreground/50">
                  X
                  <input
                    aria-label="Authored prop X"
                    type="number"
                    step="0.1"
                    min={-8}
                    max={8}
                    value={propX}
                    onChange={(event) => setPropX(event.target.value)}
                    className="mt-1 w-full rounded-lg border border-surface-border bg-background px-2 py-2 text-xs"
                  />
                </label>
                <label className="text-[11px] text-foreground/50">
                  Z
                  <input
                    aria-label="Authored prop Z"
                    type="number"
                    step="0.1"
                    min={-8}
                    max={8}
                    value={propZ}
                    onChange={(event) => setPropZ(event.target.value)}
                    className="mt-1 w-full rounded-lg border border-surface-border bg-background px-2 py-2 text-xs"
                  />
                </label>
                <label className="text-[11px] text-foreground/50">
                  Rotation°
                  <input
                    aria-label="Authored prop rotation"
                    type="number"
                    step="1"
                    min={-180}
                    max={180}
                    value={propRotation}
                    onChange={(event) => setPropRotation(event.target.value)}
                    className="mt-1 w-full rounded-lg border border-surface-border bg-background px-2 py-2 text-xs"
                  />
                </label>
                <label className="text-[11px] text-foreground/50">
                  Scale
                  <input
                    aria-label="Authored prop scale"
                    type="number"
                    step="0.05"
                    min={0.5}
                    max={2.5}
                    value={propScale}
                    onChange={(event) => setPropScale(event.target.value)}
                    className="mt-1 w-full rounded-lg border border-surface-border bg-background px-2 py-2 text-xs"
                  />
                </label>
                <label className="text-[11px] text-foreground/50 sm:col-span-6">
                  Examination prompt (optional)
                  <input
                    aria-label="Authored prop prompt"
                    value={propInteraction}
                    onChange={(event) => setPropInteraction(event.target.value)}
                    maxLength={160}
                    placeholder="Shown when you examine this object"
                    className="mt-1 w-full rounded-lg border border-surface-border bg-background px-2 py-2 text-xs placeholder:text-foreground/60"
                  />
                </label>
                <button
                  type="button"
                  onClick={addAuthoredProp}
                  disabled={authoredProps.length >= 8}
                  className="mt-1 min-h-9 self-end rounded-lg border border-accent/40 bg-accent/10 px-3 text-xs text-accent disabled:opacity-40"
                >
                  Add prop
                </button>
              </div>
              {authoredProps.length ? (
                <ul className="mt-3 flex flex-wrap gap-2">
                  {authoredProps.map((prop, index) => (
                    <li
                      key={`${prop.kind}-${prop.label}-${index}`}
                      className="flex items-center gap-2 rounded-full border border-surface-border px-3 py-1 text-[11px] text-foreground/60"
                    >
                      <span>
                        {prop.label} · {prop.kind} · ({prop.x}, {prop.z}) · {prop.rotation_deg}° ·{" "}
                        {prop.scale}×
                        {prop.interaction ? (
                          <span className="mt-1 block text-foreground/60">
                            Prompt: {prop.interaction}
                          </span>
                        ) : null}
                      </span>
                      <button
                        type="button"
                        aria-label={`Remove ${prop.label}`}
                        onClick={() =>
                          setAuthoredProps((current) =>
                            current.filter((_, position) => position !== index),
                          )
                        }
                        className="text-foreground/60 hover:text-danger"
                      >
                        ×
                      </button>
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => void generate()}
                disabled={busy}
                className="min-h-9 rounded-lg bg-accent-strong px-3 text-xs font-medium text-white disabled:opacity-40"
              >
                {busy ? "Generating…" : "Generate from seed"}
              </button>
              <button
                type="button"
                onClick={() => {
                  const next = seed + 1;
                  setSeed(next);
                  void generate(next);
                }}
                disabled={busy}
                className="min-h-9 rounded-lg border border-surface-border px-3 text-xs text-foreground/70 disabled:opacity-40"
              >
                Next seed
              </button>
              <Link
                href="/platform/simulator"
                className="min-h-9 rounded-lg border border-surface-border px-3 py-2 text-xs text-foreground/70"
              >
                Author a scenario
              </Link>
            </div>
            <p className="mt-3 text-[11px] leading-5 text-foreground/60">
              Provider: procedural-local. Audio is a descriptor only; spatial audio is unavailable.
            </p>
          </section>

          <section aria-labelledby="library-heading" className="self-start">
            <h2 id="library-heading" className="font-display text-2xl">
              World library
            </h2>
            <p className="mt-1 text-xs text-foreground/60">
              Saved specifications and sessions that used a world.
            </p>
            <div className="mt-3 flex gap-2">
              <label htmlFor="world-participant" className="sr-only">
                Local pseudonym
              </label>
              <input
                id="world-participant"
                value={participant}
                onChange={(event) => setParticipant(event.target.value)}
                placeholder="local pseudonym"
                autoComplete="off"
                className="w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
              />
              <button
                type="button"
                onClick={loadLibrary}
                disabled={!participant.trim()}
                className="min-h-9 shrink-0 rounded-lg border border-surface-border px-3 text-xs text-foreground/70 disabled:opacity-40"
              >
                Load
              </button>
            </div>
            <div className="mt-4 rounded-xl border border-surface-border bg-surface/20 p-4">
              <label htmlFor="world-name" className="text-xs text-foreground/60">
                Save this preview
              </label>
              <div className="mt-2 flex gap-2">
                <input
                  id="world-name"
                  value={worldName}
                  onChange={(event) => setWorldName(event.target.value)}
                  maxLength={80}
                  className="w-full rounded-lg border border-surface-border bg-background px-3 py-2 text-sm"
                />
                <button
                  type="button"
                  onClick={() => void saveCurrent()}
                  disabled={!participant.trim() || !worldName.trim()}
                  className="min-h-9 shrink-0 rounded-lg border border-accent/40 bg-accent/10 px-3 text-xs text-foreground/80 disabled:opacity-40"
                >
                  Save
                </button>
              </div>
              <p className="mt-2 text-[11px] leading-5 text-foreground/60">
                Saves the current template, seed, and atmosphere. The specification stays local.
              </p>
            </div>

            <h3 className="mt-8 font-display text-xl text-foreground/90">
              Your worlds
            </h3>
            <div className="mt-2 flex flex-wrap items-center gap-3">
              <label
                className={`inline-flex min-h-9 cursor-pointer items-center rounded-lg border border-surface-border px-3 text-xs ${
                  participant.trim()
                    ? "text-foreground/70 hover:border-accent/40"
                    : "cursor-not-allowed text-foreground/60"
                }`}
              >
                Import world file
                <input
                  type="file"
                  accept="application/json,.json"
                  disabled={!participant.trim()}
                  className="sr-only"
                  onChange={(event) => {
                    const file = event.target.files?.[0];
                    event.target.value = "";
                    if (file) void importWorldFile(file);
                  }}
                />
              </label>
              <span className="text-[11px] text-foreground/60">
                A `.json` recipe regenerates on this machine; it contains no sessions or pseudonym.
              </span>
            </div>
            {saved !== null && saved.length > 0 ? (
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <label htmlFor="world-search" className="sr-only">
                  Search saved worlds
                </label>
                <input
                  id="world-search"
                  type="search"
                  value={worldQuery}
                  onChange={(event) => setWorldQuery(event.target.value)}
                  placeholder="Search name, template, time, or weather"
                  className="min-h-9 min-w-56 flex-1 rounded-lg border border-surface-border bg-background px-3 text-xs text-foreground/75"
                />
                <label htmlFor="world-sort" className="sr-only">
                  Sort saved worlds
                </label>
                <select
                  id="world-sort"
                  value={worldSort}
                  onChange={(event) => setWorldSort(event.target.value as WorldSort)}
                  className="min-h-9 rounded-lg border border-surface-border bg-background px-2 text-xs text-foreground/65"
                >
                  <option value="recent">Recently updated</option>
                  <option value="name">Name</option>
                </select>
                <span role="status" className="text-[11px] text-foreground/60">
                  {visibleWorlds.length} of {saved.length}
                </span>
              </div>
            ) : null}
            <div className="mt-4 space-y-2">
              {saved === null ? (
                <p className="text-xs leading-5 text-foreground/60">
                  Load a pseudonym to see worlds you saved and sessions that used a world.
                </p>
              ) : visibleWorlds.length ? (
                visibleWorlds.map((world) => (
                  <article
                    key={world.world_id}
                    className="rounded-xl border border-surface-border bg-surface/20 p-4"
                  >
                    <div className="flex items-start gap-3">
                      <div
                        className="mt-1 h-10 w-10 shrink-0 rounded-md border border-surface-border"
                        style={{
                          background: `linear-gradient(135deg, ${world.world.palette.slice(0, 3).join(", ")})`,
                        }}
                        aria-hidden="true"
                      />
                      <div className="min-w-0 flex-1">
                        {renaming === world.world_id ? (
                          <div className="flex gap-2">
                            <label htmlFor={`rename-${world.world_id}`} className="sr-only">
                              New world name
                            </label>
                            <input
                              id={`rename-${world.world_id}`}
                              value={renameValue}
                              onChange={(event) => setRenameValue(event.target.value)}
                              maxLength={80}
                              className="w-full rounded-md border border-surface-border bg-background px-2 py-1 text-sm"
                            />
                            <button
                              type="button"
                              onClick={() => void saveRename(world.world_id)}
                              className="rounded-md border border-accent/40 px-2 text-xs"
                            >
                              Save name
                            </button>
                          </div>
                        ) : (
                          <h3 className="truncate font-display text-lg">{world.name}</h3>
                        )}
                        <p className="text-[11px] text-foreground/60">
                          {world.template_id.replaceAll("_", " ")} · seed {world.seed} ·{" "}
                          {world.time_of_day} · {world.weather}
                        </p>
                        <div className="mt-1 flex flex-wrap gap-3 text-xs">
                          <Link
                            href={{
                              pathname: "/platform/simulator",
                              query: {
                                saved_world: world.world_id,
                                saved_name: world.name,
                                template: world.template_id,
                                seed: world.seed,
                                time: world.time_of_day,
                                weather: world.weather,
                              },
                            }}
                            className="text-accent underline-offset-4 hover:underline"
                          >
                            Rehearse
                          </Link>
                          <button
                            type="button"
                            onClick={() => {
                              setRenaming(world.world_id);
                              setRenameValue(world.name);
                            }}
                            className="text-foreground/55 underline-offset-4 hover:text-foreground hover:underline"
                          >
                            Rename
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setEditing(world.world_id);
                              setEditTime(world.time_of_day);
                              setEditWeather(world.weather);
                            }}
                            className="text-foreground/55 underline-offset-4 hover:text-foreground hover:underline"
                          >
                            Edit atmosphere
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setEditing(null);
                              setEditingProps(world.world_id);
                              setEditProps(
                                world.world.objects
                                  .filter(
                                    (obj) =>
                                      (obj as typeof obj & { authored?: boolean }).authored,
                                  )
                                  .map((obj) => ({
                                    object_id: obj.object_id,
                                    kind: obj.kind,
                                    label: obj.label,
                                    x: obj.position[0],
                                    y: obj.position[1],
                                    z: obj.position[2],
                                    rotation_deg: obj.rotation_deg ?? 0,
                                    scale: obj.scale ?? 1,
                                    interaction: obj.interaction ?? "",
                                  })),
                              );
                            }}
                            className="text-foreground/55 underline-offset-4 hover:text-foreground hover:underline"
                          >
                            Edit props
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setBranching(world.world_id);
                              setBranchName(`${world.name} variant`);
                              setBranchTime(world.time_of_day);
                              setBranchWeather(world.weather);
                            }}
                            className="text-foreground/55 underline-offset-4 hover:text-foreground hover:underline"
                          >
                            Variant
                          </button>
                          <button
                            type="button"
                            onClick={() => void exportWorld(world)}
                            className="text-foreground/55 underline-offset-4 hover:text-foreground hover:underline"
                          >
                            Export
                          </button>
                          <button
                            type="button"
                            onClick={() => void toggleHistory(world.world_id)}
                            className="text-foreground/55 underline-offset-4 hover:text-foreground hover:underline"
                          >
                            History
                          </button>
                          <button
                            type="button"
                            onClick={() => void removeSaved(world.world_id, world.name)}
                            className="text-danger/70 underline-offset-4 hover:text-danger hover:underline"
                          >
                            Delete
                          </button>
                        </div>
                        {world.parent_world_id ? (
                          <p className="mt-2 text-[11px] text-foreground/60">
                            Variant of another saved world. The parent is unchanged.
                          </p>
                        ) : null}
                        {historyFor === world.world_id ? (
                          <div className="mt-3 rounded-lg border border-accent/25 bg-accent/5 p-3">
                            <p className="text-[11px] leading-5 text-foreground/55">
                              Append-only revisions. Restoring copies an earlier atmosphere and props
                              into a new revision; history is never rewritten.
                            </p>
                            {revisionHistory?.world_id === world.world_id ? (
                              <>\r\n                              <ul className="mt-2 space-y-1.5">
                                {revisionHistory.revisions.map((item) => (
                                  <li
                                    key={`${world.world_id}-r${item.revision}`}
                                    className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-foreground/60"
                                  >
                                    <span>
                                      r{item.revision} · {item.source} · {item.time_of_day}/
                                      {item.weather} · {item.authored_props} authored ·{" "}
                                      {item.created_at.slice(0, 19)}
                                    </span>
                                    <span className="flex gap-1">
                                      {item.revision > 1 ? (
                                        <button
                                          type="button"
                                          onClick={() =>
                                            void compareRevision(world.world_id, item.revision)
                                          }
                                          disabled={busy || !participant.trim()}
                                          className="rounded-md border border-surface-border px-2 py-1 text-[11px] disabled:opacity-40"
                                        >
                                          Compare r{item.revision - 1}→r{item.revision}
                                        </button>
                                      ) : null}
                                      <button
                                        type="button"
                                        onClick={() => void restoreRevision(world.world_id, item.revision)}
                                        disabled={busy || !participant.trim()}
                                        className="rounded-md border border-surface-border px-2 py-1 text-[11px] disabled:opacity-40"
                                      >
                                        Restore r{item.revision}
                                      </button>
                                    </span>
                                  </li>
                                ))}
                              </ul>
                            {comparison && comparison.from.world_id === world.world_id ? (
                              <div className="mt-3 rounded-lg border border-surface-border bg-background/40 p-3 text-[11px] leading-5 text-foreground/55">
                                <p className="font-mono text-[10px] uppercase tracking-wider text-foreground/60">
                                  r{comparison.from.revision}→r{comparison.to.revision}
                                  {comparison.cross_world ? " · cross-world" : ""}
                                </p>
                                <p className="mt-1">
                                  {comparison.diff.changed ? "Changes recorded." : "No structural differences."}{" "}
                                  {comparison.diff.before_object_count}→
                                  {comparison.diff.after_object_count} objects ·{" "}
                                  {comparison.diff.unchanged_objects} unchanged
                                </p>
                                {comparison.diff.metadata_changes.length ? (
                                  <p className="mt-1">
                                    Fields:{" "}
                                    {comparison.diff.metadata_changes
                                      .map(
                                        (change) =>
                                          `${change.field} ${String(change.before)}→${String(change.after)}`,
                                      )
                                      .join(" · ")}
                                  </p>
                                ) : null}
                                {comparison.diff.added.length ? (
                                  <p className="mt-1">
                                    Added: {comparison.diff.added.map((item) => item.label).join(", ")}
                                  </p>
                                ) : null}
                                {comparison.diff.removed.length ? (
                                  <p className="mt-1">
                                    Removed: {comparison.diff.removed.map((item) => item.label).join(", ")}
                                  </p>
                                ) : null}
                                {comparison.diff.modified.length ? (
                                  <p className="mt-1">
                                    Modified:{" "}
                                    {comparison.diff.modified
                                      .map((item) => `${item.label ?? item.object_id} (${item.changes.map((change) => change.field).join(", ")})`)
                                      .join(" · ")}
                                  </p>
                                ) : null}
                                <p className="mt-2 text-foreground/60">{comparison.diff.note}</p>
                              </div>
                            ) : null}
                              </>
                            ) : (
                              <p className="mt-2 text-[11px] text-foreground/60">
                                Loading revisions…
                              </p>
                            )}
                          </div>
                        ) : null}
                        {editing === world.world_id ? (
                          <div className="mt-3 rounded-lg border border-accent/25 bg-accent/5 p-3">
                            <p className="text-[11px] leading-5 text-foreground/55">
                              Updates this record in place. Template, seed, and object positions stay
                              the same; only the atmosphere changes.
                            </p>
                            <div className="mt-2 grid gap-2 sm:grid-cols-2">
                              <label className="text-[11px] text-foreground/55">
                                Time
                                <select
                                  aria-label="Edit time"
                                  value={editTime}
                                  onChange={(event) => setEditTime(event.target.value)}
                                  className="mt-1 w-full rounded-md border border-surface-border bg-background px-2 py-1 text-sm"
                                >
                                  {TIMES.map((item) => (
                                    <option key={item} value={item}>
                                      {item}
                                    </option>
                                  ))}
                                </select>
                              </label>
                              <label className="text-[11px] text-foreground/55">
                                Weather
                                <select
                                  aria-label="Edit weather"
                                  value={editWeather}
                                  onChange={(event) => setEditWeather(event.target.value)}
                                  className="mt-1 w-full rounded-md border border-surface-border bg-background px-2 py-1 text-sm"
                                >
                                  {WEATHER.map((item) => (
                                    <option key={item} value={item}>
                                      {item}
                                    </option>
                                  ))}
                                </select>
                              </label>
                            </div>
                            <div className="mt-2 flex gap-2">
                              <button
                                type="button"
                                onClick={() => void saveAtmosphere(world.world_id)}
                                disabled={!participant.trim()}
                                className="rounded-md border border-accent/40 px-2 py-1 text-xs disabled:opacity-40"
                              >
                                Save atmosphere
                              </button>
                              <button
                                type="button"
                                onClick={() => setEditing(null)}
                                className="rounded-md border border-surface-border px-2 py-1 text-xs"
                              >
                                Cancel
                              </button>
                            </div>
                          </div>
                        ) : null}
                        {editingProps === world.world_id ? (
                          <div className="mt-3 rounded-lg border border-accent/25 bg-accent/5 p-3">
                            <p className="text-[11px] leading-5 text-foreground/55">
                              Replaces the authored props on this record. Generated architecture, seed,
                              time, and weather stay unchanged. Base objects are never removed.
                            </p>
                            <div className="mt-2 space-y-2">
                              {editProps.map((prop, index) => (
                                <div
                                  key={`${world.world_id}-prop-${index}`}
                                  className="grid gap-2 rounded-md border border-surface-border/70 p-2 sm:grid-cols-[1.2fr_1.6fr_0.7fr_0.7fr_0.7fr_0.7fr_auto]"
                                >
                                  <label className="text-[10px] text-foreground/60">
                                    Kind
                                    <select
                                      aria-label={`Edit prop ${index + 1} kind`}
                                      value={prop.kind}
                                      onChange={(event) =>
                                        setEditProps((current) =>
                                          current.map((item, itemIndex) =>
                                            itemIndex === index
                                              ? { ...item, kind: event.target.value }
                                              : item,
                                          ),
                                        )
                                      }
                                      className="mt-1 w-full rounded-md border border-surface-border bg-background px-1.5 py-1 text-xs"
                                    >
                                      {PROP_KINDS.map((kind) => (
                                        <option key={kind} value={kind}>
                                          {kind}
                                        </option>
                                      ))}
                                    </select>
                                  </label>
                                  <label className="text-[10px] text-foreground/60">
                                    Label
                                    <input
                                      aria-label={`Edit prop ${index + 1} label`}
                                      value={prop.label}
                                      maxLength={40}
                                      onChange={(event) =>
                                        setEditProps((current) =>
                                          current.map((item, itemIndex) =>
                                            itemIndex === index
                                              ? { ...item, label: event.target.value }
                                              : item,
                                          ),
                                        )
                                      }
                                      className="mt-1 w-full rounded-md border border-surface-border bg-background px-1.5 py-1 text-xs"
                                    />
                                  </label>
                                  <label className="text-[10px] text-foreground/60">
                                    X
                                    <input
                                      aria-label={`Edit prop ${index + 1} X`}
                                      type="number"
                                      step="0.1"
                                      min={-8}
                                      max={8}
                                      value={prop.x}
                                      onChange={(event) =>
                                        setEditProps((current) =>
                                          current.map((item, itemIndex) =>
                                            itemIndex === index
                                              ? { ...item, x: Number(event.target.value) }
                                              : item,
                                          ),
                                        )
                                      }
                                      className="mt-1 w-full rounded-md border border-surface-border bg-background px-1.5 py-1 text-xs"
                                    />
                                  </label>
                                  <label className="text-[10px] text-foreground/60">
                                    Z
                                    <input
                                      aria-label={`Edit prop ${index + 1} Z`}
                                      type="number"
                                      step="0.1"
                                      min={-8}
                                      max={8}
                                      value={prop.z}
                                      onChange={(event) =>
                                        setEditProps((current) =>
                                          current.map((item, itemIndex) =>
                                            itemIndex === index
                                              ? { ...item, z: Number(event.target.value) }
                                              : item,
                                          ),
                                        )
                                      }
                                      className="mt-1 w-full rounded-md border border-surface-border bg-background px-1.5 py-1 text-xs"
                                    />
                                  </label>
                                  <label className="text-[10px] text-foreground/60">
                                    Rotation°
                                    <input
                                      aria-label={`Edit prop ${index + 1} rotation`}
                                      type="number"
                                      step="1"
                                      min={-180}
                                      max={180}
                                      value={prop.rotation_deg}
                                      onChange={(event) =>
                                        setEditProps((current) =>
                                          current.map((item, itemIndex) =>
                                            itemIndex === index
                                              ? {
                                                  ...item,
                                                  rotation_deg: Number(event.target.value),
                                                }
                                              : item,
                                          ),
                                        )
                                      }
                                      className="mt-1 w-full rounded-md border border-surface-border bg-background px-1.5 py-1 text-xs"
                                    />
                                  </label>
                                  <label className="text-[10px] text-foreground/60">
                                    Scale
                                    <input
                                      aria-label={`Edit prop ${index + 1} scale`}
                                      type="number"
                                      step="0.05"
                                      min={0.5}
                                      max={2.5}
                                      value={prop.scale}
                                      onChange={(event) =>
                                        setEditProps((current) =>
                                          current.map((item, itemIndex) =>
                                            itemIndex === index
                                              ? { ...item, scale: Number(event.target.value) }
                                              : item,
                                          ),
                                        )
                                      }
                                      className="mt-1 w-full rounded-md border border-surface-border bg-background px-1.5 py-1 text-xs"
                                    />
                                  </label>
                                  <label className="text-[10px] text-foreground/60 sm:col-span-7">
                                    Examination prompt (optional)
                                    <input
                                      aria-label={`Edit prop ${index + 1} prompt`}
                                      value={prop.interaction}
                                      maxLength={160}
                                      onChange={(event) =>
                                        setEditProps((current) =>
                                          current.map((item, itemIndex) =>
                                            itemIndex === index
                                              ? { ...item, interaction: event.target.value }
                                              : item,
                                          ),
                                        )
                                      }
                                      placeholder="Shown when you examine this object"
                                      className="mt-1 w-full rounded-md border border-surface-border bg-background px-1.5 py-1 text-xs placeholder:text-foreground/60"
                                    />
                                  </label>
                                  <button
                                    type="button"
                                    aria-label={`Remove prop ${index + 1}`}
                                    onClick={() =>
                                      setEditProps((current) =>
                                        current.filter((_, itemIndex) => itemIndex !== index),
                                      )
                                    }
                                    className="self-end rounded-md border border-surface-border px-2 py-1 text-xs text-danger/70"
                                  >
                                    Remove
                                  </button>
                                </div>
                              ))}
                              {editProps.length === 0 ? (
                                <p className="text-xs text-foreground/60">
                                  This world has no authored props. Add one to place a user-authored
                                  object.
                                </p>
                              ) : null}
                            </div>
                            <div className="mt-2 flex flex-wrap gap-2">
                              <button
                                type="button"
                                onClick={() =>
                                  setEditProps((current) =>
                                    current.length >= 8
                                      ? current
                                      : [
                                          ...current,
                                          {
                                            kind: "bench",
                                            label: "New prop",
                                            x: 0,
                                            y: 0,
                                            z: 0,
                                            rotation_deg: 0,
                                            scale: 1,
                                            interaction: "",
                                          },
                                        ],
                                  )
                                }
                                disabled={editProps.length >= 8}
                                className="rounded-md border border-surface-border px-2 py-1 text-xs disabled:opacity-40"
                              >
                                Add prop
                              </button>
                              <button
                                type="button"
                                onClick={() => void saveWorldProps(world.world_id)}
                                disabled={!participant.trim()}
                                className="rounded-md border border-accent/40 px-2 py-1 text-xs disabled:opacity-40"
                              >
                                Save props
                              </button>
                              <button
                                type="button"
                                onClick={() => setEditingProps(null)}
                                className="rounded-md border border-surface-border px-2 py-1 text-xs"
                              >
                                Cancel
                              </button>
                            </div>
                          </div>
                        ) : null}
                        {branching === world.world_id ? (
                          <div className="mt-3 rounded-lg border border-accent/25 bg-accent/5 p-3">
                            <p className="text-[11px] leading-5 text-foreground/55">
                              Keeps the template and seed; changes only atmosphere. Saves a new
                              record, so the original is never overwritten.
                            </p>
                            <div className="mt-2 grid gap-2 sm:grid-cols-3">
                              <label className="text-[11px] text-foreground/55">
                                Variant name
                                <input
                                  value={branchName}
                                  onChange={(event) => setBranchName(event.target.value)}
                                  maxLength={80}
                                  className="mt-1 w-full rounded-md border border-surface-border bg-background px-2 py-1 text-sm"
                                />
                              </label>
                              <label className="text-[11px] text-foreground/55">
                                Time
                                <select
                                  aria-label="Variant time"
                                  value={branchTime}
                                  onChange={(event) => setBranchTime(event.target.value)}
                                  className="mt-1 w-full rounded-md border border-surface-border bg-background px-2 py-1 text-sm"
                                >
                                  {TIMES.map((item) => (
                                    <option key={item} value={item}>
                                      {item}
                                    </option>
                                  ))}
                                </select>
                              </label>
                              <label className="text-[11px] text-foreground/55">
                                Weather
                                <select
                                  aria-label="Variant weather"
                                  value={branchWeather}
                                  onChange={(event) => setBranchWeather(event.target.value)}
                                  className="mt-1 w-full rounded-md border border-surface-border bg-background px-2 py-1 text-sm"
                                >
                                  {WEATHER.map((item) => (
                                    <option key={item} value={item}>
                                      {item}
                                    </option>
                                  ))}
                                </select>
                              </label>
                            </div>
                            <div className="mt-2 flex gap-2">
                              <button
                                type="button"
                                onClick={() => void saveBranch(world.world_id)}
                                disabled={!branchName.trim()}
                                className="rounded-md border border-accent/40 px-2 py-1 text-xs disabled:opacity-40"
                              >
                                Save variant
                              </button>
                              <button
                                type="button"
                                onClick={() => setBranching(null)}
                                className="rounded-md border border-surface-border px-2 py-1 text-xs"
                              >
                                Cancel
                              </button>
                            </div>
                          </div>
                        ) : null}
                      </div>
                    </div>
                  </article>
                ))
              ) : (
                <p className="text-xs text-foreground/60">
                  {saved.length === 0
                    ? "No saved worlds for this pseudonym."
                    : "No saved worlds match this search."}
                </p>
              )}
            </div>

            <h3 className="mt-8 font-display text-xl text-foreground/80">Session world history</h3>
            <p className="mt-1 text-xs text-foreground/60">Worlds persist with their sessions.</p>
            <div className="mt-3 space-y-2">
              {library === null ? (
                <p className="text-xs text-foreground/60">
                  Session worlds appear after you load a pseudonym.
                </p>
              ) : library.length ? (
                library.map((item) => (
                  <article
                    key={item.session_id}
                    className="rounded-lg border border-surface-border/70 p-3"
                  >
                    <div className="flex items-start gap-3">
                      <div
                        className="mt-1 h-8 w-8 shrink-0 rounded-md border border-surface-border"
                        style={{
                          background: `linear-gradient(135deg, ${item.world.palette.slice(0, 3).join(", ")})`,
                        }}
                        aria-hidden="true"
                      />
                      <div className="min-w-0">
                        <h4 className="truncate text-sm">{item.world.name}</h4>
                        <p className="text-[11px] text-foreground/60">
                          seed {item.world.seed} · {item.world.time_of_day} · {item.world.weather}
                        </p>
                        <Link
                          href={`/platform/session/${item.session_id}`}
                          className="mt-1 inline-block text-xs text-accent underline-offset-4 hover:underline"
                        >
                          Open session
                        </Link>
                      </div>
                    </div>
                  </article>
                ))
              ) : (
                <p className="text-xs text-foreground/60">
                  No session used a world for this pseudonym.
                </p>
              )}
            </div>
          </section>
        </div>
      </div>
    </AppShell>
  );
}
