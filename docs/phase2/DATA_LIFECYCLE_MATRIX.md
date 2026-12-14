# IMAGINA Phase II — Data Lifecycle Matrix

**Status:** code-level description of the local working tree. It is not a legal retention policy and
does not claim compliance with GDPR, HIPAA, or medical-device rules.

---

## 1. Lifecycle by data class

| Data class | Created by | Stored in | Read/exported by | Erased by | Retention |
| --- | --- | --- | --- | --- | --- |
| Session | `POST /sessions` | `platform_sessions` | snapshot, export, reports | `delete_session`, `delete_user_data`, `delete_all_data` | until user deletes |
| Events | every lifecycle action | `platform_events` | snapshot, export, replay, audit | same as session | until user deletes |
| Trials and answers | `answer_trial` | `platform_trials` | export (answer key omitted), phase analysis | same as session | until user deletes |
| Observations | reflection, comfort, sensor replay | `platform_observations` | export, replay, analysis | same as session | until user deletes |
| Follow-up | session creation when workflow declares a follow-up phase | `platform_followups` | snapshot, export | same as session | until user deletes |
| Saved world | `POST /worlds` | `platform_worlds` | world list, export | world delete, user erase | until user deletes |
| World revision | each world save | `platform_world_revisions` | world history, export | world delete, user erase, all erase | until user deletes |
| Custom scenario | scenario authoring | `platform_custom_scenarios` | list/launch by owner | scenario delete, user erase | until user deletes |
| Authored protocol | content authoring | `platform_authored_preparation_protocols` | catalog, preview, local export | all-data erase | until erase |
| Protocol review | `POST /preparation/protocols/{id}/reviews` | `platform_protocol_reviews` | review count, export | reviewer pseudonym erase, all-data erase; there is no preparation-protocol delete path | until erase |
| Preparation authorization | expert decision | `platform_preparation_authorizations` | protocol gate, export; `evidence_missing` if a recorded review was erased | all-data erase; decision retained when only a reviewer erases | until erase |
| N-of-1 link | protocol registration | `platform_protocol_sessions` | protocol summary | session delete, user erase | until user deletes |
| APIT enrolment/assessment/trial | APIT endpoints | `platform_apit_*` | research export | participant withdrawal, erasure | until withdrawal or erase |
| APIT withdrawal tombstone | withdrawal | `platform_apit_withdrawals` | counts only | all-data erase | retained to prevent slot reuse; contains no participant id; the withdrawal transaction checkpoints/truncates the WAL |
| APIT registration | pre-analysis registration | `platform_apit_registrations` | research export | all-data erase | until erase |
| Signing key | local generation | key file | signing/verification | user file operation | until user deletes |

---

## 2. Deletion semantics

- `delete_session` removes the session, events, trials, observations, follow-ups, N-of-1 links, and
  nulls APIT session provenance. It does not delete unrelated worlds or protocols.
- Pseudonym erase removes sessions, worlds and their revisions, custom scenarios, registered N-of-1
  designs and their session attachments, reviews, attributed preparation authorizations, and
  N-of-1 links for that pseudonym. Authored
  preparation protocols have no pseudonym owner, are retained by pseudonym erase (stated in the
  response scope), and are removed only by all-data erase. APIT enrolments
  use a separate participant identifier and are removed only by APIT withdrawal or all-data erase.
- All-data erase removes APIT trials, assessments, enrolments, withdrawals, registrations, authored
  preparation protocols, preparation authorization decisions, and the other platform tables;
  withdrawal tombstones contain no participant identifier and are removed by the same action. The
  response returns a scope string that also states that legacy ANIMUS Studio and research tables
  outside the platform schema are excluded.
- Deletion connections set `PRAGMA secure_delete=ON`, and deletion paths checkpoint/truncate the WAL.
  This overwrites deleted rows in the live database file; a raw-byte regression test covers the
  session payload. It is not physical media sanitization: copies in backups, editor snapshots,
  filesystem journals, or SSD remapped blocks are outside the application's control.

---

## 3. Export and consent

- Session export omits `answer_json` and includes an explicit claim ceiling.
- APIT export is separated from platform data and carries a protocol digest.
- Authored preparation protocols are included as a top-level `authored_protocols` list.
- Preparation authorization decisions are included as `preparation_authorizations`.
- Optional encrypted export exists; a lost passphrase is unrecoverable.
- Sensor observations require `optional_sensors=true`; simulated sources must be labelled as
  simulated on replay.
- Consent withdrawal is implemented as deletion, not as a retroactive anonymization of already
  exported files.

---

## 4. Open lifecycle gaps

| Gap | Consequence |
| --- | --- |
| No automatic retention or expiry | Data persists indefinitely unless deleted |
| Backup snapshot and encrypted envelope exist; manual re-keying and no-restore verification work, but no automated restore or retention | A restore can resurrect deleted rows; old envelopes remain decryptable until destroyed; pre-restore plaintext copies are owner-restricted but retained until the operator deletes them; see `BACKUP_RESTORE_DRILL.md` and `ENCRYPTED_BACKUP.md` |
| No secure-erase proof | Flash/SSD copies may persist |
| Withdrawal tombstone has no participant id | Good for privacy, but cannot audit which participant withdrew without a separate consent record |
| Sessions are not pseudonym-scoped | A session id holder can read/export/delete (G-035) |

Both erase operations open `BEGIN IMMEDIATE` on the delete connection, compute the reported
counts in that same transaction, and roll back on failure.

## Export scope (R244)

`imagina-local-export-v1` now carries an explicit `scope` string: platform sessions, events, observations, trials,
follow-ups, APIT records, worlds and revisions, scenarios, protocols, reviews and authorizations. Legacy ANIMUS
Studio, research, neural and multimodal tables are excluded; a whole-database copy requires the encrypted backup.
