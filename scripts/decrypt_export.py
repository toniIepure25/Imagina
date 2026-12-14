"""Decrypt an IMAGINA encrypted portable export offline.

The browser writes an AES-256-GCM envelope with a PBKDF2-SHA256 key. This script reads the
passphrase without echoing it, verifies the envelope version and associated data, decrypts, and
writes the original JSON export. It never uploads or logs record contents.
"""
from __future__ import annotations

import argparse
import base64
import getpass
import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

ENVELOPE_VERSION = "imagina-encrypted-export-v1"
MIN_PASSPHRASE_LENGTH = 12
MIN_ITERATIONS = 200_000
MAX_ITERATIONS = 1_000_000


def _decode(value: Any, field: str) -> bytes:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be a base64 string")
    try:
        return base64.b64decode(value, validate=True)
    except Exception as exc:  # noqa: BLE001 - report one stable CLI error
        raise ValueError(f"{field} is not valid base64") from exc


def decrypt(envelope: dict[str, Any], passphrase: str) -> dict[str, Any]:
    if len(passphrase) < MIN_PASSPHRASE_LENGTH:
        raise ValueError(f"passphrase must be at least {MIN_PASSPHRASE_LENGTH} characters")
    if envelope.get("schema_version") != ENVELOPE_VERSION:
        raise ValueError("unsupported encrypted export version")
    if envelope.get("aad") != ENVELOPE_VERSION:
        raise ValueError("encrypted export associated data does not match its version")
    if envelope.get("algorithm") != "AES-256-GCM" or envelope.get("cipher") != "AES-GCM":
        raise ValueError("unsupported cipher")
    if envelope.get("kdf") != "PBKDF2-HMAC-SHA256":
        raise ValueError("unsupported key derivation function")
    iterations = envelope.get("iterations")
    if not isinstance(iterations, int) or iterations < MIN_ITERATIONS:
        raise ValueError("PBKDF2 iterations are missing or too low")
    if iterations > MAX_ITERATIONS:
        raise ValueError("PBKDF2 iterations exceed the supported maximum")
    salt = _decode(envelope.get("salt"), "salt")
    iv = _decode(envelope.get("iv"), "iv")
    ciphertext = _decode(envelope.get("ciphertext"), "ciphertext")
    if len(salt) < 16:
        raise ValueError("salt must be at least 16 bytes")
    if len(iv) != 12:
        raise ValueError("iv must be 12 bytes")
    if len(ciphertext) < 16:
        raise ValueError("ciphertext is too short")
    key = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=iterations,
    ).derive(passphrase.encode("utf-8"))
    try:
        plaintext = AESGCM(key).decrypt(iv, ciphertext, ENVELOPE_VERSION.encode("utf-8"))
    except Exception as exc:  # noqa: BLE001 - authentication failure is the actionable error
        raise ValueError("decryption failed; the passphrase or file is incorrect") from exc
    value = json.loads(plaintext.decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError("decrypted content is not a JSON object")
    return value


def _write_private(path: Path, text: str) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0)
    descriptor = os.open(path, flags, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
        from app.core.platform.file_permissions import restrict_to_owner

        restrict_to_owner(path)
    except (ImportError, OSError):
        pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Decrypt an IMAGINA encrypted portable export")
    parser.add_argument("file", type=Path, help="path to .imagina-enc.json")
    parser.add_argument("-o", "--output", type=Path, help="output JSON path")
    parser.add_argument(
        "--force",
        action="store_true",
        help="overwrite the output file if it already exists",
    )
    args = parser.parse_args(argv)
    source: Path = args.file
    if not source.is_file():
        print(f"error: not a file: {source}", file=sys.stderr)
        return 2
    try:
        envelope = json.loads(source.read_text(encoding="utf-8"))
        if not isinstance(envelope, dict):
            raise ValueError("envelope must be a JSON object")
        passphrase = os.environ.get("IMAGINA_EXPORT_PASSPHRASE") or getpass.getpass(
            "Export passphrase: "
        )
        value = decrypt(envelope, passphrase)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    destination = args.output or source.with_name(f"{source.stem}.decrypted.json")
    if destination.exists() and not args.force:
        print(
            f"error: output exists: {destination} (pass --force to overwrite)",
            file=sys.stderr,
        )
        return 3
    temporary = destination.with_name(f".{destination.name}.{uuid.uuid4().hex}.tmp")
    try:
        _write_private(temporary, json.dumps(value, indent=2, ensure_ascii=False))
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    print(
        f"Decrypted {source.name} -> {destination.name}. "
        "The local database remains unencrypted.",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
