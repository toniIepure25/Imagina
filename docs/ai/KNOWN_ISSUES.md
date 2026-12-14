# KNOWN_ISSUES.md — Risk and Issues Register

---

## RISK-001: Dry EEG Low SNR

**Risk:** Real EEG signals (when introduced in V2) are weak, noisy, and easily contaminated by muscle artifacts, eye blinks, and environmental noise.  
**Impact:** High — proxy metrics derived from noisy EEG would be unreliable, undermining the core value proposition.  
**Mitigation:** Use MNE preprocessing pipeline with artifact detection (ICA, SSP). Require signal quality metrics before accepting data. Start with dry-electrode Muse/OpenBCI which have known SNR limitations — document these clearly.  
**Owner:** TBD  
**Status:** Mitigated in architecture (signal quality checks in feature engine, signal quality warnings in safety monitor) but not yet tested with real hardware.

---

## RISK-002: Artifact Contamination

**Risk:** Eye blinks, jaw clenching, head movement, and muscle tension produce artifacts that look like real EEG bands and could corrupt state estimation.  
**Impact:** Medium — could cause false positives in attention/relaxation proxies, leading to incorrect feedback and curriculum decisions.  
**Mitigation:** Apply ICA-based artifact removal in MNE preprocessing pipeline (V2). Use signal quality metrics to flag contaminated windows.  
**Owner:** TBD  
**Status:** Not yet implemented (V2 scope).

---

## RISK-003: Non-Stationarity Across Days

**Risk:** EEG patterns vary significantly across sessions and days due to electrode placement, skin impedance, fatigue, caffeine, and user state. Cross-session comparisons may be unreliable.  
**Impact:** High — longitudinal progress tracking and curriculum progression may be invalid if baselines drift.  
**Mitigation:** Per-session calibration with quality scores. Normalization metadata stored in calibration profiles. Acknowledge limitation in reports.  
**Owner:** TBD  
**Status:** Partially mitigated (calibration profiles exist in V1). Real EEG will amplify this risk.

---

## RISK-004: Placebo/Confound Risk

**Risk:** Perceived improvements in imagery quality could be due to practice effects, expectation, relaxation from the breathing cues, or simple exposure — not the adaptive feedback loop.  
**Impact:** High for scientific validity — without controlled experiments, we cannot attribute effects to the system.  
**Mitigation:** Include fixed-difficulty control conditions in experiment protocol framework. Conduct formal within-subjects repeated-measures experiments (V3 roadmap). Explicitly state this limitation in documentation.  
**Owner:** TBD  
**Status:** Experiment protocol framework exists in V1 but controlled validation studies are not yet designed or conducted.

---

## RISK-005: Overclaiming Risk

**Risk:** Users, media, or even developers may describe IMAGINA as "mind reading" or "dream decoding." This damages scientific credibility and could attract regulatory scrutiny.  
**Impact:** Critical — could harm the project's reputation, invite regulatory action, and mislead users.  
**Mitigation:** Claims discipline enforced via AGENTS.md, scientific claims policy, visible disclaimers in UI, and a scientific-guardian agent. All code, docs, and UI text must use proxy/estimate language.  
**Owner:** All contributors  
**Status:** Actively mitigated (claims policy in `docs/scientific_claims.md`, disclaimers throughout UI and docs).

---

## RISK-006: Fatigue and Overstimulation Risk

**Risk:** Extended imagery training sessions could cause mental fatigue, eye strain, or in rare cases, dissociation-like experiences or discomfort.  
**Impact:** Medium — user safety risk. Could cause negative experiences that discourage use and raise ethical concerns.  
**Mitigation:** Safety monitor with fatigue >0.80 warnings, 20-minute session limit, dissociation keyword detection, breathing/reset cues, and visible safety disclaimers. Users can stop any session at any time.  
**Owner:** TBD  
**Status:** Mitigated in V1 (safety monitor operational, all checks active). Should be tested with real users.

---

## RISK-007: Privacy Risk with Neural Data

**Risk:** If future versions transmit raw EEG or session data to external services (for AI processing, analytics, or cloud storage), user privacy could be compromised. Neural data is especially sensitive.  
**Impact:** Critical — privacy breach of neural/proxy data could have legal, ethical, and reputational consequences.  
**Mitigation:** Local-first architecture. No external API calls for session or neural data. No authentication or cloud sync. Data export is user-initiated only. Privacy rules enforced via AGENTS.md and security-auditor agent.  
**Owner:** All contributors  
**Status:** Mitigated in architecture (local-first, no cloud). Must be maintained in all future versions.

---

## RISK-008: Latency Risk for Generative Feedback

**Risk:** V3 plans include generative AI post-session summaries. If generative models are run locally, latency could be high. If run via API, privacy is at risk.  
**Impact:** Medium — slow feedback degrades user experience; API calls risk privacy.  
**Mitigation:** Plan for local-only generative models. If external APIs are ever considered, they must use non-sensitive data only and require explicit architecture decision and privacy review.  
**Owner:** TBD  
**Status:** Deferred to V3. No generative AI components exist in V1.

---

## RISK-009: Evaluation Validity Risk

**Risk:** V1 metrics are tested with simulated data and self-report. The evaluation harness validates internal consistency but not real-world validity against validated imagery questionnaires (VVIQ, OSIVQ) or behavioral measures.  
**Impact:** High — all V1 results may be internally consistent but externally invalid.  
**Mitigation:** Validation plan in `docs/scientific_claims.md`. Compare IQI with VVIQ/OSIVQ in future studies. Publish results with full methods and data transparency.  
**Owner:** TBD  
**Status:** Not yet validated. Evaluation harness tests internal consistency only.

---

## RISK-010: Simulated Data Not Equivalent to Real EEG

**Risk:** V1 simulated EEG-like features are deterministic mathematical functions, not real neural data. Results obtained with simulated data do not generalize to real EEG.  
**Impact:** Medium — V1 demos and metrics are illustrative, not scientifically valid as EEG studies.  
**Mitigation:** Clearly label all V1 metrics as "simulated proxy." Do not compare V1 results to published EEG studies. Document limitation prominently.  
**Owner:** TBD  
**Status:** Mitigated through documentation and claims policy. Must remain explicit.

---

## RISK-011: Frontend Test Coverage Gap

**Risk:** Frontend tests exist but are limited in scope — mostly export/import checks and basic timing verification.  
**Impact:** Medium — deeper behavioral tests (consent flow, session abort, safety stop) are still missing.  
**Mitigation:** Vitest infrastructure is in place with 11 passing tests. Playwright end-to-end tests are planned for Merge Gate B.  
**Owner:** TBD  
**Status:** Partially mitigated. Vitest runs in CI. Playwright not yet implemented.

---

## RISK-012: Repomix Compatibility

**Risk:** `repomix.config.json` and `scripts/ai_context.sh` assume repomix is available. If repomix is not installed or the config schema doesn't match the installed version, context snapshots will fail.  
**Impact:** Low — context snapshots are a convenience, not a critical path dependency.  
**Mitigation:** Check for repomix availability in ai_context.sh before running. Document installation step.  
**Owner:** TBD  
**Status:** Mitigated (ai_context.sh checks for repomix binary).

---

## RISK-013: Module-Level Mutable Session State

**Risk:** `_session_states: dict[str, dict]` in `session_stream.py` and `_replay_states` in `replay_service.py` are module-level mutable globals with no cleanup on process restart. Stale state from crashed or leaked sessions could cause incorrect "session already running" errors.  
**Impact:** Low — single-process local deployment makes concurrent access unlikely, and the dict is keyed by session UUID. Stale entries would only persist within a single process lifetime.  
**Mitigation:** Acceptable for single-process local-only V2. If the system ever moves to multi-worker or cloud, replace with a proper distributed state store.  
**Owner:** TBD  
**Status:** Noted in V2.0 review. No action needed for V2.

---

## RISK-014: Calibration Lookup Performs Full Table Scan

**Risk:** `calibration_service.get_calibration(session_id)` iterates all calibration records to find one by session_id. With many sessions, this becomes O(n).  
**Impact:** Low — in local-only use with tens or hundreds of sessions, the scan is negligible.  
**Mitigation:** Add a `session_id` index or a dedicated lookup query when calibration volume grows.  
**Owner:** TBD  
**Status:** Noted in V2.0 review. Acceptable for current scale.

