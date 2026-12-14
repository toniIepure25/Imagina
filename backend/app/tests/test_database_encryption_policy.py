from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from app.core.platform import db_security


def test_plaintext_database_is_identified(tmp_path: Path):
    target = tmp_path / "plain.db"
    connection = sqlite3.connect(target)
    connection.execute("CREATE TABLE sample (value TEXT)")
    connection.commit()
    connection.close()
    status = db_security.encryption_status(target)
    assert status["database_header"] == "plaintext_sqlite"
    assert status["live_database_at_rest"] == "plaintext"
    assert status["live_encryption_supported"] is False


def test_absent_database_is_not_reported_as_encrypted(tmp_path: Path):
    status = db_security.encryption_status(tmp_path / "missing.db")
    assert status["database_header"] == "absent"
    assert status["live_database_at_rest"] == "not_plaintext"


def test_required_encryption_fails_closed(tmp_path: Path, monkeypatch):
    target = tmp_path / "plain.db"
    target.write_bytes(b"SQLite format 3\x00" + b"\x00" * 64)
    monkeypatch.setenv("IMAGINA_REQUIRE_ENCRYPTED_DB", "1")
    with pytest.raises(RuntimeError, match="cannot be encrypted"):
        db_security.enforce_database_encryption_policy(target)


def test_default_policy_does_not_block_startup(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("IMAGINA_REQUIRE_ENCRYPTED_DB", raising=False)
    db_security.enforce_database_encryption_policy(tmp_path / "missing.db")
