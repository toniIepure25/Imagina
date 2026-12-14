# IMAGINA Phase II — Architecture Reality Map

This map distinguishes **implemented behaviour** from **advertised or planned behaviour**. It is
anchored to the code paths that actually execute, not to slide-deck descriptions.

---

## 1. Runtime shape

```
Browser (Next.js 16, React 19)
  /platform                  session start and resume
  /platform/session/[id]     phase runner for HYPERION, HYPNOS, EIDOLON
  /platform/lab              adaptive practice
  /platform/progress         per-dimension descriptive summaries
  /platform/preparation      protocol catalogue, playback, authoring
  /platform/worlds           procedural world library and walkthrough
  /platform/simulator        scripted scenario authoring and playback
  /platform/research         APIT enrollment, assessment, analysis, N-of-1
  /platform/sensors          offline sensor replay import and quality inspection
  /platform/replay/[id]      event timeline
  /platform/settings         local data controls, integrity diagnostics
        |
        |  typed client: frontend/lib/platformApi.ts
        v
FastAPI  /api/platform/*      backend/app/api/platform.py (85 routes)
        |
        v
PlatformService               backend/app/core/platform/service.py
  contracts.py                enums, Pydantic request models, phase order
  workflows.py                ordered phase specifications
  tasks.py                    seven deterministic exercise generators + scoring
  adaptive.py                 binary-coverage-first selection + descriptive Beta summaries
  phase_contrast.py           descriptive baseline-vs-training contrast
  eidolon.py                  seeded worlds, scripted scenarios, reactions
  hypnos.py / protocols.py    non-clinical preparation protocols and validation
  apit.py                     APIT allocation, stages, retention, analysis
  signing.py                  Ed25519 local signing and verification
  store.py                    SQLite persistence and event ledger
        |
        v
SQLite  platform_sessions, platform_events, platform_observations,
        platform_trials, platform_followups, platform_worlds,
        platform_apit_*, platform_*_revisions, platform_*_authorizations
```

The legacy `/api/imagina`, `/animus`, and Dream Corridor surfaces are separate and were not
modified by this Phase II slice.

---

## 2. Execution graph by capability

### 2.1 Session creation and first trial

| Layer | Implementation |
| --- | --- |
| Entry | `POST /api/platform/sessions` |
| Contract | `SessionCreate`, `ConsentIn` in `contracts.py` |
| Service | `PlatformService.create_session` |
| Persistence | `PlatformStore.create_session` (session + optional follow-up + `session.created` event atomically) |
| Validation | consent triple, optional-sensor consent for sensitive data, workflow existence, goal dimensions, protocol authorization/scenario ownership, comfort threshold, rehearsal difficulty |
| First trial | `_assign_trial` after creation for baseline/training workflows; assignment failure deletes the new session |
| Tests | `test_platform.py` creation, consent, protocol authorization, scenario ownership, and atomic-creation tests |

**Reality:** operational. The session, any follow-up declared by the workflow, and the first event
are transactionally created. A workflow without a follow-up phase now creates no follow-up, so
`guided_preparation` no longer leaves an unreachable reminder. The first trial assignment is a
separate transaction with compensating deletion, not one transaction. A crash between session
creation and trial assignment can still leave a session with no trial if the compensating delete
also fails; this is a narrow residual gap.

### 2.2 Phase advance

| Layer | Implementation |
| --- | --- |
| Entry | `POST /api/platform/sessions/{id}/advance` |
| Service | `PlatformService.advance` |
| Guard | active status, valid current phase, `_check_phase_complete` |
| Transaction | `PlatformStore.transition_session` — phase/status, completion event, optional trial and assignment event, phase-changed event |
| Tests | premature advance, target-trial enforcement, atomic transition, phase guards |

**Reality after Round 1:** operational and stricter. Baseline/training now require the configured
trial target, not one trial. The phase update and its events are one transaction. The in-process
lock serializes callers in one process only; it is not a distributed lock.

### 2.3 Trial answering

| Layer | Implementation |
| --- | --- |
| Entry | `POST /api/platform/sessions/{id}/trials/answer` |
| Service | `PlatformService.answer_trial` |
| Guard | active, phase in baseline/training, trial belongs to session and current phase, trial status `assigned` |
| Scoring | server-held answer; `tasks.score_item` |
| Transaction | `PlatformStore.answer_trial_atomic` — conditional update, observation, events, optional next trial |
| Tests | duplicate-answer race, atomic answer, phase-scoped answer, scoring |