---

## RISK-015: Session Loop Exception Handling Silently Drops Events

**Risk:** In `session_stream.py`, a bare `except Exception: break` during WebSocket emit will silently stop the session loop if any message fails to send. This is by design (client disconnected), but there is no distinction between transient network errors and permanent disconnects.  
**Impact:** Low — the finally block calls `complete_session()` and emits `session_stopped`, so session termination is still recorded.  
**Mitigation:** Added `logging.getLogger().warning()` to the completion failure handler. The emit break is acceptable for V2 (local WebSocket connection is stable).  
**Owner:** TBD  
**Status:** Mitigated with logging. Low risk for local deployment.

---

## RISK-016: pylsl Installation Varies by Platform

**Risk:** pylsl requires liblsl system library which installs differently on Linux, macOS, and Windows. Users may encounter platform-specific installation issues beyond standard pip.  
**Impact:** Medium — LSL integration is optional. Users without pylsl can still use simulated/manual/replay providers.  
**Mitigation:** pylsl is in an optional `[lsl]` dependency group, not mandatory. RealLSLProvider health reports `unavailable` when pylsl is missing. Documentation should include platform-specific installation notes.  
**Owner:** TBD  
**Status:** Mitigated by optional dependency architecture. RealLSLProvider skeleton handles missing pylsl gracefully.

---

## RISK-017: LSL Stream Discovery Is Local-Network, Not Local-Process Only

**Risk:** LSL may discover streams on the local machine or local network depending on configuration. Users should understand that LSL stream names may be visible on the local network segment. This is not an external-internet exposure, but it is broader than local-process-only.  
**Impact:** Low — IMAGINA remains local-first. Stream metadata (name, type, channel count) is the only data exposed via discovery. No raw EEG samples are transmitted.  
**Mitigation:** Health metadata includes `raw_persistence_default=False` and `clinical_use=False`. Future documentation should note: "LSL may discover streams on the local machine or local network depending on configuration."  
**Owner:** TBD  
**Status:** Noted in Phase 2. No raw EEG data is collected or transmitted.

---

## RISK-018: RealLSLProvider.next_window() Raises NotImplementedError

**Risk:** If a frontend or session loop calls `next_window()` on `lsl.real` before Phase 3/4 is implemented, it will crash with `NotImplementedError`. The session loop's current provider resolution defaults to `simulated.default`, so this only occurs if a user explicitly selects `lsl.real`.  
**Impact:** Low — `window_collection_implemented=False` in metadata allows frontend to disable the provider in future UI. Session loop default is `simulated.default`.  
**Mitigation:** Frontend should check `metadata().window_collection_implemented` before enabling provider selection (future Phase 6). Until then, `lsl.real` is visible but not usable.  
**Owner:** TBD  
**Status:** Mitigated by metadata flag and session loop default. Phase 2.5 added guardrails: `session_start_allowed` metadata field, backend REST/WebSocket checks, and frontend provider disable logic. Will be fully resolved when Phase 3 implements window collection.

---

## RISK-019: Simplified DSP Bandpower Proxies Are Not Clinical-Grade

**Risk:** Phase 3A FeatureEngine uses stdlib `math`-based time-domain heuristics (zero-crossing rate, amplitude statistics) to estimate bandpower rather than FFT-based spectral analysis. These proxies are crude approximations of actual EEG bandpower and should not be compared to published EEG studies using proper FFT/wavelet methods.  
**Impact:** Medium — feature estimates may not correlate well with real EEG bandpower as measured by clinical or research-grade tools.  
**Mitigation:** FeatureEngine docstring states: "simplified experimental EEG feature proxies, not clinical-grade EEG analysis." Future phase can add numpy-based FFT for more accurate bandpower.  
**Owner:** TBD  
**Status:** Documented limitation. Acceptable for V2.1 mock-first phase.

---

## RISK-020: LSL Sample Collection Uses Blocking Thread Executor

**Risk:** RealLSLProvider.next_window() uses `asyncio.get_event_loop().run_in_executor()` to call the blocking `pylsl.StreamInlet.pull_sample()` synchronously. This creates thread overhead and may add latency under high load.  
**Impact:** Low for single-session local use. May become noticeable with multiple concurrent sessions or low-latency requirements.  
**Mitigation:** Acceptable for V2.1 single-user deployment. Future: use native async LSL backend or dedicated collector thread with asyncio.Queue buffer.  
**Owner:** TBD  
**Status:** Documented limitation. No action needed for V2.1.

---

## RISK-021: Feedback Conditions Not Wired Into Live Session

**Risk:** Feedback conditions (adaptive, fixed, yoked) are defined in `feedback_conditions.py` but `websocket/session_stream.py` always constructs the original `FeedbackPolicyEngine`. Research conditions cannot be executed in a live session.
**Impact:** High for research — no experiment can run until this is resolved.
**Mitigation:** Merge Gate B implemented unified feedback policy adapters (AdaptiveFeedbackPolicy, FixedResearchFeedbackPolicy, FrozenYokedFeedbackPolicy) and a transport-independent ResearchSessionRuntime. The demo WebSocket loop remains unchanged.
**Owner:** TBD
**Status:** Mitigated for synthetic sessions. Demo WebSocket loop still uses original engine.

---

## RISK-022: Trial Scheduler Is In-Memory Only

**Risk:** `TrialScheduler` stores state in memory, uses wall-clock timestamps, and has no persistence, resume, or abort semantics.
**Impact:** High — session interruption loses trial data; no provenance trail.
**Mitigation:** Merge Gate B implemented persistent state machines with optimistic concurrency (state_version CAS), transition audit tables, and injectable clocks.
**Owner:** TBD
**Status:** Mitigated for research runtime. Legacy trial scheduler unchanged.

---

## RISK-023: Synthetic-Only Validation

**Risk:** Merge Gate B proves engineering execution with synthetic data only. No human behavioral or neural data has been collected or validated.
**Impact:** The system cannot be described as scientifically validated, human-ready, or publication-ready.
**Mitigation:** Explicit synthetic data classification in all records and exports. Disclaimers in UI and export metadata. Governance gates block human data collection by default.
**Owner:** TBD
**Status:** Active — by design.

---

## RISK-024: Export Path Security

**Risk:** The synthetic export API currently uses a configured export root. Path traversal, symlink escape, and overwrite attacks are partially mitigated but not fully hardened.
**Impact:** Medium — local-only deployment limits exposure, but export endpoints should validate paths rigorously.
**Mitigation:** Export root is server-configured. Client cannot specify arbitrary paths. Full hardening (fsync, atomic rename, symlink checks) planned for production readiness.
**Owner:** TBD
**Status:** Partially mitigated — B.1 adds atomic export with temp dir → rename.

---

## RISK-025: Adaptive Session Replay Non-Determinism

**Risk:** Replay-from-manifest is only verified for fixed-condition sessions. Adaptive sessions wrap FeedbackPolicyEngine which uses `utcnow()` internally and may accumulate state.
**Impact:** Medium — adaptive replay may produce hash mismatches that are false negatives.
**Mitigation:** Deterministic clock injection into AdaptiveFeedbackPolicy pending. Fixed and yoked replay verified deterministic.
**Owner:** TBD
**Status:** Active — known limitation.

---

## RISK-026: Docker Smoke Test Availability

**Risk:** Docker smoke test requires Docker daemon; may not be available in all CI environments.
**Impact:** Low — docker-smoke job is manual trigger only (workflow_dispatch).
**Mitigation:** docker-config job validates compose files on every push. Docker smoke is optional evidence.
**Owner:** TBD
**Status:** Accepted — by design.

---

## RISK-027: Playwright E2E Flakiness

**Risk:** Playwright E2E tests require both backend and frontend services running simultaneously. Timing-dependent polling may be flaky in resource-constrained CI.
**Impact:** Low-Medium — false failures in CI may block merges.
**Mitigation:** Generous timeouts (120s), reuseExistingServer, polling with 2s intervals and 60 iterations.
**Owner:** TBD
**Status:** Active — monitoring needed.

---

## RISK-028: Synthetic Cognitive Agent Model Validity

