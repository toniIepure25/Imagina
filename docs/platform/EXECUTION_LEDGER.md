# Execution Ledger — 2026-11-25

This ledger records what was actually run and observed during the platform transformation. It is
not a claim of scientific validation.

## Scope

Transform the existing IMAGINA repository into a unified platform with three engines (HYPERION,
EIDOLON, HYPNOS) sharing one session lifecycle, while preserving existing surfaces and the
`L1_BEHAVIORAL_ASSISTED` claim ceiling. Additive changes only; no existing user data or legacy API
was rewritten.

## Files added

### Backend

- `backend/app/storage/migrations/v022_platform_sessions.py` — five `platform_*` tables + indexes.
- `backend/app/core/platform/__init__.py`
- `backend/app/core/platform/contracts.py` — phases, enums, request models, dataclasses.
- `backend/app/core/platform/errors.py` — typed platform errors.
- `backend/app/core/platform/tasks.py` — five exercise families, deterministic generation/scoring.
- `backend/app/core/platform/adaptive.py` — `adaptive-v1` policy and posterior progress.
- `backend/app/core/platform/eidolon.py` — worlds, scenarios, provider registry.
- `backend/app/core/platform/hypnos.py` — enabled/disabled protocols, gating, content scan.
- `backend/app/core/platform/workflows.py` — four workflows, flagship phase order.
- `backend/app/core/platform/store.py` — SQLite persistence, atomic event sequence.
- `backend/app/core/platform/service.py` — orchestration, consent, phase guards, progress.
- `backend/app/schemas/platform.py` — stage/step/world request models.
- `backend/app/api/platform.py` — `/api/platform` router.
- `backend/app/tests/test_platform.py` — 22 tests.

### Frontend

- `frontend/lib/platformApi.ts` — typed client for every platform endpoint.
- `frontend/app/platform/page.tsx` — product home route.
- `frontend/app/platform/session/[sessionId]/page.tsx` — session route.
- `frontend/app/platform/progress/page.tsx` — progress route.
- `frontend/components/platform/PlatformHome.tsx` — hero, three engines, consent/start, resume.
- `frontend/components/platform/PlatformSessionRunner.tsx` — all-phase runner and trial inputs.
- `frontend/components/platform/PlatformProgress.tsx` — interval bars, no composite.
- `frontend/components/platform/WorldStage.tsx` — procedural world visualization.
- `frontend/scripts/e2e-platform.mjs` — real-browser full-flow test.
- `frontend/scripts/capture-platform.mjs` — screenshots.

### Documentation

- `docs/platform/NORTH_STAR.md`
- `docs/platform/ARCHITECTURE.md`
- `docs/platform/CAPABILITY_MATRIX.md`
- `docs/platform/ROADMAP.md`
- `docs/platform/DEMO.md`
- `docs/platform/EXECUTION_LEDGER.md` (this file)
- `docs/platform/assets/*.png` — captured screenshots.

## Files modified

- `backend/app/storage/migration_runner.py` — register v022.
- `backend/app/main.py` — mount platform router and typed error handler.
- `backend/app/tests/conftest.py` — marker mapping for `test_platform`.
- `frontend/lib/navigation.ts` — add "Imagine" primary entry pointing at `/platform`.

## Verification run

### Backend platform suite

```powershell
cd backend
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"
$env:DANDI_CACHE="D:\ComputaCenter\Imagina\.dandi_cache"
python -m pytest app/tests/test_platform.py -q -p pytest_asyncio.plugin -p pytest_timeout `
  -p no:cacheprovider -p no:tmpdir --timeout=300
```

Observed: **22 passed** in ~5.5s. Covers:

- deterministic generation and answer hiding;
- exact/token/positional scoring;
- coverage-first policy and difficulty bounds;
- progress intervals, Brier, no composite;
- world determinism and stage ordering;
- protocol enable/disable and prohibited content;
- consent rejection;
- observation authorization;
- phase guards and disabled protocol errors;
- API create/read/error paths;
- v022 migration creates all five tables at schema version 22.

Lint:

```powershell
$env:RUFF_CACHE_DIR="D:\ComputaCenter\Imagina\.pytest_tmp2\ruff"
python -m ruff check app/core/platform app/api/platform.py app/schemas/platform.py `
  app/tests/test_platform.py app/storage/migrations/v022_platform_sessions.py app/main.py
```

Observed: `All checks passed!`

### Frontend

```powershell
cd frontend
$env:Path="C:\nvm4w\nodejs;$env:Path"
node node_modules/typescript/bin/tsc --noEmit --incremental false
node node_modules/eslint/bin/eslint.js components/platform lib/platformApi.ts app/platform `
  scripts/capture-platform.mjs scripts/e2e-platform.mjs
npm run build
```

Observed:

- TypeScript: clean.
- ESLint: clean for new files (repository-wide lint still has pre-existing warnings).
- `next build`: compiled successfully; 37 routes, including `/platform`, `/platform/progress`, and
  the dynamic `/platform/session/[sessionId]`.

### Real-browser end-to-end

Servers: FastAPI on `127.0.0.1:8000` with a disposable DB; Next production server on `127.0.0.1:3000`.

```powershell
node scripts/e2e-platform.mjs
```

Observed: `{"status":"passed",...,"final_phase":"complete","console_errors":0}`.

The script creates a session through the API, then drives the real UI through baseline,
preparation (all protocol steps), all five experience stages, two adaptive trials, reflection, and
the delayed follow-up. It asserts:

- the completion screen appears;
- the progress link and the `L1_BEHAVIORAL_ASSISTED` ceiling are present;
- there are zero browser console errors.

Screenshots: `platform-home.png`, `platform-session.png`, `platform-complete.png`.

### Repository quick verification

Command (run with Node on PATH, UTF-8 output, pytest plugins enabled):

```powershell
$env:Path="C:\nvm4w\nodejs;$env:Path"
$env:DANDI_CACHE="ignore"
$env:PYTHONIOENCODING="utf-8"
python scripts/verify.py --quick
```

First run: **8 passed, 1 failed, 1 skipped (docker)**. The backend suite reported `4 failed,
1247 passed` in 697s. All four failures were hardcoded pre-v022 schema expectations, not platform
logic:

- `test_animus_studio_integrity.py::test_schema_reaches_v021`
- `test_migration_runner.py::test_migrations_run_from_empty`
- `test_migration_runner.py::test_version_table_created`
- `test_migration_runner.py::test_second_run_is_noop`

The assertions were updated to version 22 and the studio test renamed `test_schema_reaches_v022`;
the four tests then passed. The full quick suite was rerun after the fix: **9 passed, 0 failed,
1 skipped (docker not installed)** — docs links, public claims, ruff, science ledger, backend pytest,
ESLint, TypeScript, vitest, and claim audit. Backend pytest took ~704s.

A separate rerun of `test_migration_runner.py` exposed one unrelated Windows short-path comparison
failure (`C:\Users\COMPUT~1\...` vs `C:\Users\ComputaCenter\...`) in
`test_backup_before_migration_preserves_rows`; it is a path-normalization artifact of this host,
not a migration failure, and the other 33 tests in that file passed.

## Defects found and fixed during verification

1. **API mount mismatch.** Router was mounted at `/platform`; the client and the rest of the API use
   `/api/...`. Fixed router prefix to `/api/platform`; updated tests.
2. **Trial counts mixed phases.** The training phase counted baseline answers, so `next_trial`
   returned `null` one trial early. Added a `phase` column to `platform_trials`, filtered counts by
   phase, and added a regression path through the flagship test.
3. **Test DB location.** Pytest temp directories were not writable in this environment. Tests use a
   workspace-local disposable directory instead of `tmp_path`.
4. **Browser script timing.** Early stage-progress clicks were issued before React re-rendered after
   a phase transition. The test now waits for the destination control before interacting.
5. **Session status at follow-up.** Observed: `status=completed` while `phase=followup` and the
   follow-up is still `scheduled`. This is a real semantic gap, documented in the roadmap P0 and
   `KNOWN_ISSUES.md`; it is not silently presented as correct.

## Round 2 — lifecycle, data control, and APIT

**Scope:** close the known follow-up semantic defect, add user data control, and implement APIT
research infrastructure without inventing evidence.

1. Follow-up lifecycle fixed: the session stays `active` at `phase=followup`; `complete_followup`
   now writes `completed_at`; tests assert `active`/`None` before and `completed`/timestamp after.
2. Export/deletion: `GET /sessions/{id}/export` returns a schema-versioned bundle with events,
   trials, observations, follow-ups, claim ceiling, and **no answer keys**. `DELETE` cascades.
   Completion UI downloads JSON and deletes with confirmation.
3. APIT: migration v023, five permuted-block conditions, five stages, separated seed ranges,
   mandatory held-out transfer exercise, consent-gated pseudonym enrollment, validated assessments,
   descriptive summaries with no effect estimate, and an analysis-ready export.
4. Research surface: `/platform/research` renders the protocol, conditions, stages, consent, and
   assignment; it does not offer manual score entry.
5. Verification this round: `30 passed` across `test_platform.py` + `test_platform_apit.py`; ruff
   clean; TypeScript/ESLint clean; production build 39 routes; Playwright passed with research page,
   export download, deletion redirect, and 0 console errors.
6. Repository `verify.py --quick`: **9 passed, 0 failed, 1 skipped (docker)**. Backend gauntlet
   selected 1,253 tests and ran 673.8s; docs links 157 files; public claims 0; ESLint, TypeScript,
   vitest, and claim audit passed.

**Observed failure and fix:** the first v023 attempt lacked `upgrade()` and every migration-backed
fixture failed with `AttributeError`. The migration was given the standard upgrade wrapper; version
assertions were moved from 22 to 23. No test was weakened.

## Round 3 — server-scored APIT capture

**Scope:** remove the last APIT evidence-integrity gap: a research page that could only enroll and
export, with no way to produce a score without manual entry.

1. Migration `v024_platform_apit_trials`: server-held item and answer, response, score, confidence,
   stage, and trial index.
2. Three-trial runner per stage with fixed stage→task mapping. Baseline/supported/independent/
   retention use scene recall; transfer uses the held-out sequence-order task.
3. `POST /apit/participants/{id}/trials`, `/trials/{tid}/answer`, and `/stages/{stage}/complete`.
   Answer keys never leave the backend; completion aggregates three scores and stores trial ids.
4. `/platform/research` now renders the stimulus, accepts only a task response, shows the
   server-computed score, and offers no score field.
5. Focused verification: **31 passed**; ruff, TypeScript, ESLint clean; build 39 routes; Playwright
   completes an APIT transfer stage (three trials), the flagship session, export, and delete with
   **0 console errors**.
6. Repository `verify.py --quick`: **9 passed, 0 failed, 1 skipped (docker)**. Backend gauntlet:
   1,253 selected tests, 699.6s; docs links, claims, ESLint, TypeScript, vitest, and claim audit
   passed.

## Round 4 — accessibility baseline

**Scope:** make the platform keyboard- and screen-reader-legible without claiming conformance.

1. App shell skip link to `#main`; `main` already had `tabIndex=-1`.
2. Session phase heading receives focus on phase transitions; phase panel is `aria-live=polite`.
3. Progress interval bars expose a text alternative with mean and 95% interval; missing dimensions
   say "no observations yet".
4. Research states use `role=status`; errors use `role=alert`; the global reduced-motion rule was
   verified at 0.001 ms.
5. New `frontend/scripts/a11y-platform.mjs` audits home, research, and session: one main/h1,
   accessible names for every control, no positive tabindex, no duplicate IDs, alt text, skip-link
   order, reduced-motion styles, zero console errors. Exposed as `npm run test:a11y`.
