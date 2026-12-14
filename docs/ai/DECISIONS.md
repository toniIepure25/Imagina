# DECISIONS.md — Architecture Decision Log

All significant architectural decisions for the IMAGINA project are recorded here using a lightweight ADR (Architecture Decision Record) format.

---

## ADR-001: Local-First Privacy Architecture

**Status:** Accepted  
**Date:** 2026-05-07  
**Context:** IMAGINA processes neural-proxy and self-report data that is sensitive. Cloud-based architectures risk privacy breaches and make scientific claims harder to defend.

**Decision:** All data stays in local SQLite. No cloud authentication, no telemetry, no external API calls for session or neural data. Export is user-initiated only.

**Consequences:**
- No multi-user or cross-device sync.
- No server-side analytics.
- Users manage their own data lifecycle (delete DB = delete all data).
- Future LSL EEG data must also remain local.

---

## ADR-002: Scientific Claim Discipline

**Status:** Accepted  
**Date:** 2026-05-07  
**Context:** Mental imagery and neural interfaces are easily overclaimed. IMAGINA must remain scientifically defensible and avoid misleading users.

**Decision:** All system outputs and documentation use proxy/estimate language. A specific allow-list and deny-list of claims is maintained in `docs/scientific_claims.md`. All agents must check claims against this policy.

**Consequences:**
- Every new UI text, API field description, or doc paragraph must be checked against the claims policy.
- Marketing and external communication must be reviewed separately.
- The system can never claim to "read minds" even if future versions improve proxy accuracy.

---

## ADR-003: Closed-Loop Feedback Is Proxy-Based, Not Thought Reconstruction

**Status:** Accepted  
**Date:** 2026-05-07  
**Context:** The Dream Corridor scene adapts to estimated state. It would be tempting to claim it shows what the user is imagining. This is scientifically unsound and ethically problematic.

**Decision:** The corridor is explicitly framed as an adaptive scaffold — not a decoded or reconstructed mental image. The visual mapping is transparently documented: clarity follows IQI proxy, fog follows uncertainty/fatigue, wall distortion follows instability, etc.

**Consequences:**
- Never describe the corridor as "showing" or "visualizing" the user's imagery.
- Always describe it as "adapting to" or "responding to" estimated proxy metrics.
- The scaffolding metaphor must be maintained in all documentation and UI.

---

## ADR-004: Separate Signal Processing, State Estimation, Curriculum, Feedback, and Reporting

**Status:** Accepted  
**Date:** 2026-05-07  
**Context:** Early prototyping can blur boundaries between signal processing, state estimation, and feedback. This creates coupling that makes V2/V3 upgrades harder.

**Decision:** Maintain clear module boundaries:
1. `signals/` — data source abstraction
2. `services/feature_engine.py` — feature normalization
3. `services/state_estimator.py` — state inference
4. `services/pid_iqi_engine.py` — metric computation
5. `services/curriculum_manager.py` — level progression
6. `services/feedback_policy_engine.py` — scene param mapping
7. `services/safety_monitor.py` — independent safety checks
8. `services/report_service.py` — aggregation
9. `storage/` — persistence

**Consequences:**
- Each module can be independently tested and replaced.
- V2 can swap in a learned state estimator without touching feedback or curriculum.
- Safety monitor runs as an independent layer, not embedded in other modules.

---

## ADR-005: Use Simulated/Replay Signal Providers Before Real Hardware

**Status:** Accepted  
**Date:** 2026-05-07  
**Context:** Real EEG hardware introduces complexity (LSL, drivers, electrode quality, artifact handling) that would slow down core algorithm development.

**Decision:** V1 uses simulated signal providers (seeded, deterministic) and replay providers. The signal provider abstraction makes real LSL a drop-in replacement in V2 without rewriting the metric/feedback pipeline.

**Consequences:**
- Simulated data is not equivalent to real EEG — V1 results are not scientifically valid as EEG studies.
- All V1 metrics must be labeled as "simulated proxy" not "EEG-derived."
- The LSL provider stub exists but is not functional — documented as future work.

---

## ADR-006: Safety Override and Cooldowns Are First-Class System Features

**Status:** Accepted  
**Date:** 2026-05-07  
**Context:** Mental imagery training systems can induce fatigue, overeffort, and in rare cases dissociation-like experiences. Safety must be architected in from the start, not bolted on later.

**Decision:** The SafetyMonitor runs on every 2-second window and has authority to:
- Trigger warnings (fatigue > 0.80 for 2+ consecutive windows)
- Trigger session stop (dissociation keywords, session > 20 minutes)
- Trigger simplification (overeffort: high effort + high fatigue)
- Trigger breathing/reset cues

Safety signals have priority over curriculum advancement and feedback aesthetics.

**Consequences:**
- Safety logic must never be bypassed or reduced in severity for "better UX."
- Any new feedback mechanism must include safety checks.
- The 20-minute limit is a reasonable default but may need adjustment based on user research.

---

## ADR-007: SQLite Event Sourcing for Persistence

**Status:** Accepted  
**Date:** 2026-05-07  
**Context:** Session data needs to be persisted for reports, replay, and offline analysis. Traditional relational schemas make it hard to reconstruct session timelines.

**Decision:** Use event sourcing: every computation (features, state, PID, IQI, feedback, safety events) is stored as an EventEnvelope in the SQLite events table. Sessions table holds metadata.

**Consequences:**
- Full session replay is possible by re-reading events.
- Export formats (JSONL, CSV) can be generated from the event store.
- Adding new event types does not require schema migrations.
- Event store size grows linearly with session length — acceptable for local-only storage.

---

## ADR-008: Backend as Single FastAPI Service (No Microservices)

**Status:** Accepted  
**Date:** 2026-05-07  
**Context:** The system could be split into separate services for signal processing, state estimation, and feedback. This would add deployment complexity without clear benefit at the V1/V2 stage.

**Decision:** Single FastAPI process with modular internal architecture. Docker Compose runs backend + frontend as two services.

**Consequences:**
- Simpler development and deployment.
- All modules share the same Python process — no serialization overhead.
- If V3 requires heavy ML inference, a separate inference service may be warranted. This decision can be revisited then.

---

## ADR-009: Session Loop Uses Provider Abstraction, Not Direct SignalSimulator Calls

**Status:** Accepted
**Date:** 2026-05-07
**Context:** Prior to V2.1, the session loop in `session_stream.py` instantiated `SignalSimulator` directly, bypassing the `SignalProvider` abstraction. This meant a real LSL provider would require duplicating the entire session loop or modifying it per-provider.

**Decision:** The session loop resolves providers via the registry (`get_provider(provider_id)` with fallback to `simulated.default`). All provider lifecycle calls (`start`, `next_window`, `stop`) go through the abstraction. Self-report and scenario/seed parameters are passed through kwargs and optional params.

**Consequences:**
- Any provider implementing the `SignalProvider` protocol can drive the session loop without code duplication.
- The `next_window()` signature was extended with optional `self_report` and `total_windows` params (backward compatible).
- Simulated provider now correctly passes self-report influence to `SignalSimulator`.
- Replay service still uses `SignalSimulator` directly for demo creation (separate code path, acceptable).

---

## ADR-010: EEG Schema Contract — Optional Real-EEG Metadata Fields

**Status:** Accepted
**Date:** 2026-05-07
**Context:** Phase 1 of V2.1 prepares the schema contracts for real EEG/LSL integration without implementing any real signal processing. All new fields must be backward-compatible with existing V2.0 simulated/manual/replay flows.

**Decision:** Added 16 optional fields to EEGSampleWindow, 14 to FeatureVector, 9 to CalibrationProfile, and 2 to SessionSummary. All new fields have safe defaults: `None`/`False`/`0`. Raw EEG samples remain `Optional[list[list[float]]] = None` with `raw_persisted: bool = False` — raw EEG is never persisted by default. Artifact scores are constrained to [0,1]. Channel counts and sampling rates have `>=0` and `>0` validation where provided. SessionSummary derives `real_signal` and `provider_type` from the session's `signal_provider_id` prefix.

**Consequences:**
- Existing simulated/manual/replay providers produce FeatureVectors with `real_signal=False` and all new fields at their defaults — zero behavioral change.
- Future RealLSLProvider can simply set `real_signal=True` and populate EEG metadata fields — no schema migration needed.
- Export CSV format is unchanged (explicit field list). JSONL naturally includes all new fields when populated.
- Data dictionary now documents all V2.1 EEG metadata fields with limitation notes.

---

## ADR-011: RealLSLProvider Skeleton — No Mandatory pylsl, No Fake Data

**Status:** Accepted
**Date:** 2026-05-07
**Context:** Phase 2 adds a RealLSLProvider skeleton to the provider registry without requiring pylsl and without implementing EEG window collection. The provider must fail safely rather than silently producing fake data.

**Decision:** RealLSLProvider is registered unconditionally in the provider registry. It checks for pylsl availability at init via `importlib.util.find_spec`. When pylsl is missing, `health()` returns `status="unavailable"` with a clear error message. `next_window()` raises `NotImplementedError` — it does not fall back to simulated or fake data. `discover_streams()` returns `[]` when pylsl is missing. pylsl is added as an optional `[lsl]` dependency group in pyproject.toml — normal installs do not require it.

**Consequences:**
- Normal installs (`pip install -e ".[dev]"`) work without pylsl.
- `scripts/verify.sh` passes without pylsl.
- Frontend can check `lsl.real` health status to display appropriate UI (future phase).
- No code path silently produces real EEG data.
- Window collection is deferred to Phase 3/4.

---

## ADR-012: Provider Readiness Contract — session_start_allowed in Metadata

**Status:** Accepted
**Date:** 2026-05-07
**Context:** After registering `lsl.real` in the provider registry (Phase 2), the system had no mechanism to prevent users from starting sessions with a provider whose `next_window()` raises `NotImplementedError`. All providers needed a standardized way to declare whether they can run live sessions.

**Decision:** Every provider's `metadata()` and `health()` dicts include three standardized fields: `session_start_allowed: bool`, `window_collection_implemented: bool`, and `disabled_reason: str | None`. Backend guardrails in `session_service.start_session()` and `session_stream.run_session_loop()` check `metadata().session_start_allowed` before starting a session. Frontend `SessionSetup` disables provider selection when `session_start_allowed=False` and displays the disabled reason. `lsl.real` reports `session_start_allowed=False` with a clear reason. All existing providers report `session_start_allowed=True`.

**Consequences:**
- Adding a new non-executable provider in the future requires setting `session_start_allowed=False` and a descriptive `disabled_reason`.
- Frontend can check `session_start_allowed` without knowing provider-specific logic.
- Backend REST and WebSocket both have independent guardrails — defense in depth.
- `session_start_allowed` defaults to `True` when absent from metadata — safe for providers that haven't been updated.

---

## ADR-013: Mock-First RealLSLProvider with Two-Tier Readiness Contract

**Status:** Accepted (updated Phase 3A.5)
**Date:** 2026-05-07
**Context:** Phase 3A implemented window collection but kept `metadata().session_start_allowed=False` from Phase 2.5. This created a deadlock: the metadata check in backend guardrails always rejected lsl.real before reaching the dynamic health check. The readiness contract needed to cleanly separate static capability from runtime state.

**Decision (updated Phase 3A.5):** Two-tier readiness contract with explicit guardrails:
1. `metadata()` contains static capability flags only: `window_collection_implemented`, `real_signal_supported`, `clinical_use`, `raw_persistence_default`. Does NOT contain `session_start_allowed`.
2. `health()` contains runtime readiness: `session_start_allowed` (pylsl installed + stream found + experimental flag), `stream_found`, `available`, `connected`, `disabled_reason`.
3. Backend guardrails check `metadata().window_collection_implemented` first (must be True), then `metadata().session_start_allowed` if present (explicit `is False` check), then `health().session_start_allowed` (runtime decision).
4. Uses `is False` checks (not `not ...`) to avoid accidentally allowing providers with missing fields.

**Consequences:**
- lsl.real is blocked when experimental flag is off (health blocks)
- lsl.real can start when experimental flag is on AND stream exists
- lsl.real is blocked when flag is on but no stream (health blocks)
- All other providers continue to report `session_start_allowed=True` in both metadata and health

---

## ADR-007: Conservative Semantic Event Code Mapping

**Status:** Accepted  
**Date:** 2026-05-11  
**Context:** OpenMIIR FIF files contain 52 unique stim channel event codes across 10 subjects. These event codes are essential for unlocking perception vs imagery analysis, stimulus ID analysis, and trial-aligned EEG epoching. However, the semantic meaning of these codes (which codes represent perception/imagery/stimulus IDs/blocks) is not documented in the GitHub repository metadata.

**Decision:** Event codes are grouped into numerical families (low_single_digit, mid_100_range, mid_200_range, special_markers) based on pattern analysis. Confidence levels (`confirmed`, `strong_hypothesis`, `weak_hypothesis`, `unknown`) are assigned only based on supporting evidence from downloaded metadata or external documentation. Semantic labels are NEVER invented from numerical patterns alone. A production condition_manifest.json is generated ONLY if confirmed mappings are available, otherwise only a draft manifest with explicit warnings is produced.

**Consequences:**
- Event timing analysis can proceed (IEI distributions, code transitions, block boundary detection)
- Condition-aware analysis (perception vs imagery) is blocked until semantic mapping is confirmed
- Subject-level sanity checks (e.g., subject identity classification) remain possible
- Scientific claims about perception/imagery EEG differences are prohibited pending mapping
- Research dashboard shows amber status for condition analysis
- Contact with dataset authors or discovery of external documentation is required to unblock

---

## ADR-008: No Perception-vs-Imagery Condition Analysis Without Confirmed Semantic Mapping

**Status:** Accepted  
**Date:** 2026-05-11  
**Context:** OpenMIIR stim channels contain 52 unique event codes. Beat file naming confirms two-digit codes (11-44) map to stimulus×cue beat tracks. README confirms both perception and imagery conditions exist in the dataset. However, the explicit mapping of which event codes represent perception vs imagery vs stimulus IDs has NOT been confirmed from downloaded documentation or code. The 100-series vs 200-series code family distinction is a structural hypothesis only.

**Decision:** IMAGINA blocks all perception-vs-imagery condition analysis until a confirmed production condition_manifest.json exists. The system distinguishes three levels:
1. **Confirmed**: explicit code-to-label mapping from documentation
2. **Strong hypothesis**: structural evidence from multiple independent sources
3. **Weak hypothesis**: numerical patterns or single-source evidence

Only confirmed mappings produce production manifests. Strong hypotheses produce draft manifests with `scientific_use_allowed=false`. Condition eval is blocked until `semantic_mapping_resolved=true`.

**Consequences:**
- Research dashboard shows amber status for condition analysis
- All reports explicitly document what is confirmed vs hypothesized
- No false scientific claims about EEG differences between conditions
- Unblocks as soon as explicit mapping evidence is obtained
- Beat file naming is documented as confirmed structural evidence
- Event timing analysis and sequence motif extraction continue independently

---

## ADR-009: Binary Metadata Recovery with Safety Limits

**Status:** Accepted  
**Date:** 2026-05-11  
**Context:** OpenMIIR repository contains high-value metadata files in binary formats (.xlsx, .xls, .m, .mat) that may contain the explicit semantic mapping of event codes to conditions. These files were previously excluded by the downloader's file extension filter. Recovering and parsing these files is essential for unlocking perception-vs-imagery condition analysis.

**Decision:** Binary metadata files are allowed for download from the GitHub tree under strict conditions:
1. Only metadata/documentation file extensions: .xlsx, .xls, .ods, .m, .mat
2. Maximum file size: 10 MB (configurable via --max-file-size-mb)
3. .mat files additionally limited to 5 MB
4. Raw EEG (.fif, .edf, .bdf, etc.), audio, images, and model checkpoints remain permanently blocked
5. Downloaded binary metadata is stored in the same github_candidates/ directory as text metadata
6. A download_manifest.json tracks all downloaded and skipped files
7. Parsing uses openpyxl (preferred) or pandas for Excel; text-based parsing for MATLAB .m files

**Consequences:**
- 7 hard metadata files recovered (4 .xlsx, 2 .m, 1 .mat)
- MATLAB script yielded confirmed trigger semantics from code comments
- Excel parsing blocked by openpyxl dependency (pandas alone insufficient)
- No raw EEG or audio exposed through binary metadata channels
- Download manifest provides full audit trail

---

## ADR-011: Experimental Condition Evaluation Artifacts Must Be Separate from Production Artifacts

**Status:** Accepted  
**Date:** 2026-05-11  
**Context:** V3.9.5 introduced experimental condition evaluation mode (`--allow-empirical-hypothesis true`) that uses empirically validated but undocumented StimTracker encoding hypothesis to evaluate perception vs imagery conditions. In V3.9.5.0, the experimental mode was overwriting the main `openmiir_condition_eval.json` artifact with experimental status, creating risk of accidental scientific overclaiming.

**Decision:** The condition eval CLI maintains two strictly separate artifact paths:
1. **Main/default artifact** (`openmiir_condition_eval.json`): Always reflects canonical production status (blocked unless confirmed documentation exists). Written on every run, regardless of mode.
2. **Experimental artifact** (`openmiir_condition_eval_experimental.json`): Written ONLY when `--allow-empirical-hypothesis true`. Contains `not_for_scientific_claims=true`, `production_valid=false`, `production_unlock_allowed=false`. Must never overwrite the main artifact.

**Consequences:**
- Automated tests verify main artifact stays "blocked" after experimental runs
- Dashboard shows separate main_status and experimental_status
- Experimental artifacts are clearly labeled as hypothesis-only
- Accidental scientific overclaiming is prevented by architectural separation
- Production condition analysis requires both confirmed documentation AND a production manifest

---

## ADR-015: Custom Migration Runner over Alembic

**Status:** Accepted
**Date:** 2026-07-10
**Context:** Merge Gate A requires versioned database migrations for the research governance schema. Two options were evaluated: Alembic (standard Python migration tool) and a custom lightweight runner.

**Decision:** Use a custom sequential migration runner because:
1. IMAGINA is local-first with a single SQLite file — Alembic's multi-database, multi-developer workflow overhead is unnecessary.
2. The migration runner is ~80 lines, auditable, and tested.
3. Each migration is a Python module with VERSION, DESCRIPTION, and async upgrade().
4. The schema_version table tracks applied migrations.
5. Failed migrations do not advance the version (rollback on error).
6. All migrations are idempotent (CREATE TABLE IF NOT EXISTS for legacy tables).

**Consequences:**
- Simpler than Alembic for this use case, but limited: no auto-generation, no downgrade support.
- Rollback must be handled manually if needed (SQLite ALTER TABLE is limited anyway).
- If the schema grows significantly, migration to Alembic remains possible.

---

## ADR-016: Balanced Williams Crossover Design

**Status:** Accepted
**Date:** 2026-07-10
**Context:** The previous implementation used independent random permutation sampling per participant, which does not guarantee balanced allocation across sequences. For a 3-condition crossover study, proper counterbalancing requires both position balance and first-order carryover balance.

**Decision:** Use the six Williams-style sequences (ABC, BCA, CAB, CBA, ACB, BAC) which provide:
- Position balance: each condition appears in each period equally over complete blocks.
- First-order carryover balance: each ordered pair of conditions appears equally.
- Transactional allocation: BEGIN IMMEDIATE prevents double-allocation under concurrency.
- Deterministic tie-breaking from study_seed + participant_id hash.
- Least-used-sequence selection for incomplete cohort balance.
- Immutable allocation: once committed, cannot be changed.

**Consequences:**
- Replaces the old independent rng.choice() approach in participant_registry.
- The old randomization.py generate_condition_sequence() still exists for backward compatibility but is not used by the new allocator.
- Withdrawal does not erase allocation records (audit trail preserved).

---

## ADR-017: Public/Operator API Separation

**Status:** Accepted
**Date:** 2026-07-10
**Context:** The participant API exposed condition_sequence and randomization_seed, contradicting condition blinding claims.

**Decision:** Split research API into:
- /api/research-protocol/public/ — participant-facing, no assignment data.
- /api/research-protocol/operator/ — operator-facing, includes assignment data with explicit warning.
- ParticipantPublicView schema excludes: condition_sequence, randomization_seed, sequence_id, current_condition, future_condition, yoked_source, policy_identifier.

This is honest role-oriented information separation, not authenticated access control.

**Consequences:**
- Participant-facing integrations cannot accidentally reveal assignment.
- No authentication system is required in this pass.
- Operator warning is included in response metadata.

---

## ADR-018: Transport-Independent Research Runtime

**Status:** Accepted
**Date:** 2026-07-13
**Context:** The existing WebSocket session loop is tightly coupled to FastAPI/WebSocket objects and module-level state. Research sessions need persistent, deterministic, reproducible execution.

