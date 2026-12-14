# IMAGINA

**Human Imagination Technologies - a local-first platform for training, experiencing, and rehearsing the imagined.**

`research prototype` | `local-first` | `Next.js + FastAPI` | `claim ceiling: L1_BEHAVIORAL_ASSISTED`

IMAGINA brings three engines into one auditable session:

- **HYPERION** - adaptive behavioural imagination training.
- **EIDOLON** - procedural worlds, authored scenarios, and immersive rehearsal.
- **HYPNOS** - consent-gated, non-clinical mental preparation.

They share an **IMAGINA Cognitive Engine** for session orchestration, observations, adaptive decisions, progress, and scientific boundaries. The flagship experience is a complete public-speaking rehearsal: goal, baseline, preparation, a five-stage presentation hall, adaptive practice, reflection, and a delayed follow-up.

IMAGINA does not read minds, decode dreams, diagnose conditions, or claim that its training is scientifically validated. It is an honest research instrument built to make those limits inspectable.

![IMAGINA home](docs/platform/assets/platform-home.png)

---

## Why IMAGINA

Most imagination tools jump from a prompt or signal straight to an image. IMAGINA keeps the intermediate structure visible and testable:

1. **What did the person intend?** A symbolic scene or rehearsal goal.
2. **What did the person actually do?** Behavioural trials, decisions, confidence, and self-report.
3. **What can we legitimately infer?** A bounded estimate with uncertainty, not a hidden mental image.

The result is a product loop, not a one-shot demo: choose a goal, practise, experience a world, reflect, and return for an independent retention check.

---

## The three engines

| Engine | What it does | What it deliberately does not do |
|---|---|---|
| **HYPERION** | Deterministic exercise families for rotation, navigation, scene recall, source attribution, sequence, folding, and block transfer; server-held answers; adaptive difficulty; separate dimensions and retention | Produce a composite "imagination score" or claim generalised improvement |
| **EIDOLON** | Seeded procedural worlds, saved-world library, authored props and waypoints, first-person walkthrough, collision, local ambience, scripted scenarios | Generate photoreal imagery, decode neural content, or present a world as a picture of the user's mind |
| **HYPNOS** | Non-clinical calm, guided-scene, and rehearsal protocols; authoring composer; pause, resume, and stop; comfort checks; clinical and experimental protocols gated | Offer hypnosis treatment, induce altered states, or measure hypnotic depth |

The shared cognitive engine records every observation with source, modality, timestamp, quality, and authorization status. Progress is reported per dimension with counts and uncertainty. **No composite ability score is produced.**

---

## Flagship workflow

```text
intake and consent
       |
baseline behavioural task
       |
optional HYPNOS preparation
       |
EIDOLON presentation hall (five stages)
       |
HYPERION adaptive practice
       |
reflection and session export
       |
delayed independent follow-up
```

Every transition is persisted. Sessions can be paused, resumed, reopened, exported, and deleted. The browser end-to-end suite completes this workflow in Chromium and WebKit without manual API calls.

| Home | Session runner | Research |
|---|---|---|
| ![Home](docs/platform/assets/platform-home.png) | ![Session](docs/platform/assets/platform-session.png) | ![Research](docs/platform/assets/platform-research.png) |

---

## Capabilities

| Area | Implemented |
|---|---|
| Unified lifecycle | `intake -> baseline -> preparation -> experience -> training -> reflection -> followup -> complete`; recovery, export, deletion |
| HYPERION | Seven exercise families; coverage-first adaptive policy; goal dimensions; confidence; 24-hour retention gate |
| EIDOLON | Four seeded world templates; atmosphere; saved library; authored props; waypoints; walkthrough; local HRTF-style ambience; authored scenarios with decision points |
| HYPNOS | Three enabled non-clinical protocols; immutable authored protocols; review attestations; device speech with manual controls; gated clinical content |
| Progress | Per-dimension estimates, intervals, Brier score, retention checks; `composite: null` |
| APIT research | Three implemented conditions, sealed permuted blocks, held-out transfer, server-scored trials, trial CSV, optional session-level and trial-level provenance, signed export manifest |
| Privacy | Local data inventory, JSON export with answer keys withheld, phrase-confirmed deletion, encrypted portable export, integrity check |
| Release | CycloneDX 1.5 SBOM; optional Ed25519-signed release manifest with offline verification |
| Neural | Offline replay-only sensor windows with explicit provenance; no live device, decoder, or neuroadaptive loop |
| Accessibility | Skip link, focus management, live regions, reduced motion, larger text, keyboard controls, automated 11-page smoke test |

Scientific and commercial status is intentionally separate from engineering status. See the [capability matrix](docs/platform/CAPABILITY_MATRIX.md) for the full E/S/C ratings.

---

