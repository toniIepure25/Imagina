# Test Gate Classification

The backend suite has two different questions:

1. **Merge gate:** does the hermetic core/research code still work?
2. **Data-provisioned job:** do the legacy OpenMIIR/artifact tests work when their inputs exist?

They are not interchangeable. The merge gate is the regression gate; the data-provisioned job is an
external-evidence check.

## Merge gate

```powershell
cd backend
python -m pytest app/tests -m "core or research" -q --timeout=300
```

At the recorded revision this collects 1,598 tests and deselects 1,145. The `core` and `research`
markers cover the platform, APIT, EIDOLON, migration, safety, statistics, backup, and protocol surfaces.

## Full suite

```powershell
cd backend
python -m pytest app/tests -q --timeout=300
```

At the recorded revision this collects 2,599 tests. The full all-marker run before the
atomic-creation, reflection-guard, and secure-deletion changes produced **2,380 passed, 42 skipped, 103 failed in
39:15**; the later 1,495-test merge gate covers those changes. The
failures are not unexplained: every failing module is already classified in
`app/tests/conftest.py` as one or more of:

| Marker | Requirement |
| --- | --- |
| `legacy` | Older v3 research surface, not part of the current merge gate |
| `artifact_dependent` | Needs files under `data/exports/` |
| `external_dataset` | Needs `data/external/openmiir/manifest.json` and real OpenMIIR files |
| `hardware` | Needs a physical device or LSL runtime |

The 103 failures in this checkout are the artifact/external OpenMIIR modules. They fail on missing
files, not on platform assertions. No platform, APIT, EIDOLON, migration, or browser test is in the
failure set.

## Data-provisioned job

Once the external data exists, run only the non-hermetic classes explicitly:

```powershell
cd backend
python -m pytest app/tests -m "artifact_dependent or external_dataset or legacy" -q --timeout=600
```

Do not merge the results of this command into the merge gate. It is valid only when the corresponding
data and export artifacts are present, and the report must say which inputs were used.

## Known execution instability

A single-process merge-gate run was terminated near 94% while executing
`test_simulation_campaign.py`; the process exited with code `-1` and produced no failure summary.
Running that module alone gave **9 passed in 25.31 s**.

A second merge-gate run (campaign excluded) timed out at 53% in
`test_multimodal_closed_loop.py::test_all_fusion_baselines_above_chance_and_null_at_chance` under the
300 s per-test limit. Round 106 reproduced a **>600 s stall inside `loss.backward()`** with torch
2.7.1 CPU and its default six threads. The same test passed in **30.75 s with one torch thread**, and
in **42.63 s** after `IntermediateFusion.fit` capped itself to one thread and restored the caller's
setting. The earlier "narrow margin" interpretation was therefore incorrect: this was a reproducible
thread-pool stall, not merely a slow host. The module now passes **46 tests in 47.69 s**. This is a
runtime repair, not a scientific pass.

The final single-process gate produced **1,456 passed, 1,143 deselected, 0 failed in 30:41**. This
supersedes the earlier split run (1,352 + 9 campaign). The historical all-marker run reported
**2,380 passed, 42 skipped, 103 failed** on an earlier 2,525-test collection; it is not a result for
the current 2,599-test collection.

A Round 101 rerun of the current all-marker collection stalled at 22% for more than 15 minutes under
host contention and was stopped without a summary. It is recorded as inconclusive, not as a pass or
a new failure count.

A Round 101 `scripts/verify.py --quick` merge-gate rerun also stalled after 35 minutes with little CPU
progress and was stopped. No backend source changed after the recorded 1,456-pass gate, so that run
remains the current backend gate evidence; the stalled rerun is not counted as a failure.

A Round 106 direct gate run first hit `PermissionError` creating numbered directories under the
system `pytest-of-ComputaCenter` temp root, producing 27 setup errors. Re-running with a repository
`--basetemp` removed that environmental error. The next run then hit the torch stall above. After the
thread repair, a fresh gate run reached 24% and the process terminated without a failure summary after
an extended host stall; it is recorded as **inconclusive**, not a pass. Targeted evidence for the
changed modules is APIT **45 passed**, multimodal **46 passed**, and frontend **192 passed** with
build and E2E. The last complete single-process gate remains **1,456 passed** before these changes.

A Round 108 `python scripts/verify.py --quick` run passed the backend gate after the request-id,
Wilson-interval, and fusion-thread changes: **0 failed in 1,487.1 s**, with 1,458 gate tests
collected out of 2,601. The wrapper skipped its frontend step because `npm` was not on PATH and
skipped Docker because it is unavailable; separate frontend evidence is 192 tests, build, lint,
three-browser accessibility, mobile checks, and E2E. The earlier Round 106 terminated runs are
superseded.

Round 112 reran `python scripts/verify.py --quick` with Node on PATH after the graded-score,
Clopper–Pearson, and pairwise-Brier changes: **9 passed, 0 failed, 1 skipped**, backend **1,622.7 s**,
1,462 of 2,605 tests. That run is historical.

Round 116 reran the same gate after the empty-binary display and binary-coverage policy changes:
**9 passed, 0 failed, 1 skipped**, backend **1,169.6 s**, 1,463 of 2,606 tests.

Round 118 added three adaptive edge tests and reran the gate: **9 passed, 0 failed, 1 skipped**,
backend **1,082.2 s**, 1,466 of 2,609 tests.

Round 119 added a practice-plan scheduling test and reran the gate: **9 passed, 0 failed,
1 skipped**, 1,467 of 2,610 tests; its wall-clock duration was invalidated by host suspension.

Round 121 tightened the next-difficulty and practice-plan tests and reran the gate: **9 passed,
0 failed, 1 skipped**, 1,079.6 s, 1,467 of 2,610 tests.

Round 122 added a SQLite contended-writer test and reran the gate: **9 passed, 0 failed,
1 skipped**, 1,131.6 s, 1,468 of 2,611 tests.

Round 123 repaired failed-migration schema cleanup and added a failing-migration/retry test.

Round 124 added a non-empty-database failure drill that verifies data and the pre-migration backup
survive.

Round 125 added a simulated `ENOSPC` drill at the pre-migration backup.

Round 139 extended the platform a11y script to a real `/animus/studio` session in both the First
Look and revealed-workbench states, repairing a duplicate `h1`, unlabelled world fields, seven contrast
failures, and dangling tab `aria-controls`. Round 140 removed the plaintext temporary copy from
`verify_backup` and hardened the portable-export decryptor. Round 141 added the Studio History tab and
Save-world dialog. Round 142 added the Structure and Trace tabs, exposed a silent gradient-background
skip, raised 1,043 low-alpha text utilities, and reached **20 page states**. Round 146 re-ran the production
build at **1,511 Chromium / 1,514 Firefox / 1,517 WebKit text and 20 placeholder checks, 0 axe violations** under strict
lower-bound mode. The gate now
reports **10 checks passed, 0 failed, 1 skipped** (Docker unavailable); the backend gate took **1,341.8 s**
and collects **1,486 of 2,629 tests** (1,143 deselected). Frontend ESLint, tsc, all 195 Vitest tests, and
the production build pass. This is the current full quick-gate evidence.

- G-170: the size-budget test now uses a bounded `os.path.getsize` stub rather than a 500 MB sparse temp file.