**Risk:** The cognitive agent model generates synthetic responses using mathematical distributions and assumed correlations between constructs. These assumptions may not reflect actual human cognitive architecture.
**Impact:** High — simulation-based power and design recommendations are only as valid as the generative model.
**Mitigation:** Model parameters are transparent and versioned. Multiple adversarial scenarios test robustness. All results are labeled synthetic-only. Human pilot data is required to validate model assumptions.
**Owner:** TBD
**Status:** Active — by design. No human validation performed.

---

## RISK-029: Psychometric Properties Not Established

**Risk:** The objective task battery (feature reconstruction, manipulation, delayed imagery, perceptual control) has no established human psychometric properties (reliability, validity, sensitivity).
**Impact:** High — human response distributions may differ from synthetic model assumptions.
**Mitigation:** Calibration procedure adapts difficulty. Split-half and test-retest reliability are estimated in simulation. Human pilot testing is planned before full study.
**Owner:** TBD
**Status:** Active — synthetic validation only.

---

## RISK-030: Type-I Error Control Under Monte Carlo Uncertainty

**Risk:** With small simulation iteration counts (fast mode: 20 iterations), Monte Carlo SE is large and Type-I error estimates have wide confidence intervals. CI checks use relaxed thresholds to avoid false failures.
**Impact:** Medium — actual Type-I error control can only be established with larger iteration counts (research mode).
**Mitigation:** CI uses fast mode with relaxed bounds. Research mode (1000+ iterations) is available for thorough validation. Monte Carlo SE is always reported alongside point estimates.
**Owner:** TBD
**Status:** Accepted — monitoring needed in research mode.

---

---

## RISK-031: Primary Estimator 100% Fallback

**Risk:** The primary GEE/MixedLM crossover estimator does not converge with the default N=18 design (3-period, full covariate adjustment). All replicates use fallback aggregate estimation, yielding `inference_valid=False` and coverage/power of 0.
**Impact:** Critical — no valid inferential results are produced. Operating characteristics cannot be evaluated for the primary model.
**Mitigation:** Correctly detected and flagged by the campaign calibration checks. Resolution paths: (a) increase sample size, (b) simplify model terms (fewer covariates), (c) use human pilot data to determine appropriate model complexity. Do not weaken fallback detection or use permissive thresholds.
**Owner:** TBD
**Status:** Active — blocking for publication-quality evidence.

---

## RISK-032: Remote CI Execution Pending

**Risk:** CI workflow is defined with all required jobs but remote execution depends on push to GitHub.
**Impact:** Medium — local test passing does not guarantee remote environment compatibility.
**Mitigation:** Push branch and trigger CI. All scientific jobs are defined in `.github/workflows/ci.yml`:
- science-contrast-invariants, science-calibrated-inference
- science-objective-db-transaction, science-api-restart-recovery
- science-replay-failclosed, science-export-persistent
- science-campaign-smoke, science-frontend-e2e
**Owner:** TBD
**Status:** Active — push required.

---

## RISK-033: Multimodal pipelines validated only on synthetic ground truth

**Risk:** ECG/EDA/respiration/fNIRS/EEG pipelines pass tests against generators written in the same package.
**Impact:** High for any physiological interpretation; shared assumptions between generator and detector go unnoticed.
**Mitigation:** Validate on annotated public datasets (PhysioNet ECG/EDA/respiration, public SNIRF data) before use.
**Owner:** TBD
**Status:** Active.

---

## RISK-034: Device adapters untested against real streams

**Risk:** `LSLInletProvider` and `BrainFlowProvider` are written against documented APIs, but pylsl/brainflow are not
installed here; the ADS1299 frame protocol has only been tested with encoded byte streams.
**Impact:** Medium; first hardware contact may surface API/timing issues.
**Mitigation:** Test with an LSL replay outlet and the BrainFlow synthetic board; complete
`docs/hardware_validation_checklist.json` before any human connection.
**Owner:** TBD
**Status:** Active (HARDWARE REQUIRED).

---

## RISK-035: EDA SCR onset bias and near-threshold spurious responses

**Risk:** Zero-phase smoothing biases detected SCR onsets ~0.3 s early; slow tonic drift can yield ~0.01 uS
spurious SCRs.
**Impact:** Low to medium for event-related SCR windows and SCR rate.
**Mitigation:** Event windows are 1-4 s; consider deconvolution (cvxEDA/Ledalab-style) once validated.
**Owner:** TBD
**Status:** Active.

---

## RISK-036: Multimodal sessions are in-memory; command center not inspected in a browser

**Risk:** `/api/multimodal` keeps up to 20 sessions in process memory; the UI was verified by build, typecheck, unit
tests and an HTTP smoke test but not visually in a browser.
**Impact:** Low; restart loses demo sessions; layout issues possible.
**Mitigation:** Persist manifests (SessionStore/SQLite); add a Playwright check for `/multimodal`.
**Owner:** TBD
**Status:** Active.

---

*Last updated: 2026-10-12 — RISK-033..036 multimodal platform*

---

## RISK-037: Studio parser and renderer are bounded approximations

**Risk:** The intention parser covers a finite vocabulary of objects, colours, styles, times, moods, and spatial
relations. Unknown nouns become abstract forms; the procedural renderer is a stylised approximation rather than a
physically accurate world. A correction may therefore be represented differently from what the user pictured.
**Impact:** Medium for product fidelity; none for the claim ceiling, because the scene is explicitly symbolic.
**Mitigation:** Unknown nouns and unsupported requests surface warnings/resolutions; the element inspector exposes
exact attributes and locks; every version is diffable; regenerate is seeded and reversible.
**Owner:** TBD
**Status:** Accepted product limitation. Parser vocabulary and renderer fidelity are follow-up work, not validated
imagery measurement.

---

## RISK-038: Browser verification depends on a system Chrome/Edge

**Risk:** The Playwright package is present but its bundled Chromium is not installed in this environment. The
verification harness therefore launches a locally installed Chrome/Edge. On a machine without either browser, the
end-to-end check cannot run.
**Impact:** Low; backend, unit, typecheck, lint and production-build checks remain independent.
**Mitigation:** `frontend/scripts/verify-animus-ui.cjs` accepts `CHROME_PATH` and probes standard Chrome/Edge paths.
**Status:** Active; harness passed against local Chrome on 2026-10-22 (0 console errors, 0 px mobile overflow).

---

*Last updated: 2026-10-22 - RISK-037..039 ANIMUS Studio and test environment*

---

## RISK-039: pytest temp-directory ACL blocks the default full suite on this host

**Risk:** `pytest`'s default `tmp_path` root (`%LOCALAPPDATA%\Temp\pytest-of-ComputaCenter`) is not writable by
the current account. A plain `pytest app/tests` aborts collection/fixtures with `PermissionError: [WinError 5]`.
**Impact:** Low for product code; it obscures the full-suite signal in this environment.
**Mitigation:** Pass a writable base temp directory, e.g.
`python -m pytest app/tests -q -p no:cacheprovider --basetemp=D:\ComputaCenter\Imagina\.pytest-tmp` with
`TEMP`/`TMP` set to the same path. New Studio persistence/API tests also avoid `tmp_path` by using
`tempfile.mkdtemp`.
**Status:** Active environment issue; targeted Studio (80) and P1 (25) suites pass with the workaround.

---

## RISK-040: Studio serialization assumes a single local process

**Risk:** Per-session mutation serialization uses an in-process `asyncio.Lock`. Two backend processes
pointed at the same SQLite file would not share that lock, so a rare concurrent write could still race.
**Impact:** Low for the shipped local product (one `uvicorn` process, one user); high for any future
multi-process or hosted deployment.
**Mitigation:** Documented as an explicit assumption in ADR-042 and the API contract. SQLite still provides
atomic transactions, strict version inserts, branch-key uniqueness, and `busy_timeout`, so failed races
surface as errors rather than silent corruption. A future hosted mode needs a durable lock or revision
column check.
**Status:** Accepted product limitation; no hosted mode exists.

---

## RISK-041: Browser checks still require a live backend + system Chrome/Edge

**Risk:** The hardening changes add optimistic-concurrency and WebSocket behavior that unit tests can
simulate but not fully exercise without running the local stack and a browser. This environment does not
run servers or installs on request.
**Impact:** Medium; a transport regression could survive static review even with unit/contract tests.
**Mitigation:** `frontend/scripts/verify-animus-ui.cjs` already drives the real loop; it now also checks
candidate persistence after reload, confirmed world deletion, the typed missing-studio state, and schema
v017. The backend suites cover WS ordering/overflow/error mapping, migration repair, concurrent expected
versions, redo restart, and corrupt-state decoding.
**Status:** Verification deferred by explicit instruction; do not report the hardening as runtime-verified.

