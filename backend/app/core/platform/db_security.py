"""At-rest database encryption posture.

The platform stores its live SQLite database with the standard library driver, which does not support
SQLCipher. This module makes that limitation explicit and lets a deployment fail closed when encrypted
storage is mandatory, instead of silently running on plaintext.
"""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path

from app.storage import database

_SQLITE_MAGIC = b"SQLite format 3\x00"
_TRUTHY = {"1", "true", "yes", "on"}


def sqlcipher_available() -> bool:
    return any(
        importlib.util.find_spec(name) is not None
        for name in ("sqlcipher3", "pysqlcipher3")
    )


def database_header(path: str | Path | None = None) -> str:
    target = Path(path or database.DB_PATH)
    if not target.exists():
        return "absent"
    with target.open("rb") as handle:
        magic = handle.read(len(_SQLITE_MAGIC))
    return "plaintext_sqlite" if magic == _SQLITE_MAGIC else "opaque"


def encryption_status(path: str | Path | None = None) -> dict[str, object]:
    required = os.environ.get("IMAGINA_REQUIRE_ENCRYPTED_DB", "").strip().lower() in _TRUTHY
    header = database_header(path)
    available = sqlcipher_available()
    return {
        "required": required,
        "database_header": header,
        "live_database_at_rest": "plaintext" if header == "plaintext_sqlite" else "not_plaintext",
        "sqlcipher_available": available,
        "live_encryption_supported": False,
        "portable_backup_encryption": True,
        "policy": "fail_closed" if required else "explicit_limitation",
    }


def enforce_database_encryption_policy(path: str | Path | None = None) -> None:
    status = encryption_status(path)
    if not status["required"]:
        return
    raise RuntimeError(
        "IMAGINA_REQUIRE_ENCRYPTED_DB is set, but the live database cannot be encrypted: the standard "
        "sqlite3 driver has no cipher support and SQLCipher is not integrated. Use operating-system "
        "volume encryption or an externally encrypted container, or remove the requirement."
    )
