# IMAGINA Platform Architecture

**Implemented:** 2026-11-25, first vertical slice.
**Scope:** additive platform layer beside the existing ANIMUS/Imagine research surfaces.
**Claim ceiling:** `L1_BEHAVIORAL_ASSISTED`.

## 1. System shape

```
Browser (Next.js 16, React 19)
  /platform                     product home, consent, session start, resume
  /platform/session/[sessionId] phase runner (all three engines)
  /platform/progress            per-dimension progress, intervals, follow-ups
        │  typed client: frontend/lib/platformApi.ts
        ▼
FastAPI  /api/platform/*        backend/app/api/platform.py
        │
        ▼
PlatformService                 backend/app/core/platform/service.py
  ├─ contracts.py               phases, enums, request/response models
  ├─ workflows.py               ordered phase specs per workflow
  ├─ tasks.py                   deterministic exercise generation + scoring
  ├─ adaptive.py                coverage-first policy + posterior summaries
  ├─ eidolon.py                 procedural worlds + scripted scenarios
  ├─ hypnos.py                  governed preparation protocols and authored-protocol validation
  └─ store.py                   SQLite persistence + event ledger
        │
        ▼
SQLite  platform_sessions, platform_events, platform_observations,
        platform_trials, platform_followups
```

The legacy `/api/imagina` closed-loop API and `/animus` surfaces are untouched. The platform is
mounted separately so existing sessions, migrations, and tests keep working.

## 2. Session lifecycle

`intake → baseline → preparation → experience → training → reflection → followup → complete`

Not every workflow uses every phase. The phase order is fixed; each phase has an owning engine and
a config object:

| Phase | Engine | Implemented behaviour |
| --- | --- | --- |
| `baseline` | HYPERION | One fixed exercise; establishes a within-session reference point |
| `preparation` | HYPNOS | Consent-gated protocol steps; stop is a valid completion |
| `experience` | EIDOLON | Seeded world + scripted stages + decisions + optional rejection path |
| `training` | HYPERION | Adaptive trials; difficulty and exercise chosen by policy |
| `reflection` | core | Separate vividness, control, comfort, agency self-reports |
| `followup` | core | Delayed retention check, scheduled at session creation |

Phase advancement is guarded. A phase with required trials cannot advance until at least one trial
is answered; preparation cannot advance while incomplete unless explicitly stopped or skipped with a
reason; experience cannot advance until all stages are recorded.

The delayed follow-up has a primary held-out `scene-recall-v1` form at fixed difficulty and an
optional second form generated from a different seed. Once both are answered, the follow-up payload
stores per-form scores, their mean, and their absolute difference, labelled a descriptive
parallel-form difference. Two forms at one occasion are not a reliability coefficient, not
test–retest over time, and not transfer evidence. The primary `objective_score` remains form 1 for
backward compatibility; completing the follow-up still works with one form.

Rehearsal sessions accept `experience.rehearsal_difficulty` as `guided`, `standard`, or
`challenging` (default `standard`). The snapshot returns a `scaffolding` object. `guided` and
`standard` keep the stage objective visible; `challenging` hides it until the participant reveals it
or completes the stage. This changes the support shown, not the scenario content, and is not a
validated difficulty manipulation. After a decision, the snapshot also returns the unchosen
option's authored reaction as `alternatives`, shown as an optional “Other path not taken”.

## 3. Core contracts

- **Session**: `session_id`, `user_id` (local pseudonym), `workflow_id`, `goal`, `phase`, `status`,
  `protocol_id`, `scenario_id`, timestamps, follow-ups.
- **Event**: append-only `(session_id, seq, type, phase, payload_json, created_at)` with an atomic
  `UPDATE ... RETURNING last_seq` sequence. The ledger is the replay source of truth.
- **Observation**: `kind`, `modality`, `source`, `authorization`, `value_json`, `uncertainty`,
  `quality`. Authorization values: `simulated`, `self_report`, `behavioural`, `research_local`,
  `unauthorized`.
- **Trial**: phase-scoped, exercise, dimension, difficulty, server-held answer, public item,
  response, score, confidence, latency, timestamps.
- **Follow-up**: kind, due time, status, completion time.

Only self-report and behavioural observations are treated as progress-bearing. Simulated or
research-local signals are labelled and do not become ability claims.