---

## RISK-042: `synchronous=FULL` makes local commits slower than the previous connection default

**Risk:** Durable SQLite mode forces an fsync per commit; the UI may feel slower on slow disks.
**Impact:** Low; commits are small and local, and correctness/recovery is the priority.
**Mitigation:** The mode is explicit on every connection, documented in architecture and ADR-044, and
covered by a diagnostics test. It can be revisited only as a deliberate product tradeoff.
**Status:** Accepted.

---

## RISK-043: A custom hostname needs an explicit Host allowlist

**Risk:** The local API rejects unknown `Host` headers. A user who exposes the backend through a custom
hostname, reverse proxy, or container network name must set `ALLOWED_HOSTS`; otherwise requests return 400.
**Impact:** Medium for custom deployments; intended for the default loopback product.
**Mitigation:** `ALLOWED_HOSTS` is environment-configurable, documented in the README/architecture, and the
Docker network name `backend` is included in the default list. Public exposure still requires authentication,
which is deliberately out of scope.
**Status:** Accepted; do not widen the allowlist without an explicit deployment decision.

---

## RISK-044: A migration can be blocked by backup disk space or permissions

**Risk:** Before a non-empty database is upgraded, the runner writes a full `VACUUM INTO` copy under
`<db_dir>/backups/`, verifies it with `PRAGMA quick_check`, and retains five backups. If the disk is full,
the directory is read-only, or the copy fails verification, migration aborts and the backend does not start
with a partially upgraded database.
**Impact:** Medium for startup availability on a full or read-only disk; intended for data safety.
**Mitigation:** The failure is explicit and logged, the destination is unique per attempt, a failed partial
file is removed, old backups are pruned to five, and empty/new databases skip the copy. Operators can move
or delete backups manually; nothing is uploaded.
**Status:** Accepted fail-closed tradeoff; no automatic remote backup exists.

---

## RISK-045: Event gaps are repaired by a full snapshot, not partial replay

**Risk:** The live channel now tags events with durable `seq` and the client refreshes on a gap or overflow.
The refresh is a full snapshot; a very large scene or history can make recovery slower than a delta replay.
The event cursor exists for audit but the product does not stream a bounded catch-up log.
**Impact:** Low for local scene sizes; a future very large history could make reconnect recovery expensive.
**Mitigation:** Debounce normal events, refresh immediately on a detected gap, cap the bus backlog with an
explicit `resync_required`, and keep the durable cursor available for diagnostics. A delta protocol would
be a deliberate contract change.
**Status:** Accepted; full-snapshot recovery is the current product boundary.

---

## RISK-046: The behavioural profile can be mistaken for a validated or clinical instrument

**Risk:** Five task estimates and a Brier score look psychometric. A user, journalist, or collaborator may
treat them as a diagnosis, an "imagery IQ", or evidence of improvement, especially if a number rises.
**Impact:** High for scientific credibility and user wellbeing; a low estimate could be read as a deficit.
**Mitigation:** `behavioral_profile = EXPERIMENTAL`, `clinical_use = DISABLED`, no composite, minimum `n`
before display, uncertainty and limitations on every profile payload, and claim-guard copy. Aphantasia is
described as a variation, not a deficit. Validation is a separate preregistered study
(`VALIDATION_PROTOCOL.md`), not an assertion.
**Status:** Actively mitigated in payload, UI, and docs; not yet tested with participants.

---

## RISK-047: Task simplifications and renderer/device confounds limit construct validity

**Risk:** `spatial_view` is a multiple-choice view inference rather than a continuous mental-rotation task;
`control_choice` is a selection task, not direct manipulation; `candidate_discrimination` changes one or
more visible attributes. Renderer, display, input latency, and preview duration may influence scores.
**Impact:** Medium to high for interpretation; the instrument measures task performance, not the named
construct in general.
**Mitigation:** Name the tasks as behavioural proxies, document the simplifications in
`MEASUREMENT_MODEL.md`, log latency, keep preview duration in the task payload, and require an independent
validation study before any construct or group claim. Do not compare people or publish norms.
**Status:** Open; inherent to Phase A. A continuous manipulation task and counterbalanced renderer study
are future work.

---

## RISK-048: Reconstruction scores can be mistaken for a validated or neural measure

**Risk:** A token bank and a spatial board look like an objective reconstruction of the user's imagery. Object
F1 and position error may be read as "how much you imagined", a diagnosis, or a neural decode.
**Impact:** High for scientific credibility and user wellbeing, especially for aphantasic users.
**Mitigation:** `recon-v1` is labelled experimental; object and spatial scores stay separate; the error
signature is descriptive; the capability envelope keeps `neural_reconstruction = UNAUTHORIZED` and
`clinical_use = DISABLED`; copy names the task as behavioural. Validation is a preregistered study, not an
assertion.
**Status:** Actively mitigated in payload, UI, and docs; no participant validation yet.

---

## RISK-049: Local target leakage and device confounds limit reconstruction validity

**Risk:** The target scene remains in the local session snapshot; a determined user can inspect client state.
Token composition, decoy plausibility, preview duration, display size, input device, and grid tolerance can
change scores. A low score may reflect the interface rather than memory.
**Impact:** Medium to high for interpretation; the instrument is not secure and not device-invariant.
**Mitigation:** Hide the scene during the question, do not publish target flags or positions before
submission, log latency, keep preview duration in the payload, version the scoring as `recon-v1`, and
document the limitations. Do not use for high-stakes, clinical, or comparative decisions. A future study
must counterbalance token order and estimate device effects.
**Status:** Open; inherent to a local self-use instrument.

---

## RISK-050: A posterior reconstruction can be mistaken for a neural or objective image

**Risk:** A probability bar labelled "object presence" may be read as a picture of what the user imagined,
as an objective imagery measure, or as a neural decode. Calibration and entropy may be collapsed into a
single "imagination score" in external summaries.
**Impact:** High for scientific credibility and user wellbeing, especially for aphantasic users.
**Mitigation:** `eri-v1` is labelled experimental; object/spatial accuracy, Brier, coverage, abstention, and
entropy stay separate; the probe payload never exposes the hidden answer; copy says "behavioural posterior,
not a picture"; the capability envelope keeps `neural_reconstruction = UNAUTHORIZED` and
`clinical_use = DISABLED`; no composite is computed.
**Status:** Actively mitigated in payload, UI, and docs; no participant validation yet.

---

## RISK-051: The Beta response model and local scene snapshot limit interview validity

**Risk:** The `Beta(1, 1)` update assumes the reported confidence is a likelihood and that trials are
exchangeable. Confidence can be strategic, fatigue-sensitive, or misunderstood. The hidden symbolic scene
also remains in the local session snapshot, so this is not a secure assessment. Probe composition and form
order can change difficulty.
**Impact:** Medium to high for interpretation; the instrument is not device-invariant or secure.
**Mitigation:** Document the response model in `EPISTEMIC_INTERVIEW_SPEC.md`, report coverage and
overconfidence separately, label the simulation `simulation_only`, keep the source version pinned with
`expected_version_id`, and do not use for high-stakes, clinical, or comparative decisions. A preregistered
study must test calibration fit, form effects, and test–retest reliability.
**Status:** Open; inherent to a local self-use instrument and a stated response model.

---

## RISK-052: A contrast threshold can be mistaken for imagery strength or a universal limit

**Risk:** A lower "threshold" may be read as stronger imagery, a visual-cortex limit, or a stable trait.
The value is normalized within one scene, depends on the renderer, display, camera, feature type, and
staircase, and is not comparable across scenes or people. Side bias or abstention may be framed as failure.
**Impact:** High for scientific credibility and for aphantasic users.
**Mitigation:** `contrast-v1`/`sdt-v1` are labelled experimental; d′, threshold, side bias, Brier, and
coverage stay separate; thresholds are withheld when sparse or marked when censored; the UI says
"within-scene units, not imagery strength"; the capability envelope keeps
`neural_reconstruction = UNAUTHORIZED` and `clinical_use = DISABLED`; no composite or norm is computed.
**Status:** Actively mitigated in payload, UI, and docs; no human validation or device-invariance study yet.

