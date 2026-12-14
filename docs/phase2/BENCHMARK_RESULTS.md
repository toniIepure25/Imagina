# IMAGINA Phase II — Benchmark Results

All results here are computational or engineering results. None is human validation.

**Environment:** Windows, Python 3.13.5, Node 20.9.0, backend commit baseline `4270748` plus the
uncommitted Phase II working tree.

---

## 1. EIDOLON reference fidelity

**Command**

```powershell
cd backend
python -m app.evaluation.eidolon_fidelity --template presentation_hall --seed 7
```

**Input:** three explicit reference objects (podium, chair, frame) authored into a procedural
`presentation_hall` world, seed 7. **Scorer:** object F1, attribute accuracy, spatial accuracy,
constraint violations, composite `0.4/0.3/0.3`.

| Case | Object F1 | Attribute | Spatial | Composite |
| --- | --- | --- | --- | --- |
| Constructed authored scene | 1.000 | 1.000 | 1.000 | 1.000 |
| Missing object | 0.800 | 1.000 | 1.000 | 0.920 |
| Moved 0.8 m | 1.000 | 0.933 | 0.667 | 0.880 |
| Relabelled | 1.000 | 0.933 | 1.000 | 0.980 |
| Added distractor | 0.857 | 1.000 | 1.000 | 0.943 |

**Baseline comparison:** no prior implementation existed; this is a new instrument. The identity
case is a sanity floor, not an achievement. The metric has no human criterion.

---

## 2. APIT null and positive simulation

**Command**

```powershell
cd backend
python -c "from app.core.platform.apit import simulate_recovery; import json; print(json.dumps({'null':simulate_recovery(effect=0.0,n_per_arm=8,replicates=200,seed=7),'effect_035':simulate_recovery(effect=0.35,n_per_arm=8,replicates=200,seed=7)}, indent=2))"
```

**Data-generating process:** baseline `N(0.55, 0.15)`, transfer = baseline + arm effect + `N(0, 0.18)`,
clipped to `[0, 1]`; eight participants per arm; 200 replicates; seed 7.

| Metric | Null (prior percentile) | Null (studentized) | Effect 0.35 (prior) | Effect 0.35 (studentized) |
| --- | ---: | ---: | ---: | ---: |
| Raw mean estimate | 0.0113 | 0.0113 | 0.3074 | 0.3074 |
| Raw CI excludes zero | 0.090 | **0.055** | 0.880 | **0.760** |
| Raw mean CI width | 0.4008 | 0.4862 | 0.3491 | 0.4332 |
| Adjusted CI excludes zero | 0.075 | **0.030** | 0.945 | **0.845** |
| Adjusted mean CI width | 0.3362 | 0.4118 | 0.2989 | 0.3711 |

**Interpretation:** both contrasts are now studentized. Null rejection is 5.5% for the unadjusted
contrast and 3.0% for the adjusted contrast; the prior percentile intervals were 9.0% and 7.5%. The
unadjusted interval is wider and detects the simulated 0.35 effect in 76% of replicates (prior 88%).
These are pipeline sanity checks, not a power analysis or human validation.

### 2a. Two-arm planning and missingness

**Command:** `python -m pytest app/tests/test_statistical_framework.py -q` (33 tests).

| Scenario | Power | 95% MC interval |
| --- | ---: | ---: |
| 97/arm, complete | 0.802 | 0.787–0.818 |
| 115/arm, complete | 0.858 | 0.844–0.871 |
| 97/arm, 15% MCAR | 0.734 | 0.716–0.751 |
| 115/arm, 15% MCAR | 0.794 | 0.778–0.810 |

2,500 replicates, seed 19, `d=0.35`, `r=0.50`, two-sided `alpha=0.05`, complete-case analysis.
The 15% inflation recovers roughly the planned 80% power under MCAR, but informative missingness and
imputation are not modelled. This is a planning tool, not APIT's current 8-per-arm study.

