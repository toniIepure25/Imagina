# IMAGINA Platform Transformation — Final Report

**Date:** 2026-12-02 (updated through round 96)
**Scope:** first unified product vertical slice (HYPERION / EIDOLON / HYPNOS)
**Claim ceiling:** `L1_BEHAVIORAL_ASSISTED`
**Repository:** `D:\ComputaCenter\Imagina`, branch `main`, uncommitted working tree

> **Historical Phase I snapshot.** This report records the state through round 96 (migration head 38,
> 1,347 backend and 180 frontend tests). It is retained for provenance and is superseded by the
> Phase II evidence package in [`docs/phase2/MASTER_VALIDATION_REPORT.md`](../phase2/MASTER_VALIDATION_REPORT.md).

---

## 1. Executive summary

IMAGINA was a collection of strong but separate research surfaces: a legacy closed-loop demo, an
ANIMUS scene studio, a procedural world lab, and a scientific registry that carefully limited claims.
A user could inspect the pieces but could not have one coherent preparation experience.

This session delivered that experience. The repository now has a working, local-first platform
session that combines:

- **HYPERION** — seven deterministic behavioural exercise families, server-held answers, confidence,
  and a coverage-first adaptive policy;
- **EIDOLON** — four seeded procedural worlds, a local saved-world library with user naming and
  deletion, and three scripted rehearsal scenarios with stage
  decisions and provenance;
- **HYPNOS** — three consent-gated, non-clinical preparation protocols, an authoring composer for
  immutable locally validated protocols, pause/resume/stop controls, and experimental/clinical
  protocols disabled.

The flagship **public-speaking rehearsal** runs from goal and consent through baseline, preparation,
a five-stage presentation hall, adaptive practice, separate reflection, and a delayed follow-up. It
is persisted in a new `platform_*` schema and readable through a per-dimension progress view that
explicitly refuses a composite score.

Verification is real, not aspirational: the quick merge gate passes **1,347 backend and 180 frontend
tests** (migration head 38), the production frontend builds, and Playwright completes the flagship
flow in **Chromium and WebKit** with zero console errors. That flow includes APIT trials linked to the
flagship session, trial CSV and signed manifest downloads, an AES-256-GCM encrypted export that the
offline Python decryptor opens, N-of-1 attach/detach, session export, and deletion. The same rounds
add an automated accessibility/mobile baseline and a CycloneDX SBOM with optional signed release
provenance. The claim ceiling is unchanged.

Nothing scientific or commercial was upgraded. There is no human study, no validation, no expert
hypnosis review, no customer, and no revenue. The platform is an honest engineering instrument, not
evidence that imagination training works.

---

## 2. Capability transformation matrix

Full matrix: [`CAPABILITY_MATRIX.md`](CAPABILITY_MATRIX.md). Condensed:

| Capability | Before | After | Engineering | Scientific | Commercial |
| --- | --- | --- | --- | --- | --- |
| Unified session | Three disconnected surfaces | One persisted lifecycle across three engines | E3 | S0 | C0 |
| Flagship rehearsal | None | Baseline → preparation → world → practice → reflection → follow-up | E3 | S0 | C0 |
| Behavioural training | Legacy proxy demo + ANIMUS tasks | Seven deterministic, server-scored families + adaptive difficulty | E3 | S0 | C0 |
| Personalization | Legacy staircase | Coverage-first policy over goal dimensions; no engagement term | E2 | S0 | C0 |
| Progress | Composite dashboards | Separate dimensions, intervals, Brier, `composite: null` | E3 | S0 | C0 |
| N-of-1 design | Unlinked registration records | Fixed alternating plan; completed sessions attach in planned order; descriptive paired median and bootstrap interval | E3 | S0 | C0 |
| APIT export | Aggregate assessments only | Raw trial rows, deterministic trials CSV, assessment-linked session retention checks, and optional trial-level session provenance; answer keys excluded | E3 | S0 | C0 |
| Portable export encryption | Plain JSON exports | Browser AES-256-GCM + PBKDF2 envelope and offline Python decryptor; database at rest remains unencrypted | E3 | S0 | C0 |
| Release provenance | No dependency inventory | CycloneDX SBOM and optional signed manifest with offline verification; no CVE scan, licence review, or trusted identity | E3 | S0 | C0 |
| Immersive world | Separate scene lab | Four seeded procedural specs with palette/objects/provenance, saved-world library, and up to eight user-positioned authored props with yaw rotation, uniform scale, rotated collision footprints, and optional examination prompts | E3 | S0 | C0 |
| Mental preparation | None unified | Three non-clinical protocols, consent, stop control, disabled clinical set | E2 | S0 | C0 |
| Claim governance in product | Registry + docs | Capability endpoint, UI boundary notes, ceiling badge, prohibited list | E3 | S0 | C0 |
| Neural / diffusion / TTS | Research stubs | Offline **replay-only** sensor-window import with quality labels; live devices, decoders, diffusion, and TTS remain unavailable in platform; not faked | E2 | S0 | C0 |