**Reality:** operational. Duplicate answers are rejected by a conditional `UPDATE ... WHERE
status='assigned'` inside `BEGIN IMMEDIATE`. The in-process lock is an optimization, not the
correctness mechanism.

### 2.4 Reflection and observations

| Layer | Implementation |
| --- | --- |
| Entry | `POST /sessions/{id}/reflection`, `POST /sessions/{id}/observations`, `POST /sessions/{id}/observations/replay` |
| Guards | active status; reflection requires the reflection phase; observation authorization validated against kind/modality/source |
| Transaction | observation + audit event in one transaction; replay batch + one event in one transaction |
| Tests | authorization rules, atomic rollback on event failure, paused-session rejection, replay quality |

**Reality after Round 1:** operational. Previously these paths could write evidence without an
event, and could be called while paused or outside the reflection phase. Those gaps are closed.

### 2.5 Retention and follow-up

| Layer | Implementation |
| --- | --- |
| Entries | `GET /followups/{id}/task`, `POST /followups/{id}/answer`, `POST /followups/{id}/complete` |
| Guards | active status, follow-up phase, known follow-up, not already completed |
| Transaction | retention answer and follow-up completion are atomic in the store |
| Tests | retention assignment/reuse, parallel forms, atomic completion, paused/phase rejection |

**Reality after Round 1:** operational. Retention cannot be assigned before the delayed occasion
through the service API. The scheduled `due_at` is not enforced as a hard time gate by the service;
a caller who has reached the follow-up phase can start early. The APIT retention gate is separate
and does enforce its 24-hour delay. This distinction is recorded as a gap. The retention response
field is now hidden until the participant explicitly hides the scene; this is a UI control, not a
server-enforced study-time gate.

### 2.6 HYPERION adaptation

| Layer | Implementation |
| --- | --- |
| Entry | next-trial assignment, baseline on session creation, training after phase advance |
| Policy | `adaptive.choose_next` — binary-observation coverage floor, then goal-weighted posterior uncertainty |
| Difficulty | `0.85 * beta_mean + 0.05`, capped by the session difficulty ceiling |
| Summaries | `progress_report`, `practice_plan`, `phase_contrast` |
| Validation | unit tests; no synthetic recovery study in this slice |
| Reality | heuristic, transparent, non-validated; the Beta model is not an IRT model |

### 2.7 EIDOLON

| Layer | Implementation |
| --- | --- |
| World generation | `eidolon.generate_world` with seeded templates and provenance |
| Scenarios | built-in and user-authored scripted stages with decisions and reactions |
| Persistence | saved worlds, revisions, branches, authored props, export/import |
| Rendering | top-down SVG plus a browser WebGL walkthrough |
| Reality | procedural and scripted; no generative imagery, no photoreal claim, no outcome prediction |
| Tests | determinism, ownership, revision diff, walkthrough geometry, browser E2E |

### 2.8 HYPNOS

| Layer | Implementation |
| --- | --- |
| Protocols | built-in non-clinical protocols plus locally authored protocols |
| Gates | consent triple, optional-sensor consent, comfort threshold at preview and launch, pause/resume/stop, prohibited-pattern scan, disabled clinical/hypnosis classes |
| Review | immutable review records; authored protocols that require expert authorization cannot launch or record steps without a current decision |
| Signing | authorization decisions can be Ed25519-signed |
| Reality | text-based, non-clinical, not expert-reviewed by a qualified panel, not treatment |
| Tests | protocol validation, playback, review, authorization, signature tamper rejection |

### 2.9 APIT

| Layer | Implementation |
| --- | --- |
| Allocation | sealed permuted-block randomization, three conditions; withdrawn slots are tombstoned and never reused |
| Stages | five stages, three trials per stage, condition-aware tasks |
| Outcome difficulty | fixed 0.5 at baseline, transfer, and retention; staircase only during practice stages |
| Retention | server-enforced 24-hour gate on trial start and assessment recording |
| Registration | immutable local pre-analysis registration bound to a protocol digest |
| Export | JSON, CSV, manifest, optional signature |
| Analysis | descriptive arm summaries, paired change, gated raw contrast, baseline-adjusted contrast |
| Reality | research infrastructure; no participants, no effect estimate, no causal claim |
| Tests | balance, condition tasks, withdrawal slots, outcome difficulty, duplicate assessment, retention gate, registration lock, digest, recovery, analysis |

