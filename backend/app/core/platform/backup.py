"""Encrypted, portable backups of the local SQLite database.

The envelope uses AES-256-GCM with a PBKDF2-SHA256 key. The passphrase is supplied by the caller and
is never written into the envelope. This is backup encryption, not live database encryption.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import uuid
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from app.core.platform.file_permissions import restrict_to_owner

ENVELOPE_VERSION = "imagina-encrypted-db-backup-v1"
MIN_PASSPHRASE_LENGTH = 12
MIN_ITERATIONS = 200_000
ITERATIONS = 200_000
MAX_ITERATIONS = 1_000_000


def _key(passphrase: str, salt: bytes, iterations: int) -> bytes:
    return PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=iterations,
    ).derive(passphrase.encode("utf-8"))


def _decode(value: Any, field: str) -> bytes:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be a base64 string")
    try:
        return base64.b64decode(value, validate=True)
    except Exception as exc:  # noqa: BLE001 - one stable error for malformed input
        raise ValueError(f"{field} is not valid base64") from exc


def _quick_check(path: Path) -> None:
    try:
        db = sqlite3.connect(path)
        try:
            row = db.execute("PRAGMA quick_check").fetchone()
        finally:
            db.close()
    except sqlite3.DatabaseError as exc:
        raise ValueError("database integrity check failed") from exc
    if not row or str(row[0]).lower() != "ok":
        raise ValueError("database integrity check failed")


def _quick_check_bytes(plaintext: bytes) -> None:
    db = sqlite3.connect(":memory:")
    try:
        db.deserialize(plaintext)
        row = db.execute("PRAGMA quick_check").fetchone()
    except sqlite3.DatabaseError as exc:
        raise ValueError("database integrity check failed") from exc
    finally:
        db.close()
    if not row or str(row[0]).lower() != "ok":
        raise ValueError("database integrity check failed")


def _validate_platform_bytes(plaintext: bytes) -> dict[str, Any]:
    """Reject anything that is not a current, internally consistent IMAGINA database."""
    from app.core.platform.store import _DATA_TABLES
    from app.storage.migration_runner import latest_version

    db = sqlite3.connect(":memory:")
    try:
        db.deserialize(plaintext)
        row = db.execute("PRAGMA quick_check").fetchone()
        if not row or str(row[0]).lower() != "ok":
            raise ValueError("database integrity check failed")
        tables = {
            str(item[0])
            for item in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        required = set(_DATA_TABLES.values()) | {"schema_version"}
        missing = sorted(required - tables)
        if missing:
            raise ValueError(
                "backup is not an IMAGINA platform database (missing tables: "
                + ", ".join(missing[:4])
                + ")"
            )
        version_row = db.execute(
            "SELECT COALESCE(MAX(version), 0) FROM schema_version"
        ).fetchone()
        version = int(version_row[0]) if version_row else 0
        expected = latest_version()
        if version > expected:
            raise ValueError(
                f"backup schema version {version} is newer than supported version {expected}"
            )
        if version < 22:
            raise ValueError(
                f"backup schema version {version} predates the platform schema"
            )
        violations = db.execute("PRAGMA foreign_key_check").fetchall()
        if violations:
            raise ValueError(
                f"backup foreign-key check failed: {len(violations)} violation(s)"
            )
        counts = {
            key: int(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
            for key, table in _DATA_TABLES.items()
        }
        return {"platform_schema_version": version, "table_counts": counts}
    except sqlite3.DatabaseError as exc:
        raise ValueError("database integrity check failed") from exc
    finally:
        db.close()


def _snapshot_bytes(source: Path) -> bytes:
    source_db = sqlite3.connect(source)
    memory_db = sqlite3.connect(":memory:")
    try:
        source_db.backup(memory_db)
        serialize = getattr(memory_db, "serialize", None)
        if serialize is not None:
            return serialize()
    finally:
        memory_db.close()
        source_db.close()
    handle, path = tempfile.mkstemp(suffix=".db")
    os.close(handle)
    try:
        source_db = sqlite3.connect(source)
        snapshot_db = sqlite3.connect(path)
        try:
            source_db.backup(snapshot_db)
        finally:
            snapshot_db.close()
            source_db.close()
        return Path(path).read_bytes()
    finally:
        Path(path).unlink(missing_ok=True)


def _encrypt_bytes(plaintext: bytes, passphrase: str) -> dict[str, Any]:
    salt = os.urandom(16)
    iv = os.urandom(12)
    ciphertext = AESGCM(_key(passphrase, salt, ITERATIONS)).encrypt(
        iv, plaintext, ENVELOPE_VERSION.encode("utf-8")
    )
    return {
        "schema_version": ENVELOPE_VERSION,
        "algorithm": "AES-256-GCM",
        "cipher": "AES-GCM",
        "kdf": "PBKDF2-HMAC-SHA256",
        "iterations": ITERATIONS,
        "salt": base64.b64encode(salt).decode("ascii"),
        "iv": base64.b64encode(iv).decode("ascii"),
        "ciphertext": base64.b64encode(ciphertext).decode("ascii"),
        "plaintext_sha256": hashlib.sha256(plaintext).hexdigest(),
        "plaintext_bytes": len(plaintext),
        "aad": ENVELOPE_VERSION,
    }


def _write_private(path: Path, data: bytes) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0)
    descriptor = os.open(path, flags, 0o600)
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    restrict_to_owner(path)


def _write_envelope(destination: Path, envelope: dict[str, Any]) -> None:
    temporary = destination.with_name(f".{destination.name}.{uuid.uuid4().hex}.tmp")
    try:
        _write_private(temporary, json.dumps(envelope, indent=2).encode("utf-8"))
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def _read_envelope(source: Path) -> dict[str, Any]:
    try:
        envelope = json.loads(source.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError("encrypted backup is not valid JSON") from exc
    if not isinstance(envelope, dict) or envelope.get("schema_version") != ENVELOPE_VERSION:
        raise ValueError("unsupported encrypted backup version")
    if envelope.get("aad") != ENVELOPE_VERSION:
        raise ValueError("encrypted backup associated data does not match its version")
    if envelope.get("algorithm") != "AES-256-GCM" or envelope.get("cipher") != "AES-GCM":
        raise ValueError("unsupported cipher")
    if envelope.get("kdf") != "PBKDF2-HMAC-SHA256":
        raise ValueError("unsupported key derivation function")
    iterations = envelope.get("iterations")
    if not isinstance(iterations, int) or iterations < MIN_ITERATIONS:
        raise ValueError("PBKDF2 iterations are missing or too low")
    if iterations > MAX_ITERATIONS:
        raise ValueError("PBKDF2 iterations exceed the supported maximum")
    return envelope


def _decrypt_envelope(envelope: dict[str, Any], passphrase: str) -> bytes:
    salt = _decode(envelope.get("salt"), "salt")
    iv = _decode(envelope.get("iv"), "iv")
    ciphertext = _decode(envelope.get("ciphertext"), "ciphertext")
    if len(salt) < 16:
        raise ValueError("salt must be at least 16 bytes")
    if len(iv) != 12:
        raise ValueError("iv must be 12 bytes")
    if len(ciphertext) < 16:
        raise ValueError("ciphertext is too short")
    try:
        plaintext = AESGCM(_key(passphrase, salt, envelope["iterations"])).decrypt(
            iv, ciphertext, ENVELOPE_VERSION.encode("utf-8")
        )
    except Exception as exc:  # noqa: BLE001 - authentication failure is the actionable error
        raise ValueError("decryption failed; the passphrase or file is incorrect") from exc
    if hashlib.sha256(plaintext).hexdigest() != envelope.get("plaintext_sha256"):
        raise ValueError("decrypted database hash does not match the envelope")
    return plaintext


def encrypt_database(source: str | Path, destination: str | Path, passphrase: str) -> dict[str, Any]:
    if len(passphrase) < MIN_PASSPHRASE_LENGTH:
        raise ValueError(f"passphrase must be at least {MIN_PASSPHRASE_LENGTH} characters")
    source_path = Path(source).resolve()
    destination_path = Path(destination).resolve()
    if not source_path.is_file():
        raise ValueError("source database does not exist")
    if source_path == destination_path:
        raise ValueError("destination must differ from the source database")
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    _quick_check(source_path)
    plaintext = _snapshot_bytes(source_path)
    envelope = _encrypt_bytes(plaintext, passphrase)
    _write_envelope(destination_path, envelope)
    return {
        "path": str(destination_path),
        "schema_version": ENVELOPE_VERSION,
        "plaintext_bytes": len(plaintext),
        "plaintext_sha256": envelope["plaintext_sha256"],
    }


def reencrypt_database(
    source: str | Path,
    destination: str | Path,
    old_passphrase: str,
    new_passphrase: str,
) -> dict[str, Any]:
    if len(new_passphrase) < MIN_PASSPHRASE_LENGTH:
        raise ValueError(f"passphrase must be at least {MIN_PASSPHRASE_LENGTH} characters")
    source_path = Path(source).resolve()
    destination_path = Path(destination).resolve()
    if not source_path.is_file():
        raise ValueError("encrypted backup does not exist")
    if source_path == destination_path:
        raise ValueError("destination must differ from the encrypted backup")
    plaintext = _decrypt_envelope(_read_envelope(source_path), old_passphrase)
    _validate_platform_bytes(plaintext)
    envelope = _encrypt_bytes(plaintext, new_passphrase)
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    _write_envelope(destination_path, envelope)
    return {
        "path": str(destination_path),
        "schema_version": ENVELOPE_VERSION,
        "plaintext_bytes": len(plaintext),
        "plaintext_sha256": envelope["plaintext_sha256"],
    }


def verify_backup(source: str | Path, passphrase: str) -> dict[str, Any]:
    source_path = Path(source).resolve()
    if not source_path.is_file():
        raise ValueError("encrypted backup does not exist")
    envelope = _read_envelope(source_path)
    plaintext = _decrypt_envelope(envelope, passphrase)
    _quick_check_bytes(plaintext)
    validation = _validate_platform_bytes(plaintext)
    return {
        "path": str(source_path),
        "schema_version": ENVELOPE_VERSION,
        "plaintext_bytes": len(plaintext),
        "plaintext_sha256": envelope["plaintext_sha256"],
        **validation,
    }



def _platform_schema_version(path: Path) -> int | None:
    """Return the migration head when ``path`` is an IMAGINA platform database."""
    if not path.is_file():
        return None
    db = sqlite3.connect(str(path))
    try:
        tables = {
            str(row[0])
            for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        if "platform_sessions" not in tables or "schema_version" not in tables:
            return None
        row = db.execute("SELECT COALESCE(MAX(version), 0) FROM schema_version").fetchone()
        return int(row[0]) if row else 0
    finally:
        db.close()


def _preserve_destination(destination: Path) -> Path:
    preserved = destination.with_name(
        f".{destination.name}.pre-restore-{uuid.uuid4().hex}.db"
    )
    shutil.copy2(destination, preserved)
    restrict_to_owner(preserved)
    for suffix in ("-wal", "-shm"):
        sidecar = Path(str(destination) + suffix)
        if sidecar.exists():
            copied = Path(str(preserved) + suffix)
            shutil.copy2(sidecar, copied)
            restrict_to_owner(copied)
    return preserved

def decrypt_database(
    source: str | Path,
    destination: str | Path,
    passphrase: str,
    *,
    force: bool = False,
) -> dict[str, Any]:
    source_path = Path(source).resolve()
    destination_path = Path(destination).resolve()
    if not source_path.is_file():
        raise ValueError("encrypted backup does not exist")
    if destination_path.exists() and not force:
        raise ValueError("destination exists; pass force=True to overwrite")
    envelope = _read_envelope(source_path)
    plaintext = _decrypt_envelope(envelope, passphrase)
    validation = _validate_platform_bytes(plaintext)

    destination_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination_path.with_name(f".{destination_path.name}.{uuid.uuid4().hex}.tmp")
    preserved: Path | None = None
    try:
        _write_private(temporary, plaintext)
        _quick_check(temporary)
        if destination_path.exists():
            current_version = _platform_schema_version(destination_path)
            if current_version is None:
                raise ValueError(
                    "destination is not an IMAGINA platform database; refusing to overwrite it"
                )
            if validation["platform_schema_version"] < current_version:
                raise ValueError(
                    "backup schema is older than the destination; refusing to downgrade"
                )
            preserved = _preserve_destination(destination_path)
        temporary.replace(destination_path)
        for suffix in ("-wal", "-shm"):
            Path(str(destination_path) + suffix).unlink(missing_ok=True)
    finally:
        temporary.unlink(missing_ok=True)
    return {
        "path": str(destination_path),
        "schema_version": ENVELOPE_VERSION,
        "plaintext_bytes": len(plaintext),
        "plaintext_sha256": envelope["plaintext_sha256"],
        **validation,
        "pre_restore": str(preserved) if preserved else None,
    }