**Decision:** Create `ResearchSessionRuntime` that injects all dependencies (clock, ID generator, feedback policy, safety monitor, event sink, database). The runtime has no dependency on FastAPI, WebSocket, or frontend state. Synthetic sessions continue executing even if no client is connected.

**Consequences:**
- Same runtime code works for API-triggered, CLI, and test execution.
- Existing demo WebSocket runtime is preserved unchanged.
- DeterministicClock and DeterministicIdGenerator enable exact replay.

---

## ADR-019: Optimistic Concurrency for State Machines

**Status:** Accepted
**Date:** 2026-07-13
**Context:** Research sessions and trials need explicit state machines with protection against concurrent modification.

**Decision:** Use `state_version` compare-and-swap (CAS) semantics. Every transition increments the version; zero rows updated means a conflict. Terminal states are immutable. All transitions are persisted in transition tables.

**Consequences:**
- No silent state corruption from concurrent callers.
- Full audit trail of every state change.
- Slight overhead from version checking on every transition.

---

## ADR-020: Canonical Serialization for Replay Hashing

**Status:** Accepted
**Date:** 2026-07-13
**Context:** Deterministic replay requires comparing scientific outputs between runs. Simple `json.dumps(sort_keys=True)` is insufficient because float precision and non-finite values can cause divergence.

**Decision:** Implement versioned canonical serializer with: sorted keys, compact separators, UTF-8, allow_nan=False, float precision to 8 decimal places. Canonicalization version is tracked in manifests.

**Consequences:**
- Replay hashes are stable across Python versions (within float representation).
- NaN/Infinity in scientific output is a hard error, caught early.
- Version field allows future format evolution without breaking old hashes.

---

## ADR-021: Persistent Run Lifecycle with Idempotent Commands

**Status:** Accepted
**Date:** 2026-07-13
**Context:** The Merge Gate B API used an in-memory `_active_runs` dict as source of truth for run state, which was lost on process restart.

**Decision:** Persist all run state in `runtime_runs` table via `RunService`. Idempotency enforced through `runtime_commands` table (same key + same input hash → return existing; different input → 409 conflict). On startup, lifespan hook marks non-terminal runs as `interrupted`.

**Consequences:**
- Run state survives process restart.
- Idempotent retries are safe; conflicting inputs are rejected.
- Recovery scan on startup prevents phantom "running" states.

---

## ADR-022: Injectable Pipeline Adapters for Runtime

**Status:** Accepted
**Date:** 2026-07-13
**Context:** The runtime had inline `_generate_features`, `_estimate_state`, `_compute_pid`, `_compute_iqi` methods. These could not be swapped for different implementations.

**Decision:** Define protocol interfaces (SignalProvider, FeatureProcessor, StateEstimator, MetricProcessor, CurriculumProcessor) and inject them into the runtime constructor. Provide deterministic implementations for synthetic execution.

**Consequences:**
- Runtime is transport-independent and adapter-testable.
- Future LSL/real-EEG adapters implement the same protocols.
- Session isolation ensured by creating fresh adapter instances per session.

---

## ADR-023: Transactional Outbox for Atomic Event Persistence

**Status:** Accepted
**Date:** 2026-07-13
**Context:** Domain record writes and event publications were separate operations. A crash between write and publish could lose events.

**Decision:** PersistentOutboxWriter writes events to `runtime_event_outbox` within the same transaction as domain records. OutboxDispatcher reads and forwards committed events to consumers, marking them published.

**Consequences:**
- No lost events on crash-before-commit (both domain + events roll back).
- Eventually-observable events on crash-after-commit (outbox rows survive for later dispatch).
- Dispatch failures tracked with attempt count and last error.

---

## ADR-024: Immutable Session Manifests with Completion Sealing

**Status:** Accepted
**Date:** 2026-07-13
**Context:** Reproducibility requires a complete record of every configuration parameter used to execute a session. The `session_manifests` table existed but was never populated.

**Decision:** Create a manifest before each session starts, capturing all config (study, protocol, participant, policy, provider, yoked info, seed, processor IDs, software version). After session completes, seal with terminal status, content hash, and seal hash. Manifests are immutable after creation.

**Consequences:**
- Full provenance chain for every session.
- Replay-from-manifest is possible: load manifest, reconstruct deps, rerun, compare hashes.
- Sealed manifests serve as audit records.

---

## ADR-025: Unified Database Ownership

**Status:** Accepted
**Date:** 2026-07-13
**Context:** The orchestrator was creating a separate per-study SQLite file while the API used the main deployment database. This split-brain persistence meant run metadata and scientific session data lived in different files.

**Decision:** The orchestrator now accepts an existing `aiosqlite.Connection` from the API. All runtime entities (runs, sessions, trials, feedback, manifests, seals, outbox, exports) share the same authoritative database.

**Consequences:**
- Single DB per deployment — no split-brain.
- API can read sessions/failures directly after orchestrator completes.
- Process restart can still access all data.

---

## ADR-026: Completion Seals as Append-Only Tamper-Evident Records

**Status:** Accepted
**Date:** 2026-07-13
**Context:** Manifest sealing (ADR-024) only stored a `sealed_at` timestamp on the manifest row. No separate immutable record existed for content hash, terminal status, or seal hash.

**Decision:** Create `session_completion_seals` table (v005 migration) as an append-only table with UNIQUE(research_session_id). Seal hash covers all seal fields except itself. Service-level code prevents update or deletion of seals.

**Consequences:**
- Tamper detection: any modification to seal fields is detectable by recomputing seal hash.
- Session reproducibility requires valid seal + manifest + content hash match.
- Replay requires a completion seal before proceeding.

---

## ADR-027: Evidence-Derived Export and Replay Status

**Status:** Accepted
**Date:** 2026-07-13
**Context:** Previous API returned `export_ready: true` based on run status alone, and `replay_verified: false` as a placeholder.

**Decision:** `export_ready` is true only when a persisted `export_runs` record exists with a passing validation result. `replay_verified` is true only when all replay results for the study's sessions have `match = 1`.

**Consequences:**
- No false claims of export readiness or replay verification.
- Status endpoints reflect actual evidence in the database.

---

## ADR-028: True Transactional Outbox

**Status:** Accepted
**Date:** 2026-07-14
**Context:** `PersistentOutboxWriter.publish()` buffered events in memory and only wrote them during `flush()`. A crash between a domain `db.commit()` and the subsequent outbox write would lose the event, breaking the outbox pattern's atomicity guarantee.

**Decision:** `publish()` inserts the outbox row immediately into the database within the caller's active transaction. `flush()` becomes a no-op. Every `db.commit()` that follows a domain write + `sink.publish()` atomically persists both.

**Consequences:**
- Domain state and outbox events are always consistent after commit.
- Rollback removes both domain record and outbox event.
- Dispatcher delivery remains at-least-once after commit.

---

## ADR-029: Export Validation Before Publication

**Status:** Accepted
**Date:** 2026-07-14
**Context:** The previous export service renamed the staging directory to the final target before running validation. On overwrite, it deleted the existing export before verifying the replacement. `checksums.sha256` included itself (circular). `metadata.json` was written after checksums (not covered).

**Decision:** Write metadata.json before checksums. Exclude checksums.sha256 from itself. Validate the complete staging package before any rename. Use backup/swap for safe overwrites. Persist export records with granular status/validation columns.

**Consequences:**
- Invalid exports are never published to the final path.
- Overwrite never destroys a valid export before the replacement is verified.
- `export_ready` is evidence-derived from the newest persisted record with `status=valid`.

---

## ADR-030: Complete Versioned Manifest Dependencies

**Status:** Accepted
**Date:** 2026-07-14
**Context:** Session manifests lacked many dependency fields (feature processor, state estimator, metric processor, curriculum processor, clock, ID generator). The manifest used a weaker `_canonical_json()` than the replay canonicalizer. `git_sha` defaulted to `"synthetic"`.

**Decision:** Expand manifests to include all pipeline component IDs, versions, and config hashes. Unify canonicalization using the replay validator's `canonical_serialize()`. Resolve `git_sha` dynamically at import time via `git rev-parse HEAD`. Create a dependency registry for component resolution during replay. Replay fails closed on any mismatch.

**Consequences:**
- Every session manifest is a complete, verifiable bill of materials.
- Replay can reconstruct exact dependencies from the manifest.
- Unknown or mismatched components cause replay failure (fail-closed).

---

## ADR-031: Objective Imagery Reconstruction Error as Primary Endpoint

**Status:** Accepted
**Date:** 2026-07-14
**Context:** Previous primary outcome was self-reported vividness (subjective, Likert scale). This does not distinguish genuine imagery improvement from demand characteristics, expectancy, or response bias.

**Decision:** The primary endpoint is a standardized multi-feature objective imagery reconstruction error (composite of orientation, hue, spatial frequency, position, and size errors). Subjective vividness is retained as a secondary construct only.

**Consequences:**
- The system can detect genuine imagery improvement vs. subjective-only change.
- Falsification tests can verify that the system correctly handles subjective-only scenarios.
- No vividness, confidence, or effort measure is labeled as objective.

---

## ADR-032: Separate Objective and Subjective Constructs

**Status:** Accepted
**Date:** 2026-07-14
**Context:** Previous design treated vividness as the primary measure, conflating objective and subjective outcomes.

**Decision:** Six constructs are explicitly separated: imagery precision (objective), imagery control (objective), imagery stability (objective), metacognitive calibration (objective), subjective vividness (subjective secondary), perceptual/motor control (negative control).

**Consequences:**
- Endpoint registry enforces objective/subjective classification.
- Analysis reports clearly label which results are confirmatory vs. exploratory.
- Subjective-objective dissociation is a testable hypothesis.

---

## ADR-033: Simulation-Based Power Analysis

**Status:** Accepted
**Date:** 2026-07-14
**Context:** Previous power analysis used formula-based approximation (F-test) which cannot account for the complexity of the within-subjects crossover design with hierarchical data.

**Decision:** Power analysis uses full Monte Carlo simulation: generate complete studies with the cognitive agent model, run the exact confirmatory analysis, and record operating characteristics across multiple scenarios.

**Consequences:**
- Power estimates account for actual model complexity, missingness, and design features.
- Type-I error is directly validated under strict null scenarios.
- Monte Carlo SE is reported; power values are not presented as exact.
- Multiple adversarial scenarios (practice-only, subjective-only, carryover) are tested.

---

## ADR-034: Williams Sequences for Counterbalancing

**Status:** Accepted
**Date:** 2026-07-14
**Context:** Initial simulation used fixed condition ordering, creating systematic confounding between condition and session index.

**Decision:** Use balanced Williams sequences (6 orders for 3 conditions) to counterbalance conditions across participants. Each condition appears equally in each period.

**Consequences:**
- Eliminates systematic condition-period confounding.
- Type-I error under null is controlled.
- Carryover effects can be estimated.

---

## ADR-035: LeakageGuard for Adaptation/Evaluation Separation

**Status:** Accepted
**Date:** 2026-07-14
**Context:** Adaptive feedback policies could potentially access confirmatory endpoint values from the same trial, creating circular reasoning where the outcome being evaluated is influenced by the evaluation itself.

**Decision:** `LeakageGuard` class automatically detects and blocks reserved fields (composite_endpoint_score, component_errors, etc.) from being passed to the adaptive policy. Automated tests verify leakage prevention.

**Consequences:**
- Objective evaluation outcomes are structurally separated from online adaptation signals.
- Leakage attempts are detected and can be reported.
- The separation is testable and falsifiable.

---

---

## ADR-025: SHA-256 Deterministic RNG Streams

**Status:** Accepted
**Date:** 2026-07-14
**Context:** Python built-in `hash()` is non-deterministic across processes and `PYTHONHASHSEED` values. Scientific simulation results must be exactly reproducible.

**Decision:** All scientific randomness uses `hashlib.sha256`-based `derive_seed()` with explicit canonical serialization, organized into 14 named streams. No use of built-in `hash()` for scientific seeds.

**Consequences:**
- Identical results across processes, machines, and CI environments.
- Named streams ensure changing one RNG (e.g., dropout) doesn't affect others (e.g., stimulus generation).
- RNG version tracked in every manifest and simulation result.

---

## ADR-026: Observed-Scale Causal Oracle

**Status:** Accepted
**Date:** 2026-07-14
**Context:** The C0 simulation truth was a latent-parameter contrast (`adaptive_precision_effect - yoked_practice_effect`), not the actual primary estimand measured by the analysis. Bias and coverage calculations were comparing different quantities.

**Decision:** Oracle computes counterfactual potential outcomes `E[Y(adaptive) - Y(yoked)]` on the observed composite reconstruction error scale using common random numbers and production scoring code.

**Consequences:**
- Simulation bias and coverage now compare estimates to the same quantity the analysis targets.
- Oracle effect is approximately zero under strict null (verified: −0.001035).
- Oracle can detect scenario-specific effects (medium adaptive: −0.043371).

---

## ADR-027: Multi-Estimator Confirmatory Inference

**Status:** Accepted
**Date:** 2026-07-14
**Context:** A single MixedLM fit is fragile — it can silently produce invalid standard errors, singular covariance, or non-convergent results.

**Decision:** Three prespecified estimators (GEE marginal, Hierarchical MixedLM, Randomization Inference) with explicit convergence detection and fallback semantics. `inference_valid=False` results never count as rejection or coverage.

**Consequences:**
- Non-converged models are clearly distinguished from valid results.
- Fallback rate is tracked separately from convergence rate.
- Current N=18 design causes 100% fallback — this is correctly detected and flagged.

---

## ADR-028: Primary Estimator Convergence Limitation — SUPERSEDED by ADR-029

**Status:** Superseded
**Date:** 2026-07-14
**Context:** With N=18 participants in a 3-period crossover, the primary GEE/MixedLM models with full adjustment (period, sequence, task family, carryover) do not converge. This produces 100% fallback rate and 0% valid inference.

**Decision:** Document as a known limitation rather than weakening the model or permitting permissive thresholds. The campaign correctly identifies this as a gate issue.

**Superseded by:** ADR-029 resolved convergence by switching to a proper GEE estimator with bias-reduced SE.

---

## ADR-029: GEE with Mancl-DeRouen Correction as Primary Estimator

**Status:** Accepted
**Date:** 2026-07-14
**Context:** The MixedLM-based estimator from C0.1 produced 100% fallback. The issue was not sample size but estimator choice: MixedLM requires ML/REML optimization of random-effect variance, which is unstable with few clusters. A marginal GEE with exchangeable working correlation avoids random-effect estimation entirely.

**Decision:** Use `statsmodels.GEE` with `Gaussian()` family, `Exchangeable()` correlation, and `cov_type="bias_reduced"` (Mancl-DeRouen small-sample correction). This produces valid inference at N=18 with type-I ≈ 0.05 and coverage ≈ 0.95.

**Consequences:**
- 100% valid_inference_rate, 0% fallback_rate at N=18
- Robust sandwich SE with small-sample correction avoids liberal type-I error
- MixedLM is retained as sensitivity analysis (`random_intercept_sensitivity`)
- Bootstrap resamples clusters and refits GEE for interval estimation

---

## ADR-030: All Science APIs Must Be DB-Backed

**Status:** Accepted
**Date:** 2026-07-14
**Context:** C0.1 used in-memory dictionaries (`_SIMULATION_RUNS`, `_ANALYSIS_RUNS`, etc.) for science endpoints. These are lost on restart and cannot be audited.

**Decision:** All research-science API endpoints read/write exclusively to the authoritative SQLite database using v007/v008 tables. In-memory caches are prohibited. Idempotency keys prevent duplicate runs.

**Consequences:**
- Campaign results survive restarts
- Export packages can be rebuilt from DB at any time
- Replay reconstructs sessions from persisted trial specs, responses, and scores
- Manifests and seals are persisted for provenance auditing

---

## ADR-031: Transactional Objective Task Execution

**Status:** Accepted
**Date:** 2026-07-14
**Context:** Objective trial execution must be atomic: if a leakage violation occurs mid-session, no partial results should remain in the database.

**Decision:** `execute_objective_session_persistent` inserts trial specs, responses, and scores per-trial within a transaction. LeakageGuard is checked BEFORE finalization — violations cause rollback. Seals are only written after all trials complete.

**Consequences:**
- No orphaned trial records on leakage violations
- Each trial's spec/response/score triple is atomically committed
- Leakage audit records are persisted alongside trial data

---

## ADR-032: Indicator Coding for Causal Contrast Identity

**Status:** Accepted
**Date:** 2026-07-14
**Context:** The previous effect coding (adaptive=1,yoked=-1) made the GEE coefficient represent the deviation from the unweighted grand mean, not the adaptive−yoked contrast. This caused the coefficient to be misaligned with the oracle estimand, producing zero coverage for medium_adaptive.

**Decision:** Use indicator (reference) coding: `adaptive_ind = 1 if adaptive else 0`, `fixed_ind = 1 if fixed else 0`, with yoked as the zero reference. The coefficient on `adaptive_ind` now equals `adjusted E[Y|adaptive] − E[Y|yoked]` — identical to the oracle estimand.

**Consequences:**
- Known-means test verifies recovery of exact contrast values
- medium_adaptive coverage is now 0.967 (was 0.0)
- All 10 scenarios pass at 1000 replicates

---

---

## ADR-033: Replay Reconstructs Inputs Exclusively from Sealed DB Evidence

**Status:** Accepted
**Date:** 2026-07-15
**Context:** Earlier replay accepted caller-provided trial_specs, scenario, seed, and response provider. This violated the fail-closed principle because corrupted or mismatched inputs could produce spurious exact matches.

**Decision:** `replay_from_db(db, session_id)` is the sole replay API. All replay inputs (scenario, trial specs, seed, response provider) are resolved from the canonical persisted manifest, frozen design, schedule rows, and scenario specification. No caller-provided authoritative inputs accepted.

**Consequences:**
- Replay is truly fail-closed: missing or corrupted evidence always fails
- exact_match requires ALL verification flags (manifest, seal, schedule, scoring, response_provider, content_hash)
- Cannot replay sessions that lack manifest or seal records

---

## ADR-034: Durable Science Worker with Atomic Claiming

**Status:** Accepted
**Date:** 2026-07-15
**Context:** POST /simulations previously called run_simulation() synchronously, making execution non-durable and blocking the HTTP response.

**Decision:** POST /simulations returns 202 immediately with status=queued. A dedicated ScienceWorker claims runs atomically using compare-and-set UPDATE with lease management. Workers can reclaim queued, checkpointed, or expired-lease runs. Cooperative abort via persisted abort_requested flag.

**Consequences:**
- Simulation execution survives process restart
- Two workers cannot claim the same run (atomic CAS)
- Abort is cooperative and preserves checkpoints
- v010 migration adds lease/abort/checkpoint columns

---

## ADR-035: Multi-Session Export Outbox Validation

**Status:** Accepted
**Date:** 2026-07-15
**Context:** Export validation assumed exactly one objective_session_completed event (formula: n_trials * 4 + 1). Multi-session exports have one completion event per session.

**Decision:** Count actual objective_session_completed events in outbox_events. Expected outbox count = n_trials * 4 + max(n_completion_events, 1).

**Consequences:**
- Single-session and multi-session exports both validate correctly
- Formula remains strict (exact count match required)

---

## ADR-036: Incremental Simulation with Sufficient-Statistics Accumulator

**Status:** Accepted
**Date:** 2026-07-15
**Context:** The science worker updated checkpoint_iteration without executing actual replicates. Resume ran full n_iterations regardless of checkpoint position.

**Decision:** Introduce `SimulationAccumulator` with sufficient statistics (valid/invalid counts, rejection counts, estimate sums/squared sums, coverage counts, width sums). `run_simulation_batch()` executes deterministic replicate ranges with absolute seed `base_seed + r * FROZEN_STRIDE`. Accumulator is serialized to JSON and persisted in `simulation_checkpoints` table after every batch. Resume loads persisted accumulator and continues from the checkpoint iteration.

**Consequences:**
- Worker executes real replicates in every batch
- Checkpoint includes actual evidence (not just iteration counter)
- Resume provably skips completed replicates
- Slight floating-point difference between uninterrupted and resumed runs due to float associativity across batch boundaries (within 1e-5 tolerance)

---

## ADR-037: Replay Inputs Resolved Exclusively from Sealed Manifest

**Status:** Accepted
**Date:** 2026-07-15
**Context:** replay_from_db used hardcoded `seed = 42`, `prev_condition = None`, and scenario fallback `next(iter(SCENARIOS.values()))` — violating fail-closed provenance.

**Decision:** Add `root_seed`, `previous_condition`, `participant_generation_index`, `scenario_id` to ObjectiveManifest. Replay resolves all inputs from manifest; missing values produce structured divergences and prevent exact_match. `response_provider_verified` requires ID, version, AND config hash. `schedule_verified` requires three-way hash match (DB, manifest, recomputed).

