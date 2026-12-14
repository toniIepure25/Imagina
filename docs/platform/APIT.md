# APIT — Adaptive Perception-to-Imagination Transfer

**Status:** research infrastructure, not a study result. No participants have been enrolled. No
effect has been estimated. The claim ceiling remains `L1_BEHAVIORAL_ASSISTED`.

APIT asks whether external perceptual and generative scaffolding can improve *independently
measured* imagery-related performance, and whether any change transfers to an unseen task or
persists after a delay. The design is built to make a null result visible rather than to produce a
positive one.

## 1. Experimental sequence

| Stage | What happens | Stimulus set | Held out |
| --- | --- | --- | --- |
| Baseline | Untrained task performance | deterministic per participant/stage/index | no |
| Supported reconstruction | Reconstruct while the scaffold is visible | deterministic per participant/stage/index | no |
| Independent reconstruction | Reconstruct after hiding the scaffold | deterministic per participant/stage/index | no |
| Novel-task transfer | A task family not used in practice | deterministic per participant/stage/index | yes |
| Delayed retention | A second independent scene assessment after a delay, with different stimuli | deterministic per participant/stage/index | yes |

Practice and transfer are separated by task family, not by a declared numeric seed range. Seeds are
derived from the participant pseudonym, stage, and trial index. A gain on the practiced family is a
practice effect until the transfer stage shows otherwise.

## 2. Conditions

Assignment is open-label after consent and is balanced in permuted blocks of three implemented
conditions:

1. **Fixed external presentation** — the same scene task at a fixed difficulty of 0.5. As in every
   arm, the scene is shown during supported reconstruction and hidden before the independent
   response.
2. **Adaptive external presentation** — the same scene task during practice stages, with
   practice difficulty following a deterministic staircase from earlier scene scores (start 0.4;
   raise after ≥0.75, lower after ≤0.50; bounds 0.2–0.8). Baseline, transfer, and retention use the
   common fixed difficulty of 0.5.
3. **Active spatial control** — navigation practice during supported and independent stages;
   baseline, transfer, and retention remain common.

The active control is essential: without it, improvement can be attributed to familiarity, time on
task, or device practice rather than to imagery scaffolding.

**Design limitation.** The fixed and adaptive arms differ in difficulty policy, not in scaffold
persistence: no arm keeps the scene visible during independent reconstruction. The current design
therefore cannot separately estimate a fixed-visibility effect from an adaptivity effect.

**Condition delivery is explicit.** `interactive_perception` and `imagery_practice` are *not
offered* because their procedures are not implemented. The protocol response lists them under
`condition_delivery.not_offered`, and they are excluded from the balanced blocks. Protocol version
`apit-v2.1` supersedes the earlier five-label assignment and adds the server-enforced retention
delay. `apit-v2.2` replaces the derivable block order with a sealed order persisted before the
block opens; pre-v2.2 enrollments retain `derived_block_v1` and the analysis reports both methods.

## 3. Randomization and blinding

- Method: permuted blocks of three. The first enrollment in a block causes a system-random arm
  order to be generated and stored in `platform_apit_block_allocations`; later enrollments in that
  block reuse the stored order. Assignment cannot be precomputed from the experiment id.
- The realized order, block index, and block position are exported for audit.
- Condition is revealed only after consent.
- The participant is not blind to the condition (behavioural scaffolding is visible). The analyst can
  be blind by joining the exported assignment to coded outcomes.
- Block numbering is scoped to experiment and protocol version. A new protocol version starts its
  own block rather than inheriting a partial block from an earlier version.
- Balance is guaranteed only within complete blocks. Incomplete blocks must be reported.
- Allocation is sealed against prediction, not against an operator who can read the local database.
  There is no central concealment service and no external registration.
- Concurrent enrollment across multiple processes is not supported; the local single-process
  deployment is the current scope (ADR-086).

## 4. Outcome capture

Each stage uses three server-scored trials. Trial slots are unique per participant, stage, and index
at the database level; a concurrent duplicate start is rejected and can be retried to resume the
assigned trial. The backend generates the stimulus, holds the answer
key, and scores the submitted response; the research page never accepts a typed score. After three
answered trials the participant records the stage, which writes one assessment row with the mean. Stage
assessment uniqueness is enforced by a database index, and the withdrawal response timestamp is
the same value persisted in the tombstone.
score, mean confidence, and trial identifiers.

