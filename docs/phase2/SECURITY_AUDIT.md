# IMAGINA Phase II — Security Audit

This is the top-level security finding register. The detailed evidence, affected paths, and
regression tests are in [`SECURITY_PRIVACY_AUDIT.md`](SECURITY_PRIVACY_AUDIT.md). The data-flow and
adversary model is in [`PRIVACY_THREAT_MODEL.md`](PRIVACY_THREAT_MODEL.md); deletion semantics are in
[`DATA_LIFECYCLE_MATRIX.md`](DATA_LIFECYCLE_MATRIX.md).

---

## 1. Verdict

**No security certification is claimed.** The platform is a local, single-user research prototype
with no authentication, no transport encryption, and a plaintext SQLite store. The repairs below
remove specific authorization and deletion defects; they do not make the system secure against a
hostile local user or safe for multi-user deployment.

---

## 2. Resolved in this slice

| ID | Finding | Severity | Evidence |
| --- | --- | --- | --- |
| G-024 | Expert-authorization gate bypassed at session launch and preparation steps | Critical | launch refusal before approval, success after; step re-check |
| G-025 | `optional_sensors` stored but not enforced | Critical | sensitive-modality refusal test |
| G-026 | World revision history survived pseudonym and full erase | Critical | erase count assertions |
| G-027 | Session deletion left N-of-1 links and APIT provenance | High | attachment cleanup test |
| G-028 | Low comfort could launch a playable session | High | launch rejection test |
| G-031 | Custom scenario could be launched by another pseudonym | High | cross-pseudonym 403 test |
| G-032 | Simulated sensor replay could be stored as local research data | High | provenance tests |
| G-034 | Duplicate review POST inflated review counts | Low | idempotent-review test |
| G-033 | Duplicate `GET /scenarios` route | Low | dead handler removed |
| G-148 | Full erase left APIT trials/assessments, block allocations, and authored protocols | High | erase counts + integrity regression test |
| G-149 | Portable export omitted authored preparation protocols | Medium | export count + row presence test |
| G-150 | Full erase and export omitted preparation authorization decisions | High | erase counts + authorization row test |
| G-151 | Integrity audit missed authorizations for unknown protocols | Medium | dangling-authorization integrity test |
| G-152 | Pseudonym erase left attributed preparation authorizations | High | erase count + attributed-authorization test |
| G-154 | Integrity audit missed protocol reviews for unknown protocols | Medium | dangling-review integrity test |
| G-155 | Erase counts read outside the write transaction | Medium | atomic erase test |
| G-156 | Settings erase copy understated removed data | Medium | disclosure copy review |
| G-158 | Full erase lacked a machine-readable scope | Medium | API/UI scope and regression assertion |
| G-159 | Pseudonym erase omitted retained authored protocols | Medium | scope/UI exclusion and regression assertion |
| G-160 | Integrity report missed orphan protocol links and world revisions | Medium | three orphan checks, two counts and corruption-test assertions |
| G-161 | Integrity report did not verify APIT condition against sealed allocation | Medium | allocation-consistency check and targeted test |
| G-162 | APIT session links are operator-entered and unverified | Medium | export provenance labels and boundary note; residual cross-pseudonym link risk under G-035 |
| G-163 | APIT assessment session IDs bypassed link normalization | Low | `_session_link` reused; padded-ID test |
| G-164 | Withdrawal tombstones were not checked against sealed slots | Medium | `apit_withdrawal_slot` integrity code and test |
| G-165 | APIT participant lookups ignored the experiment | Medium | experiment-scoped lookup and cross-experiment test |
| G-166 | APIT enroll accepted an experiment the service could not operate | Medium | enrollment experiment bound to service; rejection test |
| G-167 | APIT withdrawal was not scoped to the experiment | High | `_enrollment` check before withdrawal; cross-experiment test |
| G-168 | Integrity inventory omitted block-allocation, withdrawal and review counts | Low | three counts added; ledger test |
| G-169 | APIT trial answers accepted unbounded nested response payloads | Medium | bounded depth, counts, strings and 8 KiB serialized size; schema test |
| G-171 | Integrity orphan checks loaded every authorization and review row | Low | SQL join plus LIMIT 10 sampling |
| G-172 | APIT assessment metadata accepted an unbounded JSON payload | Medium | shared bounded-mapping validator; schema test |
| G-173 | Observation value and provenance accepted unbounded nested JSON | Medium | shared helper applied to observation fields; schema test |
| G-174 | Session experience, phase payload and training answers accepted unbounded JSON | Medium | shared helper applied to three persisted request fields; schema test |
| G-175 | APIT analysis did not report stage-prerequisite deviations | Medium | descriptive counts/details in analysis; research-page warning; test |
| G-176 | Stage-prerequisite reporting ignored reversed assessment order | Medium | sequence-aware check; reversed-order test |
| G-177 | Documentation normalization overwrote round evidence | Medium | recovered R185–R189, explicit normalization note, current summary counts |
| G-178 | Sensor replay and world bundle provenance accepted unbounded JSON | Low | shared bounded-mapping validator; replay schema test |
| G-180 | APIT participant IDs with surrounding whitespace were silently stored | Low | padded ID rejected; test |
| G-181 | APIT trial answering and stage completion were not experiment-scoped | High | `_enrollment` before answer/complete; two-service test |
| G-182 | APIT pseudonyms are globally unique despite per-experiment wording | Medium | explicit global-uniqueness conflict; limitation documented |
| G-183 | Direct APIT answers bypassed response-shape and confidence checks | Low | service-level validation; trial stays assigned |
| G-184 | Malformed authored world props raised an unhandled AttributeError | Low | non-mapping props rejected as PlatformInvalid; bundle test |
| G-185 | Saved-world creation and rename accepted blank names/pseudonyms | Low | stripped-name and user validation; regression test |
| G-186 | Direct APIT assessments accepted boolean scores and unbounded metadata | Low | numeric-type checks and bounded metadata; regression test |
| G-189 | A pending APIT trial could be answered after its stage result was recorded | Medium | stage-assessment check freezes pending trials; regression test |
| G-190 | Boolean APIT expectancy was coerced to 1 | Low | strict integer at schema and service; regression test |
| G-191 | Boolean APIT score/confidence were coerced before service validation | Medium | strict schema floats; schema regression test |
| G-192 | Boolean analysis-plan sample size/looks were coerced | Medium | strict integer fields/list items; schema regression test |
| G-198 | A stale phase-advance retry could skip two phases | High | optional server-checked `from_phase`; runner sends current phase; regression test |
| G-201 | Manual APIT assessments could claim trial-runner provenance | Medium | server-owned `origin` overrides caller metadata; origins counted in analysis |
| G-204 | Concurrent identical protocol reviews could both insert | Medium | check-and-insert serialized per protocol/digest/reviewer; gather test |
| G-205 | User erasure left dangling APIT session links | Medium | both APIT session columns nulled before session delete; regression test |
| G-206 | Session delete could race protocol-session attach | Low | shared per-session lock; process-local and inherits accepted G-010 |
| G-210 | Preparation silently recorded an uncollected comfort self-report | High | preparation advance no longer sends a default `comfort_after`; data is only recorded when explicitly supplied |
| G-214 | A pending session load could overwrite another session's view | Medium | runner remounted by `sessionId`; every load guarded by a sequence token |
| G-217 | Ancillary API failure discarded successful research data | Medium | independent `Promise.allSettled` resource handling, scoped errors |
| G-228 | Failed backup destroyed the previous good backup | High | `VACUUM INTO` temp sibling, validation, atomic replace; forced-lock test |
| G-229 | Restore accepted a foreign or older SQLite file over the live database | High | platform-schema check, downgrade refusal, pre-restore copy, sidecar cleanup; regression tests |
| G-231 | Answer keys for the answered and next trial were returned to the client | Critical | private answer/response fields stripped from both response records; atomic assignment still uses the private row; regression assertions |
| G-029 | Phase advance not idempotent | High | same `request_id` returns snapshot without a second transition |
| G-049 | No caller-facing consistent backup path | High | `VACUUM INTO` snapshot verified by `quick_check`; session recovery drill |
| G-053 | Backups were plaintext | High | AES-256-GCM/PBKDF2 envelope, authenticated restore, CLI; live DB remains plaintext |
| G-056 | Backup passphrase could not be rotated | Medium | in-memory `reencrypt_database` and `rekey` CLI; old envelope fails under the new passphrase |
| G-057 | Backup integrity required a restore | Medium | `verify` CLI checks authentication, hash, and SQLite `quick_check` via in-memory deserialization; no plaintext temporary copy |
| G-058 | Envelope parser accepted unbounded KDF cost and malformed parameters | Medium | PBKDF2 capped at 1,000,000 in backup and export parsers; salt, IV, and ciphertext lengths validated before decryption |
| G-059 | Restore, envelope, and decrypted-export temps used ambient permissions | Medium | owner-only `0o600` temp creation and atomic replace; POSIX mode assertion; failed temp removed |
| G-140 | Portable-export decryptor accepted unbounded KDF cost, malformed cipher parameters, and ambient-permission output | Medium | iteration cap, 16-byte salt/12-byte IV/16-byte ciphertext checks, owner-only atomic output; export tests |
| G-142 | Stale lockfile would install Next.js 16.2.5 despite package.json declaring 16.5.0 | High | `npm ci` now installs 16.5.0; production audit **0**; Vitest 195, lint, build pass |

