"""Verify the checksum manifest of an IMAGINA local export.

Usage:
    python scripts/verify_export.py path/to/imagina-local-export.json

The digest is SHA-256 over canonical JSON of every field except ``integrity``.
A checksum detects corruption or accidental edits; it is not a signature.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any


def _canonical_value(value: Any) -> Any:
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return f"#num:{value}"
    if isinstance(value, float):
        if value.is_integer():
            return f"#num:{int(value)}"
        return f"#num:{format(value, '.17g')}"
    if isinstance(value, dict):
        return {str(key): _canonical_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_canonical_value(item) for item in value]
    return value


def canonical_digest(payload: dict[str, Any]) -> str:
    canonical = json.dumps(
        _canonical_value(payload), sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def verify(path: Path) -> tuple[bool, str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return False, f"could not read export: {exc}"
    if not isinstance(data, dict):
        return False, "export root is not a JSON object"
    integrity = data.pop("integrity", None)
    if not isinstance(integrity, dict):
        return False, "missing integrity manifest"
    if integrity.get("algorithm") != "sha256":
        return False, f"unsupported algorithm: {integrity.get('algorithm')!r}"
    expected = str(integrity.get("digest", ""))
    actual = canonical_digest(data)
    if len(expected) != 64 or expected != actual:
        return False, f"digest mismatch: expected {expected}, computed {actual}"
    sessions = data.get("sessions")
    if not isinstance(sessions, list):
        return False, "export has no sessions list"
    return True, f"digest matches; {len(sessions)} session export(s) verified"


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify an IMAGINA local export checksum")
    parser.add_argument("export", type=Path)
    args = parser.parse_args()
    ok, message = verify(args.export)
    print(message)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