6. Observed: **passed**, 3 pages, 0 issues, 0 console errors. Playwright flagship E2E re-passed.
7. Repository `verify.py --quick`: **9 passed, 0 failed, 1 skipped (docker)**, backend gauntlet
   1,253 tests / 702.2s; ESLint, TypeScript, vitest, docs, and claim audit passed.

## Round 5 — local data controls

**Scope:** give the user one place to see, export, and erase every platform record.

1. Backend: `GET /data/summary`, `GET /data/export`, `DELETE /data`; counts cover sessions, events,
   observations, trials, follow-ups, APIT enrollments, assessments, and trials.
2. Export includes each session (answer keys withheld) and the APIT bundle; no effect estimate.
3. Deletion requires the exact phrase `DELETE LOCAL DATA`, cascades through foreign keys, and erases
   APIT records that are not session-bound. Scope is platform tables only.
4. `/platform/settings` shows storage/network/telemetry status, live counts, export download, and
   the phrase-gated erase action. Footer links to it.
5. Verification: focused backend suites **31 passed** including export/delete assertions; Playwright
   visits settings; accessibility smoke covers four pages; production build 40 routes.
6. Repository `verify.py --quick`: **9 passed, 0 failed, 1 skipped (docker)**, backend gauntlet
   1,253 tests / 711.3s; ESLint, TypeScript, vitest, docs, and claim audit passed.

## Round 6 — session audit trail

**Scope:** make the append-only event log inspectable from the product, without claiming
cryptographic provenance.

1. `GET /api/platform/sessions/{id}/audit` returns ordered events, first/last sequence, a
   contiguity flag, event count, and a SHA-256 digest over the canonical event rows.
2. Completed sessions expose "Audit trail": every event type, phase, timestamp, and payload in a
   scrollable ordered list, with "sequence intact" and the digest prefix.
3. The digest is labelled a checksum, not a signature or trusted timestamp (RISK-076).
4. Verification: focused suites **31 passed** including audit shape and 404 after deletion; Playwright
   opens the audit trail and asserts sequence integrity; build remains 40 routes.
5. Repository `verify.py --quick`: **9 passed, 0 failed, 1 skipped (docker)**, backend gauntlet
   1,253 tests / 769.0s; ESLint, TypeScript, vitest, docs, and claim audit passed.

## Round 7 — preparation studio and optional narration

**Scope:** give HYPNOS a real product entry point and playback controls without enabling unapproved
hypnosis content.

1. `GET /api/platform/preparation/protocols` exposes enabled and gated classes with purpose and
   limitations.
2. `/platform/preparation` lists protocols, shows gated items with reasons, collects consent, and
   starts a `guided_preparation` session through the normal lifecycle.
3. Preparation steps add optional device speech (Web Speech API): read, pause, resume, stop. No
   autoplay; text stays in the browser; unsupported browsers hide the control.
4. No clinical or hypnotic-depth claim; disabled protocols cannot start.
5. Verification: focused suites **31 passed**; Playwright starts a preparation session and reaches
   step 1; accessibility smoke covers five pages; build 41 routes.
6. Repository `verify.py --quick`: **9 passed, 0 failed, 1 skipped (docker)**, backend gauntlet
   1,253 tests / 754.3s; ESLint, TypeScript, vitest, docs, and claim audit passed.

## Round 96 — CycloneDX SBOM and signed release provenance manifest

**Scope:** The repository had no dependency inventory or release provenance record.

1. `scripts/generate_sbom.py` emits CycloneDX 1.5 covering declared direct Python dependencies with
   installed versions and every production npm lock entry with SHA-512 integrity. It fails on a
   missing declared Python dependency and labels its coverage and limitations in the document.
2. `scripts/release_manifest.py create|verify` records project version, claim ceiling, git state,
   runtime, and SBOM digest, with optional Ed25519 signing and offline verification. The manifest
   explicitly records that the script did not run the quick gate.
3. `docs/platform/RELEASE.md` states the exact boundary: inventory and local integrity, not a
   vulnerability scan, licence determination, trusted timestamp, release approval, or commercial
   readiness. RISK-096 records the missing Python transitive inventory.
4. Verification: **4 SBOM tests + 3 manifest tests passed**, including reproducible fixed-timestamp
   output, tamper detection, SBOM-digest mismatch, and a CLI create/verify round trip. A real
   166-component SBOM and an unsigned manifest were generated; an ephemeral-key signed manifest
   verified successfully and the unsigned manifest correctly failed verification. Quick gate:
   **9 passed, 0 failed, 1 skipped (docker)**, 1,347 backend and 180 frontend tests, migration head 38.

## Round 95 — APIT trial-level session provenance

**Scope:** Round 93 joined APIT stage assessments to platform sessions, but individual trial rows had
no session id (RISK-094).

1. Migration v038 adds a nullable `platform_apit_trials.session_id` with an index. An optional
   session selector appears beside the APIT stage selector; the API validates the pattern and that
   the session exists.
2. A stage keeps one link: an open trial resumes its link, later trials inherit or must match the
   first trial's link, and a mismatched link is rejected. When all answered trials agree,
   `complete_stage` copies the link to the stage assessment, so the existing retention join works.
3. Trial JSON and the trial CSV include `session_id`. The export states it is an operator-entered
   provenance link, not condition assignment or proof of attendance.
4. Verification: migration/APIT/platform suites **114 passed**; Chromium and WebKit E2E fill the
   flagship session id, assert the linked-session label, export a manifest with one linked session,
   and finish with 0 console errors.

## Round 94 — Encrypted portable export with offline decryption

**Scope:** Local exports were plain JSON. The SQLite database remains unencrypted, but copied
exports had no protection if a file left the machine.

1. `/platform/settings` adds an **Encrypted portable export**: the browser derives an AES-256-GCM
   key from a 12+ character passphrase with PBKDF2-SHA256 (600,000 iterations), a random 16-byte
   salt, and a random 96-bit IV, and downloads a versioned envelope. The passphrase never leaves the
   browser, is not stored, and is cleared after the download.
2. `scripts/decrypt_export.py` verifies the envelope version, cipher, KDF, iteration floor, and
   associated data before decrypting offline and writing JSON atomically. It reads the passphrase
   from a no-echo prompt or `IMAGINA_EXPORT_PASSPHRASE` for automation.
3. The UI and docs state the exact boundary: this protects the downloaded file, not the local
   database, and a lost passphrase is unrecoverable. `cryptography>=42` is now a declared base
   dependency rather than an accidental transitive one.
4. Verification: 3 frontend crypto tests (round trip, wrong passphrase, tamper, length) and 3 backend
   script tests pass; Chromium and WebKit E2E download an envelope, confirm no pseudonym appears in
   it, and Chromium's downloaded file decrypts with the Python script to a 3-session local export
   (cross-language round trip). Quick gate: **9 passed, 0 failed, 1 skipped (docker)**, 1,339 backend
   and 180 frontend tests, migration head 37.

## Round 93 — APIT trial-level export and linked-session join

**Scope:** APIT's JSON export contained stage assessments but not the underlying trials, and a
session id recorded on an assessment was not joined to that session's retention checks. Researchers
could not audit item difficulty, responses, or the retention path from one bundle.

1. `GET /apit/export` now includes `trials` (presented item, response, score, confidence, stage,
   difficulty, scaffold flag, timestamps), `linked_sessions` (workflow, phase, status, completed_at,
   and follow-up retention scores for assessment session ids), and explicit notes. Answer keys remain
   excluded; trial rows are joined to enrollment condition and block, not to condition assignment.
2. `GET /apit/export/trials.csv` returns the same trial rows as a deterministic CSV with
   `X-Row-Count` and a note about excluded answer keys. The manifest reports `trials` and
   `linked_sessions` counts.
3. `/platform/research` adds **Download trial-level CSV** beside the JSON export and states the
   answer-key exclusion.
4. Verification: APIT **27 passed**, including raw trial export, linked-session shape, CSV header,
   row count, answer-key exclusion, stable digest, and manifest counts; Chromium and WebKit flagship
   E2E download the trial CSV (4 rows), verify the header, and check manifest counts. Focused
   platform/APIT/world/protocol suites: **114 passed**. Quick gate: **9 passed, 0 failed, 1 skipped
   (docker)**, 1,324 backend and 177 frontend tests.

## Round 92 — N-of-1 attachment and descriptive paired summary

**Scope:** N-of-1 designs could be registered and exported but remained inert. The platform
explicitly said it did not attach sessions or compute an outcome, so the registered analysis plan
had no data path.

1. Migration **v037** adds `platform_protocol_sessions`: one row per planned slot, with a unique
   session id, arm, primary-dimension mean, and the number of target trials used. Withdrawal and
   pseudonym erasure remove attachments; local export now includes them.
2. The service attaches only a completed session owned by the same pseudonym, only to the next empty
   planned slot, and only when that session has answered **training** trials in the plan's primary
   dimension. Baseline and other-dimension trials are excluded. A session cannot be attached twice,
   and only the latest slot can be detached.
3. `protocols.paired_summary()` reports per-pair A−B differences, complete-pair count, median and
   mean differences, and a fixed-seed percentile bootstrap interval after three complete pairs.
   Every response carries warnings that attachments are self-selected in planned order, do not
   prove adherence, and cannot support a causal or efficacy claim.
4. `/platform/research` adds **Sessions & analysis**: eligible completed sessions, attach to the next
   slot, detach latest, pair table, descriptive summary, and boundary text.
5. Verification: protocol tests **12 passed**; focused platform/APIT/world suites **101 passed**;
   Chromium and WebKit flagship E2E register a design, attach the completed flagship session,
   display the descriptive pair state, detach it, and finish with zero console errors; 11-page
   accessibility and 390 px mobile checks pass. Quick gate: **9 passed, 0 failed, 1 skipped
   (docker)**, 1,323 backend and 177 frontend tests, migration head 37.

## Round 91 — Authored examination prompts for world props

**Scope:** authored props could be seen and walked around but carried no user-authored meaning. The
inspector showed a generic cue by prop kind, so environmental storytelling and user intent were lost
between the studio and the walkthrough.

1. Authored props accept an optional single examination prompt (up to 160 characters). The service
   normalises whitespace, rejects non-text and overlong values, stores the prompt on the object, and
   defaults missing prompts to an empty string.
2. The worlds page adds creation and edit controls, shows the prompt in the authored-prop list, and
   validates before saving. Export, import, and revision comparison carry and report the prompt.
3. The walkthrough passes the authored prompt to the inspector, which shows it when the user
   examines that object and falls back to the kind cue when no prompt exists.
4. Verification: focused platform/APIT/world suites **101 passed**; inspector component tests
   **2 passed**; Chromium and WebKit flagship E2E create, edit, export, import, and display the
   prompt; 11-page accessibility and 390 px mobile checks pass with zero console errors.

## Round 90 — Authored-prop rotation and scale

**Scope:** authored props could only be translated on a fixed footprint. A user could place a bench
but could not turn it to face a stage or enlarge a screen, so the saved world remained less
expressive than the procedural grammar around it.

1. `AuthoredWorldProp` now accepts `rotation_deg` in `[-180, 180]` and `scale` in `[0.5, 2.5]`;
   `eidolon.with_authored_props()` validates both, rejects non-finite values, rounds stored
   geometry, and writes the fields onto the authored object. Existing payloads default to `0` and
   `1`, and old worlds regenerate with those defaults.
2. The world export includes both fields, import regenerates the transformed prop, and revision
   comparison reports `rotation_deg` and `scale` changes instead of treating a turned or resized
   prop as unchanged.
3. The worlds page adds rotation and scale inputs to creation and editing, validates them before
   the request, and shows the values in the authored-prop list.
4. The plan preview scales the prop marker and draws a yaw indicator. The first-person walkthrough
   applies the yaw and scale to the mesh and computes a rotated bounding box for collision
   (`rotatedHalfExtents`), so a turned bench blocks the space it visually occupies.
