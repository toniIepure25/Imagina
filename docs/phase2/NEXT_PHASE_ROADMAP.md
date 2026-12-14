# IMAGINA Phase II — Next Phase Roadmap

**Starting position:** claim ceiling `L1_BEHAVIORAL_ASSISTED`, scientific S0, commercial C0.
**Current blocker:** the 103 marked legacy/external tests need a data-provisioned job, plus external
human and expert evidence.

---

## Gate 0 — Make the evidence trustworthy (engineering, days)

1. Add a data-provisioned CI job for the 103 marked legacy/artifact/external tests; keep the merge
   gate on `-m "core or research"` so an absent external dataset cannot masquerade as a platform
   regression.
2. Extend E2E beyond the hide-step to keyboard-only and reduced-motion paths. **Done R246–R247**:
   skip-link and reduced-motion persistence pass in Chromium, Firefox and WebKit.
3. Keep the request-id idempotency regression in the merge gate (G-029 repaired).
4. Adopt `backend/constraints/security.txt` in developer environments, add a hash-pinned lockfile,
   re-run `pip-audit`, and record the database timestamp.
5. Add crash-recovery and multi-process contention drills; the consistent snapshot drill is done (G-049).
   **Done R248–R253**: four-process appends, real server kill/restart, page-limit disk-full rollback,
   startup corruption refusal and newer-schema refusal. WAL exhaustion, checkpoint ENOSPC and power loss
   remain untested.

**Exit:** full suite green, no stale migration assertions, reproducible commands.

## Gate 1 — Local safety and privacy (engineering, weeks)

1. Authenticate local users or explicitly scope all session reads/exports/deletes to a principal.
2. Add live encrypted storage with key management and tested restore; verify encryption is active, not
   a silent fallback. Encrypted backup envelopes now exist, but they do not encrypt the live database.
3. Define retention and secure-deletion semantics, including backups.
4. Independent privacy review of the threat model and data lifecycle.

**Exit:** no accepted high privacy risk for the intended local deployment; a shared deployment is
still out of scope.

## Gate 2 — Measurement credibility (science, months)

1. Freeze item banks and instrument versions.
2. Run a pilot for test–retest reliability, internal consistency, and floor/ceiling behavior.
3. Estimate convergent/discriminant validity against established tasks.
4. Replace the Beta-on-fractional-score summary with a model appropriate to F1/k-of-L, or label the
   current interval strictly descriptive.
5. Empirically calibrate chance levels and report item-level difficulty.

**Exit:** a peer-reviewable measurement report with uncertainty and negative results included.

## Gate 3 — APIT confirmatory readiness (science, months)

1. Prespecify the primary model, estimand, missing-data plan, and multiplicity control.
2. Run simulation-based power under realistic dropout and measurement error; report Monte Carlo
   uncertainty.
3. Freeze the protocol and analysis plan; implement allocation concealment and audit.
4. Obtain ethics approval and register the study.
5. Run a feasibility pilot before any confirmatory enrollments.

**Exit:** a registered protocol and an independent statistical review; no efficacy claim before data.

## Gate 4 — Human factors and accessibility (product, weeks–months)

1. Independent usability study with assistive-technology users.
2. Keyboard, screen-reader, reduced-motion, and mobile checks on the real browser matrix.
3. Adverse-event and stop-path usability validation.
4. HYPNOS expert review package sent to qualified reviewers.

**Exit:** documented usability/a11y findings and a reviewed HYPNOS protocol registry.

## Gate 5 — Deep-tech and commercial evidence (external)

1. Run the EIDOLON fidelity benchmark with human-authored intent and independent raters.
2. Test whether uncertainty-aware personalization beats population baselines; report null results.
3. Conduct buyer interviews and a priced pilot; do not call interest revenue.
4. Prior-art search before any patentability or novelty statement.

**Exit:** external evidence, not internal demos.

---

## Do-not-do list

- Do not raise the claim ceiling because tests pass.
- Do not describe synthetic simulations as human validation.
- Do not ship a multi-user deployment before authentication, encryption, and session scoping.
- Do not add an LLM or cloud dependency without a new threat model and consent flow.