### 2b. APIT attrition sensitivity

**Command**

```powershell
cd backend
python -c "from app.core.platform.apit import simulate_missingness; import json; print(json.dumps({m: simulate_missingness(effect=0.35,n_per_arm=15,replicates=100,dropout=0.25,mechanism=m,seed=20261130) for m in ('mcar','mar')}, indent=2))"
```

At 25% transfer attrition, MCAR completed 74.8% of transfer scores and produced a mean contrast of
0.294 against a realized effect of 0.295 (bias -0.001). Baseline-dependent MAR completed 72.9% and
produced 0.278 (bias -0.017). The baseline-adjusted MAR contrast was 0.288 (bias -0.007 against the
same realized effect); coverage against the nominal 0.35 effect was 0.93 MCAR, 0.89 MAR and 0.88
adjusted. This is a synthetic
sensitivity check, not a power analysis; the MAR model uses baseline only and no imputation is
implemented.

---

## 3. Engineering suites

| Suite | Command | Result |
| --- | --- | --- |
| Platform + APIT | `pytest app/tests/test_platform.py app/tests/test_platform_apit.py -q` | 104 passed |
| All platform modules | `pytest app/tests/test_platform*.py -q` | 133 passed |
| Platform + EIDOLON + migration | combined command | 174 passed |
| EIDOLON fidelity | `pytest app/tests/test_eidolon_fidelity.py -q` | 7 passed |
| Frontend unit | `npx vitest run` | 200 tests passed |
| Frontend lint | `npm run lint` | passed |
| Frontend build | `npm run build` | passed, 39 routes |
| Frontend a11y | `npm run test:a11y` | 20 page states, skip link, reduced motion, 0 console errors; **1,511 Chromium / 1,514 Firefox / 1,517 WebKit** text checks, 20 placeholder checks, **0 axe WCAG A/AA violations**, 0 warnings under strict gradient lower bounds (Round 151 production build) |
| Frontend mobile | `npm run test:mobile` | Chromium 390 px, touch menu, 0 console errors |
| Browser E2E | `npm run test:e2e` | Production Chromium workflow passed on a fresh disposable DB under Next.js 16.5.0, including hide-before-retention assertions, 0 console errors; Firefox/WebKit E2E were not rerun |
| Phase advance idempotency | targeted pytest | passed |
| Full backend (all markers) | `pytest app/tests -q --timeout=300` | historical revision: 2,380 passed, 42 skipped, 103 failed (39:15); Round 101 rerun on 2,599 tests stalled at 22% and was stopped; no current full-suite result |
| Merge gate (`core or research`) | single process | **1,598 passed, 0 failed, 1,145 deselected** in 20:33.7 (latest backend run; earlier rows are historical) |
| Backup drill | `pytest -k backup` | 2 passed: snapshot integrity, session recovery, live-path rejection |
| Phase CAS | `test_platform.py` | 3 conflict tests passed; full file 81 passed in 145.22 s |
| Status CAS | `test_platform.py` | 1 concurrent pause test passed; full file 82 passed in 150.00 s |
| Follow-up timing | `test_platform.py` + frontend | flagship test passed; full file 82 passed in 125.02 s; lint/build passed |
| Crash recovery | killed-writer subprocess | 1 passed in 4.32 s; no partial event; integrity `ok`; full file 83 passed in 145.59 s |
| Failed migration rollback | synthetic failing v001 upgrade; empty and non-empty DB; retry | version stayed **0**, partial table removed; non-empty DB preserved its row, backup existed and was readable; retry reached **v1**; 2 passed | process-kill and disk-full during migration are not tested |
| Disk full before migration | monkeypatch `VACUUM INTO` to raise `OSError(28)` | migration refused with `pre-migration backup failed`; version 0, row intact, no partial backup; 1 passed | backup-stage fault only; a genuinely full filesystem is not tested |
| Process kill during migration | subprocess killed inside a patched v001 upgrade | `quick_check=ok`, version 0, restart migration reached head; 1 passed | table debris may survive; no file-quota fault |
| APIT Monte Carlo | `simulate_recovery`, seed 7 | null exclusion **0.055** raw / **0.030** adjusted at 200 reps; positive **0.760** / **0.845** |
| Event-once | `test_platform.py` | 1 race test passed; full file 84 passed in 124.89 s |
| Encrypted backup | `test_encrypted_backup.py` | **15 passed in 2.15 s**; round-trip, rekey, verify without a plaintext temp file, malformed fields, private temps, wrong key, CLI |
| Retention collision | `test_platform.py -k flagship_flow` | 1 passed in 3.82 s; forced `UNIQUE` loser returns the existing trial |
| Next-trial collision | `test_platform.py -k trial_assignment_collision` | 1 passed; forced same-index loser returns the open trial with no extra event |
| Atomic first trial | `test_platform.py -k session_creation` | 2 passed; session and first trial share one transaction with events seq 1/2 |
| Concurrent reflection | `test_platform.py -k concurrent_reflection` | 1 passed; two service instances yield one observation/event and one typed conflict |
| Secure deletion | `test_platform.py -k deleted_session_payload` | 1 passed; marker present before delete, absent from raw DB bytes after |
| Chance-floor calibration | `test_platform.py -k expected_chance_matches` | 5 passed; random responding matches nominal chance within Monte Carlo tolerance |
| Graded-score Beta posterior | `test_platform.py` | full file **98 passed in 138.51 s**; fractional 0.9/0.5/0.1 trials yield 1 binary success, not 1.5 | pre-repair summed fractional scores as Bernoulli successes |
| Partial Brier | `test_platform.py -k brier` | 3 trials, 2 confidence values: Brier 0.04 over n=2, not null | pre-repair required complete confidence coverage |
| Empty binary evidence | frontend tsc/lint/Vitest/build/E2E | 192 tests, build pass, Chromium journey pass; binary block hidden at n=0 | pre-repair showed prior 50% and 0–100% interval |
| Binary coverage floor | `test_platform.py` | **99 passed / 169.32 s**; 5 raw trials with 0 correctness remain undercovered | pre-repair counted raw n and called coverage satisfied |
| Adaptive line coverage | `pytest --cov=app.core.platform.adaptive --cov=app.core.platform.contracts app/tests/test_platform.py` | **119 passed / 142.53 s**; adaptive **94%** (12/233 lines missed), contracts **97%**, combined **96%** | line coverage only; defensive incomplete-beta branches remain untested |
| Adaptive branch coverage | same command plus `--cov-branch` | **119 passed / 142.53 s**; adaptive **93%** (86 branches, 11 missed), contracts **96%** (1 missed), combined **94%** (12 missed) | remaining misses are incomplete-beta non-convergence guards and timestamp/error branches |
| Exact interval coverage | `test_platform.py -k clopper_pearson` | 2,000 replicates, n=5, p=0.4: **99.2% coverage** (conservative) | Jeffreys equal-tailed interval covered 91.9% at the same seed |
| Quick wrapper | `python scripts/verify.py --quick` | Round 256: **10 passed, 0 failed, 1 skipped** (Docker only); backend gate 0 failed in 1,233.7 s, 1,598 tests collected; ESLint/tsc/204 Vitest/claim audit pass | Docker unavailable |
| Frontend production build | `npm run build` | **success in 7.9 s** (cold build); compiled 39 static pages and dynamic session/replay/report routes | no browser or assistive-technology validation |
| Chromium browser E2E | `npx playwright test e2e/landing.spec.ts e2e/instrument-routes.spec.ts --project=chromium` | **20 passed / 1.2 min**; landing claims, seven routes without page/console errors, 390/1440 px overflow checks, imagine-lab interaction, evidence drawer, study-plan lock | Chromium only; no Firefox/WebKit, mobile hardware, or assistive-technology users |
| Firefox browser E2E | same specs with a temporary Firefox config | **20 passed**: landing 3/3 in 18.4 s, routes 17/17 in 52.4 s | Playwright Firefox emulation only |
| WebKit browser E2E | same specs with a temporary WebKit config | **20 passed / 58.0 s** | Playwright WebKit emulation; not real Safari, iOS, or mobile hardware |
| Signal-constellation hydration | `vitest run components/imagine/__tests__/SignalConstellation.test.tsx`; Chromium console check | computed SVG coordinates quantised to 0.1; unit test passes and no hydration warning is captured | one component; no pixel-diff or screen-reader check |
| HYPERION answer-key contract | `pytest app/tests/test_platform.py -k answer_key_earns_full_credit` | **7 passed / 1.51 s**; every family at difficulty 0 and 1 across 150 seeds scores 1.0 from its own answer key | generated synthetic items, not human responses |
| HYPERION distractor contract | `pytest app/tests/test_platform.py -k distractor_options` | **4 passed**; every wrong option across four choice families, both difficulties, and 150 seeds scores below 1.0 and is marked incorrect | generated synthetic items only |
| Evidence-drawer focus management | `vitest run components/evidence/__tests__/EvidenceDrawer.test.tsx`; Chromium glass-box E2E | **1 unit test passed**; initial focus is the close control, Escape invokes close, unmount restores the trigger; Chromium drawer test passes | jsdom focus model; no assistive-technology users |
| Save-world focus containment | `vitest run components/animus/workbench/__tests__/SaveWorldDialog.test.tsx` | **1 test passed**; initial focus is the name field, Tab from the last control wraps to the first, Escape calls close, unmount restores the trigger | jsdom focus model; no assistive-technology users |
| Automated WCAG 2 A/AA contrast scan | temporary Playwright spec injecting `node_modules/axe-core/axe.min.js` 4.11.4; Chromium; 15 routes | first 5-route scan: **26 failures on /animus/imagine**; 15-route scan: **22 on /platform/research + 1 on /animus**; after repair: **0 violations on all 15 routes** | automated rule checks only; temporary spec not committed because axe-core is a transitive dependency |
| Platform a11y routes, contrast, labels, placeholders | `npm run test:a11y` with `IMAGINA_BROWSER=chromium|firefox|webkit` | before: **34 checks**, because `oklab()` colours were silently skipped. after: **20 page states, 1,508 Chromium / 1,511 Firefox / 1,514 WebKit text + 20 placeholder checks**; sensors contrast **2.86–4.01**, worlds placeholder **1.98**, progress **2.38**, unlabelled negative-prompt textarea, a **2.82** “Got it” control, unlabelled Studio world fields, unlabelled branch-name input, twelve Studio contrast failures, and dangling tab `aria-controls` all repaired; a silent gradient-background skip exposed 515 more failures, and 1,043 low-alpha text utilities were raised; strictly checked all three browsers pass | computed-style checks only; hidden closed-details content excluded; no assistive-technology users |
| Skip link | same audit, three browsers | first `Tab` stop is the skip link; `Enter` sets `#main` | pre-repair: WebKit started at the Lab summary and the test skipped the assertion |
| Platform ARIA structure | same audit | 20 page states, **0 dangling ARIA references or structural failures** in three browsers | pre-repair: 2 dangling `aria-controls`; six Studio tab references repaired in Round 139; History/Save-world added in Round 141; Structure/Trace in Round 142 |
| npm production audit | `npm audit --omit=dev` (Node 20.9.0) | 8 advisories before, **0** after Next.js 16.5.0 plus a Round 144 lockfile repair; `npm ci` installs 16.5.0 | dev-only Vitest chain still reports 6; Python installed closure has 5 vulnerable packages |
| Python project audit | `python -m pip_audit backend` (pip-audit 2.10.1) | no known vulnerabilities in the declared resolution | not a lockfile or installed-environment audit |
| Python installed closure | `pip-audit -l` filtered to 26-package backend closure | 5 vulnerable packages, 18 advisory IDs | shared interpreter not modified; starlette constrained by FastAPI 0.116 |
| SBOM licence coverage | `python scripts/generate_sbom.py --root . --output ...` | 184 components, **119 with declared licence metadata** | no Python transitives; not a legal review |
| API cache policy | `pytest app/tests/test_api_smoke.py -q`; `npm run test:e2e` | 7 passed; `/api/health` and live E2E probe return `Cache-Control: no-store` | header policy, not database encryption |
| Cross-origin isolation | backend smoke + Chromium E2E | COOP and CORP `same-origin`, cross-domain policies `none` on both origins | no CSP; not authentication |
| HTTP security headers | `curl -sI` on ports 8000/3000; `test_api_smoke.py` | all four headers present on both origins; 7 smoke tests pass | baseline headers only; no CSP |
| Confidence calibration | `pytest app/tests/test_trial_analysis.py -q` | exact Brier 0.5 and ECE 0.5 on a constructed four-trial set; invalid confidence excluded | descriptive only; no human calibration data |
| Constrained Python candidate | disposable Python 3.13 venv; `pip install -c constraints/security.txt -e "backend[science,dev,neural]"` | **1,406 passed, 0 failed, 1,143 deselected in 905.69s**; `pip-audit -l` **0 vulnerabilities / 104 packages**; `pip check` clean | shared interpreter unchanged; Python **3.11+** required; Docker not built |
| Multimodal fusion | `pytest app/tests/test_multimodal_closed_loop.py -q` | pre-repair: >600 s torch stall; post-repair: **47 passed in 43.53 s**; TestFusion 7 passed in 17.20 s | one-thread fit, restored in `finally` |
| APIT branch coverage | `python -m coverage run --branch --source=app.core.platform -m pytest app/tests/test_platform_apit.py` | 36 passed; `apit.py` **90.30% branch/statement coverage** (564 statements, 38 missed, 240 branches, 40 partial) | targeted file only; missing paths include analysis-plan validation and some protocol errors; not a project-wide coverage claim |
| APIT branch coverage (current) | `python -m coverage run --branch -m pytest app/tests/test_platform_apit.py -q` | 67 passed in 150.41 s; `apit.py` **91%** combined, 765 statements, 51 missed, 342 branches, 52 partial | targeted file only; uncovered lines are mostly defensive validation and concurrency branches; not a project-wide claim |
| APIT mutation probes | temporary in-place mutations, then `pytest app/tests/test_platform_apit.py -q -x`; original restored and byte-compared | `TRIALS_PER_STAGE 3->4`: **KILLED** (1 failed); `RETENTION_DELAY_HOURS 24->1`: **KILLED** (1 failed); `ADAPTIVE_STEP 0.15->0.0`: **SURVIVED** (72 passed). After adding `test_adaptive_staircase_moves_and_clamps`, the same mutant is **KILLED** (1 failed) | three constants only; not a mutation score, and temporary mutations were fully restored |

