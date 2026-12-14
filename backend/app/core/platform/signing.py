"""Local Ed25519 signing for research exports.

The key is generated on explicit request, stored outside the database, and never returned by the
API. A signature proves that a manifest is byte-identical to what this installation signed with the
holder's public key. It is not a trusted identity, a timestamp, or external preregistration.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.core.config import settings
from app.core.platform.file_permissions import restrict_to_owner

KEY_ENV = "IMAGINA_SIGNING_KEY_PATH"
SIGNATURE_SCOPE = "every manifest field except this signature object"


def key_path() -> Path:
    override = os.environ.get(KEY_ENV)
    if override:
        return Path(override)
    return Path(settings.imagine_data_dir) / "keys" / "export-signing-key.pem"


def _fingerprint(public_bytes: bytes) -> str:
    return hashlib.sha256(public_bytes).hexdigest()[:16]


def key_info() -> dict[str, Any]:
    path = key_path()
    if not path.exists():
        return {
            "exists": False,
            "key_id": None,
            "public_key": None,
            "algorithm": "Ed25519",
            "note": (
                "No signing key exists. Create one explicitly; export signing stays unavailable "
                "until then."
            ),
        }
    private = serialization.load_pem_private_key(path.read_bytes(), password=None)
    public = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return {
        "exists": True,
        "key_id": _fingerprint(public),
        "public_key": public.hex(),
        "algorithm": "Ed25519",
        "note": (
            "Local self-generated key. The public key identifies this installation, not a person "
            "or institution."
        ),
    }


def create_key(replace_existing: bool = False) -> dict[str, Any]:
    path = key_path()
    if path.exists() and not replace_existing:
        return {**key_info(), "created": False}
    path.parent.mkdir(parents=True, exist_ok=True)
    restrict_to_owner(path.parent, directory=True)
    private = Ed25519PrivateKey.generate()
    pem = private.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    temporary = path.with_suffix(path.suffix + ".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(pem)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    os.replace(temporary, path)
    restrict_to_owner(path)
    return {
        **key_info(),
        "created": True,
        "replaced": replace_existing,
        "note": (
            "Private key written locally with owner-only permissions where supported. Back it up "
            "if you need to verify past exports; losing it does not damage stored data."
        ),
    }


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )


def verify_signature(payload: dict[str, Any], signature: dict[str, Any]) -> dict[str, Any]:
    """Verify one local signature against the payload fields it covers."""
    try:
        public_pem = str(signature["public_key"]).encode("ascii")
        public = serialization.load_pem_public_key(public_pem)
        raw = base64.b64decode(str(signature["signature"]), validate=True)
        public.verify(raw, _canonical(payload))
        public_bytes = public.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        expected = signature.get("key_id")
        actual = _fingerprint(public_bytes)
        if expected != actual:
            return {
                "valid": False,
                "reason": "key_id does not match the embedded public key",
                "key_id": actual,
            }
        if signature.get("algorithm") != "Ed25519":
            return {"valid": False, "reason": "unsupported signature algorithm", "key_id": actual}
        if signature.get("scope") != SIGNATURE_SCOPE:
            return {"valid": False, "reason": "signature scope is not recognized", "key_id": actual}
        digest = hashlib.sha256(_canonical(payload)).hexdigest()
        if signature.get("signed_digest") != digest:
            return {
                "valid": False,
                "reason": "signed digest does not match the verified payload",
                "key_id": actual,
            }
        return {
            "valid": True,
            "reason": "signature matches the stored fields",
            "key_id": actual,
            "signed_digest": digest,
        }
    except Exception:
        return {
            "valid": False,
            "reason": "signature or public key could not be verified",
            "key_id": None,
        }


def sign_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Sign a bare payload and return only the signature envelope."""
    return sign_manifest(payload)["signature"]

def sign_manifest(payload: dict[str, Any]) -> dict[str, Any]:
    path = key_path()
    if not path.exists():
        raise FileNotFoundError("no signing key exists")
    private = serialization.load_pem_private_key(path.read_bytes(), password=None)
    public = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    canonical = _canonical(payload)
    signature = private.sign(canonical)
    public_pem = private.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return {
        **payload,
        "signature": {
            "algorithm": "Ed25519",
            "key_id": _fingerprint(public),
            "public_key": public_pem.decode("ascii"),
            "signed_digest": hashlib.sha256(canonical).hexdigest(),
            "signature": base64.b64encode(signature).decode("ascii"),
            "scope": SIGNATURE_SCOPE,
            "note": (
                "Self-generated local signature. It proves integrity relative to this public key, "
                "not authorship, identity, time, or external registration."
            ),
        },
    }