The stage-to-task mapping is condition-aware: baseline, transfer, and retention are common
(`scene-recall-v1`, held-out `sequence-order-v1`, `scene-recall-v1`); supported and independent
stages use scene recall for the fixed/adaptive arms and `navigation-v1` for the active control.
The scene is visible only during supported reconstruction; independent reconstruction hides it
before the response. A practice gain is still not a transfer gain.

**Delayed retention is server-gated.** The retention stage cannot start until 24 hours after the
latest independent-reconstruction assessment, and it requires that assessment to exist. An early
attempt returns a conflict with the due time; the UI states the window. The direct assessment endpoint
also applies the delay gate and rejects a duplicate stage, though it still cannot independently verify
that an externally captured score was collected at the claimed time.

## 5. Outcomes and analysis plan

Two outcome dimensions are administered on every APIT arm and reported separately: scene
reconstruction (baseline, supported, independent, retention) and temporal stability (transfer).
Spatial navigation is the active control's practice task only, and source attribution is not
administered by APIT, so neither can produce an outcome contrast. Do **not** average dimensions
into an imagination score. Confidence is exported per assessment; confidenceâ€“accuracy calibration
is computed outside the platform unless a versioned analysis plan adds it.

Pre-specify before collecting data:

- primary contrast: adaptive scaffolding vs active control on the held-out transfer stage;
- secondary: retention at the delayed stage, and confidence–accuracy calibration;
- covariates: baseline score, condition block, prior task familiarity;
- missing data: report stage coverage; do not impute a completed stage;
- uncertainty: interval estimates and participant-level resampling, not a single p-value;
- multiplicity: state family-wise or false-discovery control before looking at results;
- negative controls: permuted condition labels and a no-scaffold baseline.

A null or negative result is reportable and must not be reframed as "trending".

Implemented readiness check: `GET /api/platform/apit/analysis` reports arm counts, stage coverage,
and missing data. It returns **no effect estimate** until the adaptive-scaffold and active-control
arms each have at least three transfer scores. When eligible, it reports an exploratory
adaptive-minus-control difference with a fixed-seed studentized bootstrap-t interval, explicitly not
causal and not replicated. It also reports each arm's paired baseline→transfer change when at least
three participants have both scores, and a secondary ANCOVA-style contrast adjusted for baseline
with one covariate and a studentized bootstrap interval. That adjustment assumes a common within-arm
slope, is sensitive to small samples and model misspecification, and is not the pre-specified primary
analysis. This threshold is a guardrail against reading a difference from one or two people; it is
not a substitute for the pre-registered sample-size plan.

### 5.1 Local pre-analysis registration

The protocol response carries a canonical SHA-256 `protocol_digest`. `POST
/api/platform/apit/registrations` locks a structured plan — primary contrast, primary stage,
secondary outcomes, missing-data rule, multiplicity stance, exclusions, and an optional note — to
that exact version and digest. A plan may also declare a planned complete sample per primary arm and
up to five strictly increasing interim looks (completed primary-arm participants). `/analysis`
reports the sample position and marks the effect estimate as unplanned, pre-interim, interim, or
planned-final-reached. This is descriptive: the platform does **not** implement alpha spending,
stopping boundaries, or independent oversight, and reaching a look does not authorize stopping. A second registration for the same experiment and protocol is
rejected; a changed version or digest is rejected. The lock is immutable and appears in the export.

This is a **local audit record**, not external preregistration, ethics approval, or a registered
report. Enrollment is not blocked when no plan is locked, but `/analysis` marks the contrast as
unregistered and the UI labels it exploratory. Locking after data collection does not make an
analysis confirmatory.

`GET /api/platform/apit/analysis?protocol_version=apit-v2.2` restricts counts, data-quality checks,
the exploratory contrast, and the registration lookup to one protocol version. The default pools
counts for all enrollments, flags mixed versions, and withholds both the primary and baseline-adjusted
contrasts until a version is selected. The UI offers the filter when mixing is detected. Pooling
incompatible versions is not treated as a reportable estimate.

### 5.2 Simulated pipeline recovery