Readiness scale: E3 = implemented + automated tests + real-browser exercise; E2 = implemented/unit
tested, not independently used; E0 = absent. S0/C0 = no scientific/commercial evidence.

---

## 3. Implementation details

### Backend

New package `backend/app/core/platform/`:

- `contracts.py` — session phases, enums, consent/observation/trial models, workflow dataclasses.
- `workflows.py` — `public_speaking_rehearsal`, `imagination_training`, `guided_preparation`,
  `world_exploration`; ordered phase specs with engine ownership and config.
- `tasks.py` — `rotation-v1`, `navigation-v1`, `scene-recall-v1`, `source-attribution-v1`,
  `sequence-order-v1`; seeded generation, server-only answers, deterministic scoring.
- `adaptive.py` — `adaptive-v1`: two-observation coverage floor, goal-weighted uncertainty
  selection, difficulty update, Beta posterior progress with 95% intervals and Brier score.
- `eidolon.py` — procedural world generator, four templates, three scenarios, provider registry
  (`procedural-local` available; diffusion/TTS unavailable; remote disabled).
- `hypnos.py` — enabled `calm-baseline-v1`, `guided-scene-v1`, `rehearsal-v1`; disabled
  `hypnosis-research-v1`, `clinical-hypnosis-v1`; prohibited-pattern scan.
- `store.py` — SQLite persistence and an atomic append-only event sequence.
- `service.py` — orchestration, consent validation, phase guards, trial loop, observations,
  follow-ups, progress, capability/catalog responses.

New API router `backend/app/api/platform.py` at `/api/platform` with lifecycle, trials, reflection,
observations, stage/step progress, follow-ups, progress, per-session JSON export and deletion, and
the APIT research endpoints. Typed errors return `{"detail": {"code", "message"}, "path"}`.

Migration `v022_platform_sessions` adds `platform_sessions`, `platform_events`,
`platform_observations`, `platform_trials` (phase-scoped), and `platform_followups`, plus indexes.
Additive migration `v023_platform_apit` adds balanced-block APIT enrollment and assessment tables.
Additive `v024_platform_apit_trials` adds server-scored stage trials whose answer keys never leave
the backend. Additive `v038_apit_trial_session` adds an optional indexed trial session link (schema
head 38).
The session stays `active` while a follow-up is open and becomes `completed` only when the
follow-up is completed or the workflow ends without one.

The APIT module (`backend/app/core/platform/apit.py`) defines three implemented conditions in
permuted blocks, five stages, separated practice and held-out stimulus ranges, a mandatory transfer
exercise, a three-trial server-scored runner per stage, and an analysis-ready export with no effect
estimate. `apit-v2.2` assigns only three conditions with implemented procedures: fixed scene
presentation, adaptive-difficulty scene presentation, and an active navigation control. Block orders
are system-random and persisted before the block opens, replacing the earlier derivable order.
Practice stages are condition-aware; supported reconstruction shows the scene, independent
reconstruction hides it before responding, and interactive/imagery conditions are listed as not
offered. Retention is server-gated until 24 hours after independent reconstruction. A local
pre-analysis registration binds the declared contrast, missing-data rule, and multiplicity stance to
the canonical protocol digest before data; it is explicitly not external preregistration. Exports
carry a content digest, the realized block orders, and a manifest with protocol/registration
digests; this detects changes, not authorship. An explicit local Ed25519 key can sign that manifest,
and `scripts/verify_signed_export.py` verifies it offline; the key is self-generated and is not a
trusted identity or timestamp. A synthetic recovery check exercises the production
estimator under a toy generative model; it is a code-path check, not a power analysis or evidence.
Analysis reports paired baseline→transfer changes and a secondary baseline-adjusted contrast when
eligible, both explicitly exploratory and not causal. A registered plan may declare a planned
complete sample per arm and interim looks; analysis reports descriptive sample position and maturity
but does not implement alpha spending or stopping boundaries. Analysis can be filtered to one protocol
version so incompatible stage mechanics are not pooled. These are experimental scaffolds,
not findings. The design, analysis plan, and governance gates are
specified in [`APIT.md`](APIT.md).

