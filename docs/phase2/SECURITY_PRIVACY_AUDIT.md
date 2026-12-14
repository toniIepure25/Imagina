# IMAGINA Phase II — Security and Privacy Audit (Working Tree)

**Audit type:** code and runtime-path audit of the local unified platform. This is not a penetration
test of a deployed service, and no external infrastructure was changed.

**Baseline commit:** `4270748aa1084a7829671ef6a5212b3fdf89c4a1`; all repairs below are uncommitted.

**Scope:** `backend/app/core/platform/`, `backend/app/api/platform.py`, local SQLite deletion and
export paths, frontend trial rendering for APIT.

---

## 1. Trust model actually implemented

| Property | Observed reality | Consequence |
| --- | --- | --- |
| Deployment | Local, single-user, no authentication | Pseudonym strings are client-supplied, not identities |
| Session ownership | `user_id` supplied by the client | Ownership checks are consistency boundaries, not authentication |
| Transport | Local HTTP; no TLS termination in the app | Anyone with local access can call the API |
| Persistence | Plaintext SQLite on disk | OS-level disk encryption is the only at-rest protection |
| Locks | Process-local `asyncio.Lock` | Not a multi-process or multi-host guarantee |
| Signing | Local Ed25519 key | Integrity relative to a local key; not identity, trusted time, or notarization |
| Network | No telemetry, cloud sync, or external model calls | No participant data leaves the machine |

The audit therefore treats the following as **accepted local risk**, not a repaired control:
unauthenticated session read/export/delete by a holder of a 128-bit session id (G-035). The
pseudonym boundary is enforced for worlds, scenarios, protocols, reviews, and erase; sessions remain
the exception.

---

## 2. Critical and high findings repaired in this slice

| ID | Finding | Repair | Regression evidence |
| --- | --- | --- | --- |
| G-024 | Expert-authorization gate only ran in `preview_protocol`; a gated authored protocol could launch and record steps with zero reviews | Gate `create_session` and every `record_preparation_step` through `_preparation_authorized` | `test_platform.py` gated-protocol test now asserts launch refusal before approval and launch success after approval |
| G-025 | `consent.optional_sensors` was stored but never read; neural and replay data were accepted without consent | `_require_sensor_consent` rejects all `SENSITIVE_MODALITIES` when consent is false | New refusal test plus updated observation/replay tests that explicitly consent |
| G-026 | `DELETE /data/users/{id}` and `DELETE /data` left `platform_world_revisions` (name, scene JSON, weather) behind and hid them from counts/export | Count, export, and delete revisions with their worlds | Erase test asserts `world_revisions` count and global count |
| G-027 | `delete_session` left `platform_protocol_sessions` rows with arm and score; APIT provenance could dangle | Delete N-of-1 attachments and null APIT session links in the same transaction | Session-deletion test inserts an attachment and asserts it is gone |
| G-028 | `comfort_before < 4` was blocked only in preview; launch created a playable low-comfort session | Enforce the threshold at launch with `PlatformForbidden` | Low-comfort launch test |
| G-030 | `guided_preparation` scheduled a 24 h follow-up but had no follow-up phase, leaving a permanently impossible reminder | Create a follow-up only when the workflow declares a follow-up phase | Guided-preparation test asserts no follow-up |
| G-031 | A custom scenario could be launched by a different pseudonym | `_resolve_scenario` checks the owner; all session paths pass the session user | Cross-pseudonym API test returns 403 |
| G-032 | Sensor replay accepted `source=simulated-*` with `research_local`, unlike the observation path | Apply the same simulated-source rule to replay | Replay provenance tests |
| G-037 | APIT withdrawal freed a block slot, allowing a later participant to duplicate an arm position | Persist withdrawn slots in `platform_apit_withdrawals` and allocate from all consumed slots (migration v039) | Withdrawal test asserts the replacement slot is new |
| G-038 | APIT accepted duplicate stage assessments and recorded retention at t=0 | Reject an existing stage and apply the retention-delay gate in `record_assessment` | Duplicate-stage and immediate-retention tests |
| G-049 | No caller-facing consistent platform backup | `backup_to` uses `VACUUM INTO`, verifies `quick_check`, and reopens the snapshot | Backup drill; 2 passed |
| G-053 | Backup snapshots were plaintext | AES-256-GCM/PBKDF2 envelope; authenticated restore; CLI | 5 tests passed; live DB still plaintext |
| G-056 | Backup passphrase could not be rotated | in-memory re-encryption and `rekey` CLI | Old envelope fails under the new passphrase |
| G-057 | Backup integrity required a restore | `verify` CLI; in-memory SQLite deserialization, no plaintext temp copy | Wrong key fails before `quick_check` |
| G-058 | Envelope parser accepted malformed parameters | Bounded KDF, salt/IV/ciphertext length checks in backup and export parsers | Malformed-field tests pass |
| G-059 | Restore and export temps used ambient permissions | Owner-only `0o600` creation, atomic replace, cleanup | POSIX mode assertion; Windows mode bits are advisory |
| G-140 | Export decryptor accepted unbounded KDF/malformed parameters and ambient output | Iteration cap, length checks, private atomic output | Export tests cover each field and no leftover temp |

Additional repaired integrity issues: duplicate `GET /scenarios` route (G-033), non-idempotent
protocol review POST (G-034), and non-idempotent phase advance (G-029; optional `request_id`).

---

## 3. Remaining privacy and security risks

| ID | Risk | Status |
| --- | --- | --- |
| G-010 | Session locks are process-local; phase/status, trial answer/assignment, stage/step, retention, and reflection have database guards | Mitigated; generic observation/replay duplicates and multi-worker deployment remain unsupported |
| G-011 | No authentication or server-side authorization | Accepted for the documented local single-user product |
| G-012 | Live SQLite database is plaintext; deleted rows are overwritten and WAL truncated | Open; requires OS disk encryption or an encrypted-store design |
| G-019 | No full chaos suite; killed-writer rollback and CAS races are covered | Mitigated |
| G-035 | Session read/export/delete not pseudonym-scoped | Accepted local risk; must be fixed before any multi-user deployment |

**No claim is made that the platform is secure against a hostile local user.** The repairs remove
specific authorization and deletion defects; they do not add authentication, encryption, or a
multi-tenant boundary.

---

## 4. Verification commands

```powershell
cd backend
python -m pytest app/tests/test_platform.py app/tests/test_platform_apit.py -q
python -m ruff check app/core/platform app/api/platform.py app/tests/test_platform.py app/tests/test_platform_apit.py
```

```powershell
cd frontend
npm run lint
npm run build
```
