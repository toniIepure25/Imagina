# IMAGINA Phase II — Independent Baseline Audit

**Audit scope:** the unified platform layer under `backend/app/core/platform/` and
`frontend/app/platform/`, plus the claim and test surfaces that describe it.

**Baseline commit:** `4270748aa1084a7829671ef6a5212b3fdf89c4a1` (`docs(ai): record unified
platform publication`).

**Important status:** this audit was performed on a clean commit, then the working tree was
modified by Phase II repairs. Those modifications are **not committed**. The baseline values below
are therefore the values observed before the Phase II edits; the `After` column records only what
was rerun and verified locally.

---

## 1. What was independently verified

| Item | Baseline observation | Method |
| --- | --- | --- |
| Git HEAD | `4270748` on `main` | `git rev-parse HEAD` |
| Baseline working tree | clean at HEAD before Phase II edits | `git status --porcelain` |
| Python | 3.13.5 | `python --version` |
| FastAPI / Pydantic / aiosqlite | 0.116.0 / 2.11.7 / 0.22.1 | direct import |
| Migration head | `v038_apit_trial_session` (schema 38) | migration inventory and earlier suite |
| Backend test collection | **2,489 tests collected** | `python -m pytest app/tests -q --collect-only` |
| Focused platform suite at baseline | 63 passed before Phase II edits | `python -m pytest app/tests/test_platform.py -q` |
| Focused platform suite after Round 1 repairs | **70 passed** | same command, after changes |
| Platform API route inventory | 86 decorator routes across catalogue, sessions, worlds, preparation, research, APIT, signing, export and deletion | static inspection of `backend/app/api/platform.py` |
| Platform frontend routes | 11 `page.tsx` files under `frontend/app/platform/` | file inventory |
| Claim ceiling in code | `L1_BEHAVIORAL_ASSISTED` | `capabilities()` and export payloads |
| Scientific readiness | S0 — no human validation, expert review, or criterion evidence | claim registry and absence of human data |
| Commercial readiness | C0 — no customer, pricing, LOI, or revenue evidence | same |

The previous report's figures of **1,347 backend and 180 frontend tests** were not accepted as
facts. They are plausible counts for an earlier subset, but this audit observed a larger backend
collection (2,489) and did not rerun the frontend suite before editing. The difference is recorded
as a reporting inconsistency, not as evidence that either figure is fabricated.

### Reproduction commands

```powershell
cd D:\ComputaCenter\Imagina
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all
cd backend
python -m pytest app/tests -q --collect-only
python -m pytest app/tests/test_platform.py -q
```

---

## 2. Advertised capability versus observable implementation

| Capability | Advertised | Baseline reality | Evidence |
| --- | --- | --- | --- |
| Unified session lifecycle | all phases across three engines | implemented and persisted; phase order enforced | `contracts.py`, `workflows.py`, `service.advance`, platform tests |
| HYPERION exercises | seven deterministic families, server-held answers | implemented, but several item generators had validity defects (below) | `tasks.py` |
| Adaptive policy | coverage-first Beta posterior | implemented as a heuristic, not an IRT or validated ability model | `adaptive.py` |
| EIDOLON worlds | seeded procedural worlds and scripted scenarios | implemented; no generative imagery, no photoreal claim | `eidolon.py` |
| HYPNOS preparation | non-clinical protocols, consent, stop controls | implemented; expert/clinical protocols remain disabled | `hypnos.py`, `protocols.py` |
| APIT | permuted-block allocation, sealed order, retention gate | implemented and simulation-tested; **no participants or effect estimate** | `apit.py`, research tests |
| Neural integration | offline replay only | implemented as labelled replay; live devices and decoding disabled | `sensor_quality.py`, service replay methods |
| Signed export | Ed25519 over local export | implemented; proves integrity relative to a local key, not identity or time | `signing.py` |
| Encryption | portable export encryption | database at rest remains **plaintext SQLite** | capability matrix, settings docs |
| Authentication / tenancy | none | local pseudonym passed by the client; no server authentication or user isolation | `api/platform.py` |
| Accessibility | automated browser baseline | automated checks only; no independent assistive-technology audit | frontend scripts |

