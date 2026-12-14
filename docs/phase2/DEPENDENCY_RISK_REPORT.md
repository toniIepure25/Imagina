# IMAGINA Phase II — Dependency Risk Report

**Scan status:** live npm and Python audits were completed on 2026-12-03 and rechecked on 2026-12-06. The npm production audit is clean after the Next.js upgrade **and a Round 144 lockfile repair**; the earlier clean result had been measured against `node_modules`, while `package-lock.json` still pinned Next.js 16.2.5. The declared Python project resolves without a known advisory in
an ephemeral environment, but the **installed shared environment** contains vulnerable versions in
the backend dependency closure. A constrained candidate install now resolves to a clean closure;
there is still no full hash-pinned Python lockfile. This document separates those results; a
project-metadata audit is not the same as a reproducible install audit.

---

## 1. Declared runtime dependencies

| Ecosystem | Direct dependencies (observed) | Pinning |
| --- | --- | --- |
| Python | FastAPI 0.116.0, Pydantic 2.11.7, aiosqlite 0.22.1, uvicorn, httpx, cryptography | lower bounds in `backend/pyproject.toml`; some exact versions in the environment |
| JavaScript | Next.js 16.5.0, React 19.2.4, TypeScript 5.x, Tailwind 4, React Three Fiber, Playwright, Vitest | `frontend/package-lock.json` present |
| Native/browser | Chromium/WebKit via Playwright | test-time only |

The Python project has no lockfile, so transitive versions are not fully determined by the
repository. The frontend has a lockfile.

---

## 2. What the existing SBOM covers

`scripts/generate_sbom.py` emits CycloneDX 1.5 for declared direct Python packages and every
production package in the frontend lockfile. It explicitly does **not** resolve Python transitives,
scan vulnerabilities, determine licences, or attest reproducibility. A generated SBOM is an
inventory, not a security result. It was not regenerated for this report, so its dependency versions
may not match `frontend/package-lock.json`.

---

## 3. Production npm audit

Commands, run from `frontend/` with Node 20.9.0:

```powershell
npm audit --omit=dev --json
npm install next@16.5.0 eslint-config-next@16.5.0 --save-exact
npm audit fix
npm audit --omit=dev --json
```

| State | Production advisories |
| --- | ---: |
| Before, Next.js 16.2.5 | **8** (2 moderate, 4 high, 2 critical) |
| After Next.js 16.5.0 | 4 (2 moderate, 1 high, 1 critical) |
| After compatible `npm audit fix` | **0** |

The pre-upgrade direct critical item was `next` 16.2.5, with advisories including unauthenticated
remote code execution on Windows-hosted servers and in the Image Optimization API, cache
poisoning, and server-side request forgery. The residual critical item was transitive `cross-spawn` 7.0.0–7.0.6.

**Round 144 correction.** The clean audit above had been run against the installed tree. Inspection
showed `frontend/package.json` and `node_modules` at Next.js 16.5.0 while `frontend/package-lock.json`
still resolved **16.2.5**; a fresh `npm ci` would therefore have installed the vulnerable version. The
lockfile was regenerated and transitively updated, and `npm ci` was rerun from it. Tailwind CSS was
pinned to 4.2.4 because the refresh otherwise pulled an ESM-only `magic-string` through 4.3.5 and
broke the Vite 5 PostCSS loader. From the repaired lockfile: `npm ci` succeeds, the installed Next.js
is **16.5.0**, Vitest reports **195 passed**, lint and build pass, and `npm audit --omit=dev` reports
**0 vulnerabilities**. The production audit exits 0 only when the lockfile and installed tree agree.

This is a point-in-time registry result, not a guarantee. It does not cover the Python backend,
licence obligations, or a reproducible future install.

---

## 4. Development-only advisories

`npm audit` (including dev dependencies) still reports **6** advisories: 3 moderate, 1 high, and 2
critical. They are in the Vitest/Vite toolchain (`vitest`, `tinypool`, `vite`, `vite-node`,
`esbuild`, `@vitest/mocker`). They are not shipped in the production build. The production-only audit is **0**.

The suggested fix upgrades Vitest to 5.1.2, a major change from 2.1.9. It was **not applied**
because it requires Node.js 22 (`^22.12.0 || ^24 || >=26`), while this host runs Node 20.9.0, and it is unrelated to the shipped runtime. Development tooling should not process untrusted code or archives until the runtime and test-runner migration are approved.

---

## 5. Python audit