---

## RISK-053: Test–retest reliability is usually unidentifiable with two feature types

**Risk:** The observatory aligns thresholds by feature. With only `spatial_position` and `object_color`,
there are fewer than the three aligned features required for Pearson r, so the panel usually reports
`insufficient`. A developer or user may treat this as a bug and force a coefficient, or overinterpret a
single occasion.
**Impact:** Medium for interpretation; a forced r with two points would be misleading.
**Mitigation:** Return `insufficient` with a reason, show occasion-level descriptive change instead, require
at least three aligned features before r/SEM/MDC95, and document the limitation in `OBSERVATORY_SPEC.md`.
Adding feature types or occasions is the correct fix, not lowering the threshold.
**Status:** Open by design; needs more feature types or occasions before a reliability claim is possible.

---

## RISK-054: A generated skybox can be mistaken for reconstructed imagery

**Risk:** Once a diffusion worker exists, a realistic environment texture may be read as what the person imagined,
as neural decoding, or as a validated improvement. The hybrid bundle keeps geometry symbolic, but the skybox alone
can dominate perception.
**Impact:** High for scientific credibility and for vulnerable users.
**Mitigation:** The lane is disabled by default and fails closed; consent names the exact payload; the stage badges
`local procedural` vs `diffusion skybox`; provenance names the model slot/hash/seed and states that geometry,
collision, and navigation stay local; the claim ceiling remains `L1_BEHAVIORAL_ASSISTED`; `imagine.diffusion` records
what it cannot show; the worker contract forbids raw signals and participant ids.
**Status:** Mitigated in contract, UI, and docs; no worker has been attached or evaluated, and no human study has
tested whether the skybox helps or misleads.

---

## RISK-055: A convincing procedural world can be mistaken for generated or remembered imagery

**Risk:** Lumen layers, bloom, architecture, and preset thumbnails can look more authored than a keyword demo. A person
may read the result as a generated image, a reconstruction of what they imagined, or evidence that the signal vector
carries semantic content.
**Impact:** High for scientific credibility, authorship, and the meaning of the signal controls.
**Mitigation:** `metadata.world` records prompt/archetype/style provenance; every entity carries a semantic source and
layer; the scene-read panel says the composition is symbolic and not generated imagery; signals are documented as a
perceptual budget only; presets are labelled local starters; the diffusion lane remains blocked; `/science` records
the local-composition claim with its boundary; no image model or neural decoder is loaded.
**Status:** Mitigated in UI, metadata, tests, and docs; no comprehension study has measured whether people read the
boundary correctly.

---

## RISK-056: Stage 0D theory signatures can be mistaken for human model evidence

**Risk:** The five-model signature tournament uses hand-set design signatures and a nearest-signature
classifier. A high balanced accuracy could be read as evidence that `crt_meta_eig` is the true human
model, or that the models are identifiable in real data. Neither follows. The specificity control also
uses a fixed test sequence, so it isolates prediction content but does not test active selection.
**Impact:** High for theoretical overclaiming.
**Mitigation:** Every artifact and doc calls the tournament a signature-separability analysis, not model
recovery or model validation. Human model comparison remains a Stage 1 analysis with held-out
participants. Active selection is estimated separately against random-passive exposure. The claim
ceiling is unchanged, and no claim is linked to the Stage 0D gates.
**Status:** Mitigated in code notes, docs, and registry language; the human comparison has not been run.

---

## RISK-057: Oracle prediction and prediction/outcome double counting inflated CRT results

**Risk:** The Stage 0C/0D simulator predicted outcomes from the true source and then counted the
prediction as an independent source likelihood. This can inflate prediction accuracy, source accuracy,
and the diagnostic-specificity contrast. A reader could mistake the resulting PASS for human evidence.
**Impact:** High for construct validity and for any claim based on Stage 0C/0D.
**Mitigation:** Stage 0E replaces oracle prediction with a belief-based posterior-predictive readout and
uses outcome-only source updating. The oracle path is retained only as a benchmark; `oracle_inflation`
is reported (0.101). The Stage 0D specificity gate is superseded by a belief-based audit and downgraded
to `LIMITED`; the historical artifact is preserved. New code defaults to `prediction_source="belief"` and
`source_update="outcome"`. Tests replay the observed outcomes to verify that the final posterior equals
the outcome-only posterior. The dual-prediction and policy gates are also `LIMITED`.
**Status:** Mitigated in code, tests, registry, and docs; the repaired model still requires human
calibration and full hierarchical SBC.

---

## RISK-058: Conditional recovery could be mistaken for full hierarchical validation

**Risk:** The Stage 0E recovery gate fixes `d`, guessing, and response bias, covers only `M0` versus `M2`,
and uses a uniform `pi` prior. A PASS could be over-read as full hierarchical SBC or human validation.
**Impact:** Medium for claim discipline; high if it is used to justify a human study prematurely.
**Mitigation:** The artifact note, protocol, ADR-072, and gate note state the conditional scope explicitly.
The recovery audit is opt-in (`--recovery`) so the fast verification path does not imply it was rerun.
Full hierarchical SBC, joint recovery with free nuisance parameters, and `M3`/`M4` recovery remain
required before a human-factors pilot.
**Status:** Documented; not a substitute for human calibration.

---

## RISK-059: Stage 0F could treat a design audit as human evidence

**Risk:** The Stage 0F protocol audit, design-power grid, and distortion assay are simulations. A
reader could mistake `CRT_STAGE0F_PROTOCOL_PASS` or `CRT_STAGE0F_DISTORTION_PASS` for evidence that the
task works in humans.
**Impact:** High for claim discipline and for the counterfactual label.
**Mitigation:** All artifacts carry a `note` stating simulation-only status; the registration package is
`BLOCKED`; the design-power gate is `LIMITED` because N=240 is underpowered for d=0.20. The distortion
artifact separates the `b_pi=0` readout null from the `b_pi=0.4` model-predicted bias channel. The
endpoint SBC covers the Stage 1D paired false-seen contrast, not the trial-level CRT source model; the
artifact `scope` field says so. Stage 1D is the human test. No “revolutionary”, “first”, priority,
clinical, decoding, or measurement claim is permitted.
**Status:** Documented and gated; human collection remains blocked.

---

## RISK-060: Trial-level readout model could be mistaken for the full CRT POMDP

**Risk:** `analysis/crt/trial_model.py` fits participant random effects and condition effects on
prediction/source outcomes, but it is not the full source-monitoring posterior or the meta-EIG policy.
Its SBC PASS could be over-read as full CRT validation.
**Impact:** High if used to justify registration without the full joint model.
**Mitigation:** Every artifact carries the scope string
`trial_level_hierarchical_readout_not_full_crt_pomdp`; the theory document, Stage 0G protocol, ADR-074,
and test names say “readout”. The recovery artifact records
`selection_status=post_hoc_after_full_set_review`; its 0.90 M0/M2/M4 result is a conditional pass, so
the gate is `LIMITED`, not `PASS`. The registration package remains `BLOCKED` until a pre-specified
full-set or full joint POMDP SBC, calibration, independent review, and ethics pass.
**Status:** Documented; model is a validation step, not a substitute.

---

## RISK-061: Stage 0H design and full-model gates are REVIEW, not validation

**Risk:** The Stage 0H package implements M6/M7 and a joint latent-source model, but the design
optimization (best minimum pairwise accuracy 0.625) and the small full-model screening run (SBC
coverage 0.75; recovery balanced accuracy 0.60) are `REVIEW`. A reader could mistake implementation
for empirical support.
**Impact:** High for claim discipline and for any recruitment decision.
**Mitigation:** The artifacts record the exact configs (four SBC draws, one recovery replicate,
N=6/T=20), the stage protocol states the deviation from the planned 1,000 draws, and the readiness
artifact is `BLOCKED`. The correct next step is model/design revision or a narrower claim, not human
data. No "revolutionary", "first", priority, clinical, decoding, or measurement claim is permitted.
**Status:** Documented and gated; human collection remains blocked.

---

## RISK-062: Stage 0I quick screening is not target-scale identifiability