---

## 3. Open or accepted

| ID | Risk | Status | Required action |
| --- | --- | --- | --- |
| G-010 | Process-local locks; phase/status, trial answer/assignment, stage/step, retention, and reflection have database guards | Mitigated | Generic observation/replay duplicates remain; multi-worker deployment unsupported |
| G-011 | No authentication or server-side authorization | Accepted local risk | Authenticate before any shared deployment |
| G-012 | Live SQLite database is plaintext at rest; deleted rows are overwritten and WAL truncated | Open | OS disk encryption or encrypted store; backups are now separately encrypted |
| G-019 | No full chaos suite; killed-writer, CAS, lock-contention, failed-migration, failed-backup-preservation, simulated disk-full, and process-kill-during-migration drills are covered | Mitigated | Add real filesystem-quota and remaining failure-mode drills |
| G-035 | Session read/export/delete not pseudonym-scoped | Accepted local risk | Scope to an authenticated principal |
| T-10 | npm production audit is clean from the repaired lockfile; constrained Python candidate closure has 0 advisories and passes the gate, but the shared interpreter still has 5 vulnerable packages and there is no full hash lock; dev-only Vitest chain retains advisories | Partial | Adopt the constrained install in deployment, add a hash lock and licence review, migrate Vitest |

---

## 3b. Dependency advisory remediation