**Consequences:**
- No replay-critical value inferred from defaults
- All existing replay tests updated to supply new manifest fields
- Strict three-way schedule verification prevents hash drift

---

## ADR-038: All-Valid Export Semantics

**Status:** Accepted
**Date:** 2026-07-15
**Context:** Export validation used "any valid result" semantics for inference and campaigns — one valid result could mask failures.

**Decision:** `package.inference_valid = bool(required) and all(r.inference_valid for r in required)`. `package.campaign_valid = bool(required) and all(c.campaign_valid for c in required)`. Persist `invalid_inference_ids`, `failed_campaign_ids`, and counts. Export replay validation requires all 7 verification flags.

**Consequences:**
- One invalid inference or failed campaign invalidates the entire package
- Explicit tracking of which results failed and why


## ADR-039: ANIMUS-P2-R VALIDATED — preserve the P2E block as a snapshot; advance the live decision

**Status:** Accepted
**Date:** 2026-09-26
**Context:** The P2E ROI-spatial-provenance block and the P2 confirmatory decision share one live file
(`results/animus_p2/ANIMUS_P2_SCIENTIFIC_DECISION.json`). ANIMUS-P2-R recovered the MNI2009c provenance and
the sealed decoder returned `ANIMUS_P2_PERCEPTION_DECODER_VALIDATED` (2/6 NOD subjects), so the live file
must legitimately advance — but the P2E historical block and its guards/tests must not be falsified.

**Decision:**
- Preserve the P2E block byte-for-byte as `results/animus_p2e/ANIMUS_P2E_DECISION_SNAPSHOT.json` (self-hash
  intact; normalized SHA equals the anchor-pinned hash).
- Repoint `p2r_anchor.json` immutable ref for the P2 decision to that snapshot (same file_sha256) and
  re-self-hash the anchor.
- P2E guard/test now check the historical block on the snapshot; P2R guard/test replace the pre-result
  "perception BLOCKED" check with a confirmatory-firewall check (freeze committed before any metric
  inspected) + a legitimate-outcome check. The invariant "imagery is never authorized by a perception
  advance" is asserted on the LIVE file in both suites.
- The real product bridge (`run_p2_product_bridge.py`) runs only when the live decision is VALIDATED and is
  gated by the capability enforcement; no product tuning.

**Consequences:**
- CI stays green across the milestone advance without rewriting history.
- The historical block remains auditable and byte-verifiable; a future FAIL/LIMITED re-run would still be
  representable on the live file without touching the snapshot.
- PERCEPTION_NEURAL_CONTENT=VALIDATED; imagery/dream/reconstruction UNAUTHORIZED; C3XAG unauthorized.

---

## ADR-040: Multimodal research platform as a separate package with a shadow-first controller

**Context:** The platform must add ECG/HRV, EDA, respiration, fNIRS, MEG and fMRI next to EEG, synchronize streams,
fuse them, and close the loop with Dream Corridor, without breaking the existing FeatureVector-based session stack,
the ANIMUS research tree, or the NeuroVerse export.

**Decision:**
- New package `backend/app/multimodal/` with raw-sample providers (`SampleChunk`), a per-stream clock model
  (`sync.py`), per-modality pipelines emitting `FeatureSet`s whose every value carries an `EvidenceClass`, a
  calibrated `ImageryStateEstimator`, and a `FeedbackController` state machine. Existing modules are reused, not
  modified (safety keywords, prompts, `FeedbackAction`, Holm, bootstrap).
- `ACTIVE_SHADOW` is the default mode. `FEEDBACK_RESEARCH` with any REAL_SENSOR stream requires a complete
  `FeedbackAuthorization`; synthetic/replay sessions may use it to exercise the control path.
- Safety gates precede the policy and can only make feedback more conservative. Unknown alignment uncertainty
  (host-receive timestamps) holds adaptation by default.
- Vividness is never inferred from physiology unless a registered predictor card says `VALIDATED`; the
  perception-imagination distance is a research metric with `objective_allowed=False`, and policies declaring it
  (or arousal maximization, reality confusion, dissociation) as an objective are rejected.
- Decisions are hash-chained; `replay_controller` re-executes logged inputs and must reproduce every hash.
- MEG/fMRI are offline-only (`StreamInfo` rejects real-time synthetic/replay MEG/fMRI).
- Biosignals are stored as chunked HDF5 per stream with a JSON manifest; review bundles exclude raw arrays unless
  the consent record allows it.

**Consequences:**
- The legacy session/WebSocket stack is untouched; integration with it (and SQLite persistence of multimodal
  manifests) is follow-up work.
- All current results are synthetic and labeled as such in the API, UI and reports.

---

*Last updated: 2026-10-12 — ADR-040 multimodal research platform*

---

## ADR-041: ANIMUS Studio uses a symbolic scene graph as canonical product state

**Status:** Accepted
**Date:** 2026-10-22
**Context:** The P1 engine produces belief/candidate envelopes but had no durable, editable product object.
A photoreal image model would hide provenance, add network/privacy risk, and invite unsupported imagery-content
claims. The product needs a visible candidate that can be corrected precisely, locked, diffed, versioned,
branched, and reopened.

**Decision:** The Studio's canonical state is the versioned **ANIMUS-SG-v1** symbolic `SceneGraph`. All edits are
typed commands, all versions are immutable and content-hashed, and regeneration is a seeded perturbation that
preserves locked paths and `USER_EXPLICIT` values. Rendering is local procedural React Three Fiber; candidate
thumbnails are CSS palettes. Persistence is additive SQLite migrations v014–v015. The Studio claim ceiling is
`L1_BEHAVIORAL_ASSISTED`; image generation is DISABLED and neural/dream/reconstruction content is UNAUTHORIZED.

**Consequences:**
- Every candidate is explainable and diffable; locks are enforceable rather than a UI convention.
- The renderer approximates rather than reconstructs; unknown parser nouns become abstract forms.
- No image model, upload, external inference, or new scientific claim is introduced.
- P1 APIs/tables and the frozen research artifacts are untouched; the old `/imagina/animus` route redirects.

---

*Last updated: 2026-10-22 - ADR-041 ANIMUS Studio*

---

## ADR-042: ANIMUS Studio writes are serialized, atomic, and optimistically checked

**Status:** Accepted
**Date:** 2026-10-22
**Context:** The first vertical slice persisted a commit through several independent SQLite calls
(version, branch, session, event). A crash or a concurrent request could leave a version the session did
not point at, two requests could commit from the same head, and a selected candidate could remain visible
as a stale candidate. The client also had no way to distinguish a stale view from a validation error.

**Decision:** Run one local process with a per-session `asyncio.Lock`. Persist each product mutation as a
single SQLite transaction (session head + version + branch + event, plus candidate selection where
relevant). Publish bus events only after commit; if the write fails, evict the runtime so the next request
reloads durable state. Scope candidates to `source_version_id`, hide selected candidates, reject stale
selection, and add an optional `X-Expected-Version` request header that returns `409 stale_version`.
Versions use strict inserts; branches/candidates use keyed upserts. v016 adds only the supporting indexes.

**Consequences:**
- A crash cannot expose a version that is not the session/branch head.
- Concurrent requests can no longer fork one branch silently; stale clients receive a typed conflict.
- Single-process is now an explicit product assumption; horizontal scaling would require a durable lock
  or a database-level optimistic check, which is out of scope for the local product.
- Existing clients remain compatible: omitting the header keeps last-write-wins, and error bodies keep
  their string `detail`; the stable code travels in `X-Studio-Error-Code`.
- No new dependency, external call, neural data path, or claim surface is introduced.

---

## ADR-043: ANIMUS Studio has one explicit typed wire contract

**Status:** Accepted
**Date:** 2026-10-23
**Context:** The Studio service returns JSON-compatible dictionaries and the first client duplicated
their shape inline. That made additive scene fields easy to add but made required fields, optional
clarification fields, and frontend command/WS unions easy to drift apart. OpenAPI described almost
nothing beyond request bodies.

**Decision:** Declare a Pydantic response model for every successful Studio route in
`backend/app/schemas/animus_studio_responses.py`, with `extra="allow"` so additive renderer metadata
does not break older clients. Keep internal persisted shapes in runtime-free `TypedDict`s under
`backend/app/core/animus/studio/types.py`. Mirror the same contract in `frontend/lib/animusStudioApi.ts`,
including intent/commands/regenerate snapshot variants, version detail, history, health, worlds,
the complete command union, and the WS message envelope. The service remains framework-independent;
FastAPI is only the serialization boundary.

**Consequences:**
- OpenAPI and the client now describe the same snapshot fields, including `entity_count` and world
  item `world_id`.
- A response model mismatch fails the contract test rather than silently changing the wire format.
- Additive fields remain compatible by design; removing or renaming a required field is now a visible
  contract change.
- No new dependency, external call, neural data path, or claim surface is introduced.

---

## ADR-044: Studio redo is branch-scoped and durable

**Status:** Accepted
**Date:** 2026-10-23
**Context:** Undo/redo was held only in the in-memory `RevisionStore`. The branch head was durable, but a
restart after undo lost the redo stack. Reconstructing it from version parents is unsafe: a new commit
after undo creates a sibling, and guessing which siblings were redo targets would resurrect stale history.

**Decision:** Add `redo_json` to `animus_studio_branches` in additive migration v017. Persist a branch's
redo ids in the same atomic bundle as its head (commit, undo, redo, branch, switch). Clear redo on every
new commit and persist the cleared list. Load the stack per branch into `RevisionStore.from_snapshot`;
expose `redo_ids()` for the persistence helper. Strictly decode stored branch/redo JSON and surface a
typed `corrupt_local_state` 503 rather than silently loading an empty scene.

**Consequences:**
- Undo → restart → redo works; undo → new commit → restart does not resurrect stale redo.
- The database remains the only source of truth; no extra process, cache, or dependency is added.
- A corrupt record is visible and actionable instead of being hidden by defaults.
- Existing v014–v016 databases upgrade in place; v017 is idempotent.

---

## ADR-045: The Studio live channel joins before snapshotting and signals resync

**Status:** Accepted
**Date:** 2026-10-23
**Context:** The WebSocket handler read the snapshot before subscribing to the in-process bus. A commit
between those two operations was durable but invisible to the connected client. A full queue silently
dropped the oldest event, leaving the client permanently behind.

**Decision:** Subscribe to the bus before reading the snapshot, send the snapshot first, then forward
queued events. Every event carries a stable `type: "event"` envelope with the original type in
`event_type`. When a subscriber queue overflows, drain it and insert
`{"type":"resync_required","reason":"queue_overflow"}`; the client refreshes the full snapshot. Add a
read-only `GET /sessions/{id}/events?after_seq=&limit=` cursor over the existing durable event table for
audit and reconnect recovery. Centralize Studio error-to-code mapping for HTTP and WS.

**Consequences:**
- No event committed during connection setup is lost.
- A slow client is told to resync instead of silently diverging.
- Event history is no longer write-only.
- The single-process, local-only model is unchanged; no distributed fan-out or external broker is added.

---

## ADR-046: The local API is loopback-first with an explicit Host allowlist

**Status:** Accepted
**Date:** 2026-10-23
**Context:** The product is unauthenticated by design and stores personal scene history in local SQLite.
The previous default `backend_host` was `0.0.0.0`, and the API accepted any `Host` header. A user who
started the backend on a LAN interface, or visited a malicious page while it was running, could expose the
local API beyond the intended machine. Browser CORS is not a sufficient boundary because DNS rebinding
makes the attacker page same-origin from the browser's perspective.

**Decision:** Default `backend_host` to `127.0.0.1`. Install Starlette `TrustedHostMiddleware` with an
explicit allowlist (`127.0.0.1`, `localhost`, `testserver`, `test`, `backend`), configurable through
`ALLOWED_HOSTS`. Add `Cache-Control: no-store` and `X-Content-Type-Options: nosniff` to `/animus/studio`
responses. Container images may still listen on `0.0.0.0` internally, but host port publication must be
restricted to loopback unless authentication is added.

**Consequences:**
- A default local run is not reachable from another machine.
- DNS rebinding and browser caching of scene history are blocked at the transport boundary.
- A custom hostname needs an explicit `ALLOWED_HOSTS` entry; this is intentional and documented.
- No dependency, external call, or claim change is introduced.

---

## ADR-047: Migrations are backed up first and live events carry a durable sequence

**Status:** Accepted
**Date:** 2026-10-23
**Context:** A versioned migration is the one operation that can rewrite every local Studio record at
once. The previous runner had no recovery copy if an upgrade failed mid-way. Separately, the live channel
could deliver a duplicate or could miss a low-level publish during a reconnect; clients refreshed on every
event but could not tell whether their view was already current.

**Decision:** Before a non-empty database is upgraded, run `VACUUM INTO` to a file under
`<db_dir>/backups/pre-migration-v###-to-v###-<UTC>.db`, verify it with `PRAGMA quick_check`, and retain
the five newest backups. `VACUUM INTO` is used instead of copying the main file because WAL content may
not have been checkpointed. A backup or verification failure is fatal: the runner raises and refuses to
migrate. Empty/new databases skip the copy.

Every Studio event already has a durable SQLite `seq`; repository bundles now return the inserted `seq`,
the service tracks `last_event_seq`, snapshots expose it, and bus/WS events include `seq`. Clients ignore
events at or below their last seen sequence, treat a jump greater than one as a gap, and refresh the full
snapshot immediately (duplicates are ignored, normal events keep the short debounce). Additive fields keep
older clients and servers compatible. The client also treats 60 s without any message as a dead channel
and reconnects, and aborts an in-flight mutation when a new mutation starts or the view unmounts.

**Consequences:**
- A failed upgrade leaves a consistent pre-upgrade database next to the live one; startup fails closed
  rather than continuing without a recovery point.
- Backup disk use is bounded by five files; operators can copy them elsewhere, but nothing is uploaded.
- Duplicate events no longer trigger redundant refreshes, and a dropped event produces an immediate
  resync rather than a silent divergence.
- Sequence gaps still rely on a full snapshot refresh; there is no partial replay protocol.
- No dependency, external call, neural data path, or claim change is introduced.

---

## ADR-048: Profile estimates are multidimensional, uncertainty-first, and composite-free

**Status:** Accepted
**Date:** 2026-10-23
**Context:** A single "imagination score" would hide which process failed, invite comparisons the evidence
cannot support, and make an unvalidated behavioural task look like a clinical instrument. Imagery is
multidimensional and self-report/objective measures correlate only minimally.

**Decision:** Keep separate behavioural estimates for scene stability, discrimination, spatial view,
control, and confidence calibration. Ability estimates use a Beta-Binomial posterior (uniform prior) with
`n`, posterior uncertainty, and explicit `collecting/provisional/moderate` status. Calibration uses a Brier
score computed from confidence and outcome, separate from ability. Do not compute or display a composite.
Hide an estimate until at least three trials exist, and always show evidence count and limitations next to
the number. Calibration has no scalar ability estimate (`estimate = null`); its Brier score is withheld until
three confidence-rated trials, so `1 - Brier` cannot be relabelled as an accuracy score.

**Consequences:**
- The profile cannot be reduced to one leaderboard-friendly number.
- Sparse dimensions stay visibly uncertain instead of defaulting to a flattering or alarming value.
- The model is inspectable and reproducible with the standard library; no new dependency.
- A future validated instrument can replace the estimator behind the same payload contract.

---

## ADR-049: Adaptive practice is deterministic, server-scored, and evidence-seeking

**Status:** Accepted
**Date:** 2026-10-23
**Context:** An adaptive loop that sends the answer to the browser, or picks tasks by engagement, would be
easy to game and would not produce interpretable evidence. A fixed curriculum would leave some dimensions
unmeasured for a long time.

**Decision:** Rebuild each task on the server from `(scene, task_type, seed, difficulty)` and never publish
`correct_option_id` before submission. Return a `task_id` fingerprint over the scene hash and task identity;
submission must present the same fingerprint, so an edited scene cannot silently reuse an old task. Select
the first two trials for stability and calibration, then
prefer the dimension with the fewest trials, with a seeded tie-break. Adjust difficulty by a bounded step
after a short rolling window, clamped to `[0.1, 0.9]`; do not use streaks, timers, or engagement signals.
Submission is idempotent per `client_trial_id` (checked before the version guard so a retry still returns
the saved trial), and `expected_version_id` rejects a task whose source scene has changed.

**Consequences:**
- A client cannot read the answer and cannot silently retry a mutated task under the same id.
- Task generation and scoring are replayable from a seed for audit and tests.
- The policy deliberately favours coverage over short-term success rate.
- Difficulty is a heuristic challenge point, not a validated threshold.

---

## ADR-050: The behavioural profile is experimental and never a diagnosis

**Status:** Accepted
**Date:** 2026-10-23
**Context:** Aphantasia and hypophantasia are variations in imagery experience, not deficits. The
measurement literature does not support diagnosis from a short local task, far transfer from cognitive
training, or claims that imagery strength was increased.

**Decision:** Publish the profile under `L1_BEHAVIORAL_ASSISTED` with `behavioral_profile =
EXPERIMENTAL`, `adaptive_practice = EXPERIMENTAL`, and `clinical_use = DISABLED`. Every profile payload
carries limitations and a no-diagnosis statement. Copy describes task performance and confidence
calibration, never imagery strength, neural content, treatment, or enhancement. The product does not claim
far transfer, a cure, or brain training.

**Consequences:**
- The instrument can be useful for reflection and research scaffolding without implying clinical validity.
- Aphantasic users are treated as a design variation; the UI never frames low imagery as failure.
- Any future clinical or enhancement claim requires a separate validated protocol and ethics review.
- The capability envelope makes the boundary machine-readable, not just editorial.

---

---

## ADR-051: Reconstruction is a behavioural proxy, not neural reconstruction

**Status:** Accepted
**Date:** 2026-10-23
**Context:** Multiple-choice tasks capture recognition but not how much of an object set or layout survives.
Drawing-from-memory studies show that reconstruction can expose object and spatial content, and aphantasia
work suggests object detail and spatial accuracy can dissociate. ANIMUS has no neural decoder and must not
imply one.

**Decision:** Add two deterministic reconstruction task families: `object_reconstruction` (token selection,
F1 with omissions/intrusions) and `spatial_layout` (normalized placement, mean position score and error).
Both are generated from the symbolic scene, scored server-side under `recon-v1`, and never send target flags
or target positions before submission. Persist `task_family`, `response_kind`, `scoring_version`, and
`error_profile_json` in migration v019. Show object and spatial scores separately; aggregate the error
signature descriptively; do not create a composite.

**Consequences:**
- The instrument gains a richer behavioural record without gaining a neural claim.
- Token composition and grid tolerance are versioned instrument choices and require validation.
- The local session still contains the target scene; the UI hides it, but this is not a secure assessment.
- `neural_reconstruction` remains `UNAUTHORIZED`; the claim ceiling remains L1.

---

## ADR-052: Adaptive selection uses a coverage floor and expected information gain

**Status:** Accepted
**Date:** 2026-10-23
**Context:** Coverage-first selection guarantees some evidence per dimension but can waste trials on
dimensions with narrow posteriors. Pure information gain can starve a dimension with little evidence. The
adaptive-testing literature supports uncertainty-aware selection in simulation, not as a validated policy
for this instrument.

**Decision:** After two warmup trials, select any dimension with `n < 2` first. Otherwise select the
dimension with the highest expected information gain over the Beta posterior at the current difficulty.
Keep calibration cross-cutting: it is updated on every trial but is not selectable. Keep the existing
bounded challenge-point difficulty controller. Record the reason and expected gain in the adaptive payload.
Provide a deterministic simulation harness comparing coverage-first, information-gain, and fixed-cycle
policies.

**Consequences:**
- The policy is inspectable, seeded, and testable.
- Simulation results are policy mechanics, not human validation.
- If human or simulation evidence shows a regression, coverage-first remains a simple fallback.
- The policy still assumes exchangeable trials and a one-dimensional ability per task family; those
  assumptions are open validation questions.

---

## ADR-053: The epistemic interview reports a posterior, not a decoded image

**Status:** Accepted
**Date:** 2026-10-23
**Context:** Reconstruction produces a single behavioural score after the fact. It does not expose how
uncertainty changed or which observation was most informative. A binary probe with a confidence rating can
support an inspectable belief-update trace without crossing the L1 boundary. The design is informed by
adaptive-testing and scene-memory work, but no direct human validation of this interview exists.