**Risk:** The `CRT_STAGE0I_*` artifacts currently in `results/crt/` were generated with `--quick`:
small N/T, subsets of the confirmatory model set, one policy replicate, and no NumPyro backend. Their
`REVIEW`/`LIMITED` statuses are honest code-path checks, not the target-scale N=480/T=240 result. A
reader could misread the source-audit PASS or a subset design PASS as evidence that the design works.
**Impact:** High for claim discipline and for any decision to proceed to registration.
**Mitigation:** The artifact configs and the Stage 0I protocol state “quick screening”; the design and
identifiability modules require the full confirmatory set for PASS; the readiness artifact is
`BLOCKED`; no claim is upgraded. Target-scale SBC/recovery, NumPyro, calibration, independent review,
adversarial agreement, registration, and ethics remain blockers.
**Status:** Documented and gated; human collection remains blocked.

---

## RISK-063: Policy “SBC” is a discrete rank calibration, not parameter SBC

**Risk:** `CRT_STAGE0I_POLICY_SBC.json` records `sbc_type=discrete_policy_model_rank_not_continuous_parameter_sbc`.
It can be mistaken for continuous-parameter simulation-based calibration.
**Impact:** Medium–high if cited as posterior calibration.
**Mitigation:** The field name, artifact note, Stage 0I protocol, gate note, and tests all label it a
discrete policy-model rank calibration. Full continuous-parameter SBC remains a target-scale blocker.
**Status:** Documented and gated.

---

## RISK-064: Target design projection is not a target-scale fit

**Risk:** `CRT_STAGE0I_TARGET_DESIGN_PROJECTION.json` projects pilot BIC separation to N=432/T=240
with a normal approximation. It can be mistaken for a target-scale fit or SBC result, and the pilot
sample is small.
**Impact:** High for any claim that the target design is identified or adequately powered.
**Mitigation:** Scope and note say `target_scale_bic_projection_not_target_fit_or_human_evidence`; the
gate maps both PASS and REVIEW to `LIMITED`; the package still lists “target-scale N=432/T=240 full
fit and SBC not run” as a blocker. The target-scale fit remains required.
**Status:** Documented and gated; human collection remains blocked.

---

## RISK-065: Target readout screen is single-replicate and still fails to separate M0

**Risk:** The v0.7.1 N=432/T=240 readout screen with the combined manipulation recovers M7 at 1.00,
but M0 is misclassified as M6 in one replicate; minimum pairwise accuracy is still 0.50. This could be
read as evidence that the trial design is adequate or that the full model is unidentifiable.
**Impact:** High for design claims and for any decision to proceed to registration.
**Mitigation:** Scope says `target_scale_hierarchical_readout_design_not_full_model_or_human_evidence`;
the config records `n_replicates=1` and `max_iter=80`; the gate maps both outcomes to `LIMITED`; the
protocol records M0 misrecovery and the absence of a target-scale full-model/NUTS run. A
multi-replicate full joint-model design and NUTS SBC remain required.
**Status:** Open; readout artifact and gate recorded, decision `REVIEW`.

---

## RISK-066: Stage 0J recovery is BIC-based, not NUTS marginal likelihood

**Risk:** `CRT_STAGE0J_TARGET_SCALE.json` combines NUTS SBC with BIC recovery. It can be described as a
full NUTS recovery package even though the recovery arm is not a NUTS marginal-likelihood comparison.
**Impact:** High for methods-paper claims and for any statement that the target design is fully
identified.
**Mitigation:** The artifact limitations, Stage 0J protocol, gate note, and manuscript skeleton state
the BIC limitation explicitly. A NUTS recovery implementation remains required for a stronger claim.
**Status:** Open; artifact is `BLOCKED` until compute is available.

---

## RISK-067: Release compose fix is not locally validated

**Risk:** `docker-compose.release.yml` now passes `IMAGINA_EXTRAS="[science]"`, but Docker is unavailable
in this environment, so the image was not built or health-checked locally.
**Impact:** Medium; CI release jobs must confirm the fix.
**Mitigation:** The value matches `Dockerfile.release` and the CI release job; the release checklist
requires a health check. Do not claim the release is verified until CI passes.
**Status:** Fixed in source; verification pending.

---

## RISK-068: Public surface lacks automated accessibility and real customer discovery

**Risk:** The new landing has a Playwright smoke test and, since Round 35, a computed-contrast gate
over 11 platform pages in three browsers, but no axe/WCAG gate or screen-reader pass. The business
workspace has a discovery protocol but zero interviews, LOIs, or pilots.
**Impact:** Medium for funding due diligence; high if the deck implies traction or accessibility
conformance that does not exist.
**Mitigation:** `docs/phase2/BROWSER_VALIDATION.md` records 34 contrast checks with zero failures;
`docs/operations/ACCESSIBILITY.md` and `business/CUSTOMER_DISCOVERY.md` state the remaining gaps.
The deck and one-pager say pre-traction. Add axe and interview records before claiming otherwise.
**Status:** Open.

---

## RISK-069: Session status can say "completed" while a follow-up is still scheduled

**Risk:** In the platform session lifecycle, advancing past reflection marks the session `completed`
while `phase=followup` and the retention follow-up remains `scheduled`. A user or researcher may read
"completed" as "all evidence collected" when a delayed check is still open.
**Impact:** Medium — misstates the evidence state and could inflate perceived completion in any future
analysis.
**Mitigation:** Fixed. The session stays `active` while the follow-up is `scheduled` and becomes
`completed` with a `completed_at` timestamp only when the follow-up is completed. Regression tests
cover the transition and the final status.
**Owner:** Platform engineering.
**Status:** Closed 2026-11-25; verified by `test_flagship_flow_persists_all_phases`.

---

## RISK-070: Non-clinical preparation has no expert content review

**Risk:** HYPNOS contains three enabled non-clinical protocols written in code. No clinician or
hypnosis expert has reviewed wording, contraindications, or stop instructions. Experimental and
clinical protocols are disabled, but the enabled set is still unreviewed.
**Impact:** High for user safety and regulatory positioning if the product is presented as
therapeutic or if a vulnerable user encounters it.
**Mitigation:** Consent gate, visible stop control, "not hypnosis / not treatment" language, and
disabled experimental protocols. `docs/platform/ROADMAP.md` P1 requires an expert-review workflow
before any new protocol is enabled.
**Owner:** TBD (needs named expert).
**Status:** Open; no review exists.

---

## RISK-071: No platform encryption or multi-user isolation

**Risk:** Platform data is local SQLite with encryption-at-rest beyond the filesystem absent and no
multi-user separation. A shared machine exposes all local sessions.
**Impact:** Medium privacy risk; blocks clinician handoff and research data-management claims.
**Mitigation:** Local-only architecture, no telemetry, no external generation. Sessions can be
exported as versioned JSON (answer keys omitted) or as an AES-256-GCM/PBKDF2 encrypted envelope,
deleted with cascading removal, and verified offline. The SQLite database and its filesystem backups
remain unencrypted, and there is no multi-user isolation.
**Owner:** Platform engineering.
**Status:** Partially mitigated 2026-12-02 (portable export encryption); database-at-rest encryption
and multi-user isolation remain open (P1).

---

## RISK-072: Verification screenshots were not visually reviewed

**Risk:** The Playwright run asserted content, zero console errors, and completion, and captured
screenshots. No image-capable reviewer inspected the PNGs in this session, so visual hierarchy,
contrast, and overlap are not independently verified.
**Impact:** Low for functional correctness; medium for launch-quality design claims.
**Mitigation:** TypeScript/build/ESLint and DOM assertions passed; screenshots are available for human
review in `docs/platform/assets/`. Do not claim a visual design review until someone performs one.
**Owner:** Product design.
**Status:** Open.

---

## RISK-073: APIT capture previously had no in-product runner

**Risk:** The APIT protocol, balanced enrollment, assessment validation, and export existed, but
`/platform/research` did not capture assessment scores from a real task session. A manual score box
would have invented evidence.
**Impact:** Resolved for the local slice; the remaining limitation is that no participants have been
enrolled and no effect estimate exists.
**Mitigation:** Added migration v024 and a three-trial server-scored stage runner. The answer key
stays server-side, the page accepts only task responses, and the aggregate assessment records trial
identifiers.
**Owner:** Research engineering.
**Status:** Closed 2026-11-25; E2E covers a transfer stage end to end.

---

## RISK-074: Accessibility verified automatically, not by assistive-technology users

