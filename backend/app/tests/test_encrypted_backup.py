"""Tests for encrypted local database backups."""
from __future__ import annotations

import base64
import json
import os
import sqlite3
import stat
import subprocess
from pathlib import Path

import pytest

from app.cli.db_backup import main
from app.core.platform import backup
from app.core.platform.backup import (
    decrypt_database,
    encrypt_database,
    reencrypt_database,
    verify_backup,
)
from app.core.platform.file_permissions import restrict_to_owner


def _database(path: Path, value: str = "private reconstruction") -> Path:
    db = sqlite3.connect(path)
    try:
        db.execute("CREATE TABLE payload (value TEXT NOT NULL)")
        db.execute("INSERT INTO payload (value) VALUES (?)", (value,))
        db.commit()
    finally:
        db.close()
    return path


def _platform_database(path: Path, version: int = 41, value: str = "platform") -> Path:
    from app.core.platform.store import _DATA_TABLES

    db = sqlite3.connect(path)
    try:
        db.execute("CREATE TABLE schema_version (version INTEGER NOT NULL)")
        db.execute("INSERT INTO schema_version (version) VALUES (?)", (version,))
        for table in sorted(set(_DATA_TABLES.values())):
            db.execute(f"CREATE TABLE {table} (id TEXT)")
        db.execute("CREATE TABLE payload (value TEXT NOT NULL)")
        db.execute("INSERT INTO payload (value) VALUES (?)", (value,))
        db.commit()
    finally:
        db.close()
    return path


def test_encrypted_backup_round_trip(tmp_path):
    source = _platform_database(tmp_path / "live.db", value="private reconstruction")
    encrypted = tmp_path / "backup.imagina-db.json"
    metadata = encrypt_database(source, encrypted, "correct horse battery staple")
    assert metadata["schema_version"] == "imagina-encrypted-db-backup-v1"
    assert metadata["plaintext_bytes"] > 0
    assert b"private reconstruction" not in encrypted.read_bytes()

    restored = tmp_path / "restored.db"
    decrypt_database(encrypted, restored, "correct horse battery staple")
    db = sqlite3.connect(restored)
    try:
        row = db.execute("SELECT value FROM payload").fetchone()
        assert row[0] == "private reconstruction"
    finally:
        db.close()


def test_restore_writes_private_files(tmp_path, monkeypatch):
    source = _platform_database(tmp_path / "live.db")
    encrypted = tmp_path / "backup.imagina-db.json"
    encrypt_database(source, encrypted, "correct horse battery staple")
    modes = []
    original = backup._quick_check

    def record(path):
        modes.append(stat.S_IMODE(path.stat().st_mode))
        original(path)

    monkeypatch.setattr(backup, "_quick_check", record)
    decrypt_database(encrypted, tmp_path / "restored.db", "correct horse battery staple")
    if os.name == "posix":
        assert modes and modes[0] & 0o077 == 0
        assert stat.S_IMODE(encrypted.stat().st_mode) & 0o077 == 0


def test_wrong_passphrase_and_tampering_are_rejected(tmp_path):
    source = _database(tmp_path / "live.db")
    encrypted = tmp_path / "backup.imagina-db.json"
    encrypt_database(source, encrypted, "correct horse battery staple")
    with pytest.raises(ValueError, match="decryption failed"):
        decrypt_database(encrypted, tmp_path / "wrong.db", "another correct passphrase")

    envelope = json.loads(encrypted.read_text(encoding="utf-8"))
    ciphertext = envelope["ciphertext"]
    envelope["ciphertext"] = ("B" if ciphertext[0] != "B" else "C") + ciphertext[1:]
    tampered = tmp_path / "tampered.imagina-db.json"
    tampered.write_text(json.dumps(envelope), encoding="utf-8")
    with pytest.raises(ValueError, match="decryption failed"):
        decrypt_database(tampered, tmp_path / "tampered.db", "correct horse battery staple")