**Decision:** Add `eri-v1` as a separate behavioural surface. Use a mean-field `Beta(1, 1)` posterior for
object presence and spatial relations; update it from the answer and confidence, mapping the hidden state to
the positive option (`present`/`left`) before updating; force one object and one spatial probe for coverage
when available; then select by expected information gain. Permit abstention, report coverage and
Brier separately, and never expose the hidden answer in the probe payload. Persist interview headers in
migration v020 and probe metadata on the existing trial ledger. Report no composite score.

**Consequences:**
- The interview is inspectable, deterministic, local-only, and separable from the five profile dimensions.
- The Beta response model is a design choice, not a fitted psychometric model.
- Abstention is data, not a correctness failure.
- The simulation can test policy mechanics only; human validity, calibration fit, and test–retest
  reliability remain open.
- `neural_reconstruction` remains `UNAUTHORIZED`; `clinical_use` remains `DISABLED`; the claim ceiling remains
  `L1_BEHAVIORAL_ASSISTED`.

---

## ADR-054: Scene Threshold uses 2-AFC sensitivity and reports no criterion

**Status:** Accepted
**Date:** 2026-10-24
**Context:** The profile and ERI both ask the person to report or reconstruct content. Neither estimates a
detection limit for a small scene change. A 2-AFC contrast task can measure sensitivity and a within-scene
threshold while keeping the target side hidden and the task local. In 2-AFC the yes/no criterion is not
identified, so reporting a criterion would be statistically misleading.

**Decision:** Add `contrast-v1` / `sdt-v1`. Build a pair from the encoded scene and one minimally changed
variant; withhold target side, feature, and delta; use a 2-down/1-up staircase for continuous features;
fit `p_correct(delta) = 0.5 + 0.5(1-lapse)sigmoid((delta-threshold)/slope)`; report d′, signed side bias,
per-feature thresholds, Brier/overconfidence/type-2 AUC when identifiable, and coverage. Persist sessions and
trials in migration v021. Add an observatory that exposes ERI evidence provenance, leave-one-out sensitivity,
and feature-level test–retest r/SEM/MDC95, with `insufficient` when fewer than three features align.

**Consequences:**
- No `criterion`, imagery-strength score, cross-scene norm, composite, or clinical category.
- Thresholds are within-scene normalized units; a lower value means finer discrimination, not stronger
  imagery.
- Two continuous feature types make reliability usually `insufficient`; that is honest, not a bug.
- No per-trial correctness feedback; the aggregate result appears only at completion.
- No new dependency, no image model, no external call; `local_only` and `L1_BEHAVIORAL_ASSISTED` remain.
- Human validation and recovery bias remain open; the simulation is not a validation study.

---

## ADR-055: ANIMUS is presented as an instrument, not an oracle

**Status:** Accepted
**Date:** 2026-10-24
**Context:** The Studio and measurement surfaces had accumulated strong backend contracts but inherited a
generic app shell and a navigation model that mixed ANIMUS with unrelated product routes. Research on generative
AI and co-creativity shows that these systems shift work into monitoring, evaluation, and control; that semantic
diversity matters more than visual volume; and that uncertainty displays can change trust without resolving
interpretation. The interface therefore has to carry the epistemic discipline, not just the visual polish.

**Decision:** Give ANIMUS a dedicated interface frame and interaction grammar. The frame includes a persistent
local-only status and claim ceiling, a session-level rail across Studio / Recall / Beliefs / Threshold, a
keyboard command palette, and a capability-focused home map. The studio scene gains a top-down entity index for
direct spatial selection. The inspector gains a state-aware “Next move” card that recommends an evaluation step
without executing it. The visual system is restrained and instrument-like: fine rules, mono metadata, quiet
motion, no composite score, no implied neural authority.

**Consequences:**
- ANIMUS routes no longer inherit global product navigation; the global shell remains for non-ANIMUS routes.
- Navigation and command discovery are keyboard-accessible; focus, skip link, reduced motion, and responsive
  behavior are treated as part of the instrument.
- The UI shows separate evidence registers — count, interval/censoring, scope — rather than collapsing them into
  one index.
- Candidate cards lead with semantic diffs and preserved locks; the scene index is not a decorative minimap.
- The interface remains an interaction hypothesis. No usability, efficacy, or validation claim follows from it.
- No new runtime dependency, API surface, neural input, image model, telemetry, or cloud call is introduced.
- `docs/animus/INTERFACE_PRINCIPLES.md` records the research basis and the proposed evaluation plan.

---

## ADR-056: The Studio is a versioned workbench with preview as a first-class state

**Status:** Accepted
**Date:** 2026-10-24
**Context:** Direct manipulation, candidate selection, and history were each individually present, but the
Studio still behaved like a form beside a 3D preview. A user could not inspect a candidate or historical version
without making it the active head, could not see the whole version graph, and could not move an element on the
ground plane with a keyboard. Research on metacognition and co-creativity points in the opposite direction:
the user needs to compare, defer commitment, and preserve authorship. The backend already exposes immutable
versions, branches, diffs, and transform commands; the interface needed to use those contracts rather than add
new ones.

**Decision:** Treat the Studio as a workbench with three synchronized views — **Stage**, **Structure**, and
**Ledger** — over one immutable version graph. Preview is an explicit, read-only state for a candidate or a
historical version, never an implicit change to the head. “Keep” commits a candidate; “Branch” creates a branch
from a previewed version; “Return” restores the head. Stage uses the existing transform command path with
clamped, rounded values. Structure adds a top-down, keyboard-operable move surface and relation editor. Ledger
shows branch lanes, parent edges, recent versions, intentions, and branch controls. A deliberate first-look gate
asks the user to write a starting image before the first scene appears. Candidate thumbnails are static SVGs
rather than extra WebGL canvases. All controls remain local-only and operate on the symbolic scene graph.

**Consequences:**
- Preview is read-only: transforms, relations, locks, prompts, and world saves are disabled while previewing.
- A failed transform or relation command restores the prior visual state and surfaces an error; the head is not
  partially mutated on the client.
- The version graph is derived from `VersionSummary` and `BranchSummary` only; no new endpoint or schema.
- `TransformControls` is attached only to unlocked, selected entities. Attribute locks do not disable the
  whole-entity transform.
- The first-look notes live in component state and are never persisted or uploaded.
- The workbench is an interaction hypothesis; no usability, efficacy, or validation claim follows from it.
- `docs/animus/WORKBENCH_SPEC.md` records the state model, keyboard map, and verification contract.

---

## ADR-057: History and provenance are spatial surfaces on Stage

**Status:** Accepted
**Date:** 2026-10-24
**Context:** The versioned workbench made history inspectable in the Ledger, but the common question - "what did
this look like one move ago?" - still required leaving Stage. The `changes` and `provenance` layer toggles existed
in state but had no visual effect. A review of creative version-control, provenance-badge, metacognition, and
creative-medium research supported keeping version access and source marks close to the scene, while warning
against turning either into a score or a new dashboard.

**Decision:** Add a **Timecode** strip to Stage for the active branch, with in-place preview and `[` / `]` stepping.
Make `Changes` draw outer rings for added and changed entities and make `Sources` draw provenance rings, with one
compact legend and no composite score. Replace the hidden View dropdown with a visible **Shot** deck (Wide, Eye,
Detail, Top); Detail frames the selected entity. These are client-only interactions over the existing scene graph
and version endpoints.

**Consequences:**
- Timecode preview is the same read-only preview state as Ledger; it never commits and never bypasses locks.
- Removed entities are reported by count and label; ADR-058 later adds a stored-position trace.
- Rings sit outside selection/lock rings so marks do not overwrite one another.
- The layers remain independent toggles; no automatic recommendation or "best version" ranking is added.
- `docs/animus/RESEARCH_2_0.md` records the sources, claim limits, and proposed evaluation.
- No new runtime dependency, API surface, schema, telemetry, or cloud call is introduced.

---

## ADR-058: Head-relative preview comparison and previous-position trace

**Status:** Accepted
**Date:** 2026-10-24
**Context:** ADR-057 made diff and provenance spatial on Stage, but two gaps remained. First, a historical
version's backend `diff` is relative to its parent, while the current head may be several versions later; the
preview panel could describe a comparison the user was not making. Second, removed entities and prior positions
had no spatial representation, so the Stage could show that something changed but not where it used to be. The
scene graph already stores the old transform, so no backend change is needed.

**Decision:** For version previews, compute a deterministic client-side `compareScenes(head, preview)` and state
the basis as **Since head**. Keep the backend candidate diff for candidate previews because it is relative to the
declared source version and carries the semantic explanation; state that basis as **Since source version**. Draw a
capped, non-interactive **Palimpsest** trace at the stored previous positions of moved and removed entities, with a
dashed connector for moves. Use solid rings for added and dashed rings for changed. Add local URL links for
version, candidate, and view state. Add Tab trapping and focus return to the command palette and shortcut overlay.

**Consequences:**
- The preview panel and Stage agree on the comparison basis; a parent-relative diff is no longer presented as a
  head diff.
- The trace uses only stored transforms and is capped at 16 with a visible shown/total count. No geometry is
  invented and no hidden image is implied.
- Attribute-only changes do not produce a trace; they remain visible through the dashed ring and path rows.
- The client comparison is not a replacement for the backend's canonical diff or content hash.
- URL links are local-only and use `history.replaceState`; they are not a sharing service and create no history
  spam.
- No new runtime dependency, API surface, schema, telemetry, or claim above `L1_BEHAVIORAL_ASSISTED`.
- `docs/animus/RESEARCH_2_0.md` §9 records the limits and proposed evaluation.

---

## ADR-059: A transient Comparison Chamber for head-to-preview inspection

**Status:** Accepted
**Date:** 2026-10-24
**Context:** The Palimpsest trace and change rings made history spatial, but comparing two states still required
alternating attention between the live scene and a remembered one. A second view could help, but it could also
double rendering cost and introduce a misleading comparison if the camera, basis, or filter were not controlled.
The scene graph, camera, and diff are already available on the client; no backend or persistence change is needed.

**Decision:** Add a transient, full-screen **Comparison Chamber** with two static panes: head on the left and the
inspected preview/candidate on the right. Both use the head `cameraView`, no interaction, `frameloop="demand"`, no
animation, and a capped DPR. The header states the basis (**Since head** for historical previews, **Head vs
candidate** for candidates, with the panel retaining source-relative candidate detail). Add a default-off
**Only differences** filter, a text/colour legend, a screen-reader summary, Tab trapping, focus return, body scroll
lock, and Escape that closes the chamber before the preview. Extend the client comparison with scene-level rows
(`entity_id: null`) so sky/lighting/camera changes cannot produce a false "No differences"; when only those rows
exist, the filter keeps all elements visible and explains why.

**Consequences:**
- The chamber is available from the preview banner/panel, the command palette, and `C`; it never commits, branches,
  or discards.
- Shared camera is a control, not a navigation surface; both panes are static and read-only.
- Scene-level changes count as changed rows but have no ring or focus target; the UI says so rather than inventing
  a spatial marker.
- Filtered panes still render the full trace from the head scene; counts remain full-comparison counts.
- Two canvases cost more than one; the documented fallback is a single-pane toggle if a target device measures
  poorly.
- Manual orbit now clears the active Shot label, fixing the 2.1 limitation where a named shot could remain shown
  after the camera moved.
- No new runtime dependency, API surface, schema, telemetry, or claim above `L1_BEHAVIORAL_ASSISTED`.
- `docs/animus/COMPARISON_RESEARCH.md` and `RESEARCH_2_0.md` section 10 record the evidence, limits, and proposed
  studies.

---

*Last updated: 2026-10-24 - ADR-051 reconstruction proxy, ADR-052 information-gain policy, ADR-053
epistemic interview, ADR-054 Scene Threshold 2-AFC, ADR-055 instrument interface, ADR-056 versioned workbench,
ADR-057 spatial history and provenance, ADR-058 head-relative comparison and trace, ADR-059 comparison chamber*

---

## ADR-060: One instrument, two modes — a shared platform shell for IMAGINA 3.0

**Status:** Accepted
**Date:** 2026-10-25
**Context:** The Studio had become a coherent instrument, but the surrounding platform routes still used ad-hoc
headers, tiny labels, light-on-dark research tables, hardcoded API hosts, and no shared loading/error/empty language.
The product needed to read as one instrument with two modes — a participant Studio and a Research Console — without
erasing ANIMUS's immersive workbench or changing any URL, API, schema, or scientific claim.

**Decision:** Introduce a shared `PlatformHeader`/`PlatformFooter`/`PageHeader`/`Panel`/`AsyncState`/`ClaimBadge`
system plus semantic type tokens (`--text-micro/meta/body/prose`) and a single ⌘K palette. Keep ANIMUS on its own
`AnimusShell` for workspace immersion, but add explicit links back to the platform and to the scientific framing.
Migrate every non-workspace route into the shared shell. Establish an 11px visible-text floor (enforced by
`scripts/raise-type-floor.cjs`), 24px icon targets, and 44px primary mobile actions. Add three instrument features
that use existing APIs only: a read-only event **Trace** (dedupe by `seq`, merge on `last_event_seq`, load older),
an **Intent Lens** receipt for applied commands/warnings/clarifications, and a **manual Blink** comparison using the
head camera with overlays hidden. Use `apiFetch` and `NEXT_PUBLIC_API_URL` everywhere; no relative API calls.

**Consequences:**
- URLs remain stable; `/imagina/animus` still redirects to `/animus`; no route is deleted.
- No backend, schema, database, telemetry, or runtime dependency change. Trace reads the existing events endpoint.
- Blink never runs automatically, never strobes, is capped at six alternations, and is disabled under reduced motion.
- The research simulation/analysis pages surface the backend's asynchronous `queued` state rather than inventing a
  result; a local worker is required for estimates.
- Printed reports switch to a paper dossier surface and hide platform chrome.
- ANIMUS keeps a distinct shell but is visually and navigationally joined to the platform.
- Claim ceiling stays `L1_BEHAVIORAL_ASSISTED`; no composite imagery score, decoding, diagnosis, or clinical claim.

---

*Last updated: 2026-10-25 - ADR-060 shared platform shell and instrument features (Trace, Intent Lens, Blink)*

---

## ADR-061: The falsifiable instrument - Glass Box evidence, study design, and participant mode

**Status:** Accepted
**Date:** 2026-10-26
**Context:** IMAGINA 3.0 unified the platform visually, but metric provenance still lived in prose. A reader could see
an IQI or Brier value without seeing its method, uncertainty, or what it cannot support. Research planning was also
split between static docs and backend simulation surfaces, so a local user could not commit a falsifiable plan before
seeing data. The frontend needed to make evidence a first-class object without changing any API, schema, database, or
claim.

**Decision:** Introduce a frontend evidence layer with a single JSON registry (`lib/evidence/registry.json`), a
typed lookup, a Glass Box context/store, per-metric `EvidenceMark` controls, a focus-trapped drawer, a `/method`
Method Atlas, and a static negation-aware claim audit that emits `lib/evidence/audit.json`. Add a five-step
Falsification Studio at `/research/design` with `IMAGINA-PREREG-v1` plans, deterministic allocation previews,
planning precision (explicitly not power), local SHA-256 locking, and local export. Add a local-only Participant Mode
demonstration at `/research/participant` with no persistence or network. Add instrument-grade foundations:
`ChartFrame` chart-plus-table fallbacks, `VirtualList` for long timelines, lazy 3D routes, DPR caps, visibility
pause, WebGL context-loss recovery, semantic-token cleanup, and a production bundle-budget script.

**Consequences:**
- Evidence ids are literal props and are audited; an unknown id renders a visible `?` rather than silently
  disappearing.
- The audit fails on affirmative prohibited phrases and unknown evidence ids. It cannot understand every rhetorical
  form; human review remains required.
- Study Designer never claims power, p-values, efficacy, ethics approval, or registry deposition. Its ceiling is set
  by mode and cannot be raised by export.
- Participant Mode is a demonstration, not a live study; it stores nothing and contacts nothing.
- `/method` is a stable public route and is linked from the header, footer, palette, science page, and evidence
  drawer.
- Charts without a table, and 3D canvases without context-loss handling, are considered incomplete.
- Bundle budgets are measured regression ceilings for the current Next 16 / React 19 baseline (shared 220 KB,
  non-3D 340 KB, 3D 540 KB gzip), not the original aspirational 120/180/350 targets.
- No backend, database, API, telemetry, or new runtime dependency was added. Claim ceiling stays
  `L1_BEHAVIORAL_ASSISTED`.
- ADR-060 remains valid: ANIMUS keeps its shell and visual identity while platform research surfaces become more
  instrument-like.

---

## ADR-062: Imagine lab — first-person, diffusion-ready, honestly local

**Status:** Accepted
**Date:** 2026-10-25
**Context:** The next product direction is scene generation through diffusion conditioned on more neuro/physiological
signals plus an initial text description, with adaptive feedback and a first-person view. The remote A100 pod is not
available, so no diffusion model can run. The current demo must therefore show the target architecture without
pretending to execute it, while still materially improving the scene experience.

**Decision:** Add a new `/animus/imagine` surface, separate from the Studio editing workbench, with:

- a deterministic local `SceneGraph` composer driven by a text brief and a 12-channel demo signal vector;
- a `cameraMode="firstPerson"` path in `AnimusScene` using WASD/arrow movement and drag look, with an orbit fallback;
- an adaptive preview that moves the demo vector toward a declared Calm/Immersion/Exploration target;
- a visible engine status that distinguishes `local procedural` from `diffusion offline`;
- a downloadable `IMAGINA-DIFFUSION-JOB-v1` handoff contract with `status: "blocked"`, model slot, conditioning,
  render settings, and boundary text;
- an evidence entry (`imagine.scene`, kind `simulated`) and a route-level boundary statement;
- unit, E2E, claim-audit, bundle, and UI-audit coverage.

**Consequences:**
- The route is a design instrument, not a diffusion-backed generator. The UI must never label the local scene as
  generated imagery or as a measurement/reconstruction.
- The signal vector is a control surface. No EEG, HRV, EDA, or other device data is read.
- The adaptive loop is a demo and must not be described as live neurofeedback or as evidence of efficacy.
- The job contract is the integration seam for a future GPU worker; changing it is an interface decision, not a
  cosmetic one.
- First-person mode is additive; existing Studio, comparison, and observatory camera paths stay unchanged.
- No backend, database, API, dependency, or telemetry change was made. Claim ceiling stays
  `L1_BEHAVIORAL_ASSISTED`.
- The target pipeline is documented in `docs/animus/IMAGINE_LAB.md`.

---

## ADR-063: Imagine 2.0 — fail-closed diffusion seam, 16D conditioning, hybrid skybox

**Status:** Accepted
**Date:** 2026-10-25
**Context:** ADR-062 shipped a local first-person demo with a blocked JSON handoff. The next step is a real integration
seam: richer derived conditioning, an adaptive policy with safety limits, a backend job state machine, and a future
generated environment texture. The A100 pod is still unavailable, so no model can run in this build.

**Decision:** Additive Imagine 2.0 changes:

- 16D conditioning (6 state, 4 band, 2 physiology, 4 meta) with a quality gate and eight aesthetic controls; text
  remains the only semantic input.
- A deterministic v0 adaptive policy with `0.12/s` cap, deadband, two-window hysteresis, `2500 ms` dwell, fatigue
  stop, and quality hold. Simulated scenarios exercise the policy without a device.
- Stage-first UI with composer and instrument rails, first-person pointer lock, drag fallback, touch joystick,
  collision, reset, fullscreen, and capture.
- A FastAPI `/animus/imagine` surface with `capabilities`, `jobs`, cancel/delete, and local asset serving. The remote
  provider is disabled by default and performs no network request.
- A file-backed job store under `data/imagine/`; no database migration.
- A future `IMAGINA-DIFFUSION-REQUEST-v2` / `MANIFEST-v1` contract returning a 4096×2048 skybox and 1280×720
  preview. Only the environment texture is generated; geometry, collision, and navigation stay local.
- Evidence entry `imagine.diffusion`, kind `simulated`, with an explicit cannot-show boundary.

**Consequences:**
- Blocked `POST /jobs` returns `503 diffusion_unavailable` and writes no job. Enabling the lane is a configuration
  change, not a frontend code change.
- Browser code never receives the worker token or talks to the worker origin. Only derived values, prompt, and
  controls are sent; no raw signals, session id, or participant id.
- A generated skybox is an aesthetic environment texture, never a reconstruction, measurement, or validated imagery
  score.
- The local procedural path remains the default and the fallback. The stage stays usable when the API or worker is
  absent.
- `httpx` becomes a backend runtime dependency. No GPU, model weights, or new frontend dependency is added.
- The worker contract and security acceptance are documented in `docs/animus/DIFFUSION_WORKER.md`.
- Claim ceiling stays `L1_BEHAVIORAL_ASSISTED`.

---