`npm audit --omit=dev` before the repair reported 8 production advisories, including a critical
direct `next` 16.2.5 finding. The frontend now pins Next.js **16.5.0** and `eslint-config-next`
16.5.0; compatible `npm audit fix` updates followed. The production audit then reported **0**
advisories. `npm run lint`, `npm run typecheck`, `npm test` (46 files, 192 tests), and
`npm run build` passed under the upgraded version. The 11-page accessibility audit passed in Chromium
and the E2E workflow passed on a clean disposable database after adding `allowedDevOrigins` and
fixing two stale selectors/counts.

The development audit still reports 6 advisories in the Vitest/Vite chain; the proposed fix is a
breaking Vitest 5 upgrade and was not applied. Python dependencies remain unscanned. See
`DEPENDENCY_RISK_REPORT.md`.

---

## 3c. Python dependency audit

`pip-audit 2.10.1` resolved `backend/pyproject.toml` in an ephemeral environment and found **no
known vulnerabilities**. The installed shared interpreter is a different set: restricting the local
audit to the backend's 26-package recursive closure found **5 vulnerable packages** — anyio 4.9.0,
cryptography 45.0.5, idna 3.10, python-dotenv 1.1.1, and starlette 0.46.2 — carrying 18 advisory
IDs. Starlette 0.46.2 is constrained by FastAPI 0.116.0; clearing all seven Starlette advisories
requires a coordinated FastAPI upgrade. The shared interpreter was not modified because it serves
unrelated local projects.

