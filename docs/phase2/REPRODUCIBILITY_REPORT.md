# IMAGINA Phase II — Reproducibility Report

**Scope:** the uncommitted Phase II working tree on baseline `4270748aa1084a7829671ef6a5212b3fdf89c4a1`.

Reproducibility here means "a developer with the same environment can rerun the command and obtain
the same qualitative result." It does not mean a reproducible human study.

---

## 1. Environment captured

| Component | Version / path |
| --- | --- |
| OS | Windows |
| Python | 3.13.5 |
| Node | 20.9.0 (`C:\nvm4w\nodejs`) |
| FastAPI / Pydantic / aiosqlite | 0.116.0 / 2.11.7 / 0.22.1 |
| Next.js / React | 16.5.0 / 19.2.4 |
| Migration head | `v041_apit_unique_stage_assessment` (41) |
| Temporary root | workspace `--basetemp`; default `%TEMP%\pytest-of-*` is ACL-denied on this host |

---

## 2. Commands and seeds

Frontend install is locked and checked offline before the rest of the gate:

```powershell
cd frontend
npm ci --ignore-scripts
python ../scripts/check_frontend_lock.py
npm audit --omit=dev
```

`check_frontend_lock.py` compares the lockfile root dependency specs to `package.json` and is part
of `scripts/verify.py`. It was added after Round 144 found the lockfile pinning Next.js 16.2.5 while
the manifest declared 16.5.0.

Full quick gate (backend `core or research`, frontend lock/lint/type/tests):

```powershell
cd D:\ComputaCenter\Imagina
$env:PATH="C:\nvm4w\nodejs;$env:PATH"
python scripts/verify.py --quick
```

Focused scientific and platform commands:

```powershell
cd backend
python -m pytest app/tests/test_platform.py app/tests/test_platform_apit.py app/tests/test_eidolon_fidelity.py -q --basetemp=.pytest-tmp-final
python -m pytest app/tests/test_platform.py app/tests/test_platform_apit.py app/tests/test_platform_protocols.py app/tests/test_platform_practice_plan.py app/tests/test_platform_world_bundles.py app/tests/test_eidolon_fidelity.py app/tests/test_animus_studio_integrity.py app/tests/test_migration_runner.py -q --basetemp=.pytest-tmp-focused
python -m app.evaluation.eidolon_fidelity --template presentation_hall --seed 7
python -c "from app.core.platform.apit import simulate_recovery; import json; print(json.dumps({'null':simulate_recovery(effect=0.0,n_per_arm=8,replicates=100,seed=7),'effect_035':simulate_recovery(effect=0.35,n_per_arm=8,replicates=100,seed=7)}, indent=2))"
```

```powershell
cd frontend
$env:PATH="C:\nvm4w\nodejs;$env:PATH"
npx vitest run
npm run lint
npm run build
npm run test:a11y
npm run test:mobile
npm run test:e2e
```

Browser runs require a backend on `127.0.0.1:8000` with a disposable database
(`IMAGINA_DB_PATH`) and the frontend on `127.0.0.1:3000`.

Recorded results: the current `test_platform.py` run is **103 passed**; the frontend unit suite is
**195 passed**; lint, type-check, and build pass. EIDOLON seed 7 and APIT seed 7/100 replicates
produce the numbers in `BENCHMARK_RESULTS.md`. The Round 144 quick gate passed 10 checks with 0
failures, including **1,489 backend gate tests in 970.8 s**; a separate `npm run build`
compiled the frontend successfully in 8.2 s and generated 39 static pages. A disposable-database Chromium Playwright run of the
landing and instrument-route specs passed **20/20 in 1.2 min**, including 390 px and 1440 px
overflow checks. The same specs also passed **20/20 on Firefox** (73.0 s) and
**20/20 on WebKit** (58.0 s) through temporary configs; those are browser-engine emulations, not
real Safari or mobile hardware. A coverage run over the adaptive and
contract modules reported 96% line and 94% branch coverage combined.

---

## 3. Non-determinism and boundaries

- Task generation is seeded and deterministic for a given seed and protocol version.
- APIT block order is sealed and persisted; pre-v2.2 enrollments use the derived order.
- Bootstrap intervals use fixed seeds but are Monte Carlo approximations.
- The EIDOLON scorer is deterministic; the authored scene is generated from a seed.
- The EIDOLON benchmark is deterministic for a seed; the browser checks are deterministic on
  a fresh database but not across reused databases because an APIT plan becomes locked.
- The frontend build output hash is not recorded.
- The last full-suite attempt (before later changes) produced **2,380 passed, 42 skipped, 103 failed in
  39:15**. The current merge gate collects **1,486 of 2,629 tests** and passes **0 failed in
  1,341.8 s** (Round 151), with 1,143 deselected. The full-suite failures are legacy
  OpenMIIR/v3 tests already marked `legacy`, `artifact_dependent`, or `external_dataset`; they require
  an external manifest and generated export artifacts not shipped in the repository. They are not
  reproducible from a clean checkout without that data, and the merge gate (`-m "core or research"`)
  excludes them by design. See [TEST_GATE_CLASSIFICATION.md](TEST_GATE_CLASSIFICATION.md).
- An earlier split gate (1,352 tests in 18:46 plus `test_simulation_campaign.py` 9/9 in 25.31 s)
  preceded the current single-process gate. The split is retained here only as history.
- No human, screen-reader, real-device, or independent usability result is claimed.

---

## 4. Artifacts

No generated JSON was committed. The commands are the artifact. The source tree, migration head 41,
and the two documentation result tables are the reproducible record.

---

## 5. Verdict

The **changed modules** are reproducible at the focused-test and benchmark level. The **merge gate**
is reproducibly green on this host: 1,598 tests, 0 failed, 1,233.7 s. The **whole platform** is not
reproducibly green because 103 legacy/external-data tests remain outside the gate and were last
observed failing without their manifests and generated artifacts.

## Evidence-package check

```bash
python scripts/verify_phase2_package.py
```

Verifies the 13 required Phase II deliverables plus the three science documents, the gap-register schema and
unique ids, the status vocabulary, that repaired gaps are not marked blocking, and that the current gate count and
runtime agree across `EXECUTION_LEDGER.md`, `BENCHMARK_RESULTS.md`, `MASTER_VALIDATION_REPORT.md`,
`REPRODUCIBILITY_REPORT.md` and the newest `docs/ai/SESSION_LOG.md` entry. It does not run tests and does not verify
scientific claims.