## ADR-064: Lumen world grammar — text owns semantics, signals tune the perceptual budget

**Status:** Accepted
**Date:** 2026-10-26
**Context:** The first Imagine lab composed a flat scatter of primitives from prompt keywords. It was walkable, but it
did not read as a place: no terrain/path hierarchy, no architecture grammar, no consistent foreground/midground/
horizon, and little architectural differentiation between a library, a coast, and an observatory. The final target is
still diffusion on a remote A100, which is unavailable. A stronger local engine is required so the interface, camera,
collision, provenance, and diffusion contract can be developed against a credible place rather than a placeholder.

**Decision:** Add an additive Lumen layer:

- `frontend/lib/imagine/world.ts` defines a deterministic `WorldSpec`: six biomes (`grove`, `coast`, `interior`,
  `ruin`, `observatory`, `void`), eight archetypes, time, weather, mood, style priors, palette, budgets, camera,
  seven semantic layers (`spawn`, `approach`, `threshold`, `flank`, `midground`, `horizon`, `detail`), focal object,
  and prompt/archetype/style provenance.
- `frontend/lib/imagine/composeWorld.ts` turns the spec into a capped (40-entity) `SceneGraph` with semantic
  attributes on every entity: `semantic_source`, `layer`, `collidable`, `variant`, `anchor`. A clear central approach
  path is preserved; the focal object sits beyond the walkable end.
- `frontend/components/animus/world/` adds procedural sky, terrain/path shader, practical lights, ambient motes,
  architecture bodies, and a bloom `EffectComposer`. These use only the existing `three` dependency and its bundled
  post-processing examples.
- `frontend/lib/imagine/presets.ts` ships five starter worlds and `?preset=` as the only new public route parameter.
  Invalid values fall back without changing the world.
- First-person movement adds velocity smoothing and subtle head bob; collision now respects the `collidable`
  attribute instead of treating every visible object as an obstacle.
- The existing diffusion contract is unchanged. No generated imagery is claimed, and no model or weights are added.

**Consequences:**
- Signals change perceptual budgets (fog, emissive light, detail count, palette, path width) but cannot choose
  objects, people, or meaning. Prompt/style/seed remain the semantic authority.
- Entity count is bounded for bundle, draw-call, and collision predictability; the metadata records whether the cap
  truncated detail.
- New `SceneGraph` entity kinds (`library`, `table`, `lantern`, `column`, `colonnade`, `ring`, `observatory`,
  `monolith`, `mote`, `firefly`, `path`, `shrine`) are renderer-local and remain valid opaque kinds for older
  consumers.
- The `?preset=` values are presentation state, not saved worlds; saved Studio worlds and backend contracts are
  untouched.
- Bloom is desktop-only when motion is allowed and falls back to the normal renderer under reduced motion or a lost
  context.
- Claim ceiling stays `L1_BEHAVIORAL_ASSISTED`. The stage copy and evidence registry continue to say that the scene
  is a symbolic composition, not generated or reconstructed imagery.

---

*Last updated: 2026-10-25 - ADR-063 Imagine 2.0 fail-closed diffusion seam*

---

## ADR-065: Repository governance baseline and cross-platform verification

**Status:** Accepted
**Date:** 2026-10-29
**Context:** The repository had no license, citation metadata, contribution/security/governance
documents, Python lockfile, or cross-platform verification entry point. `scripts/verify.sh` assumed
`python3`, `timeout`, and a bash environment, which fails on the project's primary Windows
workstation. The two "release" Dockerfiles were not release-grade: the backend copied a nonexistent
`requirements.txt`, and the frontend ran `npm run dev` from an unpinned image. CI validated compose
syntax but never built the release images.

**Decision:**

1. License code under Apache-2.0 and documentation under CC BY 4.0, with a `NOTICE` file and
   `CITATION.cff`. Third-party datasets and instruments keep their own terms.
2. Adopt `GOVERNANCE.md` with explicit claim authority: claim status changes only through a sealed,
   preregistered result, not consensus or product pressure.
3. Replace `scripts/verify.sh` with `scripts/verify.py` and thin `.sh`/`.ps1` wrappers. Modes:
   `--quick`, `--ci`, `--full`; every check reports PASS/FAIL/SKIP; `--ci` treats a missing critical
   tool as failure.
4. Rebuild the release images from project metadata, run them as UID 10001, add healthchecks, and
   build/start/health-check/assert-non-root them in a new CI `release-images` job.
5. Add `.dockerignore` files and least-privilege/concurrency settings to CI.
6. Treat the Windows pytest temp-ACL failure as an environment defect, not a test result: the
   documented workaround is to point `TMP`/`TEMP` at a workspace-local `.pytest_tmp/` directory.

**Consequences:**

- The repository now has a reviewable legal and contribution baseline.
- `verify.py --ci` is the single verification contract for local and CI use; Docker and npm are
  explicit skips locally and failures in CI.
- Release images are tested on every PR/main build rather than assumed.
- The full merge gate passes on Windows only with the temp-root workaround; a permanent fix
  (pytest `--basetemp` or ACL repair) remains follow-up work.
- No scientific claim or claim ceiling changed.

---

*Last updated: 2026-10-29 - ADR-065 repository governance baseline*

---

## ADR-066: One claim registry and one hash-chained result ledger

**Status:** Accepted
**Date:** 2026-10-29
**Context:** Scientific status was maintained by hand in at least five places: result JSONs, the
ANIMUS claims boundary, `implementation_status.md`, the evidence registry, and agent context files.
They disagreed. ANIMUS-P2 recorded `PERCEPTION_NEURAL_CONTENT=VALIDATED`, while P2R recorded the
confirmatory cohort as not executed and the gate blocked; the claims boundary said "not validated".
C3XAT-R1 had three decision artifacts (two blocked, one limited) with no machine-readable
supersession. A reader could not tell which file was authoritative.

**Decision:**

1. One claim registry (`science/registry/claims.yaml`) with a controlled status vocabulary
   (`UNVALIDATED`, `PILOT`, `LIMITED`, `VALIDATED`, `REPLICATED`, `DEPRECATED`, `BLOCKED`), explicit
   forbidden interpretations, evidence links, and claim level.
2. One artifact registry (`science/registry/artifacts.yaml`) that maps each registered result file
   to a gate, a dotted status path, an explicit raw-to-canonical status map, required provenance
   fields, and explicit supersession.
3. Gate status is derived, never typed in prose: exactly one canonical artifact per gate; historical
   artifacts are preserved unmodified and must point to their successor.
4. Claims cannot outrun evidence. `VALIDATED`/`REPLICATED` require passing evidence;
   `LIMITED`/`PILOT` require limited or pilot evidence. A claim above
   `L1_BEHAVIORAL_ASSISTED` cannot be marked validated while the operating ceiling is L1.
5. `backend/app/research/ledger.py` validates the registries and generates
   `docs/program/PROGRAM_STATUS.md` and `results/ledger.json` deterministically. The generated
   document says it does not validate a claim.
6. The reconciliation is explicit: P2 is historical `PILOT` and superseded by P2R; canonical
   ANIMUS_P2 is `BLOCKED`; perception content is `PILOT`; imagery content, geometry, and clinical
   use are `BLOCKED`.

**Consequences:**

- A stale or contradictory status is now a failing command/test, not a documentation defect.
- New result artifacts must add a registry entry (or carry the result envelope) before they can
  influence a claim.
- The ledger covers canonical gate artifacts, not every one of the 378 JSON files under `results/`;
  supporting artifacts remain evidence only.
- `frontend/lib/claims.json` is a separate presentation registry and is not yet generated from
  `science/registry/`; unifying it is follow-up work.
- The claim ceiling did not change.

---

*Last updated: 2026-10-29 - ADR-067 source monitoring as the next scientific object*

---

## ADR-067: Source monitoring as the next scientific object

**Status:** Proposed (Stage 0 only)
**Date:** 2026-10-29
**Context:** The neural-decoding lane is blocked by null and single-subject results (C3, C3M,
C3XAT-R1), while the platform's claim ceiling is `L1_BEHAVIORAL_ASSISTED`. The existing behavioural
surfaces measure discrimination thresholds, reconstruction beliefs, and confidence, but not the
process by which a person decides whether an experience was seen, imagined, described, or new.
Source-monitoring research provides a mature behavioural operationalization of that question, and
the platform can generate controlled seen/imagined/described/new items from its symbolic scenes.

**Decision:**

1. The next flagship scientific object is **epistemic source monitoring**, not neural decoding of
   imagery.
2. The instrument reports separate axes: source discrimination (`d_prime`), source bias (`c`),
   source calibration (Brier/ECE), and exploratory epistemic efficiency. No composite score.
3. Adaptive selection maximizes expected information gain over **person-level parameters**, not
   scene variables, and is compared with a yoked fixed schedule.
4. Stage 0 is simulation and specification only. No human data, API, migration, or UI is authorized
   until the simulation gate passes.
5. Claims stay `UNVALIDATED` or `BLOCKED`; no diagnosis, no imagery-strength claim, no neural
   inference.

**Consequences:**

- `claim.source_monitoring_measurement` is `UNVALIDATED`; training and clinical claims are `BLOCKED`.
- `ANIMUS_P3_SIM` and `ANIMUS_P3_POWER` are simulation-only gates. A PASS does not validate the
  instrument.
- The existing ERI and Scene Threshold surfaces remain available as secondary measures.
- A registered validation study is required before any training RCT or product surface.
- The claim ceiling did not change.

---

*Last updated: 2026-10-29 - ADR-068 Active Reality Testing as the active-inquiry extension*

---

## ADR-068: Active Reality Testing as the active-inquiry extension

**Status:** Proposed (Stage 0B only)
**Date:** 2026-10-29
**Context:** The Stage 0 Source and Imagination Monitor measures a passive post-hoc source judgment.
That leaves out a question the source-monitoring and metacognitive-control literatures both make
central: how does a person **select** evidence before deciding what is real? The information-search
literature shows that confidence and metacognitive sensitivity regulate sampling, but no indexed
report was found that combines source monitoring with active source-diagnostic evidence selection and
scores query choice against an expected-information-gain policy. This is a design hypothesis from a
non-exhaustive search, not a priority claim.

**Decision:**

1. Add **Active Reality Testing (ART)** as a separate construct: the accuracy, calibration, and
   efficiency with which a person selects and uses evidence to resolve source uncertainty.
2. The task gives the participant a source-neutral probe, a menu of four evidence cards with known
   likelihoods and costs, at most two samples per trial, and a four-source judgment. Active blocks are
   compared with yoked passive blocks at equal information. The four-card/two-query design is required
   because sampling every card would make cumulative EIG order-independent and `ARTE` undefined.
3. The policy model uses normalized EIG:
   `u_q = beta * (EIG_q / max(EIG) - lambda * cost_q)`, with a softmax stop option `tau`. The
   normalization is fixed before human data because raw EIG in bits is small relative to a one-point
   cost and makes the policy weakly identified.
4. `ARTE` is reported with a model-free mutual-information companion and an explicit
   `insufficient_queries` state. It is not a composite score.
5. Stage 0B is specification, simulation, recovery, and power only. No API, migration, frontend,
   human data, or claim upgrade is authorized.
6. `claim.active_reality_testing_measurement` is `UNVALIDATED`; training and clinical claims are
   `BLOCKED`. The clinical source-monitoring literature and the healthy hallucination-prone null are
   both retained; no continuum or diagnostic claim follows.

**Consequences:**

- New module `backend/app/research/art/` with model, design, metrics, simulation, and power.
- New protocol `ANIMUS-ART-v1`, draft preregistration and analysis plan, and Stage 0B artifacts.
- `ANIMUS_P4_ART_SIM`, `ANIMUS_P4_ART_POWER`, and `ANIMUS_P4_ART_RECOVERY` are simulation-only gates.
  A PASS does not validate the instrument.
- The yoked passive condition is mandatory in the human study; a fixed schedule is not a substitute.
- A registered validation study is required before any training RCT or product surface.
- The claim ceiling did not change.

---

## ADR-069: Counterfactual Reality Testing and the prospective forward-model extension

**Status:** Proposed (Stage 0C only)
**Date:** 2026-10-29
**Context:** ART measures active selection of source-diagnostic evidence, but it does not ask whether
the person can **predict** the consequence of a test before observing it. A prospective prediction
turns the test into a counterfactual comparison: the person commits to an expected outcome, observes
the actual outcome, and revises the source attribution in light of the prediction error. The relevant
evidence spans source monitoring (Johnson et al., 1993; Kwon et al., 2022), the epistemic status of
counterfactual alternatives (Espino & Byrne, 2021), agency (Kulakova et al., 2017), forward models in
imagery (Tian & Poeppel, 2010; Okanou et al., 2026), and sensory attenuation (Mifsud et al., 2018).
Counterfactual imagination can itself contaminate source memory (Dhammapeera et al., 2024; Libby,
2003), so CRT uses a sparse, experimenter-defined test consequence rather than a rich autobiographical
episode.

**Decision:**

1. Add **Counterfactual Reality Testing (CRT)** as a separate construct: prospective prediction of a
   test outcome plus precision-weighted prediction-error attribution to a seen/imagined/described/new
   source.
2. CRT uses a 2x2 design: active versus yoked test selection, crossed with intervention-only versus
   prediction. The primary contrast is `active_predict` minus `active_intervene`. AgRT is retained as
   the `active_intervene` arm; ART v1 is the observational comparator.
3. The formal model adds prediction precision `pi` and imagination-inflation bias `b_pi`. When
   `pi = 0`, CRT reduces to AgRT. The nested relation is a model constraint and a testable ablation.
4. Meta-EIG is the primary policy target: `EIG_meta(a) = H(S) - E[P,O|a] H(S | P,O,a)`. Outcome EIG
   and counterfactual discrimination are reported alongside it. The fluency test is a
   zero-diagnosticity trap.
5. Stage 0C is specification, simulation, recovery, and power only. No API, migration, frontend,
   human data, or claim upgrade is authorized.
6. `claim.counterfactual_reality_testing_measurement` is `UNVALIDATED`; training and clinical claims
   are `BLOCKED`.
7. The Stage 0C artifacts are allowed to return `REVIEW`. A REVIEW is a design result, not a reason to
   force a PASS. In particular, matched-sequence yoking cannot identify active-selection superiority,
   and `b_pi` is weakly identified in Stage 0C recovery.

**Consequences:**

- New module `backend/app/research/crt/` with model, design, metrics, simulation, recovery, and power.
- New protocol `ANIMUS-CRT-v1`, draft preregistration and analysis plan, and Stage 0C artifacts.
- `ANIMUS_P5_CRT_SIM`, `ANIMUS_P5_CRT_RECOVERY`, and `ANIMUS_P5_CRT_POWER` are simulation-only gates.
  A PASS or REVIEW does not validate the instrument.
- The active-selection claim requires a random-passive control matched on the number of tests; the
  matched-sequence yoked arm remains necessary for the prediction contrast.
- The imagination-inflation parameter is secondary and must be estimated hierarchically with SBC and
  sensitivity analyses.
- A registered validation study is required before any training RCT or product surface.
- The claim ceiling did not change.

---

*Last updated: 2026-10-30 - ADR-070 CRT Stage 0D theory tournament and design controls*

## ADR-070: CRT Stage 0D — theory tournament, specificity, and active-selection controls

**Status:** Accepted (Stage 0D simulation only)
**Date:** 2026-10-30
**Context:** Stage 0C produced a positive prediction contrast but an unresolved active-selection
contrast. The missing piece was not more simulation of the same design; it was a theory audit and
controls that could distinguish CRT from generic prediction, SDT/confidence, and the higher-order
precision account (Dijkstra, Kok & Fleming, 2022; Dijkstra & Fleming, 2026 preprint). Stage 0D was
approved as a simulation-only slice before any human protocol.

**Decision:**

1. Add a **model-signature tournament** with five models: `crt_meta_eig`, `eig_only`,
   `higher_order_precision`, `sdt_confidence`, and `heuristic_source`. The tournament asks whether the
   design signatures are separable under measurement noise; it does not fit human data.
2. Add a **matched non-diagnostic prediction** arm. The non-diagnostic prediction is source-neutral by
   construction (`pi = 0`) and controls for generic engagement, confidence reporting, and a second
   evidence channel.
3. Add **random-passive** and **algorithm-adaptive** arms. Active selection is estimated against
   random-passive exposure; algorithm-adaptive selection is a benchmark for adaptive design.
4. Add a **human test-likelihood calibration** design. Stage 0D simulates it, but the likelihood table
   must be estimated and frozen in a human calibration sample before confirmatory data collection.
5. Add a **generalizability-theory decision study** and a stricter reliability target: ICC >= 0.80 with
   lower 95% bound >= 0.70 for group-level use; individual-level use requires ICC >= 0.90 and is not
   planned.
6. Stage 0D remains simulation-only: no API, database, frontend, human data, neural data, clinical
   sample, or claim upgrade is authorized.
7. `claim.counterfactual_reality_testing_measurement` remains `UNVALIDATED`; training and clinical
   claims remain `BLOCKED`. No "first" or "revolutionary" language is permitted.

**Consequences:**

- New modules `theory.py`, `gtheory.py`, and `calibration.py` in `backend/app/research/crt/`.
- New CLI `backend/app/cli/crt_stage0d.py` and simulation-only gates `ANIMUS_P5_CRT_THEORY`,
  `ANIMUS_P5_CRT_SPECIFICITY`, `ANIMUS_P5_CRT_GTHEORY`, and `ANIMUS_P5_CRT_CALIBRATION`.
- Stage 0D artifacts may return `REVIEW`. A PASS is design evidence, not human evidence.
- The higher-order precision model is the primary theoretical competitor. If CRT does not add
  out-of-sample value beyond it, CRT must be repositioned as a measurement assay.
- The N=240 planning target is supported by a power check in the G-theory artifact; the earlier N=180
  run remains historical planning evidence.
- Human Stage 1A remains gated by PI approval, IRB, funding, registration, and an independent second
  screener.

---

## ADR-071: CRT Stage 0E — remove oracle prediction and prediction/outcome double counting

**Status:** Accepted (Stage 0E simulation only)
**Date:** 2026-10-30
**Context:** Stage 0C/0D predicted test outcomes from the true source and then treated the prediction as
an independent source likelihood. Both are oracle assumptions. They inflated prediction accuracy and
could manufacture the Stage 0D diagnostic-specificity advantage. The Stage 0D protocol did not disclose
oracle use for the main simulation; the earlier analysis-plan disclosure covered recovery only.

**Decision:**

1. Replace oracle prediction with a **belief-based posterior-predictive readout**:
   `q_i(a) = sum_s m_i(s) * p_as`, `P(P=1|a,m_i) = sigmoid(pi_i * logit(q_i(a)))`.
2. Update the source from the **outcome only**. The prediction does not enter the source likelihood.
3. Retain the oracle path only as a benchmark and report
   `oracle_inflation = advantage_oracle - advantage_belief`.
4. Add dual-hypothesis prediction (`seen`, `imagined`) with hypothesis-specific accuracy, error, and
   `counterfactual_discrepancy`. If it does not improve accuracy over single prediction on a fixed
   sequence, use **prospective reality testing** rather than "counterfactual."
5. Add policy competition against `cost_only` and the best competing policy. If meta-EIG does not win,
   the normative claim becomes descriptive.
6. Add test-facet reliability and randomized posterior PIT calibration. These are design checks, not
   human evidence.
7. Supersede the Stage 0D specificity artifact with a belief-based audit; downgrade the gate to
   `LIMITED`. Preserve the historical artifact unmodified.
8. No human data, API, DB, UI, clinical sample, neural data, or claim upgrade is authorized.
   `claim.counterfactual_reality_testing_measurement` remains `UNVALIDATED`; training and clinical claims
   remain `BLOCKED`.

**Consequences:**

- New modules `model_repair.py`, `counterfactual.py`, `policy.py`, `psychometrics.py`, and `pit.py`.
- New CLI `backend/app/cli/crt_stage0e.py` and gates `ANIMUS_P5_CRT_MODEL_REPAIR`,
  `ANIMUS_P5_CRT_COUNTERFACTUAL`, `ANIMUS_P5_CRT_POLICY`, and `ANIMUS_P5_CRT_PSYCHOMETRIC`.
- `ANIMUS_P5_CRT_SPECIFICITY` is `LIMITED`; its canonical artifact is the belief-based audit.
- Stage 0C prediction results and Stage 0D specificity results are provisional/historical, not human
  evidence.
- The next steps are model fitting, policy-level dual manipulation, and hierarchical SBC; human work
  remains PI/IRB/funding/registration-gated.

---

## ADR-072: CRT Stage 0E — conditional recovery and SBC, not full hierarchical validation

