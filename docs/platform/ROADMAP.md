# IMAGINA Platform Roadmap

**Horizon:** next three execution slices.
**Rule:** each slice must ship a usable vertical behaviour, not only documents. Scientific and
commercial claims move only when evidence moves.

## P0 — Make the first slice trustworthy

1. ~~**Follow-up lifecycle semantics.**~~ **Done.** Sessions now stay `active` while a follow-up
   is open and become `completed` only when it is resolved; regression tests cover status,
   `completed_at`, and the API.
2. ~~**APIT assessment capture.**~~ **Done.** `/platform/research` runs three server-scored trials
   per stage; the backend holds the answer key and writes an aggregate assessment. No manual score
   entry exists. JSON export includes raw trial rows and assessment-linked session retention checks;
   a trial-level CSV is downloadable. Trial rows carry no answer key and are not trial-level linked
   to platform sessions.
3. **Independent user pass.** Five target users complete the flagship session without a
   facilitator. Record task success, confusion points, drop-off phase, and whether the record was
   useful. No efficacy claim; this is usability only.
4. ~~**Deletion and export.**~~ **Done.** Session JSON export omits answer keys; deletion cascades
   through events, trials, observations, and follow-ups; both are browser-tested.
5. ~~**Data controls.**~~ **Done.** `/platform/settings` inventories local records, exports all
   platform data with answer keys withheld, erases platform records after an exact confirmation
   phrase, and downloads an AES-256-GCM encrypted export that `scripts/decrypt_export.py` opens
   offline. Database encryption at rest and trusted external timestamps remain open.
6. ~~**Accessibility baseline.**~~ **Done.** Skip link, focus management, live regions, named
   intervals, reduced motion, and an automated smoke test. Independent assistive-technology and
   contrast review remains open.

## P1 — Deepen the experience without overclaiming

7. **World fidelity, honestly labelled.** **Partial.** `/platform/worlds` previews all four
   templates with seed, time-of-day, and weather controls, saves a named world record independent of
   sessions, lists both saved worlds and session history, and starts a rehearsal from the exact
   saved specification. Up to eight user-positioned authored props persist through edits, branches,
   history comparison, and export/import; each carries a yaw rotation, uniform scale, and one
   optional examination prompt used by the preview, first-person walkthrough, collision footprint,
   and inspector. Drag-and-drop composition, freeform mesh editing, and multi-step interaction
   scripting remain open. If a local diffusion or TTS provider
   is installed, expose it with an explicit "generated, not decoded" label; never enable a remote
   provider by default.
8. ~~**Goal-conditioned training.**~~ **Done.** `/platform/lab` selects one to three dimensions and
   a hard difficulty ceiling; both are validated, persisted, and used after the coverage floor.
9. ~~**Scenario authoring.**~~ **Done.** `/platform/simulator` authors two to six ordered stages
   with optional decision points, persists them locally, and runs them in the shared stage runner.
10. ~~**Preparation studio.**~~ **Done.** `/platform/preparation` lists enabled and gated protocols,
   starts a consent-gated session, and offers optional device speech with pause/resume/stop.
11. **Preparation authoring + review gate.** **Partial.** `/platform/preparation` now validates and
   stores immutable 1–6 step non-clinical protocols, rejects clinical/hypnosis framing, and plays
   them through the shared lifecycle. Review attestations can be recorded, but there is no automatic
   enable-on-approval gate and experimental hypnosis remains disabled. Add reviewer identity,
   contraindications, approval date, and an explicit authorization change before enabling new
   classes.
12. **Longitudinal design.** **Partial.** `/platform/progress` shows separate dimension estimates,
    intervals, trend, Brier, session history, and due retention checks. Pre-registered N-of-1
    designs attach completed sessions in the fixed planned order and show a descriptive paired
    median with a fixed-seed bootstrap interval. Automatic scheduling, adherence verification,
    expectancy-aware analysis, and the delayed-transfer join remain open.

## P2 — Research and platform leverage

13. **Replay and audit view.** **Partial.** The completed-session audit trail lists every ordered
    event with a contiguity check and SHA-256 digest, and `/platform/replay/{session}` reconstructs a
    deterministic state timeline from the same log. A re-render of audiovisual output and a signed
    export remain open.
14. **Neural adapter, gated.** Only after ethics and a real device path: label neural data as
    `research_local`, never progress-bearing, with quality flags. No decoding claim. The current
    slice intentionally has no neural path.
15. **Evaluation harness.** Fixed-seed scenario suite, scoring invariance tests, and a
    reproducibility check that regenerates a session record from its event log.
16. **Packaging.** **Partial.** Local exports carry a serializer-stable SHA-256 manifest and
    `scripts/verify_export.py` checks it offline. APIT manifests can also be signed with an
    explicitly generated local Ed25519 key and verified with `scripts/verify_signed_export.py`.
    A signed local release, SBOM, trusted external identity/timestamp, and a one-command demo without
    a developer toolchain remain open.

## Explicitly deferred

- Clinical protocols, diagnosis, or treatment claims.
- Hypnotic-depth measurement.
- Mind reading, dream decoding, or neural content reconstruction.
- Social feeds, streaks, engagement optimization, or cloud accounts.
- A composite imagination score.

## Gates for any future claim upgrade

A claim above `L1_BEHAVIORAL_ASSISTED` requires, at minimum:

1. a pre-registered design with a comparator;
2. an independent sample and a pre-specified primary outcome;
3. a transfer task not used in training;
4. expert review of preparation content;
5. a registered analysis and a reproducible artifact;
6. red-team review of leakage, confounds, and selective reporting.

Until then, the registry wins: the ceiling stays `L1_BEHAVIORAL_ASSISTED`.
