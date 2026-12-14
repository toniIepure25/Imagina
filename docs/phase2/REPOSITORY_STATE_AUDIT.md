# IMAGINA Phase II — Repository State Audit

**Snapshot:** Phase II Round 104, after the accessibility and test-reliability repairs. No commit, push, merge, or
publication was performed.

**Base commit:** `4270748aa1084a7829671ef6a5212b3fdf89c4a1`.

> **Round 144 refresh:** the current tree is **249 modified + 58 untracked files = 307 entries**
> (`git status --porcelain -uall`). Of the 249, **156 frontend files carry the mechanical
> `text-foreground/*` alpha-floor sweep** (1,043 utility occurrences raised to `/60`); the remainder is
> the Phase II work described below. The earlier **154-entry** figure collapsed untracked directories
> and is not directly comparable. `frontend/package-lock.json` now has real content changes (it had
> pinned Next.js 16.2.5 while `package.json` declared 16.5.0). No source or user work was discarded.
> The Round 104 breakdown below is retained as the audit trail and totals 158 at that earlier point.

---

## 1. Git state

| Field | Value |
| --- | --- |
| Branch | `main` |
| HEAD | `4270748` |
| Working tree | **dirty** — Phase II source, tests, migrations, and evidence |
| Tracked files modified | **104** |
| Untracked files | **54** (`git status --porcelain -uall`) |
| Remote state | not queried in this round; no push attempted |
| Destructive operations | none |

Classification of the 158 entries:

| Area | Modified | Untracked | Nature |
| --- | ---: | ---: | --- |
| Backend source | 31 | 4 | platform lifecycle, APIT, backup, body limit |
| Backend tests | 18 | 5 | regression, concurrency, backup, stream, WebSocket |
| Backend configuration | 3 | 1 | dependency constraints and test config |
| Migrations | 0 | 4 | v039–v042 |
| Frontend source/config | 36 | 1 | platform pages, components, API client, single-flight hook |
| Frontend tests | 0 | 5 | platform API, single-flight hook, base API, security headers, WebSocket |
| Phase II evidence | 0 | 32 | `docs/phase2/` deliverable set |
| Science documents | 0 | 3 | construct registry, validity matrix, claim audit |
| Other documentation | 10 | 0 | platform, AI, and capability docs |
| Root/scripts | 6 | 0 | verification, SBOM, README, ignore rules |

The full per-file list is reproducible with:

```powershell
git status --porcelain -uall
```

No existing user work was discarded. A generated `.pytest_tmp_gate_r94/` directory was removed
after confirming it contained only disposable pytest output; no tracked or source content was
deleted.

### Sensitive-path review

The dirty tree contains no tracked or untracked `.env`, SQLite database, key file, participant
export, or private dataset. This is a path-name review, not a content secret scan. A content scan
remains required before any publication.

---

## 2. Ignored and generated content

Observed ignored paths include:

- `.pytest_tmp/`, `.pytest_tmp2/`, `.pytest_cache/`, `.ruff_cache/`
- `.research/`, `artifacts/`, `.acl-recovery/`, `.codex-tmp/`
- `__pycache__/` directories
- `.next/`, `frontend/node_modules/`
- local database and export directories under `data/` (only `.gitkeep` files are tracked)

Policy: ignored content may be regenerated or is local evidence, but it must not be presented as a
committed deliverable. The `.research/` dossier and `artifacts/` outputs are local Phase II working
evidence.

---

## 3. Tracked sensitive-path check

`git ls-files` found only:

- `data/.gitkeep`
- `data/exports/.gitkeep`
- `data/sessions/.gitkeep`

No tracked `.env`, SQLite database, key file, participant export, or private dataset was found in
this check.

---

## 4. Build and test inventory