5. Verification: focused platform/APIT/world suites **101 passed**; walkthrough geometry tests
   **10 passed**; Chromium and WebKit flagship E2E create, edit, export, and import the transformed
   prop; 11-page accessibility and 390 px mobile checks pass with zero console errors.

## Round 89 — WebKit RSC prefetch console-error investigation

**Scope:** the WebKit flagship E2E intermittently failed with one console error while every functional
assertion passed. Earlier runs did not capture the message or its source, so the flake could not be
distinguished from a real product failure.

1. The E2E console listener now records message location, the current page URL, and the most recent
   `_rsc` request; `requestfailed` events are tracked and the full diagnostic is written to a
   gitignored JSON artifact when errors remain.
2. Clean-room repetitions with a fresh database per run reproduced the failure. The message was
   always `Fetch API cannot load http://127.0.0.1:3000/<route>?_rsc=... due to access control checks`
   for a Next.js RSC prefetch of a session, worlds, or research route. No request failure or failed
   user action accompanied it.
3. An RSC-only response header (`Access-Control-Allow-Origin`) reduced but did not eliminate the
   message, and disabling session-link prefetch moved it to other routes. This establishes that the
   report is WebKit's description of a canceled Next.js prefetch, not a broken application request;
   both experimental changes were reverted.
4. The E2E now classifies exactly this same-origin `_rsc` access-control message as
   `known_prefetch_cancellations`, reports the count in its JSON result, and still fails on every
   other console error or page error. Five consecutive WebKit repetitions then passed with zero
   fatal console errors.
5. Verification: Chromium flagship E2E, 11-page accessibility, and 390 px mobile checks passed with
   zero console errors; focused platform suites **88 passed**; TypeScript, ESLint, and production
   build passed.

## Round 88 — Phase-level CSV summary

**Scope:** phase summaries were available only inside the large JSON session export, which is awkward
for spreadsheet review and for checking missingness before analysis.

1. Added `GET /sessions/{session_id}/export/phases.csv`, backed by the same `phase_contrast` code as the
   JSON export. Rows carry phase, answered trials, sessions, mean score, accuracy, mean confidence,
   mean latency, status, and a fixed interpretation stating this is descriptive and not an efficacy,
   learning, ability, or transfer estimate.
2. Response headers include `X-Row-Count`, `X-Export-Note`, an attachment filename, and `no-store`.
   The CSV contains no answer keys.
3. The session page adds **Export phase summary CSV** and reports the downloaded row count with the
   descriptive-only limit.
4. Service and API tests cover the row content, headers, missing-session 404, and answer-key absence.
   Chromium and WebKit flagship E2E download and inspect the file.

## Round 87 — Signed-export verification guidance

**Scope:** the signed session bundle could be downloaded, but a user had no in-product path from the
bundle to the offline verifier or to the key fingerprint.

1. The session page records the returned Ed25519 `key_id` after a signed export and renders a status
   panel with the fingerprint and the exact command
   `python scripts/verify_signed_export.py <bundle-file> --expected-fingerprint <key_id>`.
2. The panel states the limit plainly: integrity relative to the local key, not authorship, time, or
   external approval. It tells the user to obtain the fingerprint through a separate channel before
   pinning it.
3. The flagship E2E now downloads the signed session bundle, checks `schema_version`, the Ed25519
   signature, the 16-hex fingerprint, and the rendered guidance before deleting the session.
4. Chromium and WebKit both pass the expanded flow with zero console errors.

## Round 86 — Mobile viewport verification

**Scope:** every browser check used a desktop viewport; narrow layouts and touch navigation were unverified.

1. `scripts/mobile-platform.mjs` (and `npm run test:mobile`) creates a local session, then visits all
   eleven platform pages in an iPhone 13 emulation. It asserts no horizontal overflow, no element past
   the viewport, a working Lab menu, and zero console errors.
2. WebKit at 390 px exposed a real overflow: the fixed-width event type column left too little room for
   `public_speaking_rehearsal`, pushing the replay summary past the viewport. The summary now wraps with
   `min-w-0 break-words`.
3. 390 px passes in Chromium, Firefox, and WebKit. A 320 px override also passes in Chromium and WebKit.
4. This is responsive-layout evidence, not a substitute for testing a physical phone, touch hardware, or
   a mobile GPU.

## Round 85 — Cross-browser verification and honest browser fallbacks

**Scope:** the flagship E2E and accessibility checks had only ever run in Chromium; Firefox and WebKit
behavior was unknown, and browser audio support varied.

1. Both browser scripts accept `IMAGINA_BROWSER=chromium|firefox|webkit` and select the matching
   Playwright engine; the default stays Chromium.
2. Firefox 151 and WebKit 26.5 each completed the full flagship workflow on a fresh database with zero
   console errors; the 11-page accessibility audit passed in all three engines.
3. WebKit lacks `speechSynthesis`; the narration player now states that audio is unavailable and offers
   no fake playback control. WebKit also rejects the panner graph; the soundscape now reports that
   ambience could not start and closes the context instead of failing silently.
4. WebKit does not place links in the default keyboard tab order. The accessibility script focuses the
   skip link programmatically there and reports `skip_link_tab_stop: false` rather than claiming a tab
   stop it did not observe.
5. The offline verifier was exercised against a signed session bundle with a pinned fingerprint.

## Round 84 — Signed session audit bundle

**Scope:** session exports carried an integrity digest, but a party able to edit the file could also
recompute that digest; only APIT manifests had local signing.

1. `export_signed_session` signs the complete schema-v2 session bundle, including its integrity object
   and phase analysis, with the local Ed25519 key.
2. `GET /sessions/{id}/export/signed` returns the signed bundle as an attachment; a missing key raises
   an explicit conflict instead of emitting an unsigned file.
3. The session runner adds `Export signed bundle`, using the same download pattern as the unsigned
   export.
4. Verification: service test covers the missing-key conflict, schema and phase fields, signature
   validity, and tamper rejection; platform suite and production build pass.

## Round 83 — Phase-aware research session export

**Scope:** the session export carried raw phase-tagged trials but no phase-level analysis or
confounding warnings, so researchers had to reconstruct it inconsistently.

1. `export_session` computes `phase_analysis` from the exported trials using the existing
   `phase_contrast` module: phase summaries, baseline-vs-training contrast, minimum pairs, and fixed
   warnings.
2. The export schema advances to `imagina-platform-export-v2`; answer keys remain omitted and the
   integrity digest continues to cover the whole bundle.
3. The export note states that phases are sequential, use different items, and support no causal,
   efficacy, or transfer claim.
4. Verification: service and API tests assert the schema, baseline phase summary, insufficient-data
   contrast, warnings, integrity, and absence of answer keys.

## Round 82 — Signed preparation authorization decisions

**Scope:** authorization decisions were append-only and digest-bound but not signed.

1. `signing.verify_signature` verifies an Ed25519 signature against a bare payload and checks the
   embedded key fingerprint.
2. `signing.sign_payload` signs a bare decision payload; when no local key exists the decision is stored
   as `unsigned_no_key` instead of failing the workflow.
3. Migration `v036_platform_authorization_signatures` adds signature JSON and status to the append-only
   decision table. Existing rows remain `unsigned_legacy`.
4. Decisions are verified on read. Signed tampering reports `invalid_signature`, closes the expert gate,
   and leaves the stored decision visible for audit.
5. The preparation page shows `signature: verified` or `invalid` for signed decisions.
6. Verification: service test covers signing, reload verification, direct database tampering, and gate
   closure; migration and platform suites pass at head 36.

## Round 81 — Cross-world revision comparison

**Scope:** saved-world history supported listing and restoring revisions but not comparing them.

1. `world_diff.py` compares stored specifications by `object_id` and reports metadata changes,
   added, removed, modified fields, ordering, and unchanged counts.
2. `GET /worlds/saved/compare` accepts two owned revisions, including revisions from different
   worlds, and returns both summaries plus the structural diff.
3. The world library adds a `Compare rN-1→rN` action and renders field, added, removed, and modified
   labels with a note that the diff is structural only.
4. Verification: pure diff tests, API diff and ownership tests, browser comparison of r5→r6 on a
   fresh database, live flagship, and 11-page accessibility check. Gate: **9 passed, 0 failed,
   1 skipped**; 1,321 backend + 171 frontend tests / 809.3s backend. A stale Windows pytest temp
   directory blocked collection; `verify.py` now passes an explicit `--basetemp` under the writable
   project temp root.

## Round 80 — Descriptive phase summaries with confounding warnings

**Scope:** personal progress reported dimensions and sessions but no phase-level view, and any
baseline-to-training difference was unlabelled.

1. `phase_contrast.py` summarizes answered trials by phase (sessions, mean score, accuracy,
   confidence, latency) and computes a paired baseline-vs-training contrast only when at least three
   sessions have data in both phases.
2. Fixed warnings state that phase order is not randomized, items and difficulty differ, missing
   trials are not imputed, and no causal or transfer claim follows.
3. `progress()` includes the summary; the progress page renders a phase table, paired contrast, and
   warnings.
4. Verification: sparse and missing-data tests; production rebuild rendered the section; live
   flagship on a clean database and 11-page accessibility check. Gate: **9 passed, 0 failed,
   1 skipped**; 1,320 backend + 171 frontend tests / 808.6s backend.

## Round 79 — Expert-authorization gate for authored preparation

**Scope:** review attestations never affected playback and authored protocols had no authorization
state. A protocol could not be marked as requiring expert review.

1. Migration `v035` adds append-only authorization decisions bound to the exact protocol version and
   digest.
2. Authored protocols accept `requires_expert_authorization`. Eligibility requires two distinct
   `approved_with_scope` reviews for the current digest and no rejected or needs-changes review.
3. A separate operator decision (`authorized`, `denied`, `revoked`) records scope, rationale, and
   attestation; the operator cannot be one of the reviewers. Disabled protocols cannot be authorized.
4. Preview and session launch reject a gated protocol unless the latest decision is `authorized`;
   the catalogue marks it disabled and shows its state.
5. Verification: gated preview is blocked, two reviews enable eligibility, authorization enables
   preview, revocation blocks it, disabled decision rejected; migration tests, platform suite,
   live flagship, and 11-page accessibility check. Gate: **9 passed, 0 failed, 1 skipped**; 1,319
   backend + 171 frontend tests / 800.2s backend.

## Round 78 — Atomic retention answers and follow-up completion

**Scope:** a retention answer updated the trial, observation, follow-up payload, and event
separately; completion updated the follow-up, observation, session, and event separately.

1. `answer_trial_atomic` accepts a follow-up payload merge, committed with the answer.
2. `complete_followup_atomic` commits follow-up status/payload, the retention observation,
   `followup.completed`, and session closure in one transaction; a second completion is rejected.
3. Verification: a missing follow-up rolls back the retention answer to `assigned`; a duplicate
   completion adds no observation or event; full platform suite and live browser flagship. Gate:
   **9 passed, 0 failed, 1 skipped**; 1,317 backend + 171 frontend tests / 791.7s backend.

## Round 77 — Atomic reflection advance

**Scope:** advancing out of reflection with a reflection payload called `record_reflection`, which
committed the observation and event before the phase transition. A failure left a recorded
reflection in a phase that had not advanced.

1. `_reflection_observation` builds the pending self-report; `record_reflection` reuses it.
2. `_check_phase_complete` returns the reflection event and observation for the transition when a
   payload is supplied, and still accepts a reflection recorded earlier via its endpoint.
3. Verification: injected transition failure leaves the reflection phase with no observation; retry
   commits exactly one reflection and event; full platform suite and live browser flagship. Gate:
   **9 passed, 0 failed, 1 skipped**; 1,315 backend + 171 frontend tests / 777.5s backend.

