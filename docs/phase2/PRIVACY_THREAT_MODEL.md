# IMAGINA Phase II — Privacy Threat Model

**Scope:** the local unified platform, its SQLite store, exports, and the browser session runner.
**Out of scope:** cloud deployment, multi-tenant hosting, clinical records, and any live neural device.
No participant data was collected for this document.

---

## 1. Data flows

| Flow | Data | Destination | Protection in the current code |
| --- | --- | --- | --- |
| Session creation | pseudonym, goal, consent, workflow | local SQLite | local file permissions only |
| Trial answering | item, answer, latency, confidence | local SQLite | server-side scoring; export omits answer keys |
| Observations | self-report, behavioural, sensor windows | local SQLite | `optional_sensors` gate; simulated-source rule |
| APIT | allocation, stage scores, timing, operator-entered session links | local SQLite | sealed blocks; no condition leak in public view; links labelled unverified |
| Saved worlds | template, seed, scene JSON, revisions | local SQLite | pseudonym ownership |
| Export | session/data bundle | user-chosen local file | optional encrypted export; integrity signature |
| Deletion | sessions, worlds, revisions, scenarios, protocols, reviews | local SQLite | explicit table coverage, tested |

There is **no telemetry, cloud sync, external model call, or network upload** in the audited platform
code. A future integration that adds any of these would invalidate this model.

---

## 2. Assets and adversaries

| Asset | Sensitivity | Primary adversary |
| --- | --- | --- |
| Pseudonym-linked session history | Medium | Another local OS user, or a network caller if exposed |
| Sensor/neural replay windows | High (if real) | Local file reader; accidental export |
| Free-text reflections | High | Local file reader; unredacted export |
| APIT arm assignment | High for trial integrity | Operator or participant inspecting local files |
| Signing key | High | Local file reader |
| Saved-world intent | Medium | Another pseudonym using the API |

Assumed adversary capabilities: local unprivileged process, access to the API port if bound to
localhost or a LAN interface, ability to call endpoints directly, and ability to read any file the
OS permits. The model does **not** assume a hostile administrator or malware with the user's
privileges.

---

## 3. Threats and controls

| ID | Threat | Control | Residual risk |
| --- | --- | --- | --- |
| T-01 | Cross-pseudonym world/scenario/protocol access | owner checks in service methods; tests | Sessions remain id-scoped (G-035) |
| T-02 | Sensor data without consent | `optional_sensors` enforced for sensitive modalities | Existing plaintext rows are not re-encrypted |
| T-03 | Erase leaves derived data | revisions, N-of-1 links, withdrawals, APIT rows, authored protocols, and preparation authorizations included in counts and deletion | OS backups and SQLite free pages may retain data |
| T-04 | Export leaks answer keys or secrets | export omits `answer_json`; no secret fields | User-selected destination can be public |
| T-05 | Simulated signals presented as real | source labels; replay rejects simulated source unless authorized as simulated | A malicious caller can still label synthetic data as `research_local` if the schema permits; provenance is not cryptographic |
| T-06 | Unauthorized authored protocol | expert gate at launch and each step | Reviewer identity is a local string, not verified |
| T-07 | Database theft at rest | none beyond OS disk encryption | Plaintext SQLite (G-012) |
| T-08 | Network interception | none; local HTTP | No TLS |
| T-09 | Resource exhaustion | bounded observation windows; 2 MB API body cap with 413 | No global rate limit or disk quota in the app |
| T-10 | Dependency compromise | npm production audit clean after Next 16.5.0 upgrade; pip-audit project resolution clean; SBOM inventory | No Python lockfile; installed backend closure has 5 vulnerable packages; dev-only Vitest advisories |
| T-11 | Prompt injection via imported text | no LLM in the runtime; no document import path | Would need a new threat model if added |
| T-12 | APIT export includes another pseudonym's session metadata via an operator-entered link | export labels links `operator_entered_unverified` and forbids identity interpretation (G-162) | No authenticated ownership check; a link still includes the joined session metadata (G-035) |
| T-12 | Re-identification from pseudonym | pseudonyms are user-supplied | No k-anonymity or aggregation guarantee |
| T-13 | Cross-site framing or referrer leakage | global `nosniff`, `no-referrer`, `DENY` framing, permissions policy, same-origin opener/resource policy, cross-domain policy disabled | No CSP; local service has no authentication |
| T-14 | Browser cache retains cognitive observations | `Cache-Control: no-store` on every `/api/` response; E2E header probe | Non-compliant intermediaries or OS swap may still retain copies |
| T-15 | Cross-site WebSocket hijacking of a local session | session socket rejects foreign `Origin`; studio socket already did | No authentication; an attacker with a session ID and no browser Origin is still accepted |

---

## 4. Privacy claims that are and are not supported

**Supported:** local storage; explicit optional-sensor consent; pseudonym-scoped worlds, scenarios,
protocols, reviews, and erase; export that omits answer keys; optional encrypted portable export.

**Not supported:** anonymity, GDPR/medical-device compliance, encryption at rest, secure deletion
from backups or flash media, multi-user isolation, or protection from a local administrator.

---

## 5. Required before any shared deployment

1. Authentication and server-side authorization, with sessions scoped to an authenticated principal.
2. TLS or a documented trusted-local transport boundary.
3. Database encryption with key management and tested restore.
4. A data-retention schedule and verifiable secure deletion.
5. Dependency vulnerability scanning and a Python lockfile.
6. An independent privacy review and, where human data is involved, ethics approval.
