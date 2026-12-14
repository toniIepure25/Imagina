"""Tests for the offline encrypted-export decryption script."""
from __future__ import annotations

import base64
import importlib.util
import json
import os
import stat
import uuid
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "decrypt_export.py"
spec = importlib.util.spec_from_file_location("decrypt_export", SCRIPT)
decrypt_export = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(decrypt_export)

PASSPHRASE = "correct horse battery staple"
ENVELOPE_VERSION = "imagina-encrypted-export-v1"


def _envelope(payload: dict, passphrase: str = PASSPHRASE) -> dict:
    salt = b"\x01" * 16
    iv = b"\x02" * 12
    iterations = 200_000
    key = PBKDF2HMAC(
        algorithm=hashes.SHA256(), length=32, salt=salt, iterations=iterations
    ).derive(passphrase.encode("utf-8"))
    ciphertext = AESGCM(key).encrypt(
        iv, json.dumps(payload).encode("utf-8"), ENVELOPE_VERSION.encode("utf-8")
    )
    return {
        "schema_version": ENVELOPE_VERSION,
        "algorithm": "AES-256-GCM",
        "kdf": "PBKDF2-HMAC-SHA256",
        "iterations": iterations,
        "cipher": "AES-GCM",
        "salt": base64.b64encode(salt).decode("ascii"),
        "iv": base64.b64encode(iv).decode("ascii"),
        "aad": ENVELOPE_VERSION,
        "ciphertext": base64.b64encode(ciphertext).decode("ascii"),
        "created_at": "2026-12-02T00:00:00Z",
        "note": "test envelope",
    }


def test_decrypts_round_trip_payload():
    payload = {"schema_version": "imagina-local-export-v1", "sessions": [{"id": "ps_1"}]}
    assert decrypt_export.decrypt(_envelope(payload), PASSPHRASE) == payload


def test_rejects_wrong_passphrase_and_modified_envelope():
    envelope = _envelope({"ok": True})
    with pytest.raises(ValueError, match="decryption failed"):
        decrypt_export.decrypt(envelope, "another long passphrase")
    with pytest.raises(ValueError, match="associated data"):
        decrypt_export.decrypt({**envelope, "aad": "another-version"}, PASSPHRASE)
    with pytest.raises(ValueError, match="iterations"):
        decrypt_export.decrypt({**envelope, "iterations": 1000}, PASSPHRASE)
    with pytest.raises(ValueError, match="supported maximum"):
        decrypt_export.decrypt({**envelope, "iterations": 1_000_001}, PASSPHRASE)
    with pytest.raises(ValueError, match="base64"):
        decrypt_export.decrypt({**envelope, "iv": "not base64"}, PASSPHRASE)
    with pytest.raises(ValueError, match="salt must be at least"):
        decrypt_export.decrypt(
            {**envelope, "salt": base64.b64encode(b"short").decode("ascii")}, PASSPHRASE
        )
    with pytest.raises(ValueError, match="iv must be 12 bytes"):
        decrypt_export.decrypt(
            {**envelope, "iv": base64.b64encode(b"short").decode("ascii")}, PASSPHRASE
        )
    with pytest.raises(ValueError, match="ciphertext is too short"):
        decrypt_export.decrypt(
            {**envelope, "ciphertext": base64.b64encode(b"short").decode("ascii")}, PASSPHRASE
        )


def test_cli_writes_decrypted_json(monkeypatch):
    payload = {"schema_version": "imagina-local-export-v1", "counts": {"sessions": 1}}
    root = Path(__file__).resolve().parents[3] / ".pytest_tmp2" / "encrypted" / uuid.uuid4().hex
    root.mkdir(parents=True, exist_ok=True)
    source = root / "export.imagina-enc.json"
    source.write_text(json.dumps(_envelope(payload)), encoding="utf-8")
    monkeypatch.setenv("IMAGINA_EXPORT_PASSPHRASE", PASSPHRASE)
    assert decrypt_export.main([str(source)]) == 0
    output = root / "export.imagina-enc.decrypted.json"
    assert json.loads(output.read_text(encoding="utf-8")) == payload
    assert not list(root.glob(".*.tmp"))
    if os.name == "posix":
        assert stat.S_IMODE(output.stat().st_mode) & 0o077 == 0
    assert decrypt_export.main([str(source)]) == 3