**Risk:** The platform now has one main landmark and h1 per audited page, a skip link, focus
management on phase changes, live regions, named intervals, and reduced-motion CSS. The smoke test
checks accessible names and markup, but no screen-reader, switch-access, or low-vision user has
tested the flow, and contrast has not been measured independently.
**Impact:** Medium for an accessibility claim; low for functional correctness.
**Mitigation:** Automated check (`npm run test:a11y`) covers home, research, and session pages.
Do not claim accessibility conformance until an independent AT review is performed.
**Owner:** Product design / frontend.
**Status:** Open for independent audit; automated baseline passing.

---

## RISK-075: Global erase has no undo or pre-delete backup

**Risk:** `/platform/settings` deletes all `platform_*` records after an exact confirmation phrase.
The action is immediate and irreversible; the UI recommends export first but does not force a
backup. Legacy ANIMUS/research tables are outside its scope by design.
**Impact:** High if triggered accidentally, though the phrase requirement and local-only data limit
exposure.
**Mitigation:** Exact phrase, clear scope text, and a full export control on the same page. Backend
tests verify the phrase gate and cascade. A future version should write an export snapshot before
deletion.
**Owner:** Platform engineering.
**Status:** Open; documented.

---

## RISK-076: Audit digest is a checksum, not a signature

**Risk:** The session audit endpoint returns a SHA-256 digest over local event rows. It detects
accidental or post-hoc row changes only if the digest was recorded elsewhere; it is not a digital
signature, has no trusted timestamp, and cannot prove who created the record.
**Impact:** Medium for evidentiary use; low for product transparency.
**Mitigation:** The API and UI state this explicitly. The ordered event list and contiguity check
remain useful for reconstruction. Signed exports remain roadmap work.
**Owner:** Platform engineering.
**Status:** Open by design; claim boundary documented.

---

## RISK-077: Device narration was not audibly reviewed

**Risk:** Preparation steps can be read with the browser Web Speech API. Voices differ by platform,
may be absent, and pronunciation/pace were not audibly reviewed in this environment. The feature is
optional and does not upload text, but it is not a validated narration delivery.
**Impact:** Low for safety, medium for experience quality and accessibility.
**Mitigation:** No autoplay; explicit controls including stop; text always visible; unsupported
browsers hide the player. No clinical or hypnotic claim is attached.
**Owner:** Frontend / HYPNOS.
**Status:** Open for independent listening and voice review.

---

## RISK-078: Authored scenarios are not identity-isolated or expert-reviewed

**Risk:** User-authored scenarios are keyed by a self-declared local pseudonym. There is no
authentication, so anyone with local database access or the same pseudonym can list them. Content is
not clinically or editorially reviewed and is not scientific evidence.
**Impact:** Low in a single-user local install; would be high in any multi-user deployment.
**Mitigation:** Scenarios are labelled `user_authored` and simulations; the UI states they are not
evidence; the global erase removes them; no remote sync exists.
**Owner:** Platform / security.
**Status:** Open; must be resolved before multi-user or hosted use.

---

*Last updated: 2026-11-25 - RISK-069 and RISK-073 closed; RISK-071 partially mitigated; RISK-074
accessibility baseline added; RISK-075 global erase scope documented; RISK-076 audit digest boundary
added; RISK-077 narration review added; RISK-078 scenario identity boundary added*

*Prior update: 2026-11-17 - RISK-066/067/068 Stage 0J recovery scope, release compose not locally
validated, and public-surface accessibility/customer-discovery gaps*

*Prior update: 2026-11-15 - RISK-065 combined-candidate single-replicate readout; RISK-062/063/064
remain current*

*Prior update: 2026-10-25 - RISK-050 epistemic overclaiming, RISK-051 Beta/local-scene validity,
RISK-052 threshold overclaiming, RISK-053 feature-level reliability limits, RISK-054 generated-skybox
overclaiming*

## RISK-079: APIT expectancy is a single unvalidated item

**Risk:** Expectancy is measured with one 1–7 rating. Export and analysis now show it, and per-arm
baseline/expectancy means expose imbalance, but the item is not validated and the exploratory effect
estimate is not adjusted for it. Readers may over-interpret balance as confounding control.

**Mitigation:** Analysis notes and the UI state that expectancy is unvalidated and descriptive, arms
with missing expectancy show a smaller `expectancy_n`, and the effect still requires three transfer
scores per primary arm and is labelled non-causal. A covariate model requires a prespecified plan and
a larger sample.
---

## RISK-080: Protocol review attestations are unverified declarations

**Status:** Open · **Owner:** scientific governance

Review records are written locally and bind a reviewer id/role and scope to a protocol content
digest. The software does not authenticate the reviewer, verify credentials or independence, check
conflicts, confirm ethics approval, or assess review quality. A recorded `approved_with_scope`
decision therefore means only that someone entered that attestation; it is displayed as
`recorded_pending_authorization` and cannot enable playback.

**Mitigation:** authorization stays a code-level gate; UI copy says recording never enables a
protocol; exports label records as local attestations. A real deployment needs an organizational
identity and approval workflow outside this repository.
---

## RISK-081: Parallel retention forms are not a reliability study

**Status:** Open · **Owner:** HYPERION measurement

The optional second retention form uses a different scene at the same nominal difficulty. The two
scores and their absolute difference describe agreement at one occasion only. They do not estimate
test–retest reliability, internal consistency, an intraclass correlation, or measurement error, and
the two generated scenes may differ in effective difficulty. A single participant cannot support a
reliability coefficient.

**Mitigation:** the payload and UI label the metric descriptive; the primary score remains form 1;
no progress or claim is derived from the difference. A reliability study would require repeated
occasions, a participant sample, and a pre-specified analysis.
---

## RISK-082: “Challenging” rehearsal hides a hint but is not a validated difficulty level

**Status:** Open · **Owner:** EIDOLON product

The three rehearsal settings differ only in whether the stage objective is visible before
completion. They do not change scenario content, character behaviour, timing, or outcome difficulty,
and no calibration study supports calling one level harder. Participants may also reveal the
objective at any time, so adherence is self-directed.

**Mitigation:** the API and UI describe the setting as scaffolding, store it for analysis, and avoid
difficulty or ability claims. A real difficulty manipulation would need independent calibration and
outcome measurement.
---

## RISK-083: APIT omits two planned conditions and has no executed study

**Status:** Open · **Owner:** APIT research

`apit-v2` assigns only fixed, adaptive, and active-control conditions. Interactive external
presentation and scene-free imagery practice are not implemented; the protocol lists them as not
offered and excludes them from blocks. The remaining arms still have no participants, no
preregistration, no power analysis, and no completed retention data.

**Mitigation:** the protocol, UI, export, and tests all state the three implemented conditions and
the unimplemented ones. No effect, superiority, or mechanism claim is made. Adding either condition
requires a protocol revision, implementation, and tests before assignment.
### RISK-084: APIT registration is local and does not block enrollment

**Status:** Open · **Owner:** APIT research

The pre-analysis lock is stored in the same local SQLite database it governs. It is immutable through
the API, but a local operator can delete or replace the database. Enrollment and analysis remain
available without a lock; the analysis response labels such a contrast exploratory. There is no
external timestamp, signature, or third-party preregistration identifier.

**Mitigation:** the protocol digest, plan digest, creation time, and registration list are exported;
the UI and docs call the lock local, not external. Confirmatory use requires an external registry and
an independent custodian, neither of which exists here.
### RISK-085: externally posted APIT retention timing is unverified

**Status:** Open · **Owner:** APIT research

The trial runner enforces a 24-hour minimum delay before retention. The direct assessment endpoint
accepts externally captured retention rows and cannot verify when they were collected, so a caller
can submit a retention assessment immediately. Mixed protocol versions are reported by analysis but
not automatically excluded.

**Mitigation:** the export includes protocol versions and timestamps; the UI and APIT docs state the
limitation. Confirmatory retention analysis should use only trial-runner data with an audit trail,
or an external capture system with its own timestamp evidence.
### RISK-086: APIT content digest is not a signature

**Status:** Open · **Owner:** APIT research

`export_digest` and the manifest detect accidental or naive post-hoc changes. They are unkeyed
SHA-256 values: anyone who edits the JSON can recompute the digest, and no trusted timestamp or
identity is bound to the file.

**Mitigation:** docs and UI state the limitation. A signed manifest and an external custodian are
required before treating the digest as evidence of authorship or timing.
### RISK-087: APIT recovery check is not a power analysis