Mutation probes were run on three APIT constants only; the level-1 mutant score is not a
mutation score. Branch coverage was measured for the APIT module only. No performance benchmark was
run. Test count is not used as a quality score.

---

## 4. Failure conditions and artifacts

- EIDOLON benchmark output is reproducible from the command and seed; no artifact file is committed.
- APIT simulation output is reproducible from the command and seed; no `.json` artifact is committed.
- The 103 full-suite failures are missing external OpenMIIR data/export artifacts in tests already
  marked `legacy`, `artifact_dependent`, or `external_dataset`; they are not platform regressions and
  are excluded from the merge gate.
- Browser and accessibility benchmarks were run; human benchmarks were not.

### Round 231 scoring regressions (before versus after)

| Scenario | Before | After |
| --- | --- | --- |
| Five scene objects, every object named, one correct attribute | score 0.6, `correct=True` | pair F1 0.2, `correct=False` |
| Five-symbol sequence, last symbol missing | score 0.8, `correct=True` | score 0.8, `correct=False` |
| Five-symbol sequence plus one extra symbol | score 0.8333, `correct=True` | score 0.8333, `correct=False` |
| Random binary pass rate against advertised sequence chance | displayed chance 12.5% | no scalar chance reported |

These are deterministic scorer probes on generated items, not human data.