**Status:** Accepted (simulation only)
**Date:** 2026-10-30
**Context:** The Stage 0E plan required SBC/model recovery. A full hierarchical SBC with group-level
parameters and misspecified likelihoods is not feasible in the current simulator slice. Skipping the
requirement would leave `pi` identifiability untested; calling the PIT check "SBC" would overclaim.

**Decision:**

1. Add a **conditional** recovery audit in `backend/app/research/crt/recovery.py`. Fix `d`, guessing, and
   response bias; recover prediction precision `pi` over a uniform `[0.40, 2.00]` prior.
2. Report relative RMSE, absolute bias, correlation, a 10-bin conditional SBC rank histogram, and a
   BIC comparison of `M0` (no prediction) versus `M2` (single belief readout plus prediction bias).
3. Gate the result as `ANIMUS_P5_CRT_RECOVERY_BELIEF` with artifact
   `results/crt/CRT_STAGE0E_RECOVERY.json`.
4. State explicitly in the artifact note and protocol that this is **not full hierarchical SBC**, does not
   cover `M3`/`M4`, and is not human evidence.
5. Keep the slow audit behind `python -m app.cli.crt_stage0e --write --recovery`; the normal `--write`
   path remains fast.
6. A PASS does not authorize a human study, a measurement claim, or training/clinical use.

**Consequences:**

- `pi` is identifiable in the 240-trial fixed design with the stated fixed parameters; recovery is weaker
  at the 60-trial confirmatory design, so the result is a design check only.
- `M0`/`M2` recovery is strong (`0.9375` balanced accuracy); `M3`/`M4` remain future work.
- Full hierarchical SBC and misspecified-likelihood calibration remain required before a human-factors
  pilot.

---

## ADR-073: CRT Stage 0F — fix protocol arithmetic, yoked primary contrast, and block registration

**Status:** Accepted (simulation and documentation only)
**Date:** 2026-10-30
**Context:** The Stage 1 documents contained contradictory trial counts and a primary contrast
(`active_predict` versus `active_intervene`) that mixed prediction with self-selected test policy. The
N=240 power claim for d=0.20 had no condition-contrast simulation. Registering the study without repair
would have made the headline result uninterpretable.

**Decision:**

1. Canonical design: 120 trials per occasion = 4 cells × 25 + 20 `observe`; 240 total.
2. Primary H1 is `yoked_predict` minus `yoked_intervene`. The active contrast is a secondary package
   effect.
3. Add `backend/app/research/crt/protocol.py` and `science/protocols/crt-v1.yaml` as the machine-readable
   source of truth; gate `ANIMUS_P5_CRT_PROTOCOL_INTEGRITY`.
4. Add a design-power surface. At N=240 and d=0.20, power is approximately 0.61, so the registered design
   is **REVIEW**. Defensible alternatives are N≈520 for d=0.20 or d=0.30 for N=240.
5. Add a distortion assay validated against an injected +5pp shift. Separate the `b_pi=0` readout-only
   null from a `b_pi=0.4` model-predicted bias channel.
6. Add a conditional group-mean screening **and** a standalone endpoint-level full hierarchical SBC
   with M0/M2/M3/M4 recovery (`analysis/crt/hierarchical_sbc.py`). The endpoint model covers the
   Stage 1D paired false-seen contrast, not the trial-level CRT source-monitoring model.
7. Registration is **BLOCKED** until design power, a trial-level CRT hierarchical SBC, independent
   review, and ethics approval are complete.
8. No human data, clinical claim, measurement claim, or priority claim is authorized.

**Consequences:**

- The arithmetic and contrast defects are fixed in the preregistration and spec.
- The N=240/d=0.20 design can no longer be described as adequately powered.
- Endpoint SBC passes (mean rank 0.505, coverage 0.936); M0/M2/M3/M4 endpoint recovery balanced
  accuracy is 0.855, just above threshold.
- Stage 1D (single vs dual vs dual-nondiagnostic) is the human test of the counterfactual cost.
- The `counterfactual_reality_testing` label remains provisional; the fallback is prospective reality
  testing.

---

## ADR-074: CRT Stage 0G — three-account adjudication, N=480, and trial-level readout validation

**Status:** Accepted (computational and documentation only)
**Date:** 2026-10-31
**Context:** Stage 0F fixed the design arithmetic but left CRT as a single hypothesis. The 2025–2026
literature contains a credible signal-strength account and a higher-order precision account; a
top-tier contribution must adjudicate among them. The N=240/d=0.20 design is underpowered.

**Decision:**

1. Stage 0G tests three accounts: signal-strength threshold, higher-order precision, and active
   prospective inference. The decision table and falsification rules are in
   `docs/program/CRT_THEORY_ADJUDICATION.md`.
2. The main design is N=480, d=0.20, two occasions, 120 trials/day. N=360 is acceptable only with
   d=0.25 pre-registered.
3. `analysis/crt/trial_model.py` adds a trial-level hierarchical **readout** model with M0–M5,
   numerical-Hessian Laplace posterior, SBC, and BIC recovery. Scope is
   `trial_level_hierarchical_readout_not_full_crt_pomdp`; it is not the full CRT POMDP. Full-set
   recovery failed (0.375 prior-averaged; 0.733 effect-conditioned); a post hoc M0/M2/M4 sensitivity
   reaches 0.90 and is recorded as `CONDITIONAL_PASS`, not `PASS`.
4. `science/protocols/crt-v1.yaml` moves to version 0.5.0 with N=480, d=0.20, calibration N=80, and a
   model-based primary endpoint.
5. Registration remains **BLOCKED**. Full joint trial-level SBC/recovery, calibration, independent
   review, and ethics are still required.
6. No human data, clinical claim, neural-decoding claim, measurement upgrade, or priority claim.

**Consequences:**

- The preregistration no longer uses d=0.30 to compensate for an underpowered N=240 design.
- The theory competition is explicit and falsifiable rather than implied.
- The readout model is a validation step; it cannot substitute for the full source/policy model.
- The rapid scoping review is labelled non-systematic and cannot support a priority claim.

---

## ADR-075: CRT Stage 0H — rival-account models, design optimization, and an honest REVIEW

**Status:** Accepted (computational and documentation only)
**Date:** 2026-10-31
**Context:** Stage 0G declared three accounts but did not implement the M6/M7 rivals. Its trial-level
readout recovery was `LIMITED`, and a design that cannot separate M2/M4/M6/M7 cannot support a
confirmatory theory claim. A stronger package must make the rivals estimable and stop when the design
does not discriminate.

**Decision:**

1. Implement M6 (vividness/signal strength) and M7 (higher-order precision) in
   `analysis/crt/trial_model.py`; the confirmatory set is M0/M2/M4/M6/M7 and M1/M3/M5 are exploratory.
2. Add `analysis/crt/design_optimization.py` for offline maximin model-discrimination screening and
   `analysis/crt/full_model.py` for a joint latent-source model with observed test choice.
3. Protocol moves to v0.6.0, Stage 0H, with the model space, design-optimization requirement,
   full-model scope, adversarial-review draft, and optional neural extension recorded.
4. Report the gates as recorded: model space `PASS`; design optimization `REVIEW`; full-model SBC
   `REVIEW`; full-model recovery `REVIEW`; readiness `BLOCKED`. Do not relabel `REVIEW` as `PASS`.
5. The full joint model is not the policy POMDP; the scope string is
   `full_joint_source_monitoring_latent_state_not_policy_pomdp`.
6. No human data, clinical claim, neural-decoding claim, measurement upgrade, priority claim, or
   "revolutionary"/"first" language.

**Consequences:**

- The package now has a real falsification target for the strongest rivals, but the current design
  cannot yet separate them; the next step is model/design revision, not recruitment.
- The Stage 0H artifacts are screening evidence, not publication-grade validation.
- Registration remains blocked, with the blockers enumerated in `CRT_STAGE0H_PACKAGE.json`.

---

## ADR-076: CRT Stage 0I — identification-first adjudication, policy layer, and corrected likelihood

**Status:** Accepted (computational and documentation only)
**Date:** 2026-10-31
**Context:** Stage 0H produced a full-model artifact that counted the prediction-source coefficient
twice, used a readout surrogate for design optimization, and had no formal pairwise identifiability or
policy-choice comparison. A top-tier package must first show that its model space is identifiable and
that its design can separate rivals, or honestly narrow the claim.

**Decision:**

1. Fix the full-model prediction probability to `expit(pi * logit(q))`; add a regression test that
   fails if `alpha_pi` is counted twice.
2. Replace the readout-only design claim with `run_hierarchical_design_optimization`, which uses the
   full joint likelihood and can PASS only with the complete confirmatory model set.
3. Add `analysis/crt/identifiability.py`; PASS requires all five confirmatory models plus Wilson
   lower-bound margins. A REVIEW is a negative design diagnosis, not a threshold to tune.
4. Add `analysis/crt/policy_model.py`; its “SBC” is explicitly a discrete policy-model rank
   calibration, not continuous-parameter SBC. Policy recovery is not human evidence.
5. Add optional NumPyro/JAX via the `crt` extra. When unavailable, the inference gate is BLOCKED and
   Laplace remains screening-only. Do not present Laplace as confirmatory.
6. Move protocol to v0.7.0/Stage 0I and add seven Stage 0I artifacts/gates. Quick-screen artifacts do
   not establish target-scale identifiability.
7. No human data, clinical claim, decoding claim, measurement upgrade, priority claim, or
   "revolutionary"/"first" language.

**Consequences:**

- The corrected full model invalidates any Stage 0H prediction-source numerical result that depended
  on the double count; Stage 0H artifacts remain historical.
- The current package is source-audited and executable but not empirically ready. Readiness remains
  BLOCKED on the target-scale run, NumPyro, independent review, adversarial agreement, calibration,
  registration, and ethics.
- The honest contribution is an identification-first Bayesian adversarial adjudication of reality
  monitoring, conditional on the design eventually separating the models.

---

## ADR-077: Target-scale design screen uses the bounded hierarchical readout, not a projection

**Status:** Accepted (screening only)
**Date:** 2026-10-31
**Context:** A full N=432/T=240 joint-model fit is not feasible with numerical gradients and a
finite-difference Hessian, so the target-scale design question had only a pilot projection.

**Decision:** Add a target-scale N=432/T=240 screen with the hierarchical readout model and
`laplace=False`; bound the random-effect optimization to prevent boundary overflow. Record it as
`CRT_STAGE0I_TARGET_DESIGN_READOUT` and map both PASS and REVIEW to `LIMITED`. The pilot projection
remains a separate artifact and is not a substitute.

**Consequences:** The screen runs in ~9 minutes for two candidates and is a genuine target-size
hierarchical computation, but it is still a readout surrogate, not the full joint model, not SBC, and
not human evidence. A failure is a design/model diagnosis, not proof that the full model is
unidentifiable.

---

## ADR-078: The full likelihood uses the participant's sequential source belief

**Status:** Accepted
**Date:** 2026-11-15
**Context:** The Stage 0I code fixed the `alpha_pi` double count but still evaluated the likelihood
with an unweighted mean over latent sources. That object did not match the protocol's belief-weighted
prediction `q_i(a)=sum_s m_i(s) p_as`, and it made the true source necessary for fitting. The mismatch
could bias model comparison even when the generative model was correct.

**Decision:**

1. Compute the per-participant sequential source belief `m_i(s)` from the observed outcome history,
   starting uniform and updating on the outcome only.
2. Use the same belief for prediction and for marginalizing the latent source in the trial likelihood;
   `data.source` is not required by the likelihood.
3. Add a NumPyro/NUTS mirror and a likelihood-parity test; keep NUTS optional and keep Laplace
   screening-only.
4. Keep the target-scale SBC/recovery gate BLOCKED until it is actually run on the frozen design.

**Consequences:** The NumPy and NUTS implementations now agree at fixed parameters (`~3.5e-07`). The
Stage 0I projection changes because the likelihood changes; the updated projection still returns
`REVIEW` and is not a target-scale fit. The historical target readout that used only zero-spread
candidates is a design diagnosis, not evidence against M7. Human data, registration, ethics, and
independent review remain outside this decision.

---

## ADR-079: Artifact hashes use canonical LF text and CI installs optional test dependencies

**Status:** Accepted
**Date:** 2026-11-16
**Context:** The ledger hashed raw artifact bytes. A Windows working tree materialized CRLF while
Git/CI used LF, so the committed ledger hashes and byte counts could never match a Linux checkout and
`test_generated_status_document_is_current` failed only in CI. Separately, the hermetic core job
installed the science extra but ran multimodal tests that import `mne`, `torch`, `h5py`, and
`nibabel`, exposing a hidden dependency mismatch once collection succeeded.

**Decision:**

1. Hash and size UTF-8 artifact text after normalizing CRLF/CR to LF; leave binary artifacts as raw
   bytes.
2. Add a CRLF regression test and regenerate the ledger and status document from the canonical bytes.
3. Install `.[dev,science,neural]` in `backend-core` and declare `h5py` in the neural extra, so the
   tests' optional imports are satisfied rather than silently skipped.

**Consequences:** The 57 artifact hashes now match their Git blobs across platforms. The ledger no
longer records Windows-specific line endings. `backend-core` is heavier but runs the multimodal suite
it already selects by marker; optional neural tests are no longer an untested blind spot.

---

*Last updated: 2026-11-17 - ADR-080 P0 credibility fixes, public claims guard, and Stage 0J
target-scale readiness; ADR-079 canonical artifact hashing and neural CI dependencies; ADR-078
belief-weighted full likelihood and NUTS parity*

---

## ADR-080: P0 credibility fixes and Stage 0J target-scale readiness

**Status:** Accepted
**Date:** 2026-11-17
**Context:** The approved plan required a credible public surface, a release compose that actually
starts, and a computational gate between Stage 0I and any human study. The release compose still
overrode the Dockerfile's science extras with an empty string, the root landing foregrounded
deprecated PID/IQI and simulated-EEG language, and there was no public-prose claims guard. Stage 0I
also lacked a single auditable target-scale decision artifact.

**Decision:**

1. Set `IMAGINA_EXTRAS="[science]"` in `docker-compose.release.yml`; the release image imports
   NumPy/sklearn modules unconditionally.
2. Replace the root landing with an ANIMUS/Studio/evidence narrative and remove PID/IQI and simulated
   EEG from the primary surface.
3. Add `scripts/audit_public_claims.py`, scanning README, `business/`, and `paper/`; run it in
   `backend-core`.
4. Add `analysis/crt/target_scale.py`, a JSON Schema, a registry artifact/gate, and a BLOCKED
   placeholder artifact. The target run is manual and requires `--confirm-compute`; CI only exercises
   the wiring. `PASS` requires every confirmatory NUTS SBC and BIC recovery to pass.
5. Add paper, business, review, ethics, and operations scaffolds without inventing participants,
   approvals, customers, or results.

**Consequences:** Stage 0J is visible as `BLOCKED`, not silently skipped. The public landing no longer
promotes deprecated legacy scores. The public claims guard is narrow and does not replace review.
Target-scale NUTS SBC/recovery remains unrun; the BIC recovery limitation is explicit. No claim is
upgraded and no human data are authorized.

---

## ADR-081: The product platform is an additive namespace, not a rewrite

**Status:** Accepted
**Date:** 2026-11-25
**Context:** IMAGINA already has a legacy `/api/imagina` closed-loop API, ANIMUS studio surfaces, and
research routes with their own migrations and tests. A product-layer rewrite would risk user data and
invalidate existing evidence.

**Decision:** Add `/api/platform`, `backend/app/core/platform/`, `platform_*` tables, and `/platform`
routes. Do not modify or redirect the legacy surfaces. Keep the existing migration runner and add
`v022` as an additive migration.

**Consequences:** Two API generations coexist until a deliberate deprecation. The platform has its
own contracts and can evolve without breaking ANIMUS tests. Shared claim governance remains in
`science/registry/`.

---

## ADR-082: Answers stay server-side and trial counts are phase-scoped

**Status:** Accepted
**Date:** 2026-11-25
**Context:** A client-side generator would leak answers and make scores untrustworthy. A session-wide
trial counter would let baseline answers satisfy training quotas.

**Decision:** Generate public items and answers together on the server from an explicit seed, persist
the answer, and send only the public item. Store `phase` with each trial and count answered trials per
phase when deciding whether a phase is complete.

**Consequences:** Offline client-only play is impossible by design. Replays must use persisted items.
Phase quotas are correct, and the regression is covered by a flagship test.

---

## ADR-083: Preparation is consent-gated and non-clinical by default

**Status:** Accepted
**Date:** 2026-11-25
**Context:** Hypnosis-adjacent content carries foreseeable harm and regulatory risk. The repository
has no clinical validation, no expert panel, and no ethics approval for such content.

**Decision:** Enable only three non-clinical protocols (`calm-baseline-v1`, `guided-scene-v1`,
`rehearsal-v1`). Require a consent object with local-processing, non-clinical, and stop-control
acknowledgements. Expose pause/resume/stop. Keep `hypnosis-research-v1` and `clinical-hypnosis-v1`
disabled and raise `ProtocolDisabled` if requested. Scan protocol text for prohibited claims.

**Consequences:** The platform cannot claim hypnotic depth or treatment. Enabling any experimental
protocol requires an expert-review workflow and a separate decision record.

---

## ADR-084: No composite imagination score

**Status:** Accepted
**Date:** 2026-11-25
**Context:** A single "imagination score" is attractive for dashboards and marketing but has no
validated construct behind it. Averaging vividness, task accuracy, and self-report would create a
number that looks scientific and is not.

**Decision:** Report each goal dimension separately with sample count, posterior mean, 95% interval,
Brier score, and trend. Return `composite: null` from the progress API and show "composite: none" in
the UI. No engagement or streak term enters the adaptive policy.

**Consequences:** The product is less immediately comparable across users. That is accepted. Any
future composite requires a validated instrument and a claim upgrade, not a UI decision.

---

## ADR-085: Follow-up keeps a session active until resolved

**Status:** Accepted
**Date:** 2026-11-25
**Context:** Advancing past reflection marked a session `completed` while `phase=followup` and the
retention follow-up was still `scheduled`. The label overstated the evidence state.

**Decision:** A session remains `active` while any follow-up is open and becomes `completed` only
when `complete_followup` runs and writes `completed_at`. Workflows that end without a follow-up
complete at the last phase.

**Consequences:** Follow-up work appears in the active-session list rather than the completed list.
Status and evidence state now agree, and regression tests cover both transitions.

---

## ADR-086: APIT conditions use deterministic permuted blocks

**Status:** Superseded by ADR-134 (2026-11-27)
**Context:** APIT needs condition assignment that is reproducible, auditable, and approximately
balanced without a remote randomization service.

**Decision:** Assign the five conditions in blocks of five. Within each block, order arms by
SHA-256 of `protocol_version|experiment_id|block_index|arm` and take the participant's position
modulo five. Reveal the condition after consent. Export block index and position with every
enrollment so incomplete blocks can be reported.

**Consequences:** Assignment is deterministic given enrollment order and is balanced only within
complete blocks. Concurrent enrollment is not safe across multiple processes; the current
single-process local deployment is the supported scope. No allocation-concealment claim is made
beyond the fact that assignment is not shown before consent.
---

## ADR-087: APIT scores come only from server-scored trials

**Status:** Accepted
**Date:** 2026-11-25
**Context:** The APIT API accepted an assessment score from the caller. That is useful for an
external instrument but unsafe as a primary product flow: a manual score box would let a user or
demo fabricate evidence.

**Decision:** Add `platform_apit_trials` and a three-trial runner. The server generates the item,
holds the answer key, scores the submitted response, and aggregates three trials into one stage
assessment with trial identifiers. The research page exposes task responses only; no numeric score
input exists. The generic assessment endpoint remains for externally captured data and is labelled
as such.

**Consequences:** APIT capture is slower (three trials per stage) but auditable. Trial score is not
the same as transfer; the stage summary remains descriptive. Any external assessment import must be
distinguished by provenance in analysis.

---

## ADR-088: v024 trial answers stay server-side

**Status:** Accepted
**Date:** 2026-11-25
**Context:** Answer keys in the browser would allow rehearsal of the exact item and invalidate the
held-out transfer claim.

**Decision:** Store `answer_json` only in SQLite; return the public item, score, correctness, and
non-revealing feedback. Trial exports omit the answer key. The participant sees the score but not the
expected response.

**Consequences:** Debugging a scoring dispute requires server-side inspection, not the UI. This is
the intended tradeoff for assessment integrity.
### ADR-089 — User-authored scenarios are local first-class rows

**Status:** Accepted (2026-11-25)

**Context.** EIDOLON shipped three fixed scenarios. Users need interview, feedback, and presentation
variants without code changes.

