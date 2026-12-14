# IMAGINA Phase II — Capability Matrix

**Claim ceiling:** `L1_BEHAVIORAL_ASSISTED`. **Scientific readiness:** S0. **Commercial readiness:** C0.
**Verdict vocabulary:** GO, CONDITIONAL GO, NO-GO, BLOCKED — EXTERNAL DEPENDENCY.

| Capability | Verdict | What works | What is missing |
| --- | --- | --- | --- |
| Local session lifecycle | CONDITIONAL GO | Intake through follow-up, pause/resume/cancel, guards, atomic phase changes, optional idempotent advance, phase/status compare-and-set, atomic first trial, event-once stage/step/reflection completion, idempotent retention and next-trial assignment | Generic observations/replays may duplicate across processes; no supported multi-worker deployment |
| Session recovery | CONDITIONAL GO | Reload returns persisted phase and open trial; follow-up only when configured; early follow-ups are labeled | No browser-level multi-tab test; no authenticated owner |
| Crash recovery | CONDITIONAL GO | Killed uncommitted writer rolls back; no partial event; integrity check passes; consistent backup snapshot | No disk-full, power-loss, interrupted-migration, or full chaos suite |
| HYPERION tasks | CONDITIONAL GO | Seven server-scored families, seeded generation, difficulty controls, evidence-linked scoring | No reliability, item calibration, or human validity evidence |
| Adaptive difficulty | CONDITIONAL GO | Binary Beta summaries, Clopper–Pearson exact interval, pairwise Brier, goal-aware coverage | No validated IRT/ability model; thresholds and intervals are descriptive |
| EIDOLON world editing | CONDITIONAL GO | Scene graph, constraints, versions, deterministic replay, undo/redo | No human intent or presence validation |
| EIDOLON fidelity | CONDITIONAL GO | Synthetic reference scoring with perturbation cases | Not a measure of internal imagination |
| HYPNOS preparation | BLOCKED — EXTERNAL | Non-clinical protocols, consent, pause/stop, pacing, safety copy | No qualified expert review; no efficacy evidence |
| APIT randomization | CONDITIONAL GO | Sealed block order, three conditions, allocation and tombstone accounting | No independent allocation audit; no human study |
| APIT retention | CONDITIONAL GO | Server-gated 24 h delay, duplicate-stage rejection | Time of external data remains unverified |
| APIT analysis | CONDITIONAL GO | Descriptive contrasts, bootstrap intervals, missingness report, simulation pipeline | No confirmatory model, power, or preregistered human analysis |
| Sensor replay | CONDITIONAL GO | Offline windows, provenance, authorization, quality report, consent gate | Not live neural data; no decoding validation |
| Data export/erase | CONDITIONAL GO | JSON/CSV, hashes, signed manifests, pseudonym/full erase, consistent snapshot, optional encrypted backup | Live store is plaintext; no authenticated owner; backups can retain erased rows |
| Security | NO-GO for shared deployment | Input validation, CORS/host limits, baseline browser security headers with no-store API caching and cross-origin isolation, constrained patched Python install, local-first, explicit trust boundaries, encrypted backup envelopes with manual re-keying and verification | No auth, no live encryption at rest, no session isolation; shared dev interpreter still old |
| Accessibility | CONDITIONAL GO | Skip link, reduced motion, labels, focus, mobile 390 px, 20 page states with 1,511-1,517 computed contrast checks, 0 axe WCAG A/AA violations, and ARIA-reference integrity in Chromium/Firefox/WebKit, independent protocol prepared | No screen-reader or disabled-user study |
| Browser compatibility | CONDITIONAL GO | Chromium E2E under Next 16.5; a11y/contrast pass in Chromium, Firefox, WebKit | No real Safari/iOS/Android hardware |
| Reproducibility | CONDITIONAL GO | Seeded tasks/benchmarks, command record, migration tests, split merge gate | npm production audit clean from a repaired lockfile (`npm ci` installs Next.js 16.5.0); Python dependencies are not locked or scanned; all-marker suite has 103 documented non-gate failures |
| Scientific claims | CONDITIONAL GO | Claim registry, prohibited-language audit, explicit S0 | No human reliability/validity/efficacy evidence |
| Commercial readiness | BLOCKED — EXTERNAL | Evidence package, differentiation hypotheses | No buyers, pilots, revenue, or market validation |
| Full regression | GO (merge gate) | 1,598 `core or research` tests pass; all-marker run remains documented separately; focused browser checks pass | 103 marked external/legacy tests require absent data |

## Not supported

- Reading thoughts, dreams, or neural content.
- Diagnosing or treating any condition.
- A single “imagination score”, IQ, consciousness, or mental-power metric.
- Clinical hypnosis, memory recovery, subliminal influence, or live neural adaptation.
- Claims of GDPR, medical-device, or enterprise compliance.