A disposable candidate environment installed `backend[science,dev,neural]` with
`backend/constraints/security.txt`: FastAPI 0.165.1, Starlette 1.10.0, cryptography 51.0.0, anyio
4.16.0, idna 3.20, python-dotenv 1.2.4, setuptools 84.2.1. `pip-audit -l` found **0 vulnerabilities**
in the 104-package closure, `pip check` was clean, and the merge gate passed. Both backend Dockerfiles
now apply the constraints file. The shared interpreter remains on the vulnerable set. See
`DEPENDENCY_RISK_REPORT.md`.

---

## 3d. HTTP security headers

Live responses previously lacked baseline browser protections. The backend middleware and the Next.js
`headers()` configuration now set, on every response:

- `X-Content-Type-Options: nosniff`
- `Referrer-Policy: no-referrer`
- `X-Frame-Options: DENY`
- `Permissions-Policy: camera=(), microphone=(), geolocation=()`
- `Cross-Origin-Opener-Policy: same-origin`
- `Cross-Origin-Resource-Policy: same-origin`
- `X-Permitted-Cross-Domain-Policies: none`
- `/api/` request bodies are capped at 2 MB; declared oversize returns 413, streamed reads stop at the cap.
- Session WebSocket handshakes reject a present `Origin` outside the configured CORS allowlist
  (code 1008); the ANIMUS studio socket already did this.
- `Cache-Control: no-store` on every `/api/` response, so cognitive observations and session
  identifiers are not retained by browser caches

Verified with `curl -sI` against both `127.0.0.1:8000` and `127.0.0.1:3000`, a backend regression
test, and a full Chromium E2E run. The API cache header is covered by `test_api_smoke.py`. This is a baseline hardening layer, not a content-security policy,
authentication mechanism, or compliance claim.

---

## 3a. Round 233 encrypted-backup and signing hardening

An adversarial audit of encrypted backup, portable export and Ed25519 signing produced eight findings.
The restore path now validates decrypted bytes as a platform database before any write: every platform
data table must exist, the schema version must not be newer than the running code or older than the
platform schema, `PRAGMA foreign_key_check` must pass, and per-table counts are returned by verification.
This closes the absent-destination bypass and the spoofable `MAX(version)` identity. Corrupt authenticated
plaintext now raises one stable error instead of a traceback.

Owner-only permissions are applied through an explicit Windows ACL (`icacls /inheritance:r`) as well as
POSIX modes, covering signing keys, encrypted envelopes, restored databases and pre-restore copies.
The pre-restore copy is intentionally retained for operator recovery; it is plaintext and owner-restricted,
and operators should delete it after confirming the restored database starts. Automatic rotation is future
work (G-282), not a current guarantee.

Signature verification now requires the algorithm and scope it understands and recomputes the signed digest
from the verified payload, so tampered signature metadata is rejected. The browser rejects iteration counts
outside 200,000-1,000,000, malformed cipher/KDF/salt/IV fields and oversized ciphertext before key derivation;
the backend and offline script use the same floor.

## 3b. Round 234 API contract and input-boundary hardening

An adversarial review of the platform router, schemas and browser client produced ten findings. Six were
repaired, one mitigated and three remain open.

- **Validation responses no longer become 500s.** Pydantic echoes the rejected input in its error list;
  a JSON `NaN`/`Infinity` made the response itself unserialisable. A `RequestValidationError` handler now
  stringifies non-finite floats while preserving the 422 JSON contract.