Data controls add a browser-side AES-256-GCM/PBKDF2 encrypted export, an offline
`scripts/decrypt_export.py`, and a real `cryptography` dependency declaration. Release tooling adds
`scripts/generate_sbom.py` (CycloneDX 1.5) and `scripts/release_manifest.py` (optional local
Ed25519 signature and offline verification), documented in [`RELEASE.md`](RELEASE.md). Neither
changes the database-at-rest posture.

### Frontend

- `frontend/lib/platformApi.ts` — typed client and local user pseudonym.
- `/platform` — product home: thesis, three engines, consent, workflow choice, start, resume.
- `/platform/session/[sessionId]` — phase runner with task-specific inputs for all seven exercise
  families, preparation steps, world stage, decisions, reflection, follow-up, and completion.
- `/platform/progress` — interval bars, sample counts, Brier, trend, completed retention checks,
  due follow-ups, no composite.
- `/platform/replay/{session}` — deterministic state timeline reconstructed from the append-only
  event log, with contiguity, digest, step-through controls, and unrecognized-event disclosure.
- `/platform/worlds` — seeded procedural world previews with atmosphere controls, explicit
  provider/audio limits, a user-named saved-world library with owner-checked rename and delete,
  atmosphere-only variants with parent lineage, a bounded browser WebGL walkthrough (drag-look,
  W/A/S/D, solid-prop collision), optional locally synthesized HRTF ambience, a per-pseudonym
  history of worlds persisted with sessions, saved walkthrough viewpoints, on-screen move/look pads,
  interactive object cues, in-place atmosphere editing, rehearsal stage timing, an optional breathing
  pacer, local narration voice/speed, registered N-of-1 design templates, searchable saved worlds,
  pre-assignment APIT expectancy, browser-local reduced-motion and larger-text preferences, portable
  versioned world bundles, a transparent spacing/rest plan, scripted character reactions with
  persistent dialogue history, a mental-folding transformation task, a block-transfer object task,
  APIT baseline/expectancy balance, and an objective held-out reconstruction at the delayed retention check.
- `/platform/lab` — exercise families, one-to-three user-selected goal dimensions, the adaptive
  policy explained, and a consent-gated baseline start.
- `/platform/progress` — per-pseudonym session history, separate dimension estimates with 95%
  intervals, trend and Brier where available, completed delayed checks as self-report, retention
checks due, and no composite score.
- `/platform/simulator` — built-in and user-authored scenarios, stage authoring with optional
  decision points, local persistence, and a consent-gated session start.
- `/platform/preparation` — protocol catalogue with enabled/gated classes, consent-gated session
  start, and the in-session optional device-speech narration controls.
- `/platform/research` — APIT protocol, balanced conditions, consent-gated pseudonymous
  enrollment, three-trial server-scored stage runner with an optional platform-session provenance
  link, analysis-ready JSON/trial-CSV export, an analysis-readiness check that suppresses effects
  below three transfer scores per primary arm, and phrase-confirmed withdrawal of a participant’s
  APIT rows.
- `/platform/settings` — local data inventory, full JSON export with answer keys withheld, a
  trial-level CSV, a SHA-256 integrity check, a phrase-confirmed erase-all, and an encrypted portable
  export (AES-256-GCM/PBKDF2, passphrase never stored) with an offline decrypt command.
