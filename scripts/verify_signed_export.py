"""Verify an IMAGINA signed manifest offline.

Usage:
    python scripts/verify_signed_export.py manifest.json [--public-key key.pem]
        [--expected-fingerprint 0123456789abcdef]

The embedded public key is used by default. A signature proves integrity relative to that key, not
authorship or a trusted timestamp. Pass ``--expected-fingerprint`` with a fingerprint obtained
through a separate channel to pin the key; without a pinned fingerprint, an attacker who replaces
both the manifest and its embedded key is not detected.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization


def _fingerprint(public) -> str:
    raw = public.public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )
    return hashlib.sha256(raw).hexdigest()[:16]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--public-key", type=Path)
    parser.add_argument("--expected-fingerprint")
    args = parser.parse_args()

    document = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
    signature_block = document.get("signature")
    if not isinstance(signature_block, dict):
        print(json.dumps({"verified": False, "reason": "no signature object"}))
        return 1
    payload = {key: value for key, value in document.items() if key != "signature"}
    canonical = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    if args.public_key:
        public = serialization.load_pem_public_key(args.public_key.read_bytes())
    else:
        public = serialization.load_pem_public_key(signature_block["public_key"].encode("ascii"))
    actual_fingerprint = _fingerprint(public)
    if signature_block.get("key_id") != actual_fingerprint:
        print(
            json.dumps(
                {
                    "verified": False,
                    "reason": "embedded key id does not match the provided key",
                    "key_id": actual_fingerprint,
                }
            )
        )
        return 1
    if (
        args.expected_fingerprint
        and actual_fingerprint != args.expected_fingerprint.strip().lower()
    ):
        print(
            json.dumps(
                {
                    "verified": False,
                    "reason": "public key fingerprint does not match the expected fingerprint",
                    "key_id": actual_fingerprint,
                }
            )
        )
        return 1
    try:
        public.verify(
            base64.b64decode(signature_block["signature"]),
            canonical,
        )
    except InvalidSignature:
        print(json.dumps({"verified": False, "reason": "signature does not match"}))
        return 1
    print(
        json.dumps(
            {
                "verified": True,
                "key_id": actual_fingerprint,
                "algorithm": signature_block["algorithm"],
                "signed_digest": signature_block["signed_digest"],
                "fingerprint_pinned": bool(args.expected_fingerprint),
                "note": "Integrity relative to the supplied key; identity is not asserted.",
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