- **Integer identifiers are strict.** Seeds, revisions, comfort ratings, counts and durations reject
  booleans and integral floats instead of coercing `true` to revision 1.
- **Pseudonyms have one contract.** World bodies and user query parameters now use the same ASCII pattern
  as sessions and protocols; path identifiers are bounded to 100 characters and a safe character set.
  This removes the split identity where a world pseudonym contained `../`, a newline or decomposed
  Unicode that the session endpoints rejected.
- **Erasure does not depend on a DELETE body.** Confirmation moved to a typed query parameter, so
  non-browser clients and OpenAPI generators can invoke `DELETE /data`,
  `DELETE /data/users/{id}` and `DELETE /apit/participants/{id}`.
- **Session listing is paginated.** `limit` and bounded `offset` are applied in SQL and echoed in the
  response; preparation history, world revisions and the world library remain unpaginated (G-288).
- **Signing-key no-ops return 200.** A request that creates nothing no longer reports 201.

Still open: create-response status/Location consistency (G-290), response models and an OpenAPI contract
test (G-291), and streaming or bounding full-data export (G-292). The router performs no ownership claims
that fail; the documented no-auth by-id session/participant/global-export reads remain G-035.

## 4. Verification

```powershell
cd backend
python -m pytest app/tests/test_platform.py app/tests/test_platform_apit.py app/tests/test_encrypted_backup.py app/tests/test_encrypted_export.py -q
python -m ruff check app/core/platform app/api/platform.py app/cli/db_backup.py ../scripts/decrypt_export.py
```

```powershell
cd frontend
npm run lint
npm run build
npx vitest run
```

The focused suites and lint/build pass. The current quick gate is 1,598 `core or research` tests with
0 failures. The full all-marker suite after an earlier repair slice ran 2,380 passed, 42
skipped, 103 failed in 39:15; all
103 are already marked `legacy`/`artifact_dependent`/`external_dataset` and require absent OpenMIIR
data or generated exports. See `MASTER_VALIDATION_REPORT.md` for the triage and migration-head
correction.

## Export resource bounds (R239)

`GET /api/platform/data/export` now writes the export to a temporary file and returns it as a file response.
Sessions are serialized one at a time; section files are copied in 1 MiB chunks, so peak server memory does not
scale with the whole database and no second full JSON string is retained. The canonical SHA-256 digest is
computed incrementally over the same values, and a test asserts the streamed document is content-equivalent to
the in-memory export and that its integrity digest verifies. The temporary directory is removed by a response
background task; failures remove it immediately. This addresses the export memory-exhaustion finding G-292; it
does not add encryption or authentication to exports.

## Live-database encryption posture (R240)

`app.core.platform.db_security` inspects the first bytes of the configured database and reports, in
`GET /api/health`, whether the file is plaintext SQLite, opaque/absent, whether a SQLCipher driver is installed,
and whether the live database can be encrypted by this build (it cannot). Setting
`IMAGINA_REQUIRE_ENCRYPTED_DB=1` makes startup fail with an explicit message rather than run silently on
plaintext. This is a fail-closed deployment guard, not database encryption: portable backup encryption remains the
only encrypted-at-rest path, and operating-system volume encryption must supply host-level protection.

## Resource-path confinement (R243)

Legacy Imagina storage helpers join path parameters into filesystem paths. A global request middleware now rejects
null bytes, backslashes, exact `.`/`..` segments and drive-relative segments in the decoded HTTP path before
routing, returning 400. Tests cover encoded traversal, backslash and `C:` segments and confirm ordinary ids still
resolve. This is boundary enforcement for the HTTP surface; internal callers are unchanged and still rely on
caller-provided ids.

## Remote worker identifiers (R244)

`RemoteDiffusionProvider.status` and `cancel` now percent-encode the worker-supplied job id before inserting it
into the URL path, so a malformed or compromised worker cannot introduce a traversal segment. The provider still
trusts the configured worker origin; that trust boundary is unchanged.