## Round 76 — Atomic skip/stop and comfort events

**Scope:** `_check_phase_complete` appended `preparation.skipped`, `preparation.stopped`, and
`experience.skipped` events and recorded the post-preparation comfort observation before the phase
transition committed. A failed transition left those records behind.

1. `_check_phase_complete` now returns pending events and an optional comfort observation.
2. `transition_session` inserts that observation and the pending events in the same transaction as
   the phase update.
3. Verification: an injected transition failure leaves no `preparation.skipped` event and an
   unchanged event sequence; full platform suite and live browser flagship. Gate: **9 passed, 0
   failed, 1 skipped**; 1,314 backend + 171 frontend tests / 792.8s backend.

## Round 75 — Atomic trial answers

**Scope:** answering a trial updated the row, inserted an observation, appended
`training.answered`, and assigned the next trial as separate commits. A late failure left an
answered trial that could not be re-answered and had no observation or successor.

1. `store.answer_trial_atomic` conditionally updates the assigned trial and commits its observation,
   events, and optional next trial in one transaction.
2. `_prepare_trial` accepts projected statistics so the next adaptive item is chosen as if the
   current answer were already recorded.
3. Verification: a duplicate next-trial index rolls back to an assigned trial with no observation
   and an unchanged event sequence; full platform suite and live browser flagship. Gate: **9 passed,
   0 failed, 1 skipped**; 1,313 backend + 171 frontend tests / 784.0s backend.

## Round 74 — Atomic phase transitions

**Scope:** advancing a phase committed `phase.completed`, the phase update, the next trial, and
`session.phase_changed` separately. A trial-insert failure left the session advanced with no trial.

1. `_prepare_trial` builds an assignment (policy decision, deterministic item, answer key, event)
   without writing; `_assign_trial` reuses it for session creation.
2. `store.transition_session` commits the phase/status update, ordered events, and optional trial in
   one `BEGIN IMMEDIATE` transaction; any exception rolls back.
3. `advance()` builds the ordered events and optional next trial, then calls the transaction.
4. Verification: duplicate-trial conflict leaves phase, status, events, and open trial unchanged;
   full platform suite and live browser flagship. Gate: **9 passed, 0 failed, 1 skipped**; 1,312
   backend + 171 frontend tests / 801.8s backend.

## Round 73 — Atomic session creation

**Scope:** session creation committed the session row, then appended `session.created` and assigned
the first trial in separate transactions. A failure after the insert left an orphan session with
sequence 0 and no open trial.

1. `store.create_session` accepts the creation event and inserts the session, scheduled follow-up,
   and `session.created` at sequence 1 in one transaction.
2. The service no longer appends that event separately. A failure while recording the comfort
   baseline or assigning the first trial deletes the new session and re-raises the original error.
3. Verification: full platform suite plus an injected assignment failure that leaves no session.
4. Other multi-step transitions remain non-transactional and are documented as a gap. Gate:
   **9 passed, 0 failed, 1 skipped**; 1,311 backend + 171 frontend tests / 766.6s backend.

## Round 72 — Structured storage failures and signature fingerprint pinning

**Scope:** a SQLite failure surfaced as an unstructured 500, and the offline signature verifier
trusted the manifest's embedded public key, so replacing both manifest and key was undetectable.

1. `storage_error_handler` returns 503 `storage_unavailable` with `Cache-Control: no-store`, path,
   and code. It logs only the request path and exception type, never SQL, filesystem paths, or data.
   The handler is registered in the real app and in the API test fixture.
2. Read and write failure-injection tests patch store methods to raise `OperationalError`; they assert
   the envelope, the absence of SQL/table text, and that no partial session row appears.
3. `verify_signed_export.py` accepts `--expected-fingerprint`, checks it against the supplied or
   embedded key, rejects an embedded key id that does not match the key, and reports
   `fingerprint_pinned`.
4. The documentation states that pinning detects key substitution only when the fingerprint came from
   a separate trusted channel; it is not identity or timestamp.
5. Gate: **9 passed, 0 failed, 1 skipped**; 1,310 backend + 171 frontend tests / 658.2s backend.

## Round 71 — Saved-world revision history

**Scope:** editing a saved world overwrote its atmosphere and props in place. Branches preserved a
new record, but the edited world itself had no recoverable history despite the architecture claiming
persistent, editable worlds.

1. Additive `v034_platform_world_revisions` stores revision number, name, atmosphere, specification,
   source, timestamp, and SHA-256 content digest, unique per world and revision.
2. Create, rename, atmosphere edit, props edit, and restore append revisions; restore copies the
   earlier specification into a **new** revision. At most 50 recent revisions are retained and world
   deletion removes its revisions.
3. `GET /worlds/saved/{id}/revisions` returns metadata without full specifications;
   `POST /worlds/saved/{id}/restore` appends a restore revision.
4. The world library gains History and per-revision Restore, with an explicit append-only note.
5. Verification: API lifecycle test, migration tests, full browser flow with two restores, a11y.
   Gate: **9 passed, 0 failed, 1 skipped**; 1,307 backend + 171 frontend tests / 811.3s backend.

## Round 70 — Reproducible trial analysis

**Scope:** users could export a trial CSV but had no documented, deterministic way to summarize it
without writing analysis code.

1. `trial_analysis.py` produces per-dimension means, medians, population SD, observed range,
   percentile bootstrap intervals, confidence and latency summaries, and phase counts.
2. Data quality counts and warnings cover unanswered trials, invalid scores, duplicate identifiers,
   missing confidence, negative latency, and small samples. Invalid bootstrap counts are rejected.
3. `scripts/analyze_trials.py` accepts the CSV export, supports JSON or Markdown, a bounded
   bootstrap count, a fixed seed, and optional output file.
4. The report states that it performs no hypothesis test, no causal inference, and no
   generalized-improvement claim.
5. Verification: five unit tests plus a CLI smoke run; full gate. Gate: **9 passed, 0 failed,
   1 skipped**; 1,307 backend + 171 frontend tests / 764.5s backend.

## Round 69 — HYPNOS comfort baseline and change

**Scope:** guided preparation stored comfort after a step or preparation but never a baseline, so
the studio could not show whether comfort changed.

1. Guided-session creation accepts a required 0–10 `comfort_before` from the studio and stores it
   as a self-report observation with `timing: before_preparation`; after-preparation checks carry
   `timing: after_preparation`.
2. History exposes before, after, and change alongside the raw checks.
3. The studio requires a valid baseline to start and displays before → after (change).
4. Verification: service test covers baseline, after, timing, change, and invalid input; Playwright
   enters a baseline and sees it in history; a11y. Gate: **9 passed, 0 failed, 1 skipped**; 1,302
   backend + 171 frontend tests / 551.9s backend.

## Round 68 — Behavioural trials CSV export

**Scope:** research users could export the whole local database as JSON but could not obtain an
analysis-ready trial table without writing their own extractor.

1. `GET /data/export/trials.csv` returns one row per assigned trial for a single pseudonym, with
   session, workflow, phase, exercise, dimension, difficulty, status, score, confidence, latency,
   timestamps, and response. Unanswered trials stay as rows with empty outcome fields.
2. Cells beginning with spreadsheet formula prefixes are neutralized, and the response is
   attachment-only with `no-store`.
3. The settings surface accepts a pseudonym and downloads the CSV.
4. Verification: service test parses the header and row, checks pseudonym isolation and formula
   neutralization; Playwright downloads and inspects the CSV; a11y. Gate: **9 passed, 0 failed,
   1 skipped**; 1,302 backend + 171 frontend tests / 498.7s backend.

## Round 67 — Interrupted-session recovery and duplicate-answer protection

**Scope:** persistence was tested in a single process, but restart, pause, cancellation, and two
service instances answering the same trial were not exercised.

1. A restarted `PlatformService` reopens the persisted session with byte-identical events, the
   original completed trial, and valid continuation.
2. Pause blocks advancement and answers; resume restores work; cancel is terminal and cannot be
   repeated or advanced.
3. The atomic `WHERE status = 'assigned'` trial update now maps a lost race to `PlatformConflict`
   instead of an untyped `ValueError`. Two concurrent service instances produce exactly one answer,
   one event, and one observation. Gate: **9 passed, 0 failed, 1 skipped**; 1,301 backend + 171
   frontend tests / 538.4s backend.

## Round 66 — Local integrity diagnostics

**Scope:** local-first data could be exported and erased, but there was no way to check whether
stored rows still formed a coherent record.

1. `GET /data/integrity` performs a read-only check for orphaned trials, events, observations,
   follow-ups, APIT assessments, and APIT trials; foreign-key violations; invalid session phases;
   authored-protocol digest mismatches; and APIT registration protocol-digest drift.
2. The settings surface runs the check, shows issue groups and counts, and states that the check
   never repairs or deletes data.
3. Verification: a clean database test and a deliberately corrupted database test (orphan event,
   bad registration digest, malformed authored protocol); Playwright runs the check on a clean
   store; a11y. Gate: **9 passed, 0 failed, 1 skipped**; 1,299 backend + 171 frontend tests /
   766.6s backend.

## Round 65 — HYPNOS session history

**Scope:** guided-preparation sessions persisted, but the preparation studio could not show a
pseudonym's prior sessions, step completion, comfort checks, or reflection.

1. `GET /preparation/history` returns recent guided-preparation and protocol-bearing sessions with
   protocol title/class/digest, phase/status, completed steps, observed comfort checks, reflection,
   and stopped/skipped flags.
2. The preparation studio adds a pseudonym-scoped Session history panel with reopening links.
3. Self-report comfort and reflection are labelled single-item, unvalidated measures with no
   outcome or efficacy claim.
4. Verification: service/API test covers completion, comfort, protocol summary, and pseudonym
   isolation; Playwright completes a step, reloads history, and checks the record; a11y. Gate:
   **9 passed, 0 failed, 1 skipped**; 1,298 backend + 171 frontend tests / 667.7s backend.

## Round 64 — APIT sample-size and interim position

**Scope:** without a planned denominator, the analysis could not say whether data were interim,
final, or insufficient.

1. Analysis plans may record a planned complete sample per primary arm and up to five strictly
   increasing interim looks; validation rejects looks without a denominator, duplicates,
   descending values, and looks at or above the plan.
2. `/analysis` reports primary-arm completion, crossed and next looks, and a maturity label, and
   attaches the maturity to any effect estimate.
3. The research page accepts the denominator and looks, displays the locked plan, and shows the
   current sample position.
4. The platform explicitly does not implement alpha spending, stopping boundaries, or independent
   oversight.
5. Verification: plan-validation tests, monitoring unit tests across all maturity states, Playwright
   lock and position display, and a11y. Gate: **9 passed, 0 failed, 1 skipped**; 1,298 backend + 171
   frontend tests / 778.6s backend.

## Round 63 — in-place authored prop editing

**Scope:** authored props could only be set when a world was created; correcting a label or moving
a bench required saving a duplicate world.

1. `POST /worlds/saved/{id}/props` replaces the owner's authored-prop list, regenerating the
   deterministic base and leaving generated objects, seed, time, weather, and lineage intact.
2. Empty lists remove authored props; unsupported kinds, out-of-range positions, foreign owners, and
   missing worlds are rejected.
3. The world library gains Edit props with per-row kind/label/position controls, add/remove, and
   validation.
4. Verification: API lifecycle test extended through rehearsal and branching; Playwright edits,
   adds, and saves props then rehearses the edited world; a11y. Gate: **9 passed, 0 failed,
   1 skipped**; 1,296 backend + 171 frontend tests / 645.4s backend.

## Round 62 — local Ed25519 signatures for APIT manifests