---

## 3. Verified baseline defects

The following were confirmed by reading the implementation and by executing tests. Items marked
**repaired** are fixed in the uncommitted Phase II working tree and have new regression tests.

| ID | Defect | Why it matters | Baseline evidence | Status |
| --- | --- | --- | --- | --- |
| G-001 | Phase advance required only one answered trial, not the workflow target (`trials: 2` or `3`) | A client could skip practice and leave an unanswered trial behind, invalidating the intended dose and the phase record | `_check_phase_complete` used a truthiness check; `workflows.py` declared larger targets | repaired |
| G-002 | A paused or cancelled session still accepted reflection, observations, sensor replay, experience stages, preparation steps, retention assignment and follow-up completion | Pause was advisory rather than a backend invariant; terminal sessions could accumulate evidence | only `answer_trial`, `next_trial`, `advance` and `set_status` checked status | repaired |
| G-003 | `set_status` wrote the status and the audit event in two commits | A crash or injected error could leave a paused session with no pause event, or an event without the status | `update_session` then `append_event` | repaired |
| G-004 | Reflection, ordinary observation and sensor replay wrote evidence and audit events in separate transactions; replay wrote one row per window and could partially persist | Evidence could exist without a reconcilable event, or a replay could be truncated | `add_observation` + `append_event` loops | repaired |
| G-005 | Retention and follow-up endpoints did not require the follow-up phase or active status | A retention trial could be assigned or answered before the delayed occasion | `retention_task`, `answer_retention`, `complete_followup` only checked the follow-up record | repaired |
| G-006 | Rotation items could be generated where the rotated and mirrored grids were both valid answers | The item had no unique correct answer, so a correct judgement could be scored wrong | rotation generator did not test symmetry or chiral equivalence | repaired |
| G-007 | Fold items could repeat a fold after that edge was empty, and the generator did not model the folded footprint | Instructions described a physically impossible operation; the scored pattern could be arbitrary | random choice from four folds with replacement | repaired |
| G-008 | Sequence scoring truncated extra responses, so an exact sequence plus extra symbols scored 1.0 | Rewarded over-production and contradicted the instruction to reconstruct the order | slice to expected length before scoring | repaired |
| G-009 | Scene text included position words that were never scored and were not disclosed as unscored | Participants could allocate effort to an attribute the instrument ignored | `_scene` generated positions; scorer used only object and attribute | repaired by explicit disclosure |

These defects were not merely stylistic. G-001, G-006, G-007 and G-008 can change a score or the
amount of practice a session contains; G-002 through G-005 can change what evidence exists.

---

## 4. Defects that remain open at this baseline

| ID | Defect | Severity | Current mitigation | Required future work |
| --- | --- | --- | --- | --- |
| G-010 | Session locks are `asyncio.Lock` objects held in one process only | high | SQLite `BEGIN IMMEDIATE` protects individual writes; conditional trial updates protect duplicate answers | add a database-level state compare-and-set for every transition, or a single-writer process; add a multi-process test |
| G-011 | No authentication or authorization; `user_id` is client-supplied | high | local-first deployment, pseudonyms, no network exposure promised | explicit local-only deployment boundary, OS-level access control, or an authenticated mode before any shared deployment |
| G-012 | Live database is unencrypted | high | portable exports can be encrypted | SQLCipher or OS-level full-disk encryption; key management; migration and backup drills |
| G-013 | Beta posterior treats fractional scene/sequence scores as Bernoulli successes | medium | repaired in Round 109: binary `correct` drives the Beta, `mean_score` is separate | regression tests on graded scores and missing correctness |
| G-014 | No human reliability, validity, or efficacy evidence | blocking for science | claim ceiling `L1_BEHAVIORAL_ASSISTED`; S0 | approved human study with preregistration, active control, retention and transfer |
| G-015 | No independent accessibility or usability audit | medium | automated Chromium/Firefox/WebKit and mobile checks | assistive-technology testing with independent participants |
| G-016 | Full backend suite not rerun at baseline before edits | medium | focused platform suite rerun before and after | run the full suite and record failures; do not infer a pass from collection |