**Decision.** Store authored scenarios in `platform_custom_scenarios` (v025) with validated 2–6 stage
JSON, a known procedural world, and a self-declared owner pseudonym. Resolve built-in and authored
scenarios through one service helper so session create, snapshot, stage completion, and phase advance
share behaviour. Include authored scenarios in the local export and global erase. Label them
`user_authored` simulations, never evidence.

**Consequences.** No authentication or expert review exists; acceptable for a single-user local
install, not for hosted or multi-user use. A future authoring UI should add draft/approved states,
scenario duplication, and deletion of individual scenarios.
### ADR-090 — Session goal dimensions are user-selected and persisted

**Status:** Accepted (2026-11-25)

**Context.** Training workflows carried fixed `goal_dimensions`; the home form only captured a
free-text goal. A user could not say which constructs they wanted to practise.

**Decision.** Add `goal_dimensions` to session creation, validate against `tasks.DIMENSIONS`, store
the effective and user-selected lists in session context, expose both in the snapshot, and use the
session value when the adaptive policy assigns a trial. Coverage of under-sampled dimensions still
precedes goal fit; the policy never optimizes engagement.

**Consequences.** Goal selection is limited to five current dimensions. A future version needs
protocol-level goal definitions and a user-facing explanation of why a non-goal dimension may still
be sampled during coverage.
### ADR-091 — Saved worlds are read from session records

**Status:** Accepted (2026-11-25)

**Context.** EIDOLON needed a persistent world library. Worlds already travel with each session as a
seeded specification, so a second world table would create two sources of truth.

**Decision.** Add `GET /worlds/library?user_id=` that reads `world_json` from that pseudonym’s
sessions. The UI renders the same `WorldStage` used in sessions and labels the provider honestly.
Worlds are not independently deletable yet; deleting the session removes its world.

**Consequences.** One source of truth and no migration. Users cannot save a world detached from a
session or edit it after creation; those require a later authored-world model with provenance.
### ADR-092 — Difficulty is capped per session, not tuned by engagement

**Status:** Accepted (2026-11-25)

**Context.** The adaptive policy chose difficulty from the posterior, but users had no explicit
control. Uncapped growth could exceed comfort or recovery needs.

**Decision.** Accept an optional `difficulty_cap` (0.2–1.0), persist it in session context, apply it
to both fixed baseline and adaptive trials, and expose it in the snapshot. The Lab offers three
transparent levels. The cap is a ceiling, not a target; it never raises difficulty and the policy
never optimizes engagement or compliance.

**Consequences.** The cap is fixed for a session. Changing it requires a new session, which keeps
the policy record auditable. Rest/recovery controls beyond pause/stop remain open.
### ADR-093 — Replay derives from events and never fabricates missing steps

**Status:** Accepted (2026-11-25)

**Context.** The audit endpoint exposed raw events, but users could not step through a session. A
"replay" could easily overclaim by re-rendering content that was never recorded.

**Decision.** Derive a deterministic state timeline from the append-only events, reuse the audit
digest, and list unrecognized event types explicitly. The UI labels the result as a state timeline,
not audiovisual replay.

**Consequences.** Replay fidelity is limited to what events carry. Adding a new event type requires
a summary mapping or it will be disclosed as unrecognized. Signed exports and media replay remain
open.
### ADR-094 — Export integrity hashes normalized numbers, and is not a signature

**Status:** Accepted (2026-11-25)

**Context.** A digest over raw Python JSON did not survive a browser `JSON.stringify` round-trip
because `1.0` becomes `1`, so a downloaded export could fail verification despite being intact.

**Decision.** Canonicalize every number to a tagged decimal string before hashing, in both the
backend and `scripts/verify_export.py`. Hash every field except `integrity`. Label the result a
checksum, not a signature or trusted timestamp.

**Consequences.** Browser- and PowerShell-round-tripped bundles verify; a one-character edit is
detected. Without a key, the checksum cannot prove who produced a bundle. Signing requires local key
management and remains open.
### ADR-095 — Saved worlds are first-class local records, separate from session history

**Status:** Accepted (2026-11-25)

**Context.** Worlds existed only as snapshots inside sessions, so a user could not name, rename, or
reuse a world without creating a session.

**Decision.** Add `platform_worlds` (migration v026) storing the template, seed, atmosphere, and
generated specification under a local pseudonym. Expose create/list/rename/delete. Keep session
world history as a separate read-only view. Do not let a saved world alter a past session.

**Consequences.** Worlds become reusable objects and export/erase stay complete. Starting a session
from a saved world, editing composition, and branching require further work.
### ADR-096 — Sessions may reference a saved world by id, with pseudonym ownership check

**Status:** Accepted (2026-11-25)

**Context.** The saved-world library was disconnected from session creation, so “Rehearse” could
only be decorative.

**Decision.** Accept `experience.saved_world_id`; load the stored world, require the same pseudonym,
and copy its seed/template/atmosphere into the session. Record the id in context and the creation
event. The simulator carries the id in its URL state.

**Consequences.** A session reproduces exactly the world the user saved, and deleting the world does
not mutate existing sessions. Editing that world still requires creating a new saved record.
### ADR-097 — APIT effect estimates are gated at three completed transfer scores per primary arm

**Status:** Accepted (2026-11-26)

**Context.** An analysis endpoint that returns a difference from one or two participants invites
overreading and is not a finding.

**Decision.** Report arm counts, coverage, and missing data always. Return an exploratory
adaptive-minus-control transfer difference only when both primary arms have at least three transfer
scores; use a fixed-seed percentile bootstrap, label it non-causal and unreplicated, and never report
a p-value. This gate is a display guardrail, not a sample-size plan.

**Consequences.** The endpoint is usable immediately without generating a false positive from the
demo database. The real study still requires pre-registration and an adequate sample.
### ADR-098 — APIT withdrawal deletes research rows but not platform sessions

**Status:** Accepted (2026-11-26)

**Context.** The consent said a participant could withdraw, but only whole-database deletion existed.

**Decision.** Add a phrase-confirmed participant withdrawal that deletes APIT enrollment, assessments,
and stage trials. Do not silently delete platform sessions or observations, which may be linked to
other workflows; report that boundary explicitly.

**Consequences.** Withdrawal is real for the research record and cannot be undone. A complete
cross-table erasure by pseudonym remains open and must be designed before any multi-user deployment.
### ADR-099 — delayed checks are shown as self-report, never as an objective retention score

**Status:** Accepted (2026-11-26)

**Context.** Follow-up reflections were stored and exportable but invisible after completion, so the
progress view could show a due check and then nothing.

**Decision.** Include completed follow-ups in the progress report and show vividness, control, comfort,
and agency per check with an explicit self-report label. Do not compute a retention delta or call the
change learning.

**Consequences.** Longitudinal subjective trajectory is visible and exportable. Objective retention
still requires a held-out task at the delayed stage, which APIT provides separately.
### ADR-100 — saved-world variants copy the parent specification instead of editing it

**Status:** Accepted (2026-11-26)

**Context.** Users need to try different atmosphere without losing a world they already rehearsed in,
and saved-world ids were not owner-checked for rename or delete.

**Decision.** Add an explicit branch operation that reuses the parent template and seed, generates a
new specification, stores `parent_world_id`, and never mutates the parent. Require the owning pseudonym
for branch, rename, and delete. Deleting a parent leaves variants intact.

**Consequences.** World history stays append-friendly and rehearsal provenance remains stable. Full
in-place editing and multi-level branch trees are still open.
### ADR-101 — EIDOLON walkthrough is a bounded WebGL preview, not an XR or collision claim

**Status:** Accepted (2026-11-26)

**Context.** The world library had only a top-down SVG plan view, which does not let a user experience
scale or atmosphere from inside the specification.

**Decision.** Render the same procedural objects, palette, and fog on an R3F canvas with eye-height
movement clamped to the stage and drag-to-look. Detect WebGL first and show a textual fallback. Label
props as non-collidable and XR as untested.

**Consequences.** The browser experience is materially more immersive and testable. Collision,
first-person audio, controller input, and headset support remain future work, and no XR capability is
claimed.
### ADR-102 — walkthrough collision uses padded axis-aligned footprints, not a physics engine

**Status:** Accepted (2026-11-26)

**Context.** The walkthrough let a user pass through every prop, which undermines spatial credibility
and mental rehearsal.

**Decision.** Derive axis-aligned footprints from each prop kind and render scale, pad them by a player
radius, and resolve X and Z separately to allow sliding. Exclude windows and lights. Keep the policy in
a pure function with unit tests instead of adding a physics dependency.

**Consequences.** Walls, benches, frames, and trees block movement with predictable behavior. Slopes,
stairs, moving objects, and precise shape geometry are not modelled.
### ADR-103 — walkthrough ambience is synthesized locally and remains opt-in

**Status:** Accepted (2026-11-26)

**Context.** World specifications carry an ambience descriptor, but no audio was produced, and adding
audio files or a service would introduce licensing, privacy, and autoplay problems.

**Decision.** Synthesize two oscillators through HRTF panners from a deterministic recipe keyed by the
ambience descriptor and seed. Start only on a user click, keep volume low, publish camera
position/orientation to the listener, and stop/close the context when disabled. Do not change the
scientific claim or the stored descriptor status.

**Consequences.** The walkthrough has positioned local ambience with no assets or network calls.
Audibility, loudness, and accessibility have not been reviewed by a human, and the synthesis is not a
validated environmental simulation.
### ADR-104 — authored scenario deletion is owner-scoped and irreversible

**Status:** Accepted (2026-11-26)

**Context.** Custom scenarios are private local records, but the API only supported creation and
listing. A deletion path is required for data control.

**Decision.** Delete only a custom scenario whose stored `user_id` matches the query pseudonym; refuse
built-in identifiers; return 404 when no owned row matches. The UI requires an explicit browser
confirmation and clears the selection. No export or backup snapshot is retained for the scenario.

**Consequences.** Users can remove authored content. Deletion is irreversible, and sessions that
referenced the scenario keep their own stored snapshot rather than breaking.
### ADR-105 — pseudonym erasure is scoped to platform rows and excludes APIT participants

**Status:** Accepted (2026-11-26)

**Context.** Global erasure was the only removal path, which is disproportionate when a user wants to
remove one local pseudonym. APIT enrolments are keyed by a separate `participant_id` that is not
derived from or joined to the pseudonym.

**Decision.** Add `DELETE /data/users/{user_id}` with a fixed `ERASE USER` phrase. Delete platform
sessions (children count and cascade), saved worlds, and authored scenarios for that pseudonym only.
Do not delete APIT records, and state that exclusion in the response and UI. No backup snapshot is
kept.

**Consequences.** Selective deletion is possible and tested. APIT withdrawal remains a separate,
confirmation-gated action. Cross-referencing a session to an APIT participant is not supported, so
erasure cannot guarantee removal of APIT data for the same person.
### ADR-106 — delayed retention adds one objective held-out reconstruction

**Status:** Accepted (2026-11-26)

**Context.** Follow-ups captured only subjective vividness, control, comfort, and agency, so the
platform could not report any objective delayed retention.

**Decision.** At the follow-up phase, assign one novel `scene-recall-v1` item at fixed difficulty 0.6
with a seed derived from the session and a fixed retention index. Score it with the existing
reconstruction scorer, store a behavioural observation marked `held_out`, and merge the score into the
follow-up payload. The UI reports the percentage and never calls it evidence of generalization.

**Consequences.** There is now one objective, unpractised retention observation per follow-up. It is a
single item, not a validated test, and it does not estimate transfer or a learning effect.
### ADR-107 — walkthrough viewpoints live in local storage, capped and validated

**Status:** Accepted (2026-11-26)

**Context.** Exploration had no way to return to a useful position, which limits rehearsal and spatial
orientation.

**Decision.** Store up to six named viewpoints per world under `imagina:waypoints:<world_id>` in local
storage. Parse defensively, drop malformed or duplicate records, number new locations automatically,
and teleport through a window event. Do not add a database table or transmit locations.

**Consequences.** Viewpoints are instant, offline, and private to the browser profile. They are not
exported, do not follow the user across browsers, and are deleted with site data.
### ADR-108 — walkthrough exposes pointer-pad controls over the same input state

**Status:** Accepted (2026-11-26)

**Context.** Keyboard movement and drag-look exclude touch-only and switch users from navigating.

**Decision.** Add on-screen move and look pads that dispatch `imagina:virtual-key` press/release
events. The walker merges them into the existing held-key set, so physical and virtual input share one
code path. Pointer capture keeps a press active, and pitch is clamped.

**Consequences.** Touch and switch users can navigate. Controls overlay the canvas but are ordinary
focusable buttons with labels. They are not a full accessibility solution: no haptics, no XR
controllers, and no automated screen-reader walkthrough.
### ADR-109 — interactive props use proximity cues, not behavioural scoring

**Status:** Accepted (2026-11-26)

**Context.** Worlds declared interactive objects, but exploration had no interaction with them.

**Decision.** Detect the nearest interactive object within 2.4 m, highlight it, and expose a short
examine cue selected by object kind. Cues direct attention to spatial or perceptual detail. Do not
record examinations as performance, do not time them, and do not score them.

**Consequences.** The scene becomes explorable and usable for attention anchoring. Interaction depth
is limited to a cue; objects cannot be moved or scripted, and no effect on learning is claimed.
### ADR-110 — atmosphere edits update a saved world in place

**Status:** Accepted (2026-11-26)

**Context.** Branching created a new record for every atmosphere change, so simple corrections
accumulated near-duplicate worlds.

**Decision.** Add an owner-scoped atmosphere update that regenerates the world from its stored
template and seed, writes the new spec, time, weather, and `updated_at`, and leaves name, lineage,
and object IDs unchanged. The UI states that geometry is unchanged.

**Consequences.** Users can correct atmosphere without duplicate records. Edits overwrite the previous
atmosphere, so the prior state is not retained; users who want both should branch. No version history
is added.
### ADR-111 — stage timers are user-controlled and store elapsed seconds as an event

**Status:** Accepted (2026-11-26)

**Context.** Scenario stages had suggested durations, but elapsed time was neither shown nor retained.

**Decision.** Add a user-started timer with pause and reset. Report elapsed seconds with stage
completion, validate the range, and store it in the append-only stage event. Do not auto-advance, warn
audibly, or score adherence to the suggested time.

**Consequences.** Rehearsal pacing becomes observable in audit and export. Elapsed time is descriptive,
not a performance metric; it is not included in progress estimates and no timing target is enforced.
### ADR-112 — breathing pacer is optional, visual, and unmeasured

**Status:** Accepted (2026-11-26)

**Context.** Guided preparation needs a simple pacing aid that does not depend on following narration
or imply physiological inference.

**Decision.** Provide a user-started 4-second inhale and 6-second exhale visual pacer with pause, reset,
and cycle count. Keep it purely visual and local. Do not capture breathing, infer relaxation, score
adherence, or claim clinical benefit.

**Consequences.** Users can self-pace during preparation. The pacer is not a breathing measurement, not
a treatment, and not evidence of any outcome; a comfort caveat tells users not to force the count.
### ADR-113 — narration exposes only local device voices

**Status:** Accepted (2026-11-26)

**Context.** Device speech worked but offered no voice or pace choice, which matters for accessibility
and preference.

**Decision.** Extract `NarrationPlayer`, populate it only from voices whose `localService` flag is true,
persist the chosen voice URI and rate locally, and bound rate to 0.70–1.10×. Continue to synthesize
on-device only.

**Consequences.** Users can choose a local voice and pace. Remote or cloud voices are excluded even if
the browser exposes them, and the chosen voice may be unavailable on another device, in which case the
system default is used.
### ADR-114 — N-of-1 registrations are design records, not studies

**Status:** Accepted (2026-11-26)

**Context.** The platform needs single-person design infrastructure with a comparator, schedule,
analysis plan, stopping rule, and delayed transfer check before any efficacy statement, but it does
not schedule or attach sessions automatically.

**Decision.** Store immutable registration records in `platform_protocols` with a SHA-256 digest over
canonical plan JSON. Generate a seeded counterbalanced A/B schedule and a fixed analysis description
server-side. Attach no sessions, compute no outcome, and state the boundary in API, UI, and export.

**Consequences.** Researchers can record and export an a-priori plan and withdraw it. Registration
is not external preregistration, not an executed study, and not evidence; a registration must not be
cited as a finding.
### ADR-115 — world library filtering stays client-side

**Status:** Accepted (2026-11-26)

**Context.** Saved worlds are capped at fifty per pseudonym and were listed by recency only.

**Decision.** Filter and sort in the browser over the already-loaded list, with a pure helper and
unit tests. Do not add a search API or index while the list cap is small.

**Consequences.** Search is instant and works offline with no schema change. Filtering does not
search world contents beyond name, template, time, and weather; revisit if the cap or fields grow.
### ADR-116 — APIT expectancy is required before assignment

**Status:** Accepted (2026-11-26)

**Context.** Condition assignment is open-label after enrollment, so participants can form expectations
that differ across arms. Without a pre-assignment rating, expectancy cannot even be described.

**Decision.** Require a single 1–7 expected-improvement rating under the versioned `expectancy-v1`
prompt, stored on the enrollment before the condition is returned. Publish anchors in the protocol
response. Treat the rating as a descriptive covariate: no outcome, no prediction, no subgroup test.

**Consequences.** Existing API clients must send the field and receive 422 without it. A single-item
rating is coarse and unvalidated; it cannot remove expectancy effects and must not be interpreted as
a mechanism.
### ADR-117 — Accessibility preferences are browser-local and additive

**Status:** Accepted (2026-11-26)

**Context.** The platform supported system reduced-motion but had no in-product motion or text-size
controls. Storing preferences server-side would create another pseudonymous data record for a purely
presentational choice.

**Decision.** Keep `reduceMotion` and `largeText` in browser `localStorage` under one versionless JSON
key, expose them through a cached external store read with `useSyncExternalStore`, and apply them as
`data-motion` and `data-text` attributes on the document root. The shell synchronizes on mount and on
cross-tab storage events. Preferences only add restrictions or scale text; they do not override OS
settings.

**Consequences.** Clearing site storage resets the preferences. Server-rendered HTML uses defaults and
the client re-renders from storage after hydration. Automated checks cover presence, persistence,
computed font size, and horizontal overflow, but cannot replace an independent assistive-technology
audit.
### ADR-118 — Frontend lint is a release gate, and inert polling is fixed rather than hidden

**Status:** Accepted (2026-11-26)

**Context.** Repository ESLint carried 25 warnings across legacy imagina surfaces. Five `catch { /silent/ }`
blocks were regex literals evaluated and discarded, so they documented nothing. `autoPoll` in the live
neuroadaptive hook was returned to callers but never started an interval, so enabling it had no effect.

**Decision.** Treat a warning-free repository lint as a release gate. Replace no-op regex catches with
explicit comments. Make `autoPoll` start a 4-second interval that calls the newest `refresh` through an
effect-updated ref and clears on cleanup. Remove unused props, imports, and local values instead of
suppressing them, and fix exhaustive-dependency warnings by binding stable callbacks locally.

**Consequences.** Removing unused props is a breaking change for any out-of-tree consumer of these legacy
components; none exist in this repository. The polling interval has no dedicated automated test, so it is
reported as E2, not E3. Lint cleanliness does not establish runtime correctness.
### ADR-119 — World bundles contain recipes, not generated graphs

**Status:** Accepted (2026-11-26)

**Context.** Saved worlds lived only in one SQLite file. Sharing the generated object graph would couple
imports to the current generator, trust untrusted geometry, and risk carrying pseudonyms or session
references.

**Decision.** Export `imagina-world-bundle-v1` with only name, template, seed, atmosphere, timestamp, and
provenance. Import validates the schema version, owner pseudonym, name, known template, non-boolean
32-bit seed, and non-empty atmosphere, then regenerates through the local generator. The bundle omits
pseudonym, saved-world id, objects, sessions, and measurements.

**Consequences.** Imports always match the current generator version and can differ visually after a
generator change; the seed/template recipe is preserved even when the render is not byte-identical.
Import does not merge or overwrite; it creates a new local world. There is no signature, so bundles are
data, not trusted code.
### ADR-120 — Spacing is a transparent heuristic, not an optimized scheduler

**Status:** Accepted (2026-11-26)

**Context.** The progress surface reported counts and uncertainty but no next-practice view. A learned
scheduler or streak mechanic would optimize return frequency, which the product explicitly does not
want, and would imply validated scheduling evidence that does not exist.

**Decision.** Compute `spacing-v1` deterministically from answered trials: 1, 2, 4, then 7 days after
each practised block; order goal-selected dimensions first, then due/new, then next-due. Return source
counts, interval, next-due, suggested exercise/difficulty, and a rest message when the user already
practised today. No engagement, streak, or compliance term exists. The note states the schedule is not
optimized or validated.