**Scope:** manifests detected corruption but a recipient could not distinguish an unmodified
manifest from one edited along with its digest.

1. `signing.py` creates an Ed25519 key only on explicit request and stores it outside the database
   with owner-only permissions where supported; the private key is never returned.
2. `GET /apit/export/manifest/signed` signs the canonical manifest; the signature covers every field
   except itself and embeds the public key and fingerprint.
3. `scripts/verify_signed_export.py` verifies offline and rejects tampering.
4. The research page creates a key and downloads a signed manifest.
5. Verification: key creation/idempotency/rotation, signature verification, tamper rejection, an
   offline valid/invalid pair, Playwright, and a11y. Gate: **9 passed, 0 failed, 1 skipped**; 1,296
   backend + 171 frontend tests / 763.2s backend.

## Round 61 — authored non-clinical preparation protocols

**Scope:** HYPNOS shipped only three fixed protocols; there was no authoring path, despite protocol
authoring being part of the product requirement.

1. Migration v033 adds an immutable table of authored protocol snapshots.
2. Server validation enforces enabled content classes, 1–6 steps, 10–120 seconds per step, a 15-minute
   ceiling, channel lengths, and rejects clinical/hypnosis framing and coercive suggestion patterns.
3. Protocol IDs are content-addressed and idempotent; stored digests are verified on load.
4. Authored protocols play through the shared lifecycle with the same consent, comfort, pause, and
   stop controls; they cannot be edited, preserving session interpretability.
5. `/platform/preparation` gains a composer; Playwright authors a protocol, reloads the catalogue,
   and starts a session with it. Gate: **9 passed, 0 failed, 1 skipped**; 1,295 backend + 171
   frontend tests / 778.2s backend.

## Round 60 — paired change and baseline-adjusted APIT contrast

**Scope:** the exploratory effect ignored baseline imbalance and reported no within-arm change.

1. Each arm reports paired baseline→transfer change with n and a percentile bootstrap interval when
   n≥3.
2. A secondary ANCOVA-style contrast adjusts transfer for baseline with one covariate and reports a
   bootstrap interval, baseline coefficient, and arm counts.
3. The adjustment is labelled exploratory and model-dependent; the raw contrast remains primary.
4. The research page shows the change column and adjusted contrast.
5. Verification: a constructed fixture with known within-arm effect recovers 0.10 after adjustment
   while the raw difference is 0.30; suppression below three per arm is tested; Playwright and a11y
   pass; gate **9 passed, 0 failed, 1 skipped**; 1,293 backend + 171 frontend tests / 768.8s backend.

## Round 59 — sealed APIT block allocation

**Scope:** the APIT block order was a deterministic hash of public metadata, so assignment could be
precomputed and allocation concealment was nominal.

1. Protocol `apit-v2.2`: a system-random arm order is generated when a block opens and persisted.
2. Migration v032 adds the allocation table and `allocation_method` on enrollments.
3. Analysis reports `allocation_methods` and warns on mixed sequences; the research page displays
   the method and warning.
4. Legacy `derived_block_v1` rows remain readable and are not silently relabelled.
5. Verification: migration v31→v32 on an existing database; sealed-order test; export includes the
   realized block order; 52 focused tests; full Playwright and a11y pass; gate **9 passed, 0 failed,
   1 skipped**; 1,291 backend + 171 frontend tests / 725.4s backend.

## Round 58 — authored world props and APIT condition-text integrity

**Scope:** generated worlds could not accept a user-positioned object, and the fixed-presentation
condition text claimed the scene stayed visible even though every arm hides it before independent
reconstruction.

1. `SaveWorldRequest` and the world bundle accept up to eight typed `authored_props`.
2. The server regenerates the deterministic base world and appends marked authored objects; bad
   kinds, labels, duplicates, or out-of-bounds positions are refused.
3. Authored props survive atmosphere edits, branching, rehearsal start, and export/import.
4. The worlds UI adds/removes authored props, previews them in plan/walk view, and saves them.
5. Corrected the APIT fixed-presentation description and added an explicit design limitation: the
   fixed and adaptive arms differ in difficulty policy, not scaffold persistence.
6. Verification: saved-world lifecycle API test, full Playwright authored-prop round trip, a11y
   11 pages; gate **9 passed, 0 failed, 1 skipped**; 1,290 backend + 171 frontend tests / 644.7s.

## Round 57 — descriptive replay quality report

**Scope:** replay windows were validated structurally but produced no summary of spread, flat
features, low-quality windows, or outliers.

1. Added `imagina-replay-quality-v1`: per-feature mean/SD/range, robust-outlier count, flat flag,
   usable fraction, mean window duration, and flags.
2. Replay responses include the report; the sensor page displays usable fraction, outliers, window
   duration, flags, and the descriptive-only caveat.
3. Verification: pure checks cover a flat feature and a robust outlier; the replay test asserts the
   report; Playwright sees `usable 100%` and the caveat; gate **9 passed, 0 failed, 1 skipped**;
   1,290 backend + 171 frontend tests / 849.2s backend.

## Round 56 — offline sensor replay foundations

**Scope:** the platform had typed neural/physiological observation labels but no validated import
path, quality contract, or inspection surface; real devices and decoding remain unavailable.

1. Added `imagina-sensor-replay-v1`: bounded modality-specific windows with sampling rate, units,
   quality, finite features, and `research_local`/`simulated` authorization.
2. `POST /sessions/{id}/observations/replay` persists one labelled observation per window and an audit
   event; overlapping windows, unsupported modalities, self-report authorization, and non-finite
   features are rejected.
3. `GET /sessions/{id}/observations` exposes labelled records.
4. New `/platform/sensors` surface imports a JSON bundle and lists stored observations, with explicit
   replay-only, non-decoding boundaries.
5. Verification: contract, persistence, authorization, and overlap tests; Playwright imports three
   windows and reloads them; a11y includes the new page; gate **9 passed, 0 failed, 1 skipped**;
   1,289 backend + 171 frontend tests / 805.0s backend.

## Round 55 — per-protocol-version APIT analysis

**Scope:** the analysis warned about mixed protocol versions but still pooled them by default, so a
user could read a contrast spanning incompatible stage mechanics.

1. `analysis()` accepts an optional `protocol_version` and filters enrollments, assessments, counts,
   data-quality checks, and the registration lookup to that version.
2. The response reports `filtered_protocol_version`; an unknown version yields empty counts rather
   than silently falling back.
3. When mixing is detected, the research UI offers “Analyze <version> only” and labels the filtered
   view.
4. Verification: service test covers mixed, filtered, legacy, and unknown versions; a live browser
   check selected the filter and displayed `enrolled 1`; gate **9 passed, 0 failed, 1 skipped**;
   1,287 backend + 171 frontend tests / 869.3s backend.

## Round 54 — simulated pipeline recovery

**Scope:** the APIT estimator had no executable check that it recovers a known effect or that its
bootstrap interval behaves under repeated sampling.

1. `simulate_recovery()` generates independent synthetic arms from a declared toy model and runs the
   production `analysis_summary`, including its bootstrap interval.
2. `GET /apit/model-recovery` exposes estimable rate, mean estimate, bias, coverage, and interval
   width under bounded parameters.
3. Research UI runs the check and displays the generator assumptions and the “not power analysis”
   warning.
4. Verification: null and positive-effect recovery and range-rejection tests; Playwright asserts the
   synthetic panel; gate **9 passed, 0 failed, 1 skipped (docker)**; 1,286 backend + 171 frontend
   tests / 772.5s backend.

## Round 53 — APIT export and manifest digests

**Scope:** APIT exports had no content digest, so a downloaded file could be edited without a
machine-checkable trace.

1. Export now carries `export_digest`: SHA-256 over canonical JSON excluding `export_digest` and
   `exported_at`.
2. `GET /apit/export/manifest` returns the export digest, protocol digest, registration plan digests,
   and counts.
3. Research UI downloads the manifest and states that it detects content changes, not authorship.
4. Verification: digest stability across exports, tamper mismatch, manifest equality, Playwright
   download of a valid manifest; gate **9 passed, 0 failed, 1 skipped (docker)**; 1,284 backend +
   171 frontend tests / 782.1s backend.

## Round 52 — server-enforced retention delay

**Scope:** APIT described a delayed retention stage, but the server let it start immediately, and the
protocol version had not changed despite content changes.

1. Require a completed independent-reconstruction assessment before retention.
2. Reject retention until 24 hours after that assessment; return the due time.
3. Expose `retention_policy` in the protocol and state the window in the trial UI.
4. Bump the protocol to `apit-v2.1`; report all protocol versions and flag mixed-version experiments.
5. Verification: missing-anchor, early-retention, and delayed-start tests; mixed-version analysis
   test; Playwright confirms the early-retention rejection; gate **9 passed, 0 failed, 1 skipped
   (docker)**; 1,283 backend + 171 frontend tests / 723.9s backend.

## Round 51 — local APIT pre-analysis lock

**Scope:** APIT had a versioned protocol and a prose analysis plan, but an analyst could change the
contrast or missing-data rule after seeing data. No external preregistration is available here.

1. Add a canonical SHA-256 digest to the protocol response.
2. Add `platform_apit_registrations` (`v031`) storing one immutable plan per experiment and protocol
   version, with protocol and plan digests and creation time.
3. Reject duplicate registration and any version/digest mismatch.
4. Expose `GET/POST /apit/registrations`; include registrations in the export.
5. Mark `/analysis` as registered or exploratory; show the locked plan and digest in the research UI.
6. Verification: registration lock, mismatch, duplicate, wrong-contrast, export, and analysis-flag
   tests; Playwright locks the plan before enrollment; a11y smoke; gate **9 passed, 0 failed,
   1 skipped (docker)**; 1,281 backend + 171 frontend tests / 621.3s backend.

## Round 50 — APIT condition delivery made real

**Scope:** APIT advertised five conditions, but all practice stages generated the same
`scene-recall-v1` item at a fixed 0.5 difficulty, the scene stayed visible in both supported and
independent reconstruction, and the active control never ran its navigation task. The labels implied
manipulations that did not exist.

1. Reduce assignment to three conditions whose procedures are implemented: fixed scene
   presentation, adaptive-difficulty scene presentation, and an active navigation control.
2. Make practice-stage exercises condition-aware; keep baseline, transfer, and retention common.
3. Implement a deterministic adaptive staircase and expose `condition`, `difficulty`, and
   `scaffold_visible` on trials.
4. Show the scene only in supported reconstruction; independent/baseline/retention require hiding it
   before responding.
5. Add navigation response support to the APIT trial runner and protocol UI.
6. List unimplemented interactive and scene-free imagery conditions under
   `condition_delivery.not_offered`; exclude them from blocks.
7. Verification: 13 APIT tests including condition-task, stair-case, and scaffold-visibility
   assertions; Playwright hides a baseline scene and then runs the transfer flow; a11y smoke; gate
   **9 passed, 0 failed, 1 skipped (docker)**; 1,279 backend + 171 frontend tests / 491.4s backend.

## Round 49 — home recommended practice and catalogue consistency

**Scope:** home showed recent sessions but no recommended next practice, despite the spacing policy
already producing one. Current docs and the HYPERION home copy still said five exercise families.

1. Load `/progress/{pseudonym}` on home and render the real `next_practice` with status, dimension,
   suggested difficulty, due date, and a deep link that preselects the dimension in the Lab; state
   that it is a suggestion, not improvement.
2. Add one shared dimension-label map, fixing missing labels in Lab and progress.
3. Correct the current family count to seven in the home copy, North Star, report, matrix, and brief.
4. Repair mojibake in four current-status documents exposed during the consistency pass.
5. Verification: Playwright asserts the recommendation card, deep link, and preselected focus;
   TypeScript/build clean; repository gate **9 passed, 0 failed, 1 skipped (docker)**;
   1,313 tests / 492.8s.