### Round 232 measurement consistency

| Check | Before | After |
| --- | --- | --- |
| Platform calibration label | "Brier" on both surfaces, different targets | "Brier (binary)" in progress; "Brier (score)" in trial analysis |
| Adaptive maximum | implicit, unreachable 1.0 claim | explicit `OPERATIONAL_DIFFICULTY_MAX = 0.9` |
| Navigation median forward count at difficulty 0.0 / 0.5 / 1.0 | not ordered by difficulty | deterministic 400-seed medians strictly increasing |

### Round 233 encrypted backup and signing checks

| Scenario | Before | After |
| --- | --- | --- |
| Foreign encrypted SQLite restored to an absent destination | accepted after quick_check | rejected; no file created |
| Forged `schema_version=9999` database restored over a live database | accepted | rejected as newer than supported |
| Authenticated non-SQLite plaintext through CLI | raw `sqlite3.DatabaseError` traceback | one `ValueError` message |
| Windows ACLs on signing key and restored database | inherited `Users`/`Authenticated Users` ACEs | inheritance removed, current account only |
| Tampered signature `algorithm`/`scope`/`signed_digest` | reported valid | rejected |
| Browser envelope with 5,000,000,000 PBKDF2 iterations | attempts derivation | rejected before key derivation |

These are disposable-database and unit checks, not a production recovery-time guarantee.