### 2.10 Neural/physiological replay

| Layer | Implementation |
| --- | --- |
| Entry | `POST /sessions/{id}/observations/replay` |
| Modalities | oculomotor, cardiac, respiratory, electrophysiology, haemodynamic |
| Validation | optional-sensor consent, finite features, bounded windows, quality labels, authorization labels, simulated-source rule |
| Persistence | quality-labelled observations and one replay event |
| Reality | offline replay only; not live device data, not decoding, not neuroadaptive control |
| Tests | quality assessment, consent refusal, authorization, provenance, replay persistence, pause rejection |

---

## 3. State machine — actual transition matrix

Legend: **A** allowed, **C** conditional (phase completion or target met), **X** rejected.

| From status | pause | resume | cancel | advance | answer trial | reflection/observation | retention |
| --- | --- | --- | --- | --- | --- | --- | --- |
| active | A | X | A | C | C | C | X unless follow-up phase |
| paused | X | A | A | X | X | X | X |
| completed | X | X | X | X | X | X | X |
| cancelled | X | X | X | X | X | X | X |

Terminal states are `completed` and `cancelled`. A cancelled session is not resumable. Pause is not
a terminal state. The backend enforces these rules after Round 1; before Round 1 several content
mutations bypassed them.

---

## 4. What is genuinely real, what is bounded, what is absent

### Real and exercised

- Local session lifecycle with a persisted event ledger.
- Seven deterministic behavioural tasks with server-held answers.
- Procedural worlds and scripted scenarios.
- Non-clinical preparation with consent and stop controls.
- APIT allocation and assessment infrastructure in simulation.
- Versioned local exports and deletion.
- Browser E2E in Chromium, Firefox, and WebKit from the prior phase.

### Real but narrowly bounded

- Adaptive policy: a heuristic, not a validated ability estimator.
- Beta intervals: descriptive and driven by binary correctness; `mean_score` carries the graded score, so neither is a calibrated credibility interval.
- APIT analysis: descriptive and gated; no causal estimate.
- Neural replay: offline, labelled, and non-adaptive.
- Signed exports: integrity relative to a local key, not identity or trusted time.
- Accessibility: automated checks, not an independent assistive-technology audit.

### Absent or disabled

- Authentication, server-side authorization, and multi-tenant isolation.
- Database encryption at rest.
- Live neural devices, decoding, and neuroadaptive control.
- Generative image/video/audio providers in the platform.
- Clinical or diagnostic claims and clinical protocols.
- Human validation, expert HYPNOS review, commercial evidence.
- A validated composite imagination or intelligence score.

---

## 5. Architectural inconsistencies found

1. **Capability matrix versus code.** Rows 73–78 describe atomic reflection and follow-up paths.
   The phase-transition reflection was atomic, but the endpoint-only `record_reflection` path was
   not, and status changes were not. Round 1 repairs close the status/evidence paths; the matrix
   must not be read as proof until reverified.
2. **Documentation versus code on trial targets.** `ARCHITECTURE.md` says a trial phase can advance
   after at least one trial. `workflows.py` declares two or three. Round 1 aligns code with the
   declared target and this document records the change.
3. **"Local-first" versus "no auth".** The product is local-first by design, but the API has no
   authentication. This is acceptable only while bound to a trusted local machine; it is not a
   multi-user security boundary.
4. **"Atomic" claims.** Several previous atomicity claims were true for phase transitions and trial
   answers but not for status/reflection/observation/replay. The store now has explicit atomic
   methods for those paths; the remaining separate-transaction path is first-trial assignment after
   session creation.
5. **Two definitions of retention timing.** APIT enforces 24 hours; the general platform follow-up
   records a due date but does not hard-block early completion once the phase is reached. These are
   different products and must not be conflated.

---

## 6. Review boundary

An independent reviewer can inspect the repository and rerun the focused platform suite without
external services. They cannot verify human validity, expert review, database encryption, or
commercial demand from this repository, because those artifacts do not exist.