- `WorldStage.tsx` — renders the procedural specification as a top-down stage, not a photoreal claim.
- Session completion offers JSON export, a sequence-checked audit trail with a SHA-256 digest, and
  cascading local deletion; `/platform/settings` adds a local record inventory, full export, and
  phrase-confirmed erase-all for platform tables.
- Settings shows the export SHA-256 manifest and the exact offline verification command after a
  bundle is downloaded. The digest normalizes numbers before hashing so a browser round-trip does
  not invalidate it.
- The Observatory has a replay surface: a deterministic state timeline built only from the event
  log, with sequence contiguity, digest, and explicit disclosure of unrecognized event types. It
  does not claim audiovisual reconstruction.
- EIDOLON has an Experience Studio surface: four seeded procedural templates, time-of-day/weather
  controls, deterministic regeneration, honest provider/audio status, a saved-world library that is
  independent of sessions (create, rename, delete), a direct “Rehearse” path that starts a session
  from the saved specification, and a separate session world history.
- HYPERION has a dedicated Imagination Lab: exercise families, one to three user-selected goal
  dimensions, and a hard difficulty ceiling (gentle/balanced/challenge) persisted into the session.
  The goal and ceiling are validated, exposed in the snapshot, and used by the adaptive policy;
  coverage still precedes goal fit.
- Personal progress is a real surface: per-pseudonym history, separate dimension estimates,
  intervals, trend, Brier, and due retention checks. No composite score is shown.
- EIDOLON scenarios can be user-authored: two to six ordered stages, optional two-option decision
  points, an optional named scene partner with fixed option-specific lines, and a chosen procedural
  world. Authored scenarios persist locally, are labelled user-authored simulations, and resolve
  through the same stage runner as built-ins.
- HYPNOS protocols expose a catalogue at `/platform/preparation`; disabled classes are visible with
  their limitations and cannot start. Preparation steps offer optional device speech with
  pause/resume/stop and no autoplay; narration text stays local.
- Skip-to-content link, phase-heading focus on transitions, live regions for phase and trial
  results, named progress intervals, and reduced-motion support; `npm run test:a11y` verifies them.
- "Imagine" added as the first primary navigation entry.

### Deliberate non-implementations

No neural input, no mobile app, no auth, no cloud sync, no diffusion/TTS, no clinical protocol, and
no composite score. Each absence is visible in the capability matrix.

---

## 4. Demo and launch commands

```powershell
# Terminal 1 — backend (default local DB)
cd backend
python -m uvicorn app.main:app --reload --port 8000

# Terminal 2 — frontend
cd frontend
npm run dev
```

Open <http://localhost:3000/platform>.

Disposable demo database:

```powershell
$env:IMAGINA_DB_PATH = "D:\ComputaCenter\Imagina\.pytest_tmp2\platform_demo.db"
cd backend
python -m uvicorn app.main:app --port 8000
```

Full walkthrough, talking points, and prohibited claims: [`DEMO.md`](DEMO.md).

---

## 5. Verification evidence