| Surface | Count / value | Notes |
| --- | --- | --- |
| Python test collection | **2,599 tests** | latest `pytest --collect-only` |
| Merge gate | **1,456 passed, 1,143 deselected** | `-m "core or research"`, 1841.72s |
| Focused platform tests | 94 passed | `test_platform.py` |
| Focused APIT tests | 45 passed | `test_platform_apit.py` |
| Platform API routes | 85 decorators | `backend/app/api/platform.py` |
| Platform frontend pages | 11 | `frontend/app/platform/**/page.tsx` |
| Platform frontend components | 25 `.tsx` files | `frontend/components/platform/` |
| Frontend tests | 45 files / **188 tests** | latest full Vitest run |
| Migration head | **42** | `v042_world_restore_provenance` |
| Backend modules in platform core | 18 `.py` files | includes APIT, backup, signing |

The collection count is not a quality metric. It includes legacy and research suites outside the
platform layer. Passing tests are evidence of regression protection only where the tests exercise
the invariant in question.

---

## 5. Dependency and environment state

Observed directly:

- Python 3.13.5
- FastAPI 0.116.0
- Pydantic 2.11.7
- aiosqlite 0.22.1
- Starlette 0.46.2
- Node 20.9.0, Next.js 16.5.0, React 19.2.4

The repository contains a CycloneDX SBOM and an optional release-manifest script. Their presence is
not evidence that the current dependency graph is vulnerability-free. The dependency risk report
records the remaining advisories and the dev-only scope of the Vitest findings.

---

## 6. Evidence artifacts

| Artifact | Status |
| --- | --- |
| `docs/phase2/BASELINE_AUDIT.md` | current |
| `docs/phase2/REPOSITORY_STATE_AUDIT.md` | this file |
| `docs/phase2/ARCHITECTURE_REALITY_MAP.md` | current |
| `docs/phase2/GAP_REGISTER.json` | **141 findings: 124 repaired, 9 mitigated, 3 open, 3 blocked external, 3 accepted risks** |
| `docs/science/*` | construct registry, validity matrix, claim audit |
| `docs/phase2/APIT_STATISTICAL_SIMULATION.md` | synthetic simulation only |
| `docs/phase2/EIDOLON_FIDELITY_BENCHMARK.md` | synthetic benchmark only |
| Full backend gate | passed; see `BENCHMARK_RESULTS.md` |
| Frontend lint/type/build | passed |
| Browser E2E | Chromium flagship flow passed, 0 console errors |
| Encrypted backup drill | see `BACKUP_RESTORE_DRILL.md` |
| Crash recovery drill | see `CRASH_RECOVERY_DRILL.md` |

New code artefacts:

| Path | Purpose |
| --- | --- |
| `backend/app/storage/migrations/v039_apit_withdrawal_slots.py` | Withdrawal tombstones without participant identifiers |
| `backend/app/storage/migrations/v040_apit_unique_trial_index.py` | One trial per participant/stage/index |
| `backend/app/storage/migrations/v041_apit_unique_stage_assessment.py` | One stage assessment per participant/stage |
| `backend/app/evaluation/eidolon_fidelity.py` | Reference-versus-scene fidelity scorer and perturbation harness |
| `backend/app/core/platform/backup.py` | AES-256-GCM encrypted backup envelope and restore checks |
| `backend/app/core/body_limit.py` | Request-body size guard |
| `backend/app/cli/db_backup.py` | Local backup/restore command |
| `frontend/lib/__tests__/api.test.ts` | API request and error contract |
| `frontend/lib/__tests__/security-headers.test.ts` | Header contract |
| `frontend/lib/__tests__/websocket.test.ts` | Reconnect and message contract |

---

## 7. Preservation and commit recommendation

The working tree contains the complete Phase II repair and evidence set, not only the first repair
slice. Before any commit:

1. Re-run the focused and merge-gate backend suites in a clean temp directory.
2. Re-run frontend lint, type-check, tests, and build.
3. Re-run the Chromium flagship flow and the accessibility checks.
4. Review the current 154-entry diff for unrelated changes and generated files.
5. Run a content secret scan and a dependency audit on the exact commit candidate.
6. Obtain explicit authorization for the commit and push.

No commit is made by this audit. The dirty state is intentional and documented.