### Round 234 API boundary checks

| Scenario | Before | After |
| --- | --- | --- |
| `POST /worlds/preview` with `seed:NaN` | 500 text/plain | 422 JSON with a detail list |
| `POST /worlds/saved/.../restore` with `revision:true` | 200, revision 1 | 422 |
| World body `user_id:"../evil"` | 200 and stored | 422 |
| `GET /progress/%20` | 200 with whitespace id | 422 |
| `DELETE /data` without a body | 422 `body.missing` | 422 missing query confirmation; with query it succeeds |
| `GET /sessions?offset=2` | offset ignored | second page returned and echoed |
| `POST /signing/key` no-op | 201 | 200 |

These are disposable-database HTTP checks; no production traffic was used.

### Round 235 EIDOLON integrity checks

| Scenario | Before | After |
| --- | --- | --- |
| Reorder-only world edit | `changed=false` | `changed=true`, ordering reported in the destination order |
| Palette/lighting/audio-only edit | not compared | reported in metadata changes |
| Object `interactive` flip | not compared | reported as a per-object change |
| Restore an older revision without `expected_updated_at` | overwrote a newer edit | 409 conflict |
| Double-click a world save | two requests; second 409 | second click ignored while in flight |
| Save conflict | stale token retained | library reloaded before the error is shown |