@pytest.mark.parametrize(
    ("field", "value", "match"),
    [
        ("iterations", 10_000_000, "supported maximum"),
        ("iv", base64.b64encode(b"short").decode("ascii"), "iv must be 12 bytes"),
        ("salt", base64.b64encode(b"short").decode("ascii"), "salt must be at least"),
        ("ciphertext", "", "ciphertext is too short"),
    ],
)
def test_malformed_envelope_fields_are_rejected(tmp_path, field, value, match):
    source = _database(tmp_path / "live.db")
    encrypted = tmp_path / "backup.imagina-db.json"
    encrypt_database(source, encrypted, "correct horse battery staple")
    envelope = json.loads(encrypted.read_text(encoding="utf-8"))
    envelope[field] = value
    malformed = tmp_path / "malformed.imagina-db.json"
    malformed.write_text(json.dumps(envelope), encoding="utf-8")
    with pytest.raises(ValueError, match=match):
        verify_backup(malformed, "correct horse battery staple")


def test_restore_refuses_to_overwrite_without_force(tmp_path):
    source = _platform_database(tmp_path / "live.db", value="private reconstruction")
    encrypted = tmp_path / "backup.imagina-db.json"
    encrypt_database(source, encrypted, "correct horse battery staple")
    destination = _platform_database(tmp_path / "restored.db", value="existing")
    with pytest.raises(ValueError, match="destination exists"):
        decrypt_database(encrypted, destination, "correct horse battery staple")
    result = decrypt_database(encrypted, destination, "correct horse battery staple", force=True)
    assert result["pre_restore"]
    assert Path(result["pre_restore"]).exists()
    db = sqlite3.connect(destination)
    try:
        assert db.execute("SELECT value FROM payload").fetchone()[0] == "private reconstruction"
        assert db.execute("SELECT MAX(version) FROM schema_version").fetchone()[0] == 41
    finally:
        db.close()


def test_restore_rejects_a_foreign_database_over_a_platform_destination(tmp_path):
    source = _database(tmp_path / "foreign.db")
    encrypted = tmp_path / "foreign.imagina-db.json"
    encrypt_database(source, encrypted, "correct horse battery staple")
    destination = _platform_database(tmp_path / "restored.db")
    with pytest.raises(ValueError, match="not an IMAGINA platform database"):
        decrypt_database(encrypted, destination, "correct horse battery staple", force=True)
    db = sqlite3.connect(destination)
    try:
        assert db.execute("SELECT value FROM payload").fetchone()[0] == "platform"
    finally:
        db.close()


def test_restore_rejects_a_foreign_database_at_a_new_destination(tmp_path):
    source = _database(tmp_path / "foreign.db")
    encrypted = tmp_path / "foreign.imagina-db.json"
    encrypt_database(source, encrypted, "correct horse battery staple")
    destination = tmp_path / "fresh" / "restored.db"
    with pytest.raises(ValueError, match="not an IMAGINA platform database"):
        decrypt_database(encrypted, destination, "correct horse battery staple")
    assert not destination.exists()


def test_restore_rejects_a_forged_future_schema_version(tmp_path):
    source = _platform_database(tmp_path / "forged.db", version=9999)
    encrypted = tmp_path / "forged.imagina-db.json"
    encrypt_database(source, encrypted, "correct horse battery staple")
    with pytest.raises(ValueError, match="newer than supported"):
        decrypt_database(encrypted, tmp_path / "restored.db", "correct horse battery staple")


def test_verify_wraps_non_sqlite_plaintext_as_a_value_error(tmp_path):
    envelope = backup._encrypt_bytes(b"garbage-bytes", "correct horse battery staple")
    corrupted = tmp_path / "corrupted.imagina-db.json"
    corrupted.write_text(json.dumps(envelope), encoding="utf-8")
    with pytest.raises(ValueError, match="integrity check failed"):
        verify_backup(corrupted, "correct horse battery staple")


def test_restore_rejects_a_schema_downgrade(tmp_path):
    source = _platform_database(tmp_path / "old.db", version=40, value="old")
    encrypted = tmp_path / "old.imagina-db.json"
    encrypt_database(source, encrypted, "correct horse battery staple")
    destination = _platform_database(tmp_path / "restored.db", version=41, value="current")
    with pytest.raises(ValueError, match="refusing to downgrade"):
        decrypt_database(encrypted, destination, "correct horse battery staple", force=True)
    db = sqlite3.connect(destination)
    try:
        assert db.execute("SELECT value FROM payload").fetchone()[0] == "current"
        assert db.execute("SELECT MAX(version) FROM schema_version").fetchone()[0] == 41
    finally:
        db.close()


