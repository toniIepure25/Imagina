# Encrypted Database Backups

**Scope:** backup files. **Not:** live SQLite encryption.

## Envelope

`app/core/platform/backup.py` creates an `imagina-encrypted-db-backup-v1` JSON envelope:

- AES-256-GCM ciphertext;
- PBKDF2-HMAC-SHA256 key, 200,000 iterations, random 16-byte salt;
- random 12-byte IV;
- version-bound associated data;
- SHA-256 of the plaintext database;
- plaintext byte count.

The snapshot is taken with SQLite's backup API into an in-memory database on Python 3.11+, so it is
consistent while the live database is open and no plaintext temporary snapshot is written to disk.
Python 3.10 falls back to a temporary snapshot file. The source database is never modified.

`verify_backup` deserializes the decrypted bytes into an in-memory SQLite database for
`PRAGMA quick_check`, so verification never writes a plaintext copy to disk.

## Commands

```powershell
cd backend
$env:IMAGINA_DB_BACKUP_PASSPHRASE = "a long local passphrase"
python -m app.cli.db_backup encrypt ..\data\imagina.db ..\data\imagina.backup.imagina-db.json
python -m app.cli.db_backup verify ..\data\imagina.backup.imagina-db.json
python -m app.cli.db_backup decrypt ..\data\imagina.backup.imagina-db.json ..\data\restored.db
$env:IMAGINA_DB_BACKUP_NEW_PASSPHRASE = "a new long local passphrase"
python -m app.cli.db_backup rekey ..\data\imagina.backup.imagina-db.json ..\data\imagina.rekeyed.json
```

Restoring over a live database requires `--force` and should only be done with the backend stopped.
Without `--force`, an existing destination is refused. With `--force`, both the destination and the
snapshot must be IMAGINA platform databases; a schema downgrade is refused. A valid restore copies the
displaced database and its `-wal`/`-shm` sidecars to a `pre-restore` name, then removes the stale
sidecars after the atomic replacement. Restoring to a new path remains permitted for a generic SQLite
fixture, such as the focused encryption tests.

## Verified behavior

`test_encrypted_backup.py` covers:

- round-trip encrypt/restore and row recovery;
- no plaintext substring in the envelope;
- wrong passphrase rejection;
- tampered ciphertext rejection;
- existing-destination refusal and `--force`; foreign-database and schema-downgrade rejection;
- preservation of the displaced database and removal of stale sidecars;
- short-passphrase rejection;
- CLI encrypt and restore;
- re-keying, including failure of the old passphrase on the new envelope;
- CLI rekey;
- verification without restoring, including wrong-passphrase rejection and a monkeypatched
  `mkstemp` that proves no plaintext temporary file is created;
- rejection of malformed iteration counts, salts, IVs, and ciphertexts;
- owner-only temp files on POSIX.

Observed: **17 passed in 2.28 s**.

## Limits

- The live database remains **plaintext**. This does not close G-012.
- The passphrase is supplied through an environment variable or prompt; there is no OS keychain,
  automatic rotation, or multi-user access control.
- Re-keying is a manual copy operation. It does not discover or rewrite old backup copies, so old
  envelopes remain decryptable with the old passphrase until they are destroyed.
- The envelope protects a backup copy, not a running server or its WAL files.
- Restore does not migrate schema versions. Over an existing destination it refuses a foreign or
  older snapshot, but it still does not run application migrations; start the application after
  restoring a compatible snapshot.
- A forgotten passphrase means the backup cannot be recovered.
- Encryption does not make an untrusted destination safe; file permissions and transport remain the
  operator's responsibility.