**Offline sensor replay.** `POST /sessions/{id}/observations/replay` accepts a bounded
`imagina-sensor-replay-v1` bundle: one supported modality (oculomotor, cardiac, respiratory,
electrophysiology, or haemodynamic), source, `research_local` or `simulated` authorization, sampling
rate, units, and 1–300 ordered non-overlapping windows with 1–16 finite features each. Each window
becomes one observation with its quality and replay provenance (`sample_rate_hz`, `units`,
`window_index`). The endpoint refuses self-report or behavioural authorization, unsupported
modalities, overlapping windows, and non-finite features. It does **not** verify device identity,
clock alignment, or that the file came from a real sensor; it is an offline import path, not live
acquisition. `GET /sessions/{id}/observations` lists the labelled records.

Each import also receives a descriptive `imagina-replay-quality-v1` report: per-feature mean, SD,
range, robust-outlier count, flat-feature flags, usable-window fraction (quality ≥ 0.5), and mean
window duration. These are descriptive checks, not artifact detection or correction.

## 4. HYPERION: deterministic tasks and adaptive policy

Seven exercise families, each with a public item and a server-only answer:

| Exercise | Dimension | Answer | Scoring |
| --- | --- | --- | --- |
| `rotation-v1` | mental rotation | relation | exact |
| `navigation-v1` | spatial navigation | grid cell | exact |
| `scene-recall-v1` | scene reconstruction | object/attribute set | token F1 |
| `source-attribution-v1` | source attribution | seen/new | exact |
| `sequence-order-v1` | temporal stability | ordered symbols | positional accuracy |
| `fold-v1` | mental transformation | pierced-cell set | exact |
| `assembly-v1` | object manipulation | peg configuration | exact |

`fold-v1` describes 1–3 folds of a 3×3 sheet, punches one cell, and asks which cells are pierced
after unfolding. The server computes the fold chain over all nine cells and offers four distinct
cell-set choices; chance level is 0.25. This is a behavioural transformation task, not a validated
measure of imagery ability.

`assembly-v1` starts with three labelled blocks split across two pegs and 2–5 valid top-block moves.
The server applies the moves, labels each peg bottom-to-top, and offers four configurations; chance
level is 0.25. It is a trackable object-state task, not a validated test of motor imagery or
manipulation ability.

Generation is seeded and deterministic. The client never receives the correct answer before
submission. Scoring is deterministic and conservative; feedback names the mismatch.

Policy `adaptive-v1`:

1. ensure at least `MIN_COVERAGE = 2` observations per goal dimension;
2. otherwise choose the goal dimension with the highest uncertainty;
3. set difficulty from the dimension's recent performance, bounded to a safe range.

No engagement, streak, or return-frequency term exists in the policy.

`progress` also returns a `spacing-v1` practice plan. It is a transparent heuristic: 1, 2, 4, then
7 days after each practised block, goal dimensions first, with rest called out when the user already
practised today. It is not an optimized or validated schedule, and every field carries its source
count and next-due timestamp.

Progress uses a Beta(0.5, 0.5) prior per dimension, reports a 95% interval, Brier score for
confidence calibration, and a recent-minus-early trend. It explicitly returns `composite: null`.
No engagement, streak, or return-frequency term exists in the policy.

## 5. EIDOLON: procedural worlds and scripted scenarios

World templates: `presentation_hall`, `gallery`, `forest_clearing`, `rooftop`.
Scenarios: `public_speaking`, `interview`, `spatial_practice`.

Decision points may carry authored reactions: `{option: {character_id, line}}`. Completing a stage
records the selected option and the matching reaction in the append-only event log; the session
snapshot exposes `character_turns`, so dialogue history persists and reopens with the session. Cast
members carry a role and objective. There is no model-generated dialogue and no claim of autonomous
characters; unmatched decisions simply have no reaction.

User-authored scenarios may add one named scene partner and a fixed line for each option of each
decision. The partner is stored as `role: scene_partner` with an explicit “not an AI character”
objective; both option lines are required, and lines without a partner name or decision prompt are
rejected. Authored reactions use the same event-log and dialogue-history path as built-ins. Custom
scenarios remain limited to one partner and two options per stage.

`generate_world(template_id, seed, params)` returns a reproducible specification: world id, seed,
palette, object list with positions/scales, time of day, weather, audio descriptor, provider,
generation status, and provenance. The UI renders a top-down/stage visualization from that
specification, not a photoreal render.