| Check | Command | Result |
| --- | --- | --- |
| Platform backend tests | `pytest test_platform.py test_platform_apit.py test_platform_world_bundles.py` | **103 passed** |
| N-of-1 backend tests | `pytest test_platform_protocols.py` | **12 passed**; registration, fixed-order attach, owner/completion/dimension rejection, duplicate rejection, latest-only detach, descriptive summary, API contracts, cascade erasure, export |
| APIT backend tests | `pytest test_platform_apit.py` | **28 passed**; randomization, retention gate, trial runner, analysis plan, trial JSON/CSV export, assessment- and trial-level session joins, answer-key exclusion, manifest counts, stable digest |
| Encrypted export tests | `pytest test_encrypted_export.py`; `vitest encryptedExport.test.ts` | **3 + 3 passed**; browser round trip/tamper/short passphrase and Python envelope validation/CLI; Chromium download decrypted by `scripts/decrypt_export.py` to a valid export |
| Release provenance tests | `pytest test_release_sbom.py test_release_manifest.py` | **4 + 3 passed**; CycloneDX 1.5 coverage/reproducibility, missing dependency failure, Ed25519 sign/verify, tamper and SBOM-digest mismatch, CLI round trip |
| Backend lint | `ruff check` on all new/changed backend files | **clean** |
| TypeScript | `tsc --noEmit --incremental false` | **clean** |
| ESLint | repository-wide | **clean, 0 warnings** |
| Production build | `npm run build` | **compiled successfully**, 45 routes |
| Browser E2E | `node scripts/e2e-platform.mjs` (`IMAGINA_BROWSER=chromium\|firefox\|webkit`) | **passed in Chromium and WebKit this round**; flagship full flow, world revision comparison, signed APIT manifest, APIT trial CSV, encrypted export, N-of-1 attach/detach, exports, and delete; **0 console errors** |
| Accessibility smoke | `node scripts/a11y-platform.mjs` (`IMAGINA_BROWSER=…`) | **passed in all three**; 11 pages, skip link, reduced motion, 0 console errors; WebKit reports `skip_link_tab_stop: false` by browser policy |
| Docs links | `python scripts/check_docs_links.py` | **158 files OK** |
| Public claims | `python scripts/audit_public_claims.py` | **0 affirmative prohibited phrases** |
| Quick verify | `python scripts/verify.py --quick` | **9 passed, 0 failed, 1 skipped (docker)**, 1,347 backend + 180 frontend tests / 1,110.0s backend, migration head 38 |
| Phase CSV summary | `GET /sessions/{id}/export/phases.csv`, browser E2E | **passed**; descriptive phase rows, `X-Row-Count`, 404 for unknown sessions, no answer keys; downloaded in Chromium and WebKit |
| Signed export guidance | flagship E2E | **passed** in Chromium and WebKit; Ed25519 bundle, 16-hex fingerprint, offline command, and integrity-only wording rendered; **0 console errors** |
| Mobile viewport | `node scripts/mobile-platform.mjs` | **passed**; 11 pages, 390 px in Chromium/Firefox/WebKit and 320 px in Chromium/WebKit, no horizontal overflow, 0 console errors |
| WebKit prefetch diagnosis | 5 clean-room WebKit E2E repetitions with a fresh DB each | **5 passed, 0 fatal console errors** after classifying only canceled same-origin `_rsc` prefetches; all other console/page errors still fail the run |
| Authored-prop geometry | focused backend suites, walkthrough vitest, Chromium/WebKit E2E | **passed**; ±180° yaw and 0.5–2.5× scale validated, persisted through edit/export/import and history diff; rotated collision extents covered by 10 unit tests; 0 browser console errors |
| Authored examination prompt | focused backend suites, inspector component tests, Chromium/WebKit E2E | **passed**; ≤160-character prompt normalised, persisted, diffed, exported/imported, and displayed in the inspector; fallback cue covered by component tests; 0 browser console errors |