## Architecture

```text
Next.js 16 / React 19 / TypeScript / Tailwind 4 / R3F
  /platform  home, lab, session, worlds, simulator, preparation,
             progress, research, settings, sensors, replay
                         |
                  typed REST API
                         |
FastAPI / Pydantic v2
  platform service, APIT, worlds, protocols, signing,
  exports, encrypted-export support, SBOM/release tooling
                         |
               SQLite (WAL) + migrations v022-v038
  sessions, events, observations, trials, follow-ups,
  worlds, scenarios, APIT, protocols, authorizations
                         |
        local filesystem only - no accounts, telemetry, or cloud sync
```

**Design properties**

- **Local-first.** SQLite and local files; no accounts, telemetry, or hidden upload path.
- **Auditable.** Append-only event sequence, content hashes, migration backups, typed errors, and deterministic seeds.
- **Recoverable.** Pause/resume/reopen; destructive actions require explicit confirmation.
- **Fail-closed claims.** A machine-readable claim ceiling gates product language and exports.
- **Uncertainty is visible.** Counts, intervals, censoring, and abstention are part of the interface.
- **Author control.** The system proposes candidates and difficulty changes; the user keeps the final decision.

Read the detailed [architecture](docs/platform/ARCHITECTURE.md) and [north star](docs/platform/NORTH_STAR.md).

---

## Quick start

**Requirements:** Python 3.11+ and Node.js 20+ (Next.js 16).

### 1. Backend

```powershell
cd backend
python -m pip install -e ".[dev,science]"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 2. Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open **http://localhost:3000/platform**. API documentation is at **http://127.0.0.1:8000/docs**.

The backend creates and migrates the local SQLite database on startup. Before upgrading a non-empty database it writes an integrity-checked recovery copy under the database directory.

### 3. Optional environment

```powershell
# Isolate a demo database
$env:IMAGINA_DB_PATH = "D:\ComputaCenter\Imagina\data\demo.db"

# Use a local Ed25519 key for signed research exports
$env:IMAGINA_SIGNING_KEY_PATH = "D:\ComputaCenter\Imagina\data\keys\export-signing-key.pem"
```

No `.env` file is required or read. Never commit private keys.

---

## Product routes

| Route | Purpose |
|---|---|
| `/platform` | Home: continue sessions, recommended practice, recent worlds |
| `/platform/lab` | HYPERION exercise families, goal dimensions, difficulty ceiling |
| `/platform/session/[sessionId]` | The unified session runner |
| `/platform/worlds` | EIDOLON world library, authoring, walkthrough, variants |
| `/platform/simulator` | Built-in and user-authored future scenarios |
| `/platform/preparation` | HYPNOS protocol catalogue and authoring |
| `/platform/progress` | Per-dimension progress, intervals, retention |
| `/platform/research` | APIT enrolment, stage runner, analysis readiness, export |
| `/platform/settings` | Data inventory, integrity, export, encryption, deletion |
| `/platform/sensors` | Offline replay-only sensor-window import and quality summary |
| `/platform/replay/[sessionId]` | Deterministic event-log replay |

The legacy ANIMUS studio remains available at `/animus`; it is preserved as a separate research surface.

---

## Verification

The repository's merge gate is:

```powershell
python scripts/verify.py --quick
```

Current verified state (2026-12-02, migration head **38**):

| Check | Result |
|---|---|
| Backend `core or research` suite | **1,347 passed** |
| Frontend Vitest suite | **180 passed** |
| Quick gate | **9 passed, 0 failed, 1 skipped (Docker unavailable)** |
| Browser E2E | Chromium and WebKit flagship flow, **0 console errors** |
| Accessibility smoke | 11 pages, skip link, reduced motion, 0 console errors |
| Mobile sweep | 390 px, no horizontal overflow, 0 console errors |
| Documentation links | 158 files checked |
| Public claims | 0 affirmative prohibited phrases |

Useful commands:

```powershell
# Backend lint
cd backend
python -m ruff check app

# Frontend typecheck and tests
cd frontend
npm run typecheck
npm test