**Authored props.** A saved world may append up to eight user-positioned props from a fixed kind
set. The server regenerates the deterministic base and appends the props, marks them
`authored: true`, and records the count in provenance. Authored props survive atmosphere edits,
branching, rehearsal start, and export/import; generated objects are never replaced. The owner can
replace the authored-prop list in place through `POST /worlds/saved/{id}/props`; generated
architecture, seed, time, weather, and lineage stay unchanged.

**Revision history.** Saving, renaming, editing atmosphere, or editing props appends a revision with
the name, atmosphere, world specification, source, timestamp, and a SHA-256 content digest. Restoring
an earlier revision copies its atmosphere and specification into a new revision; it never rewrites
or deletes history. Each world retains the most recent 50 revisions, and deleting a world deletes its
revisions. `GET /worlds/saved/{id}/revisions` returns metadata without full specifications, and
`POST /worlds/saved/{id}/restore` appends the restored state.

Generation providers are explicit:

| Provider | Status | Data leaves device |
| --- | --- | --- |
| `procedural-local` | available | no |
| `diffusion-local` | unavailable (not installed) | no |
| `remote-image` | disabled | would, but disabled |
| `tts-local` | unavailable | no |

There is no claim that the rendered world matches the user's mental imagery. It is a shared,
inspectable rehearsal environment.

## 6. HYPNOS: governed preparation

Enabled protocols:

- `calm-baseline-v1` — general relaxation
- `guided-scene-v1` — guided imagery
- `rehearsal-v1` — mental rehearsal

Disabled protocols raise `ProtocolDisabled`:

- `hypnosis-research-v1`
- `clinical-hypnosis-v1`

Every protocol declares purpose, eligibility, limitations, duration, steps, controls (`pause`,
`resume`, `stop`), a stop instruction, and a claims string. Preparation requires a consent object
with local processing, non-clinical acknowledgement, and stop-control acknowledgement. The UI
states that this is not hypnosis and not a treatment. No hypnotic depth is measured.

Guided sessions record a 0–10 comfort baseline before playback and may record a comfort check after
preparation. Both are single-item self-reports stored as observations with explicit timing; history
reports before, after, and raw change without treating the change as a validated outcome.

Each protocol has a SHA-256 content digest. External reviewers can record an immutable local
attestation against that digest, version, role, decision, scope, conditions, conflicts, and review
date. A recorded attestation is displayed as `recorded_pending_authorization`, but it never changes
the `authorization` field or enables playback; disabled protocols continue to raise
`ProtocolDisabled`. The attestation is the reviewer's declaration, not independently verified
credentials or ethics approval.

## 7. API surface