These are disposable-database and static component checks, not a usability study.

### Round 236 EIDOLON provenance checks

| Scenario | Before | After |
| --- | --- | --- |
| Restored revision provenance | source revision/digest absent | `restored_from_revision`/`restored_from_digest` persisted |
| World export revision metadata | absent | revision, content_digest, updated_at |
| Import of a tampered recipe | accepted as a different world | 422 digest mismatch |
| Current revision summary | name/time/weather only | revision, updated_at, content_digest |
| Schema head | 41 | 42 (`v042_world_restore_provenance`) |

These are disposable-database checks, not a fidelity study.

### Round 237 EIDOLON presentation checks

| Scenario | Before | After |
| --- | --- | --- |
| Day vs night palette | identical palette | sky colour and lighting differ |
| Fog weather | no visual field | `fog_density` 0.65 and fog fill |
| Unknown atmosphere label | n/a | deterministic neutral fallback |
| Two saved worlds, same recipe | identical nested `world_id` | distinct nested IDs, identical content digest |
| Atmosphere edit | text metadata only | regenerated palette/lighting, authored props and nested ID preserved |

Disposable-database checks; not a fidelity or human study.

### Round 238 create-contract checks

| Scenario | Before | After |
| --- | --- | --- |
| Session creation | 200, no Location | 201 + `Location`, canonical GET 200 |
| Saved world / import / branch | 200, no Location | 201 + `Location`, canonical owner-scoped GET |
| Custom scenario | 200, no Location | 201 + `Location`, canonical owner-scoped GET |
| `/worlds/saved/compare` after adding GET-by-id | n/a | static route still matches before `{world_id}` |

