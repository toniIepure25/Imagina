# IMAGINA Phase II — Round 2 Repair Log

**Baseline:** `4270748aa1084a7829671ef6a5212b3fdf89c4a1`. All changes are in the working tree and
uncommitted. No result in this log is human evidence, and no claim ceiling has been raised.

This round followed two independent read-only audits: a platform authorization/deletion audit and a
HYPERION task/adaptive/APIT measurement audit. Findings were reproduced against the live modules
before repair. Two task-generator defects (rotation ambiguity, repeated fold instructions) had
already been fixed in Round 1 and were excluded from this round's count.

---

## 1. Security and lifecycle repairs

| Area | Defect | Change |
| --- | --- | --- |
| Expert gate | Gated protocols launched and recorded steps with zero reviews | `create_session` and `record_preparation_step` now require an authorization decision for the current digest |
| Sensor consent | `optional_sensors=false` did not block neural or replay data | Sensitive modalities now require explicit consent; existing tests updated, refusal test added |
| Erase | World revision history survived pseudonym and full erase | Revisions counted, exported, and deleted with their worlds |
| Session deletion | N-of-1 attachments survived with cached arm/score | Attachments deleted; APIT provenance nulled, in one transaction |
| Safety | Low comfort could launch | `<4` is rejected at launch |
| Follow-up | Guided preparation created an impossible reminder | Follow-ups only for workflows with a follow-up phase |
| Scenario ownership | Another pseudonym could launch a custom scenario | Owner check on every scenario resolution |
| Replay provenance | Simulated source could be stored as local research data | Same simulated-source rule as observations |
| Review idempotency | Retried review created duplicate attestations | Identical reviewer/digest/date returns the existing row |
| API surface | Two `GET /scenarios` handlers | Dead handler removed |

---

## 2. Scientific measurement repairs

### 2.1 APIT

- **Outcome difficulty contamination (critical).** The adaptive arm's staircase was applied to
  baseline, transfer, and retention, so arms did not share an outcome scale. The staircase now
  applies only to `supported_reconstruction` and `independent_reconstruction`; baseline, transfer,
  and retention use fixed difficulty 0.5.
- **Copy-task presentation (critical).** The transfer sequence and scene were rendered beside the
  response field. Both research surfaces now require an explicit hide action before the response
  input. Backend still returns the item to the client, so a scripted client can copy; the browser
  affordance is fixed but a browser-level test is not yet present.
- **Withdrawal slot reuse (high).** Block positions were derived from the live enrollment count.
  Withdrawal now records a tombstone and later allocations count consumed slots (migration v039).
- **Duplicate assessments and retention bypass (high).** `record_assessment` rejects an existing
  stage and enforces the 24 h retention delay.
- **Protocol text mismatch (medium).** Decorative seed ranges were removed, retention is described
  as a different-stimulus repeat, and only administered outcome dimensions are advertised.

### 2.2 HYPERION task families

- **Scene memory shortcut (critical).** Attributes were a fixed 1:1 map and pair F1 ≥0.6, so a
  constant canonical list passed. Attributes are now drawn from a 16-item pool, and scoring is
  `0.5 × object F1 + 0.5 × attribute recall`. A constant full cross-product and an object-only
  response both fail.
- **Assembly copy answer (high).** The final configuration could equal the displayed initial state.
  Generation retries until it differs.
- **Navigation annotation and degenerate endpoint (high).** Blocked-edge annotations were removed,
  and generation retries until the final cell is not the start. A constant `[0,0]` response is no
  longer rewarded by construction.
- **Fold punch (high).** The punch was always the centre. It is now sampled from the folded
  footprint.
- **Chance labels.** Static `expected_chance` values remain nominal, not empirically calibrated.
  This is now a documented limitation, not a claim of exact chance correction.

### 2.3 Adaptive model and phase summaries

- **Trend sign (high).** `stats_from_trials` sorts by `answered_at` before computing
  `late − early`. An improving history now reports +0.8, not −0.8.
- **Interval (medium).** `DimensionStat.interval` uses exact equal-tailed Beta quantiles instead of
  a normal approximation. Continuous scores are still summed as successes; that likelihood is not
  fixed, so G-013 remains mitigated rather than repaired.
- **Goal coverage (high).** The coverage floor now ranks goal dimensions first. A short session no
  longer samples an alphabetical round-robin unrelated to the goal.
- **Double-counted nudge (high).** The service no longer passes the just-answered score to a
  posterior that already contains it.
- **Phase contrast (medium).** Contrasts are restricted to a shared exercise family, and
  `correct` is selected so accuracy is no longer always null.

---

## 3. Verification actually run

| Command | Result |
| --- | --- |
| `python -m pytest app/tests/test_platform.py app/tests/test_platform_apit.py -q` | **104 passed** |
| `python -m pytest` platform + APIT + EIDOLON final focused run | **111 passed** |
| `python -m pytest app/tests/test_platform*.py -q` | **133 passed** |
| `python -m pytest` on platform + EIDOLON + migration suites | **174 passed** |
| `python -m pytest app/tests/test_eidolon_fidelity.py -q` | **7 passed** |
| `python -m ruff check` on modified backend files | passed |
| `npm run lint` | passed |
| `npm run build` | passed; 39 static/dynamic routes generated |
| `npx vitest run` | **41 files, 180 tests passed** |
| `npm run test:a11y` | **passed**: 11 pages, skip link, reduced motion, 0 console errors |
| `npm run test:mobile` | **passed**: Chromium 390 px, touch menu, 0 console errors |
| `npm run test:e2e` | **passed** in Chromium, Firefox, and WebKit on fresh disposable databases; final phase `complete` |
| Full `python -m pytest app/tests -q --timeout=300` | **2,358 passed, 42 skipped, 103 failed** in 38:42. All 103 failures are already marked `legacy`/`artifact_dependent`/`external_dataset` and need `data/external/openmiir/manifest.json` or generated `data/exports` files absent from the checkout; the merge gate excludes them. No platform/APIT/EIDOLON/migration failure. |
| Merge gate `-m "core or research"` | **1,361 passed, 0 failed**: 1,352 in 18:46 plus campaign 9/9 in 25.31 s |


**Not run:** human reliability, validity, expert review, or efficacy studies; multi-process chaos;
encrypted-storage tests; real-device or screen-reader usability.

---

## 4. What this does and does not establish

**Establishes:** the listed code paths now enforce the stated invariants, the focused suites pass,
and several tasks no longer have a trivial non-imagery path to a passing score.

**Does not establish:** that the constructs are valid, that APIT can detect a treatment effect, that
the adaptive policy improves imagery, or that any human can use the system safely. The ceiling stays
`L1_BEHAVIORAL_ASSISTED`, scientific readiness S0, commercial readiness C0.

**Immediate next scientific gate:** a synthetic-agent and null-simulation study of the revised APIT
pipeline, including copy/no-imagery agents, missing stages, and withdrawal, before any human pilot.