## Round 48 — rehearsal difficulty and other-path outcomes

**Scope:** the simulator had no explicit difficulty and only showed the chosen scripted reaction.

1. Accept `guided`/`standard`/`challenging` rehearsal difficulty, default `standard`, stored in
   session context and exposed with a `scaffolding` contract.
2. Hide the stage objective in `challenging` until revealed or completed; keep it visible otherwise.
3. Derive each unchosen option's authored reaction from the scenario and expose it as an alternative.
4. Show a collapsed “Other path not taken” in dialogue history.
5. Verification: service tests for scaffolding/default/invalid values and alternatives; Playwright
   asserts the alternative disclosure; accessibility smoke. Repository gate **9 passed, 0 failed,
   1 skipped (docker)**; 1,313 tests / 484.6s.

## Round 47 — parallel-form retention consistency

**Scope:** the delayed check had one held-out score, so users and analysts could not see whether two
equivalent forms at the same occasion agreed.

1. Add an optional second `scene-recall-v1` form (different seed, same 0.6 difficulty).
2. Preserve form 1 exactly as the primary `objective_score`; add per-form scores, mean, and absolute
   difference with a note that this is not test–retest reliability or transfer evidence.
3. Show the second form and the descriptive difference in the session runner; add a progress column.
4. Verification: service test with distinct scenes and exact scoring; flagship E2E completes both
   forms; accessibility smoke. Repository gate **9 passed, 0 failed, 1 skipped (docker)**; 1,312
   tests / 563.6s.

## Round 46 — HYPNOS review attestations

**Scope:** gated protocols showed a static label with no auditable review path. The gate itself is
correct and stays closed.

1. Add a SHA-256 digest for each protocol and a `platform_protocol_reviews` table (`v030`).
2. Record reviewer id/role, decision, version, digest, scope, conditions, conflicts, and date;
   reject digest/version mismatch, future dates, and unaffirmed attestation.
3. Expose review count/status and digest in the catalogue; show records in exports and counts.
4. Never change `authorization` or enable playback: a test records approval and asserts
   `ProtocolDisabled` still raises.
5. Verification: migration upgrade, API contract/export test, catalogue rendering, Playwright and
   accessibility smoke. Repository gate **9 passed, 0 failed, 1 skipped (docker)**; 1,311
   tests / 761.4s.

## Round 45 — object manipulation exercise

**Scope:** HYPERION covered spatial transformation but no task required tracking object state across
a sequence of moves.

1. Add `assembly-v1`: three labelled blocks on two pegs, 2–5 valid top-block moves, four final
   configurations, exact scoring, chance 0.25.
2. Keep the answer server-side and generate candidates by reversing/swapping pegs and seeded fills.
3. Generalize the choice renderer to show initial peg state and move list alongside fold items.
4. Add the progress label and E2E trial helper.
5. Verification: determinism/move-count/options/scoring test, updated policy coverage, flagship and
   Playwright with 0 console errors, accessibility smoke. Repository gate **9 passed, 0 failed,
   1 skipped (docker)**; 1,310 tests / 733.5s.

## Round 44 — authored scene partners and reactions

**Scope:** custom scenarios had a participant-only cast and no reactions, so the dialogue feature
vanished exactly when users authored their own situation.

1. Accept one optional named scene partner and two fixed option-specific lines per decision stage.
2. Reject lines without a partner or decision prompt, a single missing line, or overlong text.
3. Store the partner as `scene_partner` with an explicit “not an AI character” objective; reuse the
   existing event-log and `character_turns` dialogue path.
4. Add authoring fields for partner and replies; verify persisted cast/reaction through Playwright.
5. Verification: API test for cast, reactions, and both rejection paths; E2E authoring plus fetch;
   accessibility smoke. Repository gate **9 passed, 0 failed, 1 skipped (docker)**; 1,309 tests /
   821.3s.

## Round 43 — APIT baseline and expectancy balance

**Scope:** expectancy was recorded before assignment but omitted from the export and invisible in the
analysis readout. Baseline imbalance was also unreported.

1. Include `expectancy` and `expectancy_prompt_version` in the APIT export.
2. Add per-arm baseline and expectancy n/mean to `/apit/analysis`, plus recorded/missing expectancy
   counts and an explicit “unvalidated single item, not adjusted” note.
3. Render a descriptive balance table and expectancy-missing line on the research surface.
4. Verification: unit test asserts arm means, counts, and wording; export test asserts both fields;
   Playwright checks the table and counts with 0 console errors; accessibility smoke. Repository gate
   **9 passed, 0 failed, 1 skipped (docker)**; 1,308 tests / 731.9s.

## Round 42 — mental transformation exercise

**Scope:** HYPERION had five exercise families and no transformation task beyond 2D rotation.

1. Add `fold-v1`: 1–3 folds of a 3×3 sheet, one punched cell, and four distinct pierced-cell choices.
2. Compute the fold chain over all nine cells server-side; answer stays server-held; chance 0.25.
3. Add the generic `choice` task renderer, with fold sequence, punch location, and option buttons.
4. Extend scoring, expected chance, policy coverage, progress labels, and the E2E trial helper.
5. Verification: determinism/options/scoring unit test, updated coverage-floor test, flagship flow,
   Playwright fold trial with 0 console errors, accessibility smoke. Repository gate
   **9 passed, 0 failed, 1 skipped (docker)**; 1,307 tests / 752.9s.

## Round 41 — scripted rehearsal characters

**Scope:** every scenario declared a cast, but no character ever appeared and decisions had no
consequence beyond a stored string. This closes the smallest honest slice of interactive characters.

1. Add authored `reactions` to public-speaking pace/question decisions and the interview detail
   decision; each maps an option to one character line.
2. Add character objectives to the built-in cast.
3. Record the matched reaction in `experience.stage_completed`; return it from the stage call and
   expose `character_turns` in the session snapshot, so history survives reload.
4. Render a cast panel and persistent dialogue history in the experience phase.
5. Verification: flagship flow asserts two turns, character ids, and an exact authored line;
   Playwright sees cast objectives and both reaction lines with 0 console errors; accessibility smoke.
   Repository gate **9 passed, 0 failed, 1 skipped (docker)**; 1,306 tests / 764.4s.

## Round 40 — transparent spacing and rest

**Scope:** progress reported static counts but offered no schedule. Users had no honest way to see
when a dimension was next due, and nothing protected rest.

1. Add `spacing-v1`: 1, 2, 4, then 7 days after each practised block, per dimension.
2. Order goal-selected dimensions first, then due/new, then next-due; expose next-due timestamps,
   source counts, suggested exercise, and suggested difficulty.
3. Treat same-day practice as `practised_today` and return a rest message; no streak, return-frequency,
   or engagement term exists.
4. Return the plan inside `GET /progress/{user_id}` and render a Practice rhythm panel with the
   heuristic label, rest note, per-dimension due list, and a Lab link.
5. Verification: **5 unit tests** (empty history, goal priority, interval expansion, rest,
   malformed timestamp), flagship plan assertions, Playwright rhythm/label/rest/Lab checks with 0
   console errors, accessibility smoke. Repository gate **9 passed, 0 failed, 1 skipped (docker)**;
   1,306 tests / 768.5s.

## Round 39 — portable world bundles

**Scope:** saved worlds were trapped in one local database. There was no way to move a world recipe
between machines or share it without exporting unrelated sessions.

1. Add `imagina-world-bundle-v1` export containing only name, template, seed, atmosphere, timestamp,
   and provenance. Pseudonym, world id, generated objects, and sessions are excluded.
2. Add strict import: exact schema version, owner pseudonym, name length, known template, signed
   32-bit non-boolean seed, and non-empty atmosphere. Import regenerates the world rather than trusting
   a submitted object graph.
3. Add typed API contracts and owner-only export (`403` for another pseudonym, `404` when absent).
4. Add per-world Export and a labelled Import world file control to `/platform/worlds`, with
   download/notice/error handling.
5. Verification: **12 backend tests** cover round-trip identity, ownership, missing world, and eight
   invalid bundles; the API test covers 403 and 422. Playwright downloads the bundle, asserts schema
   and absent identifiers, imports a renamed copy, sees three worlds, deletes all, and reports 0
   console errors. Repository gate **9 passed, 0 failed, 1 skipped (docker)**, 1,301 tests / 583.9s.

## Round 38 — frontend dead-code cleanup and inert polling fix

**Scope:** repository lint carried 25 warnings. Two were substantive: five `catch { /silent/ }` blocks
were regex literals with no effect rather than comments, and `useLiveNeuroadaptiveDemo` exposed an
`autoPoll` flag whose interval ref was never started.

1. Replace the five no-op regex catches with explicit comments.
2. Start a 4-second interval when `autoPoll` is on, read the latest `refresh` through an effect-updated
   ref, and clear the interval on cleanup.
3. Remove unused props, imports, interfaces, and local values across the legacy imagina panels and
   hooks; fix both exhaustive-dependency warnings by binding `refreshAll` locally.
4. Remove an unused E2E variable rather than assigning it without a later read.
5. Verification: TypeScript clean, **ESLint 0 errors / 0 warnings**, production build 45 routes; two
   hook tests cover disabled polling, the 4-second refresh with expected request paths, and unmount
   cleanup. Repository gate **9 passed, 0 failed, 1 skipped (docker)**, 1,289 tests / 723.2s.

## Round 37 — browser-local interface access preferences

**Scope:** the platform honoured the operating-system reduced-motion query but offered no in-product
access settings, and settings covered data only.

1. Add a cached external preference store with safe parsing of absent or malformed JSON, boolean
   coercion, and `data-motion`/`data-text` root attributes.
2. Mount a synchronizer in the platform shell so the choice applies on every surface and follows
   storage events across tabs.
3. Add "reduce interface motion" and "larger interface text" (16→18px) toggles to Settings, with an
   explicit statement that they supplement rather than replace OS settings.
4. Add CSS overrides that zero animation/transition duration and disable smooth scrolling when the
   preference is on.
5. Verification: four store tests; Playwright enables both preferences, confirms computed 18px,
   reloads and confirms persistence, asserts no horizontal overflow on Settings and Home, restores
   defaults, and reports 0 console errors; accessibility smoke passes. Repository gate **9 passed, 0
   failed, 1 skipped (docker)**, 1,287 tests / 813.6s.

## Round 36 — pre-assignment APIT expectancy

**Scope:** APIT recorded consent and balanced-block assignment but no expectancy, so groups could not
be checked for differences in expected benefit.

1. Additive migration `v029_platform_apit_expectancy` adds `expectancy` and
   `expectancy_prompt_version` with an experiment/rating index.
2. Enrollment now requires an integer 1–7 rating captured before assignment; invalid or missing
   values raise `PlatformInvalid` and the API returns 422.
3. The protocol response publishes the prompt, anchors, range, timing, and the rule that expectancy
   is a descriptive covariate only.
4. The research page adds a labelled 1–7 selector, records it at enrollment, and echoes it with the
   assignment. Export includes both fields.
5. Verification: APIT suite **11 passed**; focused backend suite **75 passed**; Playwright enrolls at
   6/7 with 0 console errors; accessibility smoke passes. Repository gate **9 passed, 0 failed,
   1 skipped (docker)**, 1,283 tests / 722.5s.

## Round 35 — saved-world search, sort, and count

**Scope:** the library listed up to fifty saved worlds by recency only, with no way to find one.

1. `filterWorlds` searches name, template, time, and weather case-insensitively and sorts by
   recency or name without mutating the input.
2. The worlds page adds a labelled search field, sort selector, visible/total count, and a distinct
   no-match message. Controls appear only when worlds exist.