Tooling: `pip-audit` 2.10.1, installed temporarily and removed after the audit. The findings below are
point-in-time and are not reproducible without reinstalling it.

### 5a. Declared project metadata

```powershell
python -m pip_audit backend --progress-spinner off
```

This resolves the `backend/pyproject.toml` dependency set in an ephemeral environment. Result:
**no known vulnerabilities**. That is a statement about a fresh resolution, not about the versions
currently installed.

### 5b. Installed backend closure

The shared interpreter contains 365 distributions. Restricting the local audit to the recursive
closure of `backend/pyproject.toml` leaves **26 packages**, of which **5 have known advisories**
(18 advisory IDs):

| Package | Installed | Advisories | First fixed version |
| --- | ---: | ---: | ---: |
| anyio | 4.9.0 | 2 | 4.14.2 |
| cryptography | 45.0.5 | 7 | 48.0.1–50.0.0 depending on advisory |
| idna | 3.10 | 1 | 3.15 |
| python-dotenv | 1.1.1 | 1 | 1.2.2 |
| starlette | 0.46.2 | 7 | 0.47.2–1.1.0 depending on advisory |

`starlette` is constrained by FastAPI 0.116.0; remediating all seven advisories requires a FastAPI /
Starlette upgrade, not a standalone Starlette bump. The shared interpreter also serves unrelated
local projects, so packages were **not** upgraded in place. A dedicated virtual environment or
container with a locked dependency set is required.

### 5c. Remaining gaps

| Risk | Impact | Status |
| --- | --- | --- |
| No Python lockfile | A fresh install can resolve different transitives | Mitigated by `constraints/security.txt`; no full hash lock |
| Installed backend closure has 5 vulnerable packages | Runtime exposure depends on the vulnerable code path; not fully triaged | Shared interpreter unchanged; constrained install is clean |
| No licence review | Distribution or commercial use may violate a dependency licence | Open |
| SBOM lacks Python transitives and a legal licence review | Inventory under-reports the installed closure | Regenerated 2026-12-03 with direct-licence metadata; transitives still absent |
| Dev-only Vitest 2.x advisories | Local test tooling only | Accepted temporarily |

### 5d. Constrained candidate stack validation (Round 33)

A disposable Python 3.13 virtual environment was created outside the repository. It installed the
project with the new minimum pins and `backend/constraints/security.txt`:

```powershell
python -m venv $env:TEMP\imagina_r33_venv
& $env:TEMP\imagina_r33_venv\Scripts\python.exe -m pip install -c backend/constraints/security.txt -e "backend[science,dev,neural]"
```

Resolved runtime versions:

| Package | Candidate |
| --- | ---: |
| fastapi | 0.165.1 |
| starlette | 1.10.0 |
| cryptography | 51.0.0 |
| anyio | 4.16.0 |
| idna | 3.20 |
| python-dotenv | 1.2.4 |
| setuptools | 84.2.1 |

`pip-audit -l` on the resulting **104-package** closure reported **0 vulnerabilities**. `pip check`
reported no broken requirements. The merge gate was run in that environment; the result is recorded
in `BENCHMARK_RESULTS.md`.

This upgrade changes the minimum interpreter: FastAPI 0.165.1 and Starlette 1.10.0 declare
`Requires-Python >=3.11`, so `backend/pyproject.toml` now requires **Python 3.11+**. The Docker
images already use Python 3.12 and the validated workspace interpreter is 3.13. Python 3.10 is no
longer a supported install target for the pinned backend.

This validates a candidate install. It does **not** upgrade the shared interpreter in this workspace,
which still has the five vulnerable packages in section 5b, and it does not prove Docker builds or
licence compliance. `constraints/security.txt` is now applied by both backend Dockerfiles.

Before distribution, build a pinned Python environment, run `pip-audit` against it, regenerate the
SBOM, and record the database timestamp and full output. A zero exit code alone is not a licence or
compliance finding.

---

## 6. Verdict

**Frontend production dependencies were clean at the audit timestamp after upgrading Next.js to
16.5.0 and applying compatible transitive fixes.** A constrained Python candidate install resolves
to a 104-package closure with **0 known advisories** and passes the merge gate. The shared
interpreter in this workspace was deliberately left unchanged and still contains five vulnerable
packages, there is no full hash lockfile, licence obligations remain unreviewed, and the development
test toolchain retains known advisories. The platform must not be described as vulnerability-free,
compliant, or fully supply-chain audited.