---

## 5. Scientific baseline

The platform's scientific position at baseline is unchanged:

- **Claim ceiling:** `L1_BEHAVIORAL_ASSISTED`.
- **Scientific readiness:** S0. No human participants, no reliability estimate, no criterion
  validation, no expert HYPNOS review, no clinical evidence.
- **Construct status:** the seven task families are behavioural practice tasks. They are not
  validated measures of a unitary imagination ability, and the platform explicitly refuses a
  composite score.
- **Neural status:** offline replay only. No live device, no decoding, no neuroadaptive control.
- **APIT status:** experimental infrastructure, not an experiment. There are no enrolled
  participants and no effect estimate.

The Phase II scientific audit therefore starts from a deliberately low claim position. Any later
document that raises it must cite new human evidence, not engineering tests.

---

## 6. Baseline verdict

The platform is a real, locally runnable engineering instrument with a coherent session ledger and
substantial automated coverage. It is **not** scientifically validated, commercially validated, or
safe for multi-user deployment in its current form.

The Phase II repairs improved backend invariants and item validity. They did not change the
scientific or commercial readiness level.

---

## 7. Round 2 observed state (working tree)

| Item | Observed after Round 2 | Method |
| --- | --- | --- |
| Migration head | `v039_apit_withdrawal_slots` (schema 39 at audit time; current head 41) | migration inventory; updated migration test |
| Focused platform suite | **104 passed** | `pytest app/tests/test_platform.py app/tests/test_platform_apit.py -q` |
| All platform test modules | **133 passed** | `pytest app/tests/test_platform*.py -q` |
| Backend lint | passed | `ruff check` on modified files |
| Frontend lint and build | passed | `npm run lint`, `npm run build` |
| Frontend unit | **41 files / 180 tests passed** | `npx vitest run` |
| Focused platform + EIDOLON + migration | **174 passed** | combined run with workspace basetemp |
| Full backend suite | **not verified** | first run hit an ACL-denied temp root; workspace-temp rerun stalled at 34% |

The focused count rose from 70 to 104 because this round added regression tests for the
authorization gate, sensor consent, revision erase, session-link cleanup, low-comfort launch,
guided follow-up, custom-scenario ownership, APIT difficulty/withdrawal/assessment integrity,
task shortcut resistance, trend direction, and exact Beta intervals.

The full 2,489-test collection was started in the background after the focused suites passed. The
first run used the default `C:\Users\...\Temp\pytest-of-...` root, which is ACL-denied and produced
mass errors unrelated to the code. The rerun with `--basetemp .pytest-tmp-round2` removed those
errors but stalled at 34% in the CRT simulation block for more than 30 minutes; it was stopped. A
quick-gate run reached **1,356 passed, 4 failed**; all four were stale `schema_version == 38`
assertions. They were updated to 39 and the affected migration/integrity suites now pass (24 tests,
then part of the 174-test focused run). The quick gate was not rerun to completion.

**Post-repair update:** a later full run completed in 38:42 with 2,358 passed, 42 skipped, and 103
failed. Every failure was a legacy OpenMIIR/v3 test already marked `legacy`, `artifact_dependent`, or
`external_dataset`; those markers require absent external data or generated exports and are excluded
from the merge gate. See `MASTER_VALIDATION_REPORT.md`; this baseline snapshot is not rewritten.

**Do not treat the full suite as passed.** The honest status is "focused suites pass; full suite
blocked by an execution stall, not green."