3. Verification: **4** filter tests; Playwright fills, clears, and sorts the library with 0 console
   errors; accessibility smoke passes. Repository gate **9 passed, 0 failed, 1 skipped (docker)**,
   1,282 tests / 730.1s.

## Round 34 — registered N-of-1 design templates

**Scope:** the platform could run APIT group infrastructure but had no way to record a single-person
a-priori design with a comparator, a balanced schedule, a fixed analysis, a stopping rule, and a
delayed transfer check.

1. Additive migration `v028_platform_protocols` stores an immutable design record with a SHA-256
   digest over canonical plan JSON.
2. `protocols.py` builds three comparator templates, a seeded counterbalanced A/B schedule,
   a fixed median-difference bootstrap analysis, a stopping rule, a blinding caveat, and explicit
   limitations. Out-of-range designs raise `PlatformInvalid`.
3. Four `/research/protocols` routes list templates, list per pseudonym, register, and withdraw.
   Records join the local export and both erasure paths; counts include `registered_protocols`.
4. The research page exposes the form, schedule chips, digest, JSON download, and withdrawal. The
   surface states that no sessions are attached and no outcome is computed.
5. Verification: **9** protocol tests and **83** focused backend tests pass; Playwright registers and
   withdraws a design with 0 console errors; accessibility smoke passes. Repository gate **9 passed,
   0 failed, 1 skipped (docker)**, 1,278 tests / 735.5s.

## Round 33 — local narration voice and speed

**Scope:** narration used one device voice at a fixed rate with no way to choose a voice or adjust pace.

1. `NarrationPlayer` becomes a standalone component that lists only voices marked `localService`, sorted
   by name, and applies the chosen voice and a 0.70–1.10× rate.
2. Voice and rate persist in local storage and apply on the next step; pause, resume, and stop remain.
3. Verification: Playwright selects the default voice and changes speed with 0 console errors;
   accessibility smoke passes; no remote audio is requested. Repository gate **9 passed, 0 failed,
   1 skipped (docker)**, 1,269 tests / 744.5s.

## Round 32 — optional breathing pacer

**Scope:** preparation narrated a step but offered no simple visual pacing aid, and no way to self-pace
without following speech.

1. A pure frame function maps elapsed milliseconds to a 4s inhale, 6s exhale, fraction, and cycle
   count, clamping invalid input.
2. `BreathingPacer` starts only on request, updates a circle and phase label, pauses, resets, and shows
   completed cycles. It carries a comfort caveat and performs no measurement.
3. Verification: Vitest **4 passed**; Playwright starts, pauses, and resets the pacer with 0 console
   errors; accessibility smoke passes. Repository gate **9 passed, 0 failed, 1 skipped (docker)**,
   1,269 tests / 807.1s.

## Round 31 — rehearsal stage timing

**Scope:** stages declared `duration_seconds`, but the UI showed it only as static text and discarded
elapsed time.

1. A local timer starts, pauses, resets, and reports elapsed seconds against the suggested duration. It
   never advances or ends a stage.
2. Stage completion sends `elapsed_seconds`, validated to 0–86,400, and the server records it in the
   `experience.stage_completed` audit event.
3. Verification: focused suite **40 passed**; pytest asserts exact stored values; Playwright runs the
   timer and asserts persisted elapsed ≥1s with 0 console errors; accessibility smoke passes.
   Repository gate **9 passed, 0 failed, 1 skipped (docker)**, 1,269 tests / 771.3s.

## Round 30 — in-place world atmosphere editing

**Scope:** a saved world could be renamed, branched, or deleted, but its atmosphere was frozen at save
time, so correcting a time or weather choice required a new record.

1. `update_world_atmosphere` checks ownership, regenerates the same template and seed, and updates time,
   weather, spec, and updated timestamp in place.
2. `POST /worlds/saved/{id}/atmosphere` exposes the edit; blank fields are rejected by schema and
   unknown worlds are 404.
3. The saved-world card gains **Edit atmosphere** with time and weather selects and explicit copy that
   geometry is unchanged.
4. Verification: focused suite **40 passed**; Playwright edits to night/fog and sees the new card and
   rehearsal; accessibility smoke passes. Repository gate **9 passed, 0 failed, 1 skipped (docker)**,
   1,269 tests / 784.9s.

## Round 29 — interactive walkthrough objects

**Scope:** world objects carried an `interactive` flag and a label, but the walkthrough rendered them
as inert geometry.

1. `nearestInteractive` selects the closest interactive object within 2.4 m.
2. The walker emits changes at 5 Hz; the stage highlights the nearby object with emissive material.
3. `WorldInspector` shows the label and kind and offers an examine cue chosen from the object kind,
   such as a sightline check at a lectern or a landmark check at a stone.
4. Verification: Vitest **6 passed**; Playwright exercises the inspector and cue with 0 console
   errors; accessibility smoke passes. Repository gate **9 passed, 0 failed, 1 skipped (docker)**,
   1,269 tests / 769.4s.

## Round 28 — on-screen movement and look controls

**Scope:** the walkthrough required a physical keyboard and drag gestures, so touch users and switch
users could enter but not navigate reliably.

1. `WorldWalkControls` adds pointer-pad move and look buttons. Pointer capture keeps a press alive
   while the pointer leaves the button; Enter and Space also press and release.
2. The walker consumes `imagina:virtual-key` actions and applies yaw and pitch with clamped pitch.
3. A live position readout provides feedback and an accessible `aria-live` update.
4. Verification: Playwright holds Move forward and asserts the position changes, then holds Look right,
   with 0 console errors; accessibility smoke passes. Repository gate **9 passed, 0 failed, 1 skipped
   (docker)**, 1,269 tests / 749.2s.

## Round 27 — locally saved walkthrough viewpoints

**Scope:** users could move through a world but had no way to bookmark or return to a viewpoint.

1. A pure parser validates, de-duplicates, caps at six, and numbers locations.
2. `WorldWaypoints` stores viewpoints in `localStorage` per world, saves the latest camera pose, and
   sends `imagina:teleport` to move the walker.
3. The walker listens for teleport events and keeps eye height.
4. Verification: Vitest **4 passed**; Playwright saves, moves, jumps, and deletes a location with 0
   console errors; accessibility smoke passes. Repository gate **9 passed, 0 failed, 1 skipped
   (docker)**, 1,269 tests / 759.0s.

## Round 26 — objective held-out retention reconstruction

**Scope:** the delayed follow-up recorded only self-report, so the platform had no objective retention
measure.

1. `retention_task` assigns one novel `scene-recall-v1` item in the follow-up phase, reuses an existing
   assignment, and never exposes the answer key.
2. `answer_retention` scores the response, stores a behavioural observation labelled `held_out`, and
   merges `objective_score`, exercise, and dimension into the follow-up payload.
3. Follow-up completion now merges the reflection into the existing payload instead of overwriting the
   objective fields.
4. The follow-up UI loads the scene, accepts one `object: attribute` per line, and reports the score;
   progress shows a Reconstruction column and labels it as an objective held-out check.
5. Verification: focused suite **40 passed**; Playwright loads and answers the retention scene and sees
   the score with 0 console errors; accessibility smoke passes. Repository gate **9 passed, 0 failed,
   1 skipped (docker)**, 1,269 tests / 744.1s.

## Round 25 — per-pseudonym erasure

**Scope:** global erase was the only deletion path, so removing one local pseudonym required deleting
every record on the machine.

1. `delete_user_data` counts and deletes sessions, events, observations, trials, follow-ups, saved
   worlds, and authored scenarios for one `user_id`.
2. `DELETE /api/platform/data/users/{user_id}` requires the phrase `ERASE USER` and reports per-table
   counts plus the explicit exclusion of APIT enrolments, which use a participant identifier.
3. Settings gains a separate pseudonym field, phrase gate, and result status.
4. Verification: pytest proves scoped deletion and preserved foreign records; Playwright erases the
   authored pseudonym; accessibility smoke passes. Focused platform/APIT suite **40 passed**;
   repository gate **9 passed, 0 failed, 1 skipped (docker)**, 1,269 tests / 767.8s.

## Round 24 — authored-scenario deletion

**Scope:** user-authored scenarios could be created and listed but never deleted, leaving permanently
orphaned local records.

1. `delete_custom_scenario` deletes only when `scenario_id` and `user_id` both match; built-ins are
   refused before lookup.
2. `DELETE /api/platform/scenarios/custom/{id}?user_id=` returns 204, foreign pseudonyms 403, repeats
   404, missing pseudonym 422.
3. The simulator library gains a per-scenario Delete button with an explicit browser confirmation and
   clears the selection when the selected scenario is removed.
4. Verification: pytest covers all failure and success paths; Playwright creates, starts, reloads, and
   deletes the scenario with no console errors; accessibility smoke passes. Focused platform/APIT
   suite **39 passed**; repository gate **9 passed, 0 failed, 1 skipped (docker)**, 1,268 tests /
   714.5s.

## Round 23 — locally synthesized positioned ambience

**Scope:** the world specification carried an audio descriptor but the walkthrough was silent.

1. `soundRecipe()` maps known ambience descriptors to deterministic base/filter frequencies with a
   seeded fallback.
2. `WorldSoundscape` synthesizes two oscillators through HRTF panners at prop positions, with a
   low-pass master; the walkthrough publishes camera position/orientation to the audio listener at
   10 Hz.
3. Sound is opt-in; the status reports emitter count; the copy states that the specification stores a
   descriptor and the walkthrough synthesizes it locally.
4. Verification: Vitest **3 passed**; Playwright enables and disables sound, sees the emitter status,
   and reports 0 console errors; accessibility smoke passes; screenshot refreshed. Repository
   `verify.py --quick`: **9 passed, 0 failed, 1 skipped (docker)**, 1,267 tests / 735.5s.

## Round 22 — solid-prop collision in the walkthrough

**Scope:** movement was bounded to the stage but walked through walls, benches, and frames.

1. Extract a pure `isBlocked()` helper with a player-radius pad over each prop footprint.
2. Build obstacle footprints from prop kind and scale; exclude windows and lights.
3. Move on X and Z separately so a blocked axis still permits sliding along the other.
4. Add Vitest coverage for inside, padded edge, clearance, and empty lists.
5. Verification: Vitest **3 passed**; Playwright movement with 0 console errors; accessibility smoke
   passes; walkthrough screenshot regenerated. Repository `verify.py --quick`: **9 passed, 0 failed,
   1 skipped (docker)**, 1,267 tests / 759.8s.

## Round 21 — browser walkthrough of procedural worlds

**Scope:** EIDOLON offered a top-down plan view only; the product claimed immersive experience but had
no navigable environment.

1. `WorldWalkthrough` renders the same world specification in WebGL: floor, palette lighting, props as
   boxes at their specified positions, fog, and boundary-clamped movement.
2. Drag on the canvas changes yaw/pitch; W/A/S/D or arrows move at eye height; position is clamped to
   the stage.
3. The worlds page toggles Plan / Walk and states that props are visual placeholders, not collidable,
   and that XR is untested.
4. WebGL availability is checked before mounting; unsupported browsers get an explicit fallback.
5. Verification: Playwright renders the canvas, sends a movement key, returns to plan view, and reports
   0 console errors; accessibility smoke passes; a real screenshot is stored in
   `docs/platform/assets/platform-world-walk.png`. Repository `verify.py --quick`: **9 passed,
   0 failed, 1 skipped (docker)**, 1,267 tests / 734.6s.

## Round 20 — saved-world variants and ownership checks

**Scope:** a saved world could be renamed or deleted by anyone holding its id, and atmosphere could
only change by creating an unrelated world.

