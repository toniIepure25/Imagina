# Backup and Restore Drill

**Scope:** local SQLite platform database. **Status:** verified on disposable databases only.

## Why

A live SQLite file plus its WAL sidecar is not a safe backup unit. Copying only `platform.db` can
silently omit committed WAL content or capture a torn snapshot. Migration backups already used
`VACUUM INTO`; the platform itself had no equivalent, verifiable, caller-facing path.

## Implementation

`PlatformStore.backup_to(destination)`:

1. resolves the live database path from `PRAGMA database_list`;
2. rejects `:memory:` and the live database itself;
3. creates the destination directory;
4. writes a consistent snapshot to a unique temporary sibling with `VACUUM INTO`;
5. reopens the temporary snapshot and runs `PRAGMA quick_check`;
6. counts `platform_sessions` and reads the migration head;
7. deletes only the temporary file and raises if integrity is not `ok`;
8. atomically replaces the destination only after validation. A failure leaves any previous backup
   byte-identical.

It returns:

```json
{"path": "...", "integrity": "ok", "sessions": 1, "migration_version": 39}
```

The method is explicit and offline-style. It is not wired to an API endpoint and does not overwrite
the live database.

## Drill

```powershell
cd backend
python -m pytest app/tests/test_platform.py -k backup -q --timeout=300 --basetemp=.pytest-tmp-backup
```

Observed result: **3 passed**, including a forced lock failure that proves the previous backup is
preserved byte-for-byte.

The drill creates a session, takes a backup, verifies integrity/count/migration head, opens a new
`PlatformStore` on the backup, and confirms the session snapshot survives. A second test confirms the
live database is rejected as a destination.

## Restore boundary

This proves the snapshot is consistent and readable. It does **not** prove zero-data-loss restore on a
running server, encrypted backup, off-device replication, retention policy, or disaster recovery time.
Restore is still an operator action on a stopped/disposable instance. Multi-process crash recovery
remains open in `GAP_REGISTER.json`.