The first full `verify.py --quick` run (round 1) was **8 passed, 1 failed, 1 skipped (docker)**.
The failure was four hardcoded pre-v022 schema assertions; after updating them the rerun passed
**9 passed, 0 failed, 1 skipped**, with 1,247+ backend tests. Round 2 added migration v023 and the
APIT scaffold; the focused suites passed 30/30 and the repository-wide rerun passed all 9 executable
checks (backend gauntlet: 1,253 tests, 673.8s). Round 3 adds v024 and the server-scored stage runner;
the focused suites pass 31/31 and that rerun passed **9/9 executable checks** (backend gauntlet:
1,253 tests, 699.6s). Round 4 adds the accessibility baseline and local data controls; that rerun
passed **9/9 executable checks** (1,253 tests, 711.3s). Round 5 adds the session audit trail; that
rerun passed **9/9 executable checks** (1,253 tests, 769.0s). Round 7 adds the preparation studio;
that rerun passed **9/9 executable checks** (1,253 tests, 754.3s). Round 8 adds authored scenarios;
that rerun passed **9/9 executable checks** (1,253 tests, 535.0s). Round 9 adds the personal
progress surface; that rerun passed **9/9 executable checks** (1,253 tests, 750.0s). Round 10 adds
the goal-conditioned lab; that rerun passed **9/9 executable checks** (1,253 tests, 520.9s). Round 11
adds the world studio; that rerun passed **9/9 executable checks** (1,253 tests, 512.5s). Round 12
adds the difficulty ceiling; that rerun passed **9/9 executable checks** (1,254 tests, 509.2s).
Round 13 adds event replay; that rerun passed **9/9 executable checks** (1,255 tests, 515.9s).
Round 14 adds export integrity; the final rerun passed **9/9 executable checks** (1,255 tests,
837.6s; slower because local servers were running), plus the ten-page browser accessibility smoke.
Round 15 adds migration v026 and the saved-world library; focused suites pass **35/35**, and the
repository rerun passed **9/9 executable checks** (1,257 tests, 722.7s). Round 16 links “Rehearse”
to the exact saved world; focused suites remain **35/35**. The first rerun exposed an ESLint
set-state-in-effect error in the simulator, fixed by moving URL parsing into the async load; the
final rerun passed **9/9 executable checks** (1,257 tests, 785.9s). Round 17 adds the gated APIT
analysis-readiness check; focused suites pass **37/37**, and the rerun passed **9/9 executable
checks** (1,257 tests, 733.6s). Round 18 adds APIT withdrawal and puts the APIT suite into the
repository gate; focused suites pass **40/40**, and the final rerun passed **9/9 executable checks**
(**1,267** tests, 864.2s). Round 19 surfaces completed delayed checks in progress and reruns the
gate: **9/9 executable checks** (1,267 tests, 874.9s). Round 20 adds world variants and owner checks;
the first gate run caught a hard-coded schema version in the Studio integrity test, which now asserts
the head version. Final gate: **9/9 executable checks** (1,267 tests, 759.5s). Round 21 adds the
browser walkthrough and reruns the gate: **9/9 executable checks** (1,267 tests, 734.6s). Round 22 adds
solid-prop collision and three collision unit tests; final gate: **9/9 executable checks**
(1,267 tests, 759.8s). Round 23 adds locally synthesized positioned ambience; final gate: **9/9
executable checks** (1,267 tests, 735.5s). Round 24 adds owner-scoped authored-scenario deletion;
final gate: **9/9 executable checks** (1,268 tests, 714.5s). Round 25 adds per-pseudonym erasure; final gate: **9/9
executable checks** (1,269 tests, 767.8s). Round 26 adds an objective held-out retention reconstruction;
final gate: **9/9 executable checks** (1,269 tests, 744.1s). Round 27 adds saved walkthrough
viewpoints; final gate: **9/9 executable checks** (1,269 tests, 759.0s). Round 28 adds on-screen
walkthrough controls; final gate: **9/9 executable checks** (1,269 tests, 749.2s). Round 29 adds
interactive object cues; final gate: **9/9 executable checks** (1,269 tests, 769.4s). Round 30 adds
in-place atmosphere editing; final gate: **9/9 executable checks** (1,269 tests, 784.9s). Round 31 adds
rehearsal stage timing; final gate: **9/9 executable checks** (1,269 tests, 771.3s). Round 32 adds an
optional breathing pacer; final gate: **9/9 executable checks** (1,269 tests, 807.1s). Round 33 adds
local narration voice and speed; final gate: **9/9 executable checks** (1,269 tests, 744.5s). Round 34 adds
registered N-of-1 design templates; final gate: **9/9 executable checks** (1,278 tests, 735.5s). Round 35 adds
saved-world search and sort; final gate: **9/9 executable checks** (1,282 tests, 730.1s). Round 36 adds
pre-assignment APIT expectancy; final gate: **9/9 executable checks** (1,283 tests, 722.5s). Round 37 adds
browser-local motion and text preferences; final gate: **9/9 executable checks** (1,287 tests,
813.6s). Round 38 removes frontend dead code and fixes inert auto-poll and no-op catches; final gate:
**9/9 executable checks** (1,287 tests, 737.4s), **ESLint 0 warnings**. Round 38 finishes with two
auto-poll hook tests; final gate: **9/9 executable checks** (1,289 tests, 723.2s). Round 39 adds portable
world bundles; final gate: **9/9 executable checks** (1,301 tests, 583.9s). Round 40 adds the
transparent spacing/rest plan; final gate: **9/9 executable checks** (1,306 tests, 768.5s). Round 41
adds scripted character reactions; final gate: **9/9 executable checks** (1,306 tests, 764.4s). Round 42
adds the mental-folding task; final gate: **9/9 executable checks** (1,307 tests, 752.9s). Round 43 adds
APIT baseline/expectancy balance; final gate: **9/9 executable checks** (1,308 tests, 731.9s). Round 44
adds authored scene partners; final gate: **9/9 executable checks** (1,309 tests, 821.3s). Round 45 adds
the block-transfer task; final gate: **9/9 executable checks** (1,310 tests, 733.5s). Round 46 adds
protocol review attestations; final gate: **9/9 executable checks** (1,311 tests, 761.4s). Round 47 adds
parallel-form consistency; final gate: **9/9 executable checks** (1,312 tests, 563.6s). Round 48 adds
rehearsal scaffolding and other-path outcomes; final gate: **9/9 executable checks** (1,313 tests,
484.6s). Round 49 adds a home recommended-practice card with dimension deep links and one shared
dimension-label map; final gate: **9/9 executable checks** (1,313 tests, 492.8s). Round 50 makes APIT
condition delivery real: three implemented arms, condition-aware practice tasks, a deterministic
adaptive staircase, visible/hidden scaffold stages, navigation response support, and explicit
not-offered conditions. Final gate: **9/9 executable checks** (1,279 backend + 171 frontend tests,
491.4s backend). Round 51 binds a local analysis plan to the canonical protocol digest, rejects
duplicates and mismatches, exports registrations, and labels unregistered contrasts exploratory.
Final gate: **9/9 executable checks** (1,281 backend + 171 frontend tests, 621.3s backend). Round 52
adds a server-enforced 24-hour retention gate, bumps the protocol to `apit-v2.1`, and flags
mixed-version experiments. Final gate: **9/9 executable checks** (1,283 backend + 171 frontend tests,
723.9s backend). Round 53 adds export and manifest SHA-256 digests; the manifest is change detection,
not a signature. Final gate: **9/9 executable checks** (1,284 backend + 171 frontend tests,
782.1s backend). The isolated migration backup
test passes on both normal and Windows short paths; an earlier run had compared a resolved SQLite
path to an unresolved temp path.