def test_owner_file_acl_is_restricted_on_windows(tmp_path):
    if os.name != "nt":
        pytest.skip("Windows ACL check")
    target = tmp_path / "secret.db"
    target.write_bytes(b"private")
    assert restrict_to_owner(target) is True
    listing = subprocess.run(
        ["icacls", str(target)], capture_output=True, text=True, check=False
    ).stdout
    assert "BUILTIN\\Users:" not in listing
    assert "Authenticated Users:" not in listing


def test_short_passphrase_is_rejected(tmp_path):
    source = _database(tmp_path / "live.db")
    with pytest.raises(ValueError, match="at least 12"):
        encrypt_database(source, tmp_path / "backup.json", "short")


def test_rekey_changes_the_required_passphrase(tmp_path):
    source = _platform_database(tmp_path / "live.db")
    old = tmp_path / "old.imagina-db.json"
    new = tmp_path / "new.imagina-db.json"
    encrypt_database(source, old, "correct horse battery staple")
    reencrypt_database(old, new, "correct horse battery staple", "a different long passphrase")
    restored = tmp_path / "restored.db"
    decrypt_database(new, restored, "a different long passphrase")
    with pytest.raises(ValueError, match="decryption failed"):
        decrypt_database(old, tmp_path / "old-still.db", "a different long passphrase")


def test_verify_checks_authentication_and_sqlite_integrity(tmp_path):
    source = _platform_database(tmp_path / "live.db")
    encrypted = tmp_path / "backup.imagina-db.json"
    encrypt_database(source, encrypted, "correct horse battery staple")
    result = verify_backup(encrypted, "correct horse battery staple")
    assert result["plaintext_bytes"] > 0
    assert len(result["plaintext_sha256"]) == 64
    with pytest.raises(ValueError, match="decryption failed"):
        verify_backup(encrypted, "the wrong long passphrase")


def test_verify_does_not_write_plaintext_to_disk(tmp_path, monkeypatch):
    source = _platform_database(tmp_path / "live.db")
    encrypted = tmp_path / "backup.imagina-db.json"
    encrypt_database(source, encrypted, "correct horse battery staple")

    def fail_mkstemp(*args, **kwargs):
        raise AssertionError("verify_backup must not create a plaintext temporary file")

    monkeypatch.setattr(backup.tempfile, "mkstemp", fail_mkstemp)
    result = verify_backup(encrypted, "correct horse battery staple")
    assert result["plaintext_bytes"] > 0


def test_verify_rejects_non_sqlite_plaintext(tmp_path):
    envelope = backup._encrypt_bytes(b"not a sqlite database", "correct horse battery staple")
    corrupted = tmp_path / "corrupted.imagina-db.json"
    corrupted.write_text(json.dumps(envelope), encoding="utf-8")
    with pytest.raises(ValueError, match="integrity check failed"):
        verify_backup(corrupted, "correct horse battery staple")


def test_cli_encrypts_and_restores(tmp_path, monkeypatch):
    source = _platform_database(tmp_path / "live.db", value="private reconstruction")
    encrypted = tmp_path / "backup.imagina-db.json"
    restored = tmp_path / "restored.db"
    monkeypatch.setenv("IMAGINA_DB_BACKUP_PASSPHRASE", "correct horse battery staple")
    assert main(["encrypt", str(source), str(encrypted)]) == 0
    assert main(["decrypt", str(encrypted), str(restored)]) == 0
    db = sqlite3.connect(restored)
    try:
        assert db.execute("SELECT value FROM payload").fetchone()[0] == "private reconstruction"
    finally:
        db.close()


def test_cli_rekeys_a_backup(tmp_path, monkeypatch):
    source = _platform_database(tmp_path / "live.db")
    encrypted = tmp_path / "backup.imagina-db.json"
    rekeyed = tmp_path / "rekeyed.imagina-db.json"
    restored = tmp_path / "restored.db"
    monkeypatch.setenv("IMAGINA_DB_BACKUP_PASSPHRASE", "correct horse battery staple")
    assert main(["encrypt", str(source), str(encrypted)]) == 0
    monkeypatch.setenv("IMAGINA_DB_BACKUP_NEW_PASSPHRASE", "a different long passphrase")
    assert main(["rekey", str(encrypted), str(rekeyed)]) == 0
    monkeypatch.setenv("IMAGINA_DB_BACKUP_PASSPHRASE", "a different long passphrase")
    assert main(["verify", str(rekeyed)]) == 0
    assert main(["decrypt", str(rekeyed), str(restored)]) == 0