`GET /api/platform/apit/model-recovery` runs the production contrast and bootstrap code on synthetic
participants with a known effect. It reports estimable rate, mean estimate, bias, the share of
intervals containing zero, and mean interval width. That share estimates 95% coverage only under a
true null; under a positive effect it is one minus the detection rate. The UI labels the output
synthetic, names the zero-inclusion rate explicitly, and shows the generator assumptions.

This is a **code-path sanity check**, not a power analysis. The generator is simple and independent;
real participants violate its assumptions. A good recovery result says the estimator is wired
correctly under a toy model, not that APIT works.

## 6. Data and privacy

- Enrollment uses a local pseudonym; no names, emails, or contact details are collected.
- Assessment rows contain stage, exercise, score, confidence, optional session link, and metadata.
- JSON export contains the protocol, enrollments, assessments, registrations, and analysis notes; it
  omits server answer keys.
- The export lists consumed withdrawal slots separately from enrolled participants, so incomplete
blocks remain auditable after data minimisation.

- The export carries `export_digest`: SHA-256 over canonical JSON with `export_digest` and
  `exported_at` removed. `GET /api/platform/apit/export/manifest` returns the same digest with
  protocol and registration digests, plus row counts including withdrawals. This detects content changes but is **not a signature** and
  does not establish who produced a file.
- An explicit local Ed25519 key enables a signed manifest at
  `GET /api/platform/apit/export/manifest/signed`. The key is generated on request, stored outside
  the database, and never returned. `scripts/verify_signed_export.py` verifies a downloaded file
  offline. The signature proves integrity relative to the embedded public key; it is **not** a
  trusted identity, timestamp, ethics approval, or external registration.
- Data stays in local SQLite. There is no cloud sync, telemetry, or external generation.
- Withdrawal is acknowledged at consent. `DELETE /api/platform/apit/participants/{id}` requires the
  pseudonym to be repeated and deletes the enrollment, assessments, and trials for that participant.
  Platform sessions and their observations are separate and remain until deleted from Settings; a
  complete cross-table erasure is not implemented.

## 7. What APIT cannot establish

- That perception training causes general imagination enhancement.
- That a practice gain transfers to everyday life.
- That confidence is ability.
- That any neural signal decodes imagined content.
- Clinical benefit, diagnosis, or hypnotic depth.

## 8. API surface

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/platform/apit/protocol` | Versioned protocol, conditions, stages, digest, prohibited claims |
| GET | `/api/platform/apit/registrations` | Local pre-analysis registrations |
| POST | `/api/platform/apit/registrations` | Lock a plan to the exact protocol digest |
| POST | `/api/platform/apit/enroll` | Consent-gated pseudonym enrollment; reveals assignment |
| POST | `/api/platform/apit/participants/{id}/trials` | Start or resume a server-scored stage trial |
| POST | `/api/platform/apit/participants/{id}/trials/{tid}/answer` | Submit and score a response |
| POST | `/api/platform/apit/participants/{id}/stages/{stage}/complete` | Aggregate three trials into one assessment |
| POST | `/api/platform/apit/participants/{id}/assessments` | Validated assessment for externally captured data |
| GET | `/api/platform/apit/participants/{id}` | Descriptive stage coverage; no effect estimate |
| GET | `/api/platform/apit/analysis` | Arm counts, stage coverage, gated contrast; optional `protocol_version` filter |
| DELETE | `/api/platform/apit/participants/{id}` | Phrase-confirmed deletion of that participant’s APIT rows |
| GET | `/api/platform/apit/export` | Analysis-ready export with content digest |
| GET | `/api/platform/apit/export/manifest` | Protocol, registration, and export digests |
| GET | `/api/platform/apit/model-recovery` | Synthetic pipeline-recovery check; not power analysis |

The research page at `/platform/research` renders the protocol, pre-analysis registration, enrollment,
and the three-trial runner. The page offers no manual score entry; scores only come from server-scored
submissions. When withdrawals exist, the analysis panel shows the withdrawn count and states that
their allocation slots remain consumed and are listed in the export.

## 9. Governance gates before any claim

1. Named PI, statistician, and ethics approval for the actual protocol.
2. Pre-registration with the analysis plan above fixed before data collection.
3. A complete block or a stated stopping rule; report incomplete blocks.
4. Independent replication or a pre-specified internal replication.
5. Claim review against the registry; no ceiling upgrade without evidence at the required level.