Screenshots:

- [Home](assets/platform-home.png)
- [Research protocol](assets/platform-research.png)
- [Session runner](assets/platform-session.png)
- [Completed session](assets/platform-complete.png)
- [Data & privacy](assets/platform-settings.png)
- [Future simulator and scenario authoring](assets/platform-simulator.png)
- [Personal progress](assets/platform-progress.png)
- [Imagination lab](assets/platform-lab.png)
- [World library](assets/platform-worlds.png)
- [Mental preparation studio](assets/platform-preparation.png)

The screenshots were captured but not visually inspected by an image-capable reviewer in this
session; functional layout was verified by DOM assertions and build success, not aesthetic review.

---

## 6. Scientific integrity

- Claim ceiling unchanged: **`L1_BEHAVIORAL_ASSISTED`**. No registry gate was upgraded.
- No human participants, calibration, transfer test, retention study, or expert review exists.
- Progress reports separate dimensions with uncertainty and returns **no composite**. The adaptive
  policy has no engagement, streak, or dependency objective.
- HYPNOS states that it is **not hypnosis and not a treatment**; experimental and clinical protocols
  are disabled and raise `ProtocolDisabled`.
- EIDOLON states that the world is a **procedural specification**, not a reconstruction or a picture
  of the user's imagery.
- Neural capability is reported as **offline replay only**, not live recording or decoding. Bounded
  sensor windows can be imported with explicit `research_local`/`simulated` labels and receive a
  descriptive spread/flat/outlier summary; no device, decoder, or neuroadaptive loop is enabled, and
  no external generation provider is enabled.
- Observations carry explicit authorization labels; only self-report and behavioural sources are
  progress-bearing.
- APIT is described as infrastructure with **no enrolled participants and no effect estimate**; its
  export omits answer keys and states that a null result is reportable. Trial session links are
  operator-entered provenance, not attendance proof or condition assignment.