Additive HTTP contract change; no measurement implications.

### Round 239 export resource bounds

| Check | Result |
| --- | --- |
| Streamed document vs in-memory export | content-equivalent ignoring timestamps/nested checksums |
| Integrity digest recomputation | verifies on the streamed document |
| Session serialization | one session at a time |
| Section transfer to response file | 1 MiB chunks |
| Temp section directory | removed after success and on failure |

Memory-bound check on a disposable fixture; no production load claim.

### Round 240 database-encryption posture

| Check | Result |
| --- | --- |
| Plaintext SQLite header | identified as `plaintext_sqlite` |
| Absent database | `absent`, never reported as encrypted |
| `IMAGINA_REQUIRE_ENCRYPTED_DB=1` | startup raises, no silent plaintext |
| Default deployment | runs with `explicit_limitation` status |
| `/api/health` | exposes posture without secrets |

This is a guard and disclosure, not encryption; G-012 remains open.

### Round 241 route reachability

| Check | Result |
| --- | --- |
| Application method/path pairs | 537 |
| Duplicate or shadowed entries before | 11 |
| After namespacing and specificity sort | 0 |
| V23 studio endpoints reachable | 18 paths under `/protocol-studio` |
| Regression coverage | whole-app duplicate/shadow audit + builtin library probe |

Reachability is a routing property, not an executed end-to-end study.

### Round 242 response-shape snapshots

| Check | Result |
| --- | --- |
| Critical platform read routes covered | 9 |
| Assertion | exact top-level key set |
| Drift detection | undocumented key change fails the gate |
| OpenAPI response models | still absent (G-291 mitigated, not repaired) |

Contract snapshot only; no live client was exercised.

### Round 243 unsafe-path probes

| Request path | Result |
| --- | --- |
| `/api/imagina/protocols/%2e%2e/%2e%2e/Windows` | 400 `unsafe resource path` |
| `/api/imagina/protocols/a%5Cb` | 400 |
| `/api/imagina/protocols/C:` | 400 |
| `/api/imagina/protocols/ordinary-user` | 200 |

HTTP-boundary probes only; internal callers are unchanged.

### Round 244 targeted probes

| Check | Result |
| --- | --- |
| Export `scope` present in streamed and in-memory export | yes, identical |
| Export names legacy exclusions | yes |
| Worker `remote_id` `../../admin` | `..%2F..%2Fadmin`, no `/../` segment |
| `C:temp` resource path | 400 |

### Round 246 keyboard and motion E2E

| Check | Result |
| --- | --- |
| First Tab stop after hydration | `Skip to content` |
| Enter on skip link | focus moves to `#main` |
| Reduce-motion toggle | `data-motion="reduced"` |
| Reload persistence | still checked, still reduced |
| Automated test | **2 passed** (Chromium only) |

### Round 247 targeted Playwright matrix

| Project | Specs | Result |
| --- | --- | --- |
| chromium | all workflow specs | 52 passed |
| firefox-accessibility | keyboard/motion | 2 passed |
| webkit-accessibility | keyboard/motion | 2 passed |
| Total | 56 | **56 passed in 1.6 min** |

Serial workers; automated browsers only, no assistive-technology users.