# Browser suite (requires both servers)
npm run test:e2e
npm run test:a11y
npm run test:mobile
```

Verification is engineering evidence, not scientific validation. The full evidence table, including limitations and skipped checks, is in [REPORT.md](docs/platform/REPORT.md).

---

## Scientific integrity

The operating claim ceiling is **`L1_BEHAVIORAL_ASSISTED`**. It is unchanged by this product work.

**IMAGINA may say:**

- "This is a behavioural and self-report rehearsal instrument."
- "It reports task performance with uncertainty and no composite ability score."
- "The world is reproducible from a seed and is not a rendering of your mind."

**IMAGINA must not claim:** mind reading, dream decoding, direct reconstruction of imagined content,
a clinical cure or treatment, hypnotic-depth measurement, guaranteed performance improvement, or
scientific proof that training generalises.

The platform has:

- no human validation study, enrolled cohort, or expert clinical review;
- no neural decoding or live neuroadaptive claim;
- no scientific evidence that training transfers to independent imagination or real-world performance;
- no commercial validation, customer traction, or revenue.

See the canonical [program status](docs/program/PROGRAM_STATUS.md), [scientific claims](docs/scientific_claims.md), and [APIT design](docs/platform/APIT.md).

---

## Privacy and security

- **Local by default.** Data stays in SQLite on this machine. No accounts, telemetry, cloud sync, or external generation provider is enabled.
- **Portable exports can be encrypted.** `/platform/settings` derives an AES-256-GCM key from a user passphrase using PBKDF2-SHA256, and `scripts/decrypt_export.py` decrypts offline. The passphrase is never stored.
- **The live database is not encrypted at rest.** Portable-export encryption protects copied JSON files only; SQLite, WAL, and direct database copies remain plaintext on disk.
- **Deletion is explicit.** Platform records can be erased after an exact confirmation phrase; destructive actions are not silent.
- **No secrets in the repository.** `.env`, private keys, local databases, exports, and test scratch space are ignored.

Read [RELEASE.md](docs/platform/RELEASE.md) for the SBOM and signed-manifest workflow. A local signature proves integrity relative to its key; it is not a trusted identity or timestamp.

---

## Repository map

```text
backend/
  app/api/platform.py             unified platform + APIT REST surface
  app/core/platform/              sessions, tasks, adaptive policy, worlds,
                                   protocols, APIT, signing, store
  app/schemas/platform.py         typed wire contracts
  app/storage/migrations/         additive migrations v022-v038
  app/tests/                      platform, APIT, privacy, release tests

frontend/
  app/platform/                   product routes
  components/platform/            session runner, worlds, walkthrough, progress
  lib/platformApi.ts              typed client
  lib/encryptedExport.ts          browser-side AES-GCM export
  scripts/                        E2E, accessibility, mobile, visual review

scripts/
  verify.py                       repository verification entry point
  decrypt_export.py               offline encrypted-export decryptor
  generate_sbom.py                CycloneDX SBOM generator
  release_manifest.py             signed provenance manifest
  analyze_trials.py               descriptive trial export analysis

docs/platform/                    product, architecture, APIT, demo, report
docs/program/                     canonical scientific status and gates
science/registry/                 artifacts, gates, and claims
results/                          canonical research artifacts
```

The legacy IMAGINA/ANIMUS research stack remains intact. Platform work is additive and does not overwrite existing results or claim gates.

---

## Documentation

| Document | Purpose |
|---|---|
| [North star](docs/platform/NORTH_STAR.md) | Product thesis, engines, experience principles |
| [Architecture](docs/platform/ARCHITECTURE.md) | Backend, frontend, data model, scientific engine |
| [Capability matrix](docs/platform/CAPABILITY_MATRIX.md) | Before/after status with engineering, scientific, commercial ratings |
| [APIT](docs/platform/APIT.md) | Adaptive Perception-to-Imagination Transfer design |
| [Demo](docs/platform/DEMO.md) | Ten-minute walkthrough and talking points |
| [Report](docs/platform/REPORT.md) | Implementation evidence, verification, blockers |
| [Roadmap](docs/platform/ROADMAP.md) | Completed phases and remaining work |
| [Release](docs/platform/RELEASE.md) | SBOM, signing, verification boundary |
| [Execution ledger](docs/platform/EXECUTION_LEDGER.md) | Round-by-round implementation record |
| [Session log](docs/ai/SESSION_LOG.md) | Engineering session history |
| [Known issues](docs/ai/KNOWN_ISSUES.md) | Risks and mitigations |

---

## Status and limitations

IMAGINA is a **research prototype**. Engineering readiness is not scientific validity, clinical approval, or commercial readiness.

Known blockers include:

- no database encryption at rest or multi-user isolation;
- no trusted external timestamp or institutional signing identity;
- no independent usability, accessibility, or expert-content review;
- no human study, preregistration, ethics approval, or replication;
- no physical-device, Safari/macOS, or screen-reader hardware validation;
- no CVE scan, licence review, or Python transitive lock in the SBOM;
- no customer discovery, pilots, legal entity, or revenue.

The highest-value next work is independent usability and accessibility review, encrypted database backup/restore with corruption drills, and an externally approved validation study.

---

## License

Code is licensed under the [Apache License 2.0](LICENSE). Documentation, figures, and written research artifacts are licensed under [CC BY 4.0](LICENSE-DOCS).

---

**IMAGINA - Train your mind. Experience the imagined. Shape your future.**