Base: `/api/platform`.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/capabilities` | Claim ceiling, engine status, providers, prohibited claims |
| GET | `/catalog` | Workflows, exercises, worlds, scenarios, protocols |
| GET | `/protocols`, POST `/protocols/{id}/preview` | List and consent-preview preparation |
| GET | `/worlds`, POST `/worlds/preview` | List and seed-preview worlds |
| GET | `/worlds/saved/{id}/export`, POST `/worlds/import` | Portable world recipe bundle; pseudonym and sessions excluded |
| GET | `/worlds/saved/{id}/revisions`, POST `/worlds/saved/{id}/restore` | Append-only revision metadata; restore appends a new revision |
| GET | `/scenarios` | Public scenario scripts |
| POST | `/sessions` | Create session with consent and goal |
| GET | `/sessions?user_id=` | Resume list |
| GET | `/sessions/{id}` | Full snapshot |
| POST | `/sessions/{id}/advance` | Guarded phase transition |
| POST | `/sessions/{id}/pause`, `/resume`, `/cancel` | Status control |
| POST | `/sessions/{id}/trials/next`, `/trials/answer` | Adaptive trial loop |
| POST | `/sessions/{id}/reflection` | Separate self-reports |
| POST | `/sessions/{id}/observations` | Authorized observation record |
| GET | `/sessions/{id}/observations` | Labelled session observations |
| POST | `/sessions/{id}/observations/replay` | Bounded offline sensor-window import |
| POST | `/sessions/{id}/experience/stages` | Stage decision/progress |
| POST | `/sessions/{id}/preparation/steps` | Protocol step progress |
| POST | `/sessions/{id}/followups/{fid}/complete` | Delayed follow-up |
| GET | `/sessions/{id}/export` | JSON export; answer keys omitted |
| DELETE | `/sessions/{id}` | Cascading local deletion |
| GET | `/progress/{user_id}` | Dimension-level progress, uncertainty, and spacing plan |
| GET | `/apit/protocol` | Versioned APIT protocol, digest, and prohibited claims |
| GET | `/apit/registrations` | Local pre-analysis registrations |
| POST | `/apit/registrations` | Lock an analysis plan to the exact protocol digest |
| POST | `/apit/enroll` | Consent-gated balanced-block assignment plus pre-assignment expectancy |
| POST | `/apit/participants/{id}/trials` | Start or resume a server-scored stage trial |
| POST | `/apit/participants/{id}/trials/{tid}/answer` | Submit and score a response |
| POST | `/apit/participants/{id}/stages/{stage}/complete` | Aggregate three trials into an assessment |
| POST | `/apit/participants/{id}/assessments` | Stage-scored assessment record for external data |
| GET | `/apit/participants/{id}` | Descriptive stage coverage, no effect estimate |
| GET | `/apit/analysis` | Arm counts, baseline/expectancy balance, guarded exploratory effect |
| GET | `/apit/export` | Analysis-ready APIT export, including expectancy and prompt version |
| GET | `/apit/export/manifest` | Protocol, registration, and export SHA-256 digests |
| GET | `/apit/export/manifest/signed` | Manifest signed with the local Ed25519 key |
| GET, POST | `/signing/key` | Key status or explicit local key creation/rotation |
| GET | `/apit/model-recovery` | Synthetic pipeline-recovery check; not a power analysis |
| GET | `/research/protocols/templates`, `/research/protocols` | N-of-1 design templates and registrations |
| POST | `/research/protocols` | Register an immutable N-of-1 design record |
| DELETE | `/research/protocols/{id}?user_id=` | Withdraw a registration; no analysis exists |
| GET | `/data/summary` | Local platform record counts; no network or telemetry |
| GET | `/data/integrity` | Read-only structural and digest integrity report |
| GET | `/data/export/trials.csv` | Pseudonym-scoped behavioural trial CSV |
| GET | `/preparation/protocols` | Enabled and gated non-clinical protocol catalogue |
| GET | `/preparation/history` | Pseudonym-scoped guided-preparation history |
| GET | `/preparation/reviews` | Local review attestations and authorization note |
| POST | `/preparation/protocols/{id}/reviews` | Record an immutable review attestation |
| GET | `/scenarios?user_id=` | Built-in and user-authored rehearsal scenarios |
| POST | `/scenarios/custom` | Validate and persist a local authored scenario, optional scene partner and fixed reactions |
| GET | `/sessions/{id}/audit` | Ordered event ledger, contiguity check, SHA-256 digest |
| GET | `/data/export` | All sessions and APIT records; answer keys withheld |
| DELETE | `/data` | Erase platform records after exact phrase confirmation |

Errors return `{"detail": {"code", "message"}, "path"}` with specific status codes (400/403/404/409/422).
A local storage failure returns **503** `storage_unavailable` with `Cache-Control: no-store`; the
handler logs only the path and exception type, never SQL, paths, or row content.

APIT `/analysis` reports per-arm enrollment, completion, and descriptive baseline, transfer,
retention, and expectancy means, plus recorded/missing expectancy counts. These are balance
descriptors only: the single-item expectancy is unvalidated, is not adjusted for in the effect
estimate, and no causal claim follows from either the table or the guarded bootstrap interval.

## 8. Persistence and migrations

Additive migration `v022_platform_sessions` creates the five `platform_*` tables and indexes.
Additive `v023_platform_apit` creates balanced-block enrollments and assessment records, and
`v024_platform_apit_trials` stores server-generated items, answer keys, responses, and scores.
`v025_platform_scenarios` adds authored scenarios, `v026_platform_worlds` saved world
specifications, `v027_platform_world_parent` variant lineage, `v028_platform_protocols`
registered N-of-1 design records with a SHA-256 content digest, `v029_platform_apit_expectancy`
adds the pre-assignment expectancy rating and prompt version to APIT enrollments,
`v030_platform_protocol_reviews` stores review attestations, `v031_platform_apit_registrations`
adds local pre-analysis locks, `v032_platform_apit_allocations` stores sealed block orders and the
recorded allocation method, `v033_platform_authored_protocols` stores immutable authored
non-clinical protocol snapshots, and `v034_platform_world_revisions` stores append-only saved-world
revision metadata and specifications. `v035_platform_preparation_authorizations` stores append-only
authorization decisions bound to an exact protocol digest; an authored protocol can request this gate,
which requires two distinct reviewer approvals, no blocking review, and a separate operator decision.
A decision is a local attestation, never identity verification, ethics approval, or a way to enable a
disabled protocol. `v036_platform_authorization_signatures` adds an optional local Ed25519 signature and
signature status to each decision. Stored fields are verified on read; a signed decision whose fields no
longer match is reported as `invalid_signature` and does not satisfy the expert gate. Legacy decisions
recorded before the migration stay `unsigned_legacy`, which is reported honestly rather than treated as
signed. The existing migration runner backs
up before upgrade and remains the only schema path. Platform tables use foreign keys to
`platform_sessions` with cascade delete; events are append-only. Session creation inserts the
session row, any scheduled follow-up, and the `session.created` event at sequence 1 in a single
transaction. Post-creation work (a comfort baseline and the first trial) is wrapped in a
compensation that deletes the new session if it fails, so a failed first assignment does not leave a
session with no open trial. A phase advance commits the phase/status update, `phase.completed`, any
new `training.assigned` event, the next trial row, and `session.phase_changed` in one transaction; a
constraint failure rolls all of them back. Preparation skip/stop events and the optional post-preparation
comfort observation are now part of that transition rather than pre-writes. Answering a trial commits
the trial update, its task-response observation, the `training.answered` event, and the optional next
`training.assigned` event and trial in one transaction; a conflict leaves the trial unanswered.
A reflection supplied with the phase
advance is committed by `transition_session` together with `reflection.recorded`; a reflection
recorded earlier through its own endpoint is still accepted. A retention answer commits the trial
update, observation, `followup.retention_answered` event, and follow-up payload together; follow-up
completion commits its status, payload, observation, completion event, and session closure together. APIT assessments cascade from the
enrollment row. A registered protocol is a plan only: no table links it to sessions and no outcome
is computed.

A session remains `active` while its follow-up is scheduled and becomes `completed` only when the
follow-up is completed. Workflows without a follow-up complete at their last phase.

The demo uses a disposable DB via `IMAGINA_DB_PATH`. Production/local use keeps the default
`data/imagina.db`.

## 9. Privacy and security posture

- Local-only; no authentication or cloud account by design.
- No telemetry or analytics.
- No raw neural or physiological data path is enabled in this slice. Neural capability is reported
  as unavailable, not simulated as real.
- External generation is disabled by default; provider metadata states whether data would leave the
  device.
- Consent is persisted with the session; stop control is always visible in preparation.
- The browser client is not trusted with answers or scoring logic.
- Interface preferences (reduced motion, larger text) live only in browser `localStorage` and are
  never sent to the backend. They supplement the operating-system media queries rather than
  overriding them.
- Export signing uses an explicitly generated Ed25519 key stored outside the database with
  owner-only permissions where supported. The private key is never returned by the API. This proves
  integrity relative to the published public key, not identity or a trusted timestamp.

**Known gaps:** no encryption-at-rest beyond the host filesystem, no multi-user isolation, and no
externally anchored identity or timestamp for signatures. The offline verifier accepts a caller-supplied
expected fingerprint, which detects key substitution only when that fingerprint was obtained through a
separate trusted channel. These are tracked in the roadmap, not
hidden. Global deletion covers only the `platform_*` tables; legacy ANIMUS and research data keep
their own surfaces.

## 10. Verification

- Backend: the platform and APIT suites pass, including generator determinism, answer hiding,
  scoring, policy, progress, world determinism, protocol gating, consent, phase guards,
  export/deletion, balanced-block randomization, sealed allocation, server-held APIT answer keys,
  assessment validation, baseline/expectancy balance, authored protocols, export signatures, and
  migrations through v034.
- Frontend: TypeScript clean, repository-wide ESLint clean, production `next build` succeeds (45
  routes).
- Browser: a Playwright script runs an APIT transfer stage through three server-scored trials,
  completes the entire flagship session, exports and deletes it, and reports zero console errors;
  screenshots are in `docs/platform/assets/`.
- Repository: `python scripts/verify.py --quick` result is recorded in the execution ledger.
