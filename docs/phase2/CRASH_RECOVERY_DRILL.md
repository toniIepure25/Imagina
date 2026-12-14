# Crash-Recovery Drill

**Scope:** killed SQLite writer, multi-process appends, killed HTTP server, controlled disk-full, startup corruption detection and newer-schema refusal. **Status:** disposable-database drills, not production guarantees.

## Test

`backend/app/tests/test_platform.py::test_killed_writer_leaves_no_partial_event`

1. Creates a platform session and records its event list.
2. Starts a Python subprocess that opens the same database.
3. The subprocess runs `BEGIN IMMEDIATE` and inserts a `crash.partial` event without committing.
4. It prints `ready` and sleeps.
5. The parent kills the process and waits.
6. The parent reloads the event list, asserts it is unchanged, and runs `PRAGMA integrity_check`.

Observed result: **1 passed in 4.32 s**; event list unchanged and integrity `ok`.

## What it establishes

- An uncommitted insert from a killed writer is rolled back by SQLite.
- The surviving database opens and passes an integrity check.
- A parent process can detect a killed writer without reading its partial state.

## What it does not establish

- No backend process was killed during an HTTP request; the drill kills a separate SQLite writer.
- No disk-full, power-loss, WAL-corruption, interrupted-migration, or lock-starvation scenario.
- No recovery-time or data-loss boundary for a running server.
- No multi-worker coordination beyond the phase/status compare-and-set tests.

These limits keep G-019 at **mitigated**, not repaired.


## Multi-process append drill (R248)

`backend/app/tests/test_platform.py::test_multiprocess_appends_keep_one_contiguous_sequence`

Four independent Python processes open the same disposable database and each append ten events through
`PlatformStore.append_event`, which uses `BEGIN IMMEDIATE`, an atomic `last_seq` update and one transaction per event.

Observed result: **1 passed in 8.66 s**. All 40 events persisted exactly once, event sequence numbers were contiguous,
each worker/index pair was present once, and `PRAGMA integrity_check` returned `ok`.

### What it adds

- SQLite write serialization and `busy_timeout` behaviour were exercised across real OS processes, not only asyncio
  tasks in one process.
- The event sequence stayed gap-free under four competing writers.
- No event was lost or duplicated.

### What it still does not establish

- No backend process was killed during an HTTP request, and no multi-worker HTTP server was run.
- The platform's in-process allocation/transition locks are still process-local; this drill covers the durable event
  log only.
- No disk-full, power-loss, WAL-corruption, lock-starvation, or interrupted-migration scenario.
- No production recovery-time or data-loss guarantee.

G-019 remains **mitigated**. G-010 remains **mitigated** because allocation and rate-limit locks are still
process-local.


## Server termination during HTTP traffic (R249)

`backend/app/tests/test_platform.py::test_killed_server_preserves_committed_session`

A real `uvicorn app.main:app` process is started on a free loopback port against a disposable database. One session
is committed through `POST /api/platform/sessions`. A second create request is started on a worker thread, the server
process is killed 50 ms later, and the server is restarted on the same port.

Observed result: **1 passed in 11.49 s** (repeated twice, 10.25 s and 11.56 s). The committed session was still
readable after restart, `PRAGMA integrity_check` returned `ok`, and every session's `last_seq` equalled both its
event count and maximum event sequence.

### What it adds

- A real ASGI server was killed during concurrent HTTP traffic, not only a separate SQLite writer.
- Restart recovered committed data and remained internally consistent.
- The event-accounting invariant `last_seq == COUNT(events) == MAX(seq)` held for every stored session.

### What it still does not establish

- The in-flight request's outcome is intentionally not asserted; it may have committed or failed.
- No measured recovery-time SLA, no repeated crash loop, no multi-worker server, no power loss.
- No disk-full during a live write, no WAL corruption, no lock starvation.
- Termination was a process kill, not an operating-system crash or storage failure.

G-019 remains **mitigated**. G-010 remains **mitigated** because allocation and rate-limit locks are still
process-local.


## Controlled disk-full during an event append (R250)

`backend/app/tests/test_platform.py::test_disk_full_during_event_append_rolls_back`

The test opens each store connection with `PRAGMA max_page_count` pinned to the current page count, then attempts a
single 500 KB event append. SQLite raises `OperationalError: database or disk is full`.

Observed result: **1 passed in 4.71 s**. The failed append left no partial event, `last_seq` was unchanged,
`PRAGMA integrity_check` returned `ok`, and a subsequent normal append committed the next sequence number.

### What it adds

- A live write encountered a deterministic storage-exhaustion condition inside the transactional append path.
- The transaction rolled back without corrupting the event log or sequence counter.
- The store remained writable after the condition was removed.

### What it still does not establish

- This is fault injection through SQLite's page limit, not a physically full filesystem.
- No WAL file exhaustion, no ENOSPC during checkpoint or migration, no power loss.
- No multi-process writer while the disk is full and no recovery-time measurement.

G-019 remains **mitigated**.


## Corrupted database fails closed at startup (R251)

`backend/app/storage/database.py::init_db` now runs `PRAGMA quick_check` before migrations. A non-`ok` result raises
`RuntimeError("database integrity check failed; refusing to start")`.

`backend/app/tests/test_platform.py::test_corrupted_database_fails_closed_at_startup` corrupts a data page of a
disposable database and calls `init_db`: startup is refused, the file length is unchanged, and bytes after the SQLite
header (which the WAL pragma updates) are preserved. `test_healthy_database_passes_startup_integrity_check` confirms
a healthy database still starts and reports `quick_check = ok`.

Observed result: **2 passed in 6.01 s**.

### What it adds

- Previously, a malformed page could still be read as a partial event list and migrations could proceed; only an
  explicit integrity command surfaced the damage. Startup now refuses to serve a database that fails `quick_check`.
- The failed startup does not rewrite the damaged data pages.

### What it still does not establish

- `quick_check` is not a forensic recovery tool and does not identify which records are lost.
- No automatic repair, quarantine or backup promotion is performed.
- Startup cost scales with database size on the first check; the result is cached by file size and modification time, so repeated starts of an unchanged database skip the scan. A 20-call probe took 0.632 s for the first check and 0.089 s for 20 cached calls.
- No corruption introduced in the WAL file specifically, no hardware fault model.


## Newer database schema is refused (R253)

`run_migrations` now raises `RuntimeError("database schema vNNN is newer than this application ...")` when the
recorded schema version exceeds the application's latest migration, instead of silently skipping every migration and
serving against an unknown schema.

`backend/app/tests/test_migration_runner.py::test_newer_schema_is_refused_without_downgrade` inserts a future
version, calls `run_migrations`, asserts the refusal and confirms the version was not downgraded.

Observed result: **1 passed in 0.29 s**.

### What it adds

- A database written by a newer build is no longer opened as if it were compatible.
- No migration rows, schema objects or version records are rewritten during the refusal.

### What it still does not establish

- There is no migration path from a future schema back to this build.
- No rolling-upgrade or multi-version compatibility matrix was tested.
- The check compares only the numeric schema version, not the full schema shape.