**Status:** Open · **Owner:** APIT research

`/apit/model-recovery` uses a simple independent-participant generator with normal residuals and no
task measurement model. Good coverage under those assumptions says the estimator and bootstrap are
wired correctly; it says nothing about power for a real study, clustering, dropout, or the validity
of the task.

**Mitigation:** endpoint and UI state the assumptions and the warning. A real power analysis requires
pilot variance components, a prespecified analysis model, and a statistician.
### RISK-088: offline sensor replay is unverified input

**Status:** Open · **Owner:** NeuroAI research

`imagina-sensor-replay-v1` validates structure, modality, ordering, finite values, and authorization
labels. It cannot verify device identity, clock alignment, preprocessing, that the file came from a
real sensor, or that the features measure what their names imply.

**Mitigation:** every record is labelled `research_local` or `simulated`, does not feed progress, and
is described as replay-only. Attestation, signed device manifests, and a preprocessing audit are
required before any scientific use.
---

## RISK-089: local export signatures do not establish identity or time

**Status:** Open · **Owner:** Security / research operations

Ed25519 signing proves a manifest matches the private key held on this installation. The key is
self-generated, unauthenticated, and stored on the same host as the data. Anyone with filesystem
access can read or replace it, and no external timestamp or identity binds a signature to a person,
laboratory, or date.

**Mitigation:** key generation is explicit, the private key is never returned by the API, the UI
and verifier state the limit, and the design does not claim authorship or preregistration. A trusted
external identity, hardware-backed key, or RFC 3161-style timestamp is required before treating a
signature as institutional evidence.
---

## RISK-090: interim looks are descriptive and do not control error

**Status:** Open · **Owner:** APIT research

The registered planned sample and interim looks let the analysis state where it sits, but the
platform does not compute alpha-spending boundaries, enforce a stopping rule, or provide independent
monitoring. Looking repeatedly at an unadjusted interval inflates false-positive risk.

**Mitigation:** the API, UI, and docs label maturity as descriptive and state that no stopping
authority exists. A real group-sequential design needs prespecified boundaries, a statistician, and
independent oversight before any interim decision.---

## RISK-091: integrity diagnostics are read-only and structural

**Status:** Open · **Owner:** Platform reliability

The local integrity check detects orphaned rows, foreign-key violations, invalid phases, and
content-digest drift. It does not detect semantically wrong but structurally valid records, and it
offers no repair path. A user who sees an issue must export the data and decide how to proceed.

**Mitigation:** the UI and API describe the check as read-only and non-repairing. Foreign keys are
enabled on every store connection, so ordinary operation should prevent most orphan classes; the
check exists for corrupted files, manual edits, or interrupted migrations.

---

## RISK-092: WebKit reports canceled Next.js RSC prefetches as access-control errors

**Status:** Mitigated in test · **Owner:** Platform reliability

WebKit intermittently logs `Fetch API cannot load ...?_rsc=... due to access control checks` for a
Next.js client-router prefetch that is abandoned during navigation. The request is not a user action,
the page completes, and no API call fails. The message appeared in roughly one of three clean-room
runs and moved to different routes when session-link prefetch was disabled, so it is a browser
diagnostic of a canceled request rather than evidence of a broken same-origin request.

**Mitigation:** the flagship E2E records console location, page URL, recent `_rsc` request, and
`requestfailed` events, and classifies only exact same-origin `_rsc` access-control messages as
`known_prefetch_cancellations`. Every other console error or page error still fails the run. The
count is reported rather than hidden. An RSC-only response header was tested but did not remove the
message and was reverted. Users inspecting WebKit devtools may still see the canceled prefetch; it
has no observed functional effect.
---

## RISK-093: N-of-1 attachments are self-selected and do not prove adherence

**Risk:** A user chooses which completed sessions to attach and when to detach them. Attachments are
constrained to the next planned slot and validated against the primary dimension, but the platform
does not schedule sessions, verify the interval between slots, record expectancy, or prove that the
attached sessions are representative of the planned contrast.
**Impact:** High for inference — a paired median from self-selected sessions can reflect session
selection, practice, or time trends rather than a condition contrast.
**Mitigation:** The API always labels the summary `descriptive_only`, reports complete-pair count
and a fixed-seed bootstrap interval without a p-value, emits self-selection/adherence/no-causal-claim
warnings, and the UI repeats the boundary. Detach is latest-slot only to prevent arbitrary reshuffling.
**Owner:** Research lead.
**Status:** Open until automatic scheduling, adherence capture, expectancy measurement, and an
independent analysis plan are implemented; no efficacy claim may be made.
---

## RISK-094: APIT trial rows are not linked to platform sessions

**Risk:** APIT assessments may carry an optional platform `session_id`, and the export joins that
session's follow-up retention checks. Trial-level provenance was previously absent.
**Impact:** Medium for audit — stage-level links were available, but trial-level provenance required
joining by participant and timestamps.
**Mitigation:** APIT trials now carry a nullable session link chosen before the stage starts. The
stage result inherits the link when all answered trials agree, the export and CSV expose it, and the
API rejects mixed links. This records provenance only; it does not import platform condition,
outcomes, or observations into APIT scoring.
**Owner:** Research engineering.
**Status:** Resolved 2026-12-02 for trial-level provenance; links remain optional and operator-entered,
so they are not proof that a trial occurred in that session.
---

## RISK-096: SBOM is an inventory, not a vulnerability or licence audit

**Risk:** `scripts/generate_sbom.py` covers declared direct Python dependencies and production npm
lock entries. It does not resolve Python transitives (there is no Python lockfile), scan for known
vulnerabilities, determine licences, or attest a reproducible build.
**Impact:** Medium for commercial or regulated distribution; consumers may mistake the SBOM for a
compliance artifact.
**Mitigation:** The document carries explicit coverage and limitation properties, `RELEASE.md` states
the same boundary, and the release manifest marks its quick-gate field as not run by the script.
**Owner:** Release engineering.
**Status:** Partially mitigated 2026-12-03: `backend/constraints/security.txt` constrains the vulnerable
runtime transitives and both Dockerfiles apply it. The SBOM still does not enumerate Python transitives
and no licence review exists; add a hash lock and licence audit before any distribution claim.
---

## RISK-097: Session read, export, and delete remain pseudonym-unscoped

**Risk:** The local API resolves session operations by 128-bit session id without requiring the
requesting pseudonym. Worlds, scenarios, protocols, and erase are owner-scoped, but sessions are not.
**Impact:** Medium in a local single-user deployment; high if the API is ever exposed to more than one
local account or a network.
**Mitigation:** Documented in `docs/phase2/SECURITY_PRIVACY_AUDIT.md` as accepted local risk. Session
ids are random and the product promises a local single-user boundary.
**Owner:** Platform security.
**Status:** Accepted local risk; must be fixed before any shared or authenticated deployment.

---

## RISK-098: Beta summaries still treat continuous scores as successes

**Risk:** `DimensionStat` sums fractional scores into a Beta posterior. The exact interval is now
correct for that Bernoulli-style summary, but the summary is not a likelihood for continuous F1 or
k-of-L scores.
**Impact:** Medium for the interpretation of uncertainty; the interval can be read as a calibrated
posterior for a score it does not model.
**Mitigation:** `MEASUREMENT_VALIDITY_MATRIX.md` and `ROUND2_REPAIR_LOG.md` state the limitation; the
UI does not present the interval as a validated ability estimate.
**Owner:** Measurement engineering.
**Status:** Mitigated for the interval calculation; the likelihood model remains open.

---

## RISK-099: `verify.py --quick` pytest subprocess terminates without a summary

**Risk:** Two quick-verification runs after the chance-calibration slice ended at 41–72% of the
`core or research` selection with no pytest failure summary, while an independent full merge-gate
run passed all 1,391 tests in the same tree.
**Impact:** Medium for developer-loop confidence; the wrapper can report a failure with no
actionable test identity.
**Mitigation:** The wrapper now streams child stdout/stderr to a temporary file instead of a pipe.
`python scripts/verify.py --quick` then passed its 1,406-test backend selection in 1094.2s; a
direct pytest diagnostic with the wrapper's temp environment also passed all 1,391 tests present at that time.
**Owner:** Test infrastructure.
**Status:** Repaired; pipe-capture termination was the isolated cause.