**Consequences.** The plan is reproducible and explainable, but spacing is not personalized to memory
decay and has no efficacy evidence. It is a suggestion, never a gate; users can practise any dimension
at any time.
### ADR-121 — Scripted reactions, not model-generated characters

**Status:** Accepted (2026-11-26)

**Context.** The scenarios declared a cast and lines, but no character ever appeared. A model-generated
character would require provider credentials, add uncontrolled content, and complicate consent and
scientific framing. The smallest honest slice is authored, deterministic dialogue attached to choices
the user already makes.

**Decision.** Decision points may declare `{option: {character_id, line}}`. Stage completion validates
the option, stores the matched reaction in the append-only `experience.stage_completed` event, returns
it, and exposes a derived `character_turns` history in the session snapshot. The UI shows cast roles,
objectives, and history. Unmatched decisions produce no reaction; custom scenarios keep their
participant-only cast.

**Consequences.** Dialogue is reproducible, offline, and auditable, but it is not adaptive and has a
small authored branch space. There is no conversational AI, no free-text character response, and no
claim of autonomous or emotionally responsive characters. Adding model dialogue later requires a
provider abstraction, consent, and content controls.
### ADR-122 — Mental folding is generated and scored server-side

**Status:** Accepted (2026-11-26)

**Context.** HYPERION covered rotation, navigation, scene recall, source attribution, and sequence
order, but no transformation task that requires tracking a changing spatial structure. A free-text or
image-based task would add rendering and scoring ambiguity.

**Decision.** Add `fold-v1`: 1–3 folds of a 3×3 sheet, one punched cell, four distinct cell-set
choices. The server simulates each cell through the fold chain, derives the pierced set, generates
distractors by dropping/adding/shifting cells, and stores the correct set. The client renders the fold
sequence and choices; it never receives the answer before submission. Chance level is 0.25.

**Consequences.** The item is deterministically generated, self-contained, and objectively scored. It
uses simplified fold geometry (columns/rows fold onto the centre, not arbitrary creases), so it is a
behavioural transformation exercise, not a validated measure of mental imagery or spatial ability.
### ADR-123 — Expectancy is exported and balanced descriptively, never adjusted

**Status:** Accepted (2026-11-26)

**Context.** APIT recorded pre-assignment expectancy but omitted it from the analysis-ready export and
showed no baseline or expectancy balance. Analysts could not inspect a plausible source of
confounding, and the primary effect estimate silently ignored it.

**Decision.** Include `expectancy` and `expectancy_prompt_version` in the export. Add per-arm baseline
and expectancy n/mean plus recorded/missing counts to `/apit/analysis`. Render them as a descriptive
table with an explicit note that the single item is unvalidated and that the effect estimate is not
adjusted for it.

**Consequences.** Analysts can see baseline and expectancy imbalance before interpreting any effect.
The analysis remains exploratory: no p-value, no adjustment, no causal claim. A future covariate model
requires a larger sample, a prespecified analysis plan, and governance review.
### ADR-124 — Authored scenarios may include one fixed scene partner

**Status:** Accepted (2026-11-26)

**Context.** Built-in scenarios had scripted reactions, but user-authored scenarios were limited to a
participant-only cast. Authors could not rehearse a conversation with a second person, and the
dialogue-history feature disappeared for exactly the situations users cared about.

**Decision.** Accept one optional `character_name` and, per decision stage, two fixed `reaction_one` /
`reaction_two` lines keyed to the two options. Persist the partner as `scene_partner` with an explicit
“Authored scene partner with fixed lines; not an AI character” objective. Reject lines without a
partner or decision prompt, a single missing line, or overlong text. Reuse the existing event payload
and `character_turns` snapshot path.

**Consequences.** Authored scenarios gain reproducible dialogue without a model provider or free-text
generation. The limit is one partner, two options, and no branching beyond the stage sequence. The
feature is still local and unvalidated as a rehearsal outcome measure.
### ADR-125 — Object manipulation uses a two-peg state simulation

**Status:** Accepted (2026-11-26)

**Context.** HYPERION had rotation and folding tasks but no exercise that required tracking labelled
objects through a sequence of moves. A freely authored block scene would add rendering and ambiguity.

**Decision.** Add `assembly-v1`: three labelled blocks split across two pegs, 2–5 valid top-block
moves, and four final configurations. The server applies each move, labels pegs bottom-to-top, and
generates distractors by reversing pegs, swapping top blocks, and seeded fills. Scoring is exact;
chance is 0.25. The UI renders the initial pegs and move list through the shared choice renderer.

**Consequences.** The task is deterministic and self-contained, and tracks object state without a
3D dependency. It is a behavioural tracking exercise, not a validated measure of motor imagery,
working memory, or object-manipulation ability; the simplified two-peg world limits ecological
validity.
### ADR-126 — Expert review is an immutable attestation, never an authorization switch

**Status:** Accepted (2026-11-26)

**Context.** Gated HYPNOS protocols carried a static `disabled_pending_expert_review` label but no
auditable record of what was reviewed, by whom, or against which content. Making an approval toggle
would let a local checkbox bypass scientific governance.

**Decision.** Hash each protocol's canonical JSON with SHA-256 and store immutable review records
against that digest, version, reviewer role, decision, scope, conditions, conflicts, and date.
Expose counts and digest in the catalogue and export. A record is displayed as
`recorded_pending_authorization` and never mutates `authorization` or enables playback. Playback
continues to require a code-level authorization change and, for hypnosis protocols, a new decision.

**Consequences.** Review provenance is auditable and content-bound. The record is a self-declared
local attestation; the software cannot verify credentials, independence, ethics approval, or the
quality of the review, and it does not constitute scientific validation.
### ADR-127 — A second retention form is descriptive, not a reliability estimate

**Status:** Accepted (2026-11-26)

**Context.** One held-out retention score cannot show whether performance is stable across
equivalent stimuli. Calling a retest of the same item “test–retest reliability” would confound
memory for the answers with measurement consistency, and two forms at one occasion cannot estimate
an intraclass correlation at the participant level.

**Decision.** Keep form 1 as the pre-existing primary `objective_score` and offer an optional form 2
from a different seed at the same fixed difficulty. Store both scores, their mean, and absolute
difference under `parallel_form`, labelled a descriptive parallel-form difference. The UI says
explicitly that this is not test–retest reliability, not an ICC, and not transfer evidence.

**Consequences.** Users can inspect form-to-form agreement without changing the historical primary
outcome. A real reliability study still needs repeated occasions, multiple participants, and a
pre-specified model; none of that is created by this feature.
### ADR-128 — Rehearsal difficulty changes scaffolding, not hidden content difficulty

**Status:** Accepted (2026-11-26)

**Context.** The simulator offered one presentation of each scenario. A “difficulty” control that
only changed a label would be theatre; varying character behaviour or outcomes without calibration
would create an unsupported psychological manipulation.

**Decision.** Offer `guided`, `standard`, and `challenging`. The only implemented difference is
whether the stage objective is visible before completion; `challenging` hides it until the
participant reveals it or completes the stage. The session stores the choice and the snapshot
returns an explicit `scaffolding` contract and support note. The UI states that this is a scaffolding
choice, not a validated difficulty manipulation.

**Consequences.** Participants can choose the support they want, and the choice is analysable.
Objective visibility is not a validated manipulation of task difficulty, and it must not be used as
evidence that training intensity or imagery ability changed.
### ADR-130 — Assign only APIT conditions whose procedures exist

**Status:** Accepted (2026-11-26)

**Context.** `apit-v1` balanced five condition labels. In the implementation, every practice stage
generated `scene-recall-v1` at difficulty 0.5 regardless of assignment, the scene remained visible in
both supported and independent reconstruction, and the active control never ran navigation. The
labels therefore implied experimental manipulations that did not exist.

**Decision.** `apit-v2` assigns only three conditions with distinct, testable procedures: fixed
scene presentation at 0.5, adaptive scene difficulty via a documented staircase, and an active
navigation control during practice stages. Baseline, transfer, and retention remain common. Practice
trials now carry `condition`, `difficulty`, and `scaffold_visible`; independent reconstruction
requires hiding the scene before responding. Interactive presentation and scene-free imagery
practice are explicitly listed as not offered and excluded from balanced blocks.

**Consequences.** The design has fewer arms but each arm is real. Any future protocol that adds the
omitted conditions must implement and test their procedures before including them in assignment.
`apit-v1` data, if any existed, cannot be pooled with `apit-v2`.
### ADR-131 — APIT analysis plans are locked locally to the protocol digest

**Status:** Accepted (2026-11-26)

**Context.** APIT had a versioned protocol and an analysis narrative, but nothing prevented an
analyst from changing the primary contrast, missing-data rule, or multiplicity stance after seeing
data. External preregistration is unavailable in this environment.

**Decision.** The protocol exposes a canonical SHA-256 digest. A new
`platform_apit_registrations` table stores one immutable analysis plan per experiment and protocol
version, including the plan digest, protocol digest, and creation time. A changed protocol version or
digest is rejected; duplicate registration is a conflict. Enrollment is not blocked, but `/analysis`
marks an unregistered contrast as exploratory and the export includes every registration.

**Consequences.** This is a local audit lock, not external preregistration or ethics approval. A
determined operator can still delete the database or register after collecting data; the record makes
that visible rather than impossible. Any future external registration must store its identifier and
must not be conflated with this local lock.
### ADR-132 — Protocol version increments when content changes; retention is server-gated

**Status:** Accepted (2026-11-26)

**Context.** A registration is unique per experiment and protocol version but bound to a content
digest. Adding the retention policy changed the digest while the version stayed `apit-v2`, which
would make re-registration impossible and leave old registrations looking current. Separately, the
retention stage could be run immediately, so "delayed retention" was only a label.

**Decision.** Any digest-affecting protocol change increments the version; the retention policy moved
the version to `apit-v2.1`. Retention now requires a completed independent-reconstruction assessment
and at least 24 hours since that assessment; the server returns the due time otherwise. Analysis
reports all protocol versions present and flags mixed-version experiments.

**Consequences.** Old `apit-v2` registrations remain historical and do not authorize `apit-v2.1`
analyses. The 24-hour gate makes same-day retention impossible by design. Externally posted
assessments bypass the timing check and are not independently verified.
### ADR-133 — APIT exports use content digests, not signatures

**Status:** Accepted (2026-11-27)

**Context.** APIT export files are the analysis handoff. Without a digest, accidental edits or
selective post-hoc changes are invisible.

**Decision.** The export includes `export_digest`, computed as SHA-256 over canonical JSON after
removing `export_digest` and the volatile `exported_at`. `/apit/export/manifest` returns the same
digest plus protocol and registration digests. The UI labels this as change detection, not
authorship. No signing key, trusted timestamp, or external custodian exists.

**Consequences.** A digest mismatch proves the content changed after export; a match does not prove
who produced or when. Anyone who rewrites the content can recompute the digest. Signed manifests
remain future work requiring key management.
### ADR-134 — APIT block orders are sealed and persisted

**Status:** Accepted (2026-11-27)

**Context.** ADR-086 derived each block order from the experiment id, protocol version, and block
index. Anyone who knew those values could precompute the assignment sequence, which defeats
allocation concealment even when the condition is hidden until consent.

**Decision.** Protocol `apit-v2.2` generates a system-random arm order when a block opens, persists
it in `platform_apit_block_allocations`, and assigns subsequent positions from the stored order.
Every enrollment records `allocation_method` (`sealed_block_v1` for new records;
`derived_block_v1` for migrated history). Analysis reports both methods and warns when they are
mixed. The protocol digest changes because randomization metadata changed.

**Consequences.** Assignment can no longer be derived from public metadata. The local operator can
still read the database, so this is prediction resistance, not central concealment. No external
custodian or registration exists. Legacy v2.1 enrollments remain readable but must not be pooled
with v2.2 as one randomization sequence without an explicit plan.
### ADR-135 — Authored preparation protocols are immutable and non-clinical

**Status:** Accepted (2026-11-27)

**Context.** The platform could play only three built-in preparation protocols. Users and researchers
need to compose local protocols, but free-form authoring can introduce coercive suggestions or
clinical framing, and mutable protocol text would invalidate session history.

**Decision.** Authors submit a title, purpose, eligibility, limitations, enabled content class, and
one to six steps. The server validates lengths and timing, rejects clinical/hypnosis vocabulary and
the existing coercive-suggestion patterns, and derives a content-addressed ID. The full protocol is
stored as an immutable snapshot with a SHA-256 digest verified on load. Authored protocols use the
same session lifecycle, consent, comfort threshold, pause, and stop controls. Review attestations may
be recorded, but recording one does not change authorization.

**Consequences.** Users can play their own non-clinical sequences without a code change. Typos cannot
be edited in place; a corrected protocol is a new record. The validator is a content filter, not
expert review, and cannot certify safety or efficacy. Clinical and hypnosis classes remain
unavailable regardless of authoring.
### ADR-136 — Export signatures use an explicit local Ed25519 key

**Status:** Accepted (2026-11-27)

**Context.** SHA-256 manifests detect accidental corruption, but a recipient cannot tell whether a
manifest and its digest were edited together. A signature raises integrity assurance, yet the
platform is local-first with no accounts, certificate authority, or trusted timestamp.

**Decision.** Key generation is an explicit local action. The Ed25519 private key is written outside
the database with owner-only permissions where supported and is never returned by the API. Signed
APIT manifests embed the public key, a fingerprint, the signed digest, and a base64 signature over
canonical JSON excluding the signature object. `scripts/verify_signed_export.py` verifies offline.
The UI and docs state that this is not a trusted identity, timestamp, or external registration.

**Consequences.** A recipient can detect post-signing changes given the public key. Losing the key
prevents verifying past signatures but does not damage data. Anyone with filesystem access can
replace the key and sign new files, so signatures are not institutional evidence without an external
trust anchor.
### ADR-137 — APIT interim looks are descriptive, not sequential-testing boundaries

**Status:** Accepted (2026-11-27)

**Context.** Without a planned denominator, an APIT analysis cannot distinguish interim from final
data. Implementing alpha spending or stopping rules without a statistician and independent oversight
would create false assurance.

**Decision.** Registration may record a planned complete sample per primary arm and up to five
strictly increasing looks. Analysis reports the minimum completed primary-arm count, crossed and next
looks, and a maturity label. No p-value, alpha boundary, or stop decision is produced.

**Consequences.** Teams can see whether data are interim or at the planned denominator. Repeated
unadjusted looks remain a risk, documented as RISK-090, until a group-sequential design is adopted.
### ADR-138 - N-of-1 sessions attach only in planned order and remain descriptive

**Status:** Accepted (2026-12-02)

**Context.** Registered N-of-1 designs had no data path. Letting users attach arbitrary sessions to
arbitrary arms would break the pre-registered alternation and invite post-hoc selection. Presenting
a paired difference as an effect would exceed single-person, self-selected data.

**Decision.** A session attaches only to the next empty planned slot, only when owned by the same
pseudonym, complete, and containing answered training trials in the plan's primary dimension. The
stored value is the mean over those trials; baseline and other dimensions are excluded. A session
may appear once per design, and only the latest slot can be detached. After three complete pairs the
API reports pair differences, median, mean, and a fixed-seed percentile bootstrap interval labelled
`descriptive_only`, with warnings about self-selection, adherence, and causal interpretation.

**Consequences.** The fixed A/B sequence survives ordinary user behaviour. Automatic scheduling,
adherence evidence, expectancy control, and delayed-transfer joining remain absent, so the summary
cannot support efficacy or causal claims.
### ADR-139 - APIT export is trial-level but never answer-key bearing

**Status:** Accepted (2026-12-02)

**Context.** Stage aggregates were insufficient to audit item difficulty and response patterns, while
shipping answer keys in a research export risks accidental reuse in later trials.

**Decision.** The APIT bundle adds raw presented items, responses, scores, and timestamps but omits
answer keys, and the trials CSV mirrors those fields with a row count. An optional assessment session
id joins only session structure and follow-up retention summaries; it does not become a condition or
trial-level assignment.

**Consequences.** Researchers can audit scoring inputs and reproduce stage aggregates, but cannot
re-score from the export. Trial-to-session provenance remains a documented gap.
### ADR-140 - Portable exports are encrypted in the browser; the database is not

**Status:** Accepted (2026-12-02)

**Context.** Local SQLite is the source of truth and is not SQLCipher-encrypted. Plain JSON exports
are easy to copy and were unprotected outside the machine. Sending passphrases to the backend would
create a credential path that the local-first architecture does not otherwise need.

**Decision.** The browser derives an AES-256-GCM key from a 12+ character passphrase using
PBKDF2-SHA256 with 600,000 iterations, a random salt and IV, and a versioned associated-data string.
Only the envelope leaves the browser. `scripts/decrypt_export.py` validates the envelope parameters
and decrypts offline. UI and docs distinguish file encryption from database encryption at rest.

**Consequences.** A copied export is confidential without the passphrase, and the passphrase is
never stored. Record contents remain readable in the local SQLite file, backups, and process memory;
full at-rest encryption still requires a database-level solution and key management.
### ADR-141 - APIT trial links are optional, single-valued, and provenance-only

**Status:** Accepted (2026-12-02)

**Context.** Stage assessments could name a platform session, but individual trial rows could not,
weakening audit joins to observations and retention checks.

**Decision.** Store a nullable `session_id` on each APIT trial. The runner may select one session
before a stage starts. An open trial keeps its link, later trials inherit or must match it, and
completing a stage copies the shared link to the assessment. The API rejects unknown or malformed
sessions and mixed links. Exports label the field as an operator-entered provenance link.

**Consequences.** Stage summaries and trial rows can be joined to a session timeline without
changing APIT scoring or condition assignment. The link is not proof that the trial occurred in that
session, is not required, and does not import platform outcomes into the APIT analysis.
### ADR-142 - Release provenance is generated locally and signed only optionally

**Status:** Accepted (2026-12-02)

**Context.** IMAGINA has many local dependencies and no release inventory. A signed artifact could
easily be mistaken for institutional approval or a trusted build.

**Decision.** Provide a CycloneDX 1.5 SBOM generator and a release manifest that records git state,
runtime, project version, claim ceiling, and the SBOM digest. Signing uses the existing local Ed25519
format and is optional. Verification requires the SBOM for digest comparison and reports only local
integrity. Both documents state their coverage limits, and the manifest records that it did not run
the verification gate.

**Consequences.** A release tree can be inventoried and its manifest checked offline. The SBOM omits
Python transitives, vulnerability status, licences, and reproducible-build attestations; the
signature proves no identity or time. Those remain release-engineering work.
### ADR-143 - APIT withdrawal tombstones retain slots without retaining participant IDs

**Status:** Accepted (2026-12-02)

**Context.** Allocating a block position from the live enrollment count let a later participant reuse
the slot of someone who withdrew. Keeping the withdrawn participant's pseudonym in a tombstone
would preserve the slot but retain an identifier after withdrawal.

**Decision.** Store only a random tombstone id, experiment, protocol version, block index, block
position, and withdrawal time. The allocator counts live enrollments plus tombstones. The table
contains no participant id.

**Consequences.** Slot integrity survives withdrawal and pseudonym erase, but the tombstone cannot
identify who withdrew. Any audit that needs that link must use a separate consented record; it must
not be reconstructed from the tombstone.

### ADR-144 - APIT outcome stages use a common fixed difficulty

**Status:** Accepted (2026-12-02)

**Context.** The adaptive staircase was applied to baseline, transfer, and retention, so the arms
were measured on different difficulty scales and the primary contrast was confounded with the
manipulation.

**Decision.** Apply the staircase only to supported and independent practice stages. Baseline,
transfer, and retention use a common fixed difficulty of 0.5. The protocol text advertises only the
administered outcome dimensions.

**Consequences.** The primary contrast is no longer contaminated by arm-specific outcome difficulty.
The adaptive manipulation is now confined to practice, and the design still cannot separate
scaffold persistence from adaptivity.

---

## D-2026-12-04-APIT-INTERVAL: studentized bootstrap for the unadjusted APIT contrast

**Decision.** The unadjusted adaptive-minus-control difference, paired changes, and the
baseline-adjusted contrast use a fixed-seed studentized bootstrap-t interval instead of a percentile
interval. The adjusted interval uses an analytic standard error for the group-intercept model.

**Reason.** At eight per arm the percentile interval excluded zero in 9.0% of 200 null simulations.
Studentizing reduced that to 5.5%. The adjusted contrast moved from 7.5% to 3.0% null rejection,
at the cost of wider intervals and lower detection of a simulated 0.35 effect (76% unadjusted and
84.5% adjusted).

**Boundary.** These are synthetic pipeline checks. They do not establish power for a real study,
model dropout or protocol deviations, or provide human evidence.
