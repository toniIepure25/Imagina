# IMAGINA Phase II — Architecture Review

## 1. Current shape

- FastAPI backend, 87 platform routes, SQLite via aiosqlite, migrations v001–v042.
- Next.js 16 frontend with client-side platform API calls.
- Domain modules: HYPERION tasks, EIDOLON scenes, HYPNOS protocols, APIT experiments, platform
  lifecycle, export/signing.
- Local-first, no authentication, no telemetry, no cloud dependency.

## 2. Boundaries that hold

- The platform lifecycle is server-enforced; the frontend is not the authority for phase, status, or
  trial completion.
- Observations and trials are persisted with phase and provenance.
- APIT condition assignment is server-side and block-sealed; the frontend cannot choose an arm.
- Sensor replay requires consent, source, and authorization labels.
- Exports and erasure operate on explicit table lists and are covered by tests.

## 3. Boundaries that do not hold

- **Identity:** `user_id` is client-supplied. Session read/export/delete is not scoped to an
  authenticated principal. This is acceptable only for a single-user local deployment.
- **Encryption:** the SQLite database is plaintext. File permissions and OS encryption are the only
  controls.
- **Concurrency:** session creation persists the session, first trial, and both events in one
  transaction; phase advance and pause/resume/cancel use a database compare-and-set, and
  stage/preparation completion uses an event-once check inside the write transaction, and reflection
  is event-once inside its observation transaction. Generic observations and sensor replays may still
  duplicate across processes; a full multi-worker deployment remains unsupported.
- **Retention provenance:** an external assessment's timestamp is asserted by the client; the server
  can enforce a delay from the recorded time but cannot verify collection time.
- **Scientific model:** Beta summaries are descriptive, not a validated latent ability model.

## 4. Deliberate non-changes

- No microservices split.
- No LLM dependency in the clinical-adjacent path.
- No learned cognitive model without data.
- No automatic claim escalation from engineering tests.

## 5. Priority repairs

1. Authenticate and scope sessions, or explicitly bind the app to one local OS user.
2. Encrypt the store and test key loss, corruption, and restore.
3. Add an owner/tenant column and enforce it in every query.
4. Extend the phase compare-and-set to pause/resume/cancel/erase and remove reliance on process-local
   locks for those paths.
5. Lock Python dependencies and record a vulnerability scan.

## 6. WebSocket connection ownership

A session has one active socket. Opening a second tab closes the first with code 1000, and the
old handler cannot remove the new socket or stop its shared loop. This is tested directly; browser
multi-tab behaviour beyond the socket layer is not independently usability-tested.

## 7. Verdict

The architecture is coherent for a single-user research prototype and **not ready for a shared or
multi-tenant deployment**. That is a scope boundary, not a bug to hide.

## Route reachability (R241)

The application registers 537 method/path pairs. An order audit found 11 duplicate or shadowed entries in the
legacy Imagina surface: static segments such as `/protocols/builtin` and `/protocol-runs/{run}/next-step` were
captured by earlier parameter routes, and two studio handlers shared paths with engine handlers, leaving the V23
Protocol Studio family unreachable. The studio family now lives under `/protocol-studio`, its frontend client uses
those paths, and the router is sorted by static-segment specificity. A regression test fails on any duplicate or
shadowed route across the whole app.

## Response-shape snapshots (R242)

Nine critical platform read routes (capabilities, catalog, protocols, world templates, data summary, data
integrity, APIT protocol, research protocol templates, scenarios) now assert exact top-level key sets in CI. This
does not add FastAPI response models; OpenAPI remains incomplete. It does make an undocumented top-level shape
change fail the merge gate for the routes the TypeScript client depends on.
