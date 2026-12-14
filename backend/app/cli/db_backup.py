"""Encrypt or restore a local IMAGINA SQLite backup."""
from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

from app.core.platform.backup import (
    decrypt_database,
    encrypt_database,
    reencrypt_database,
    verify_backup,
)


def _passphrase() -> str:
    return os.environ.get("IMAGINA_DB_BACKUP_PASSPHRASE") or getpass.getpass(
        "Database backup passphrase: "
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Encrypt or restore an IMAGINA database backup")
    subparsers = parser.add_subparsers(dest="command", required=True)

    encrypt = subparsers.add_parser("encrypt", help="encrypt a live SQLite database")
    encrypt.add_argument("source", type=Path)
    encrypt.add_argument("destination", type=Path)

    decrypt = subparsers.add_parser("decrypt", help="restore an encrypted backup")
    decrypt.add_argument("source", type=Path)
    decrypt.add_argument("destination", type=Path)
    decrypt.add_argument("--force", action="store_true")

    rekey = subparsers.add_parser("rekey", help="re-encrypt a backup under a new passphrase")
    rekey.add_argument("source", type=Path)
    rekey.add_argument("destination", type=Path)

    verify = subparsers.add_parser("verify", help="verify a backup without restoring it")
    verify.add_argument("source", type=Path)

    args = parser.parse_args(argv)
    try:
        if args.command == "encrypt":
            result = encrypt_database(args.source, args.destination, _passphrase())
        elif args.command == "rekey":
            new_passphrase = os.environ.get("IMAGINA_DB_BACKUP_NEW_PASSPHRASE") or getpass.getpass(
                "New database backup passphrase: "
            )
            result = reencrypt_database(
                args.source, args.destination, _passphrase(), new_passphrase
            )
        elif args.command == "verify":
            result = verify_backup(args.source, _passphrase())
        else:
            result = decrypt_database(
                args.source, args.destination, _passphrase(), force=args.force
            )
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    labels = {"encrypt": "encrypted", "decrypt": "restored", "rekey": "rekeyed", "verify": "verified"}
    print(f"{labels[args.command]} {result['path']} ({result['plaintext_bytes']} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