- Portable export encryption protects a copied JSON file with a user passphrase; it does **not**
  encrypt the database at rest, and a lost passphrase is unrecoverable.
- The SBOM and signed release manifest are engineering provenance. They are not a CVE scan, licence
  determination, trusted timestamp, institutional approval, or commercial-readiness claim.
- Session status now remains `active` while a follow-up is open; the earlier completed-vs-scheduled
  inconsistency (RISK-069) is fixed and regression-tested.

What the platform may say:

- "This is a behavioural and self-report rehearsal instrument."
- "It reports task performance with uncertainty and no composite ability score."
- "The world is reproducible from a seed and is not a rendering of your mind."

What it may not say:

- "Reads your mind", "decodes your dreams", "shows what you imagined".
- "Cures aphantasia", "treats anxiety", "measures hypnotic depth".
- "Proves training improves imagination" or "guarantees performance".

---

## 7. Remaining blockers

**Engineering**
- No database encryption at rest and no multi-user isolation. Portable exports can be encrypted, but
  the live SQLite database, WAL, and direct file copies are plaintext on disk.
- Signatures are local Ed25519 only: no trusted external timestamp, institutional identity, or
  independent transparency log. The SBOM has no Python transitive inventory, CVE scan, or licence
  review.
- Accessibility baseline is automated (names, landmarks, keyboard skip link, focus, reduced
  motion), but no independent screen-reader, contrast, or assistive-technology audit exists.
- Cross-browser E2E is automated in Chromium/WebKit/Firefox; physical iOS, Safari/macOS, and
  screen-reader hardware were not exercised. Docker is unavailable locally, so the release compose
  check is skipped by the quick gate.
- Screenshots not visually reviewed; no independent design QA.

**Scientific**
- No independent user testing or usability study.
- No expert review of preparation content.
- No pre-registered external protocol, enrolled cohort, comparator execution, or retention evidence.
  N-of-1 designs can attach completed sessions in planned order and show a descriptive paired median
  and bootstrap interval, but there is no automatic scheduling, adherence verification, expectancy-
  aware analysis, or delayed-transfer join.
- APIT trial session links are operator-entered provenance, not proof of attendance or condition
  assignment.
- No named PI/statistician/ethics approval for any human work.

**Commercial**
- No customer discovery, pricing, LOIs, pilots, or revenue.
- No legal entity or data-processing agreements.
- No evidence that the product thesis is a market need.

---

## 8. Prioritized remaining work

1. **Independent usability pass** with five target users; record confusion and drop-off.
2. **Independent assistive-technology and contrast audit** beyond the automated baseline.
3. **Expert review workflow** for preparation protocols before enabling anything new.
4. **Database encryption at rest and atomic backup/restore**, including key-loss and corruption
   drills; the current portable-export encryption is not database encryption.
5. **External scientific validation**: named protocol, ethics approval, enrolled comparator study,
   preregistration, and a reportable null or positive result.
6. **Release hardening**: Python lock/transitive SBOM, CVE and licence review, trusted build
   provenance, and CI execution on a machine with Docker and physical devices.
7. **N-of-1 completion path**: schedule the remaining slots, record adherence and expectancy, then
   join the delayed-transfer check before any efficacy claim.

Full roadmap: [`ROADMAP.md`](ROADMAP.md).

---

## 9. Repository state

- Branch `main`; no commit or push was made. Changes are left for review.
- `git status --short` reports **110 entries: 30 modified tracked paths and 80 untracked paths**
  covering the platform package, migrations v022–v038, API router, frontend routes/components/client,
  tests, scripts, docs, and screenshots.
- Existing user work and legacy surfaces were preserved: `/api/imagina`, ANIMUS studio, Imagine
  lane, research registry, and migrations v001–v021 are untouched except for registering
  v022–v038 and updating schema-version assertions.
- Untracked `.research/` and `.acl-recovery/` predate the platform work and were not modified;
  disposable `.pytest_tmp2/` databases, screenshots, and SBOM/manifest artifacts are under ignored
  paths and were not added to source control.
- No private participant data was created or uploaded. The only generated release artifacts are
  local, gitignored files under `data/exports/`.
- Canonical scientific status remains generated from `science/registry/`; prose here does not
  override it.