1. Rename and delete now require the owning pseudonym; a mismatch is refused.
2. Migration `v027` adds `parent_world_id` to `platform_worlds`.
3. `POST /worlds/saved/{id}/branch` regenerates the parent’s template and seed with new time/weather,
   records lineage, and leaves the parent untouched.
4. `/platform/worlds` adds a Variant control and shows that a variant derives from another record.
5. Verification: platform + migration suites **51 passed**; Playwright creates and deletes a variant
   while the original survives; build 45 routes. The first repository gate failed on a hard-coded
   schema-version assertion in `test_animus_studio_integrity`, now updated to the head version. Final
   `verify.py --quick`: **9 passed, 0 failed, 1 skipped (docker)**, 1,267 tests / 759.5s.

## Round 19 — completed delayed checks in personal progress

**Scope:** the delayed follow-up was persisted but invisible once completed, so retention could only
be inferred from event history.

1. `completed_followups()` joins follow-ups to sessions and returns the stored reflection payload.
2. `GET /api/platform/progress` includes `retention`, the completed delayed checks for that pseudonym.
3. `/platform/progress` shows completion date, goal, and vividness/control/comfort/agency, explicitly
   labelled self-report and not objective retention or evidence of generalization.
4. Verification: focused platform suite **28 passed**; Playwright loads the section with 0 console
   errors; build 45 routes. Repository `verify.py --quick`: **9 passed, 0 failed, 1 skipped
   (docker)**, backend gauntlet 1,267 tests / 874.9s.

## Round 18 — APIT participant withdrawal

**Scope:** honour the withdrawal term in the consent rather than only acknowledging it.

1. `DELETE /api/platform/apit/participants/{id}` requires the pseudonym to be repeated exactly,
   then deletes that participant’s enrollment, assessments, and stage trials.
2. The response reports per-table deleted counts and states explicitly that platform sessions and
   observations are separate and remain until deleted from Settings.
3. The research page offers a phrase-gated withdrawal control and clears the enrollment state.
4. Verification: APIT suites **10 passed** and focused platform/APIT **38 passed**; Playwright
   enrolls, runs a stage, checks readiness, then withdraws with 0 console errors; build 45 routes.
5. The repository gate previously did not include `test_platform_apit.py`; it is now marked
   `core`/`integration`. Repository `verify.py --quick`: **9 passed, 0 failed, 1 skipped (docker)**,
   backend gauntlet **1,267 tests / 864.2s**.

## Round 17 — APIT analysis readiness with a sample gate

**Scope:** make the research export’s analysis path testable without inventing a finding.

1. `analysis_summary()` reports per-arm enrollment/completion, transfer and retention coverage,
   missing-stage counts, and the pre-specified primary contrast.
2. It returns **no effect estimate** unless the adaptive and active-control arms each have at least
   three transfer scores. Eligible estimates are exploratory adaptive-minus-control differences with
   a fixed-seed percentile bootstrap interval, labelled non-causal and unreplicated.
3. `GET /api/platform/apit/analysis` and a “Check analysis readiness” control expose it; the UI
   shows counts and either the suppression reason or the guarded estimate.
4. Verification: focused suites **37 passed** (two new analysis tests); Playwright loads readiness
   with 0 console errors; build 45 routes. Repository `verify.py --quick`: **9 passed, 0 failed,
   1 skipped (docker)**, backend gauntlet 1,257 tests / 733.6s.

## Round 16 — rehearsal starts from a saved world

**Scope:** connect the world library to the session lifecycle.

1. `SessionCreate.experience.saved_world_id` loads the stored specification, verifies it belongs to
   the requesting pseudonym, and reuses its seed, template, and atmosphere. Unknown or deleted ids
   are rejected.
2. The session context and `session.created` event record the saved-world id for provenance; the
   effective seed is the saved world's seed.
3. The worlds library gains “Rehearse”, which prefills the simulator with the saved world and shows
   which world will be used. The simulator sends the id at session creation.
4. Verification: focused suites **35 passed** (including an exact-world and deleted-world API test);
   Playwright saves, renames, follows Rehearse, and deletes with 0 console errors; build 45 routes.
   Repository `verify.py --quick`: **9 passed, 0 failed, 1 skipped (docker)**, backend gauntlet
   1,257 tests / 785.9s.

## Round 15 — saved worlds independent of sessions

**Scope:** make EIDOLON worlds first-class authored objects instead of incidental session records.

1. Migration **v026** adds `platform_worlds`: user, display name, template, seed, atmosphere,
   generated specification, created/updated timestamps.
2. `POST/GET/PATCH/DELETE /api/platform/worlds/saved` support create, pseudonym-scoped list,
   rename, and delete. Invalid templates are rejected; unknown ids return 404; whole-data export and
   erase include saved worlds.
3. The worlds surface saves the current preview under a user name, renames and deletes saved
   entries, and keeps session world history as a separate section.
4. Verification: focused suites **35 passed**; migration/backup tests **23 passed**; Playwright
   saves, renames, and deletes a world with 0 console errors; a11y ten pages; build 45 routes.
   Repository `verify.py --quick`: **9 passed, 0 failed, 1 skipped (docker)**, backend gauntlet
   1,257 tests / 722.7s.

## Round 14 — serializer-stable export integrity

**Scope:** make a downloaded export independently checkable without pretending it is signed.

1. Per-session and whole-database exports carry a SHA-256 manifest. Numbers normalize to decimal
   strings before hashing so Python, PowerShell, and browser round-trips produce the same digest.
2. `scripts/verify_export.py` recomputes the digest and exits non-zero on a mismatch.
3. Settings shows the digest and the offline command; a browser-downloaded bundle verified, and a
   one-character tamper was detected.
4. Verification: focused suites **34 passed**; Playwright downloads the bundle; a11y covers ten
   pages; build 45 routes. Repository `verify.py --quick`: **9 passed, 0 failed, 1 skipped
   (docker)**, backend gauntlet 1,255 tests / 837.6s.

## Round 13 — deterministic event replay

**Scope:** turn the audit log into a usable Observatory timeline without claiming reconstruction of
what the participant saw or heard.

1. `GET /sessions/{id}/replay` derives a step timeline from the same ordered events and digest as the
   audit endpoint, and reports unrecognized event types instead of silently dropping them.
2. `/platform/replay/{session}` supports restart/back/next/end, shows the current phase and timestamp,
   and states that this is a state timeline, not audiovisual replay.
3. Progress history links each session to its timeline.
4. Verification: focused suites **34 passed**; Playwright steps the replay; a11y covers ten pages;
   build 45 routes. Repository `verify.py --quick`: **9 passed, 0 failed, 1 skipped (docker)**,
   backend gauntlet 1,255 tests / 515.9s.

## Round 12 — explicit difficulty ceiling

**Scope:** satisfy the requirement for explicit user control over difficulty without weakening the
adaptive policy.

1. `SessionCreate.difficulty_cap` validates 0.2–1.0 and is optional for backward compatibility.
2. Service persists it, applies it to fixed baseline and adaptive trials, and exposes it in
   `policy.difficulty_cap`.
3. `/platform/lab` offers gentle (0.40), balanced (0.70), and challenge (1.00); the session runner
   shows the effective ceiling.
4. Verification: focused suites **34 passed**; Playwright starts a capped lab session; a11y covers
   nine pages; build 44 routes. Repository `verify.py --quick`: **9 passed, 0 failed, 1 skipped
   (docker)**, backend gauntlet 1,254 tests / 509.2s.

## Round 11 — world preview and saved-world library

**Scope:** give EIDOLON a real Experience Studio surface without inventing generative providers.

1. `/platform/worlds` previews the four procedural templates with seed, time-of-day, and weather
   controls and renders the actual generated specification.
2. `GET /worlds/library?user_id=` reads worlds from the sessions that used them instead of
   duplicating a world store.
3. Provider and audio limits are stated in the UI: procedural-local only, audio is a descriptor.
4. Verification: focused suites **33 passed**; Playwright previews, regenerates, and loads history;
   a11y covers nine pages; build 44 routes. Repository `verify.py --quick`: **9 passed, 0 failed,
   1 skipped (docker)**, backend gauntlet 1,253 tests / 512.5s.

## Round 10 — goal-conditioned imagination lab

**Scope:** make user-selected training goals real rather than a free-text label.

1. `/platform/lab` lists the five exercise families, lets a user select one to three goal
   dimensions, explains the coverage-then-goal policy, and starts `imagination_training`.
2. `SessionCreate.goal_dimensions` is validated against the known dimensions, stored in session
   context, exposed in `policy.selected_goal_dimensions`, and used by trial assignment.
3. Selection remains coverage-first, then uncertainty-weighted goal fit; no engagement objective.
4. Verification: focused suites **33 passed**; Playwright starts a lab session; a11y covers eight
   pages; build 43 routes. Repository `verify.py --quick`: **9 passed, 0 failed, 1 skipped
   (docker)**, backend gauntlet 1,253 tests / 520.9s.

## Round 9 — personal progress surface

**Scope:** expose the existing uncertainty-aware progress model as a real product surface.

1. `/platform/progress` loads by local pseudonym and shows sessions, completed count, answered
   trials, follow-ups due, and per-dimension estimates with 95% intervals.
2. Trend and Brier appear only where the model has enough data; no composite score is shown.
3. Session history links back to the persisted session; due retention checks are surfaced.
4. `ProgressReport.sessions` was corrected from a full-session type to the actual summary rows.
5. Verification: Playwright loads progress for the completed flagship pseudonym; a11y covers seven
   pages; build 42 routes. Repository `verify.py --quick`: **9 passed, 0 failed, 1 skipped
   (docker)**, backend gauntlet 1,253 tests / 750.0s.

## Round 8 — user-authored scenarios

**Scope:** close the fixed-scenario limitation with local authoring that reuses the real stage runner.

1. Migration **v025** adds `platform_custom_scenarios`; session create, snapshot, stage completion,
   and phase advance all resolve built-in or authored scenarios through one helper.
2. `POST /api/platform/scenarios/custom` validates 2–6 ordered stages, optional two-option decision
   points, and a known world. `GET /scenarios?user_id=` returns built-ins plus authored items.
3. `/platform/simulator` lists the library, authors stages, saves locally, and starts a
   consent-gated session.
4. Authored scenarios are labelled simulations, excluded from scientific evidence, included in the
   full local export, and removed by global erase.
5. Security fix: phase advance no longer trusts a client-supplied `completed_stages` payload; it
   reads the actual event log.
6. Verification: focused suites **32 passed**; Playwright authors and starts a scenario; a11y covers
   six pages; build 42 routes. Repository `verify.py --quick`: **9 passed, 0 failed, 1 skipped
   (docker)**, backend gauntlet 1,253 tests / 535.0s; ESLint, TypeScript, vitest, docs, and claim
   audit passed.

## Environment notes

- Node 20.9.0 exists at `C:\nvm4w\nodejs` but is not on the default PATH; it was prepended for
  build/test commands.
- The sandbox initially denied writes to `data/` and new directories; the demo used
  `IMAGINA_DB_PATH=.pytest_tmp2\platform_demo.db`. With the current full-access policy the default
  path is writable, but the disposable-DB command remains the recommended demo path.
- Playwright Chromium is installed under `%LOCALAPPDATA%\ms-playwright`. Launch required a
  non-confined process; the successful run is recorded above.

## What remains unverified

- No independent human user has completed the session.
- No expert reviewed the HYPNOS content.
- No longitudinal, transfer, or retention evidence exists.
- No encryption, signed export, or multi-user isolation exists in the platform layer; plain local
  export and cascading deletion do exist.
- APIT has no in-product assessment capture; scores cannot yet be recorded from a real session
  without the API.
- No diffusion/3D/TTS provider is enabled.
- The screenshots were captured but not visually inspected by an image-capable reviewer in this
  session; layout was verified by DOM assertions and build success, not aesthetic review.
