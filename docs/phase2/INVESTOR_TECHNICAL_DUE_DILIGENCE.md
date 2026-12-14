# IMAGINA Phase II — Investor Technical Due Diligence

**Purpose:** what a technical reviewer should inspect, and what they will find.

## 1. What is real

- A local FastAPI + Next.js research platform with a unified session lifecycle.
- Seven server-scored HYPERION task families.
- EIDOLON scene editing with constraints, versions, undo/redo, deterministic replay.
- A synthetic fidelity scorer with perturbation cases.
- A non-clinical HYPNOS protocol surface with consent and stop controls.
- APIT randomization with sealed block order, allocation accounting, and descriptive analysis.
- Export/erase paths, hashes, SBOM, and optional Ed25519 signing.
- Automated backend, migration, browser, accessibility, and mobile checks.

## 2. What is not real

- No human efficacy, reliability, or validity evidence.
- No clinical validation or regulatory clearance.
- No authentication, encryption at rest, or multi-tenant isolation.
- No live neural decoding or stimulation.
- No commercial traction, revenue, or buyer evidence.
- No patent or freedom-to-operate opinion.

## 3. Questions a reviewer should ask

1. Can a user read another pseudonym's session without authentication?
2. Is the SQLite file encrypted? Where is the key?
3. What happens when two workers advance the same session?
4. Can a participant infer their APIT condition from the UI or seed?
5. Does the fidelity scorer agree with independent human raters?
6. What is the test–retest reliability of each task?
7. Which claims are registered, and what evidence supports each?
8. What happens when the backend dies mid-session?
9. Is the Python dependency graph reproducible?
10. What is the deletion boundary for backups?

## 4. Honest answers

1. Yes, within the local deployment; `user_id` is client-supplied.
2. No; plaintext SQLite. OS/file permissions are the only control.
3. Process-local locks do not coordinate workers; a database compare-and-set is needed.
4. The sealed block order is server-side, but no formal concealment audit exists.
5. Not tested against humans.
6. Not estimated.
7. See `docs/science/SCIENTIFIC_CLAIM_AUDIT.md`; ceiling is L1.
8. Persisted sessions survive restart; in-flight requests are not transactional across processes.
9. Not fully; there is no Python lockfile.
10. Backups are not covered by the erase path.

## 5. Verdict

**Suitable for a scoped technical review of a local research prototype. Not suitable for a claim of
clinical, commercial, or enterprise readiness.**
