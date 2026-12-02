"""Create or verify an IMAGINA release provenance manifest.

A manifest records project versions, git state, runtime, and the SBOM digest. Optional Ed25519
signing proves integrity relative to the supplied local key; it does not establish identity,
authorship, a trusted timestamp, or a completed release review.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import tomllib
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

SCHEMA_VERSION = "imagina-release-manifest-v1"
KEY_ENV = "IMAGINA_SIGNING_KEY_PATH"


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git(root: Path, *args: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def _project(root: Path) -> dict[str, Any]:
    with (root / "backend" / "pyproject.toml").open("rb") as handle:
        return tomllib.load(handle)["project"]


def build_manifest(root: Path, sbom_path: Path, created_at: str | None = None) -> dict[str, Any]:
    sbom = json.loads(sbom_path.read_text(encoding="utf-8"))
    if sbom.get("bomFormat") != "CycloneDX":
        raise ValueError("SBOM is not CycloneDX")
    project = _project(root)
    changed = _git(root, "status", "--porcelain")
    return {
        "schema_version": SCHEMA_VERSION,
        "created_at": created_at
        or datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "project": {
            "name": project["name"],
            "version": project["version"],
            "claim_ceiling": "L1_BEHAVIORAL_ASSISTED",
        },
        "git": {
            "commit": _git(root, "rev-parse", "HEAD"),
            "branch": _git(root, "rev-parse", "--abbrev-ref", "HEAD"),
            "dirty": bool(changed),
        },
        "runtime": {
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "sbom": {
            "filename": sbom_path.name,
            "sha256": _sha256(sbom_path),
            "components": len(sbom.get("components", [])),
            "serial_number": sbom.get("serialNumber"),
        },
        "verification": {
            "quick_gate": "not_run_by_this_script",
            "note": (
                "Passing tests are recorded in docs/platform/REPORT.md; this manifest does not "
                "claim that any verification command was run."
            ),
        },
        "limitations": [
            "No trusted external timestamp or institutional identity.",
            "A local signature proves integrity relative to its embedded public key only.",
            "The SBOM covers declared direct Python dependencies and production npm lock entries.",
            "This manifest is not a release approval, certification, or commercial readiness claim.",
        ],
    }


def _sign(payload: dict[str, Any], key_path: Path) -> dict[str, Any]:
    private = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
    if not isinstance(private, Ed25519PrivateKey):
        raise ValueError("signing key is not Ed25519")
    public_raw = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    signature = private.sign(_canonical(payload))
    public_pem = private.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return {
        **payload,
        "signature": {
            "algorithm": "Ed25519",
            "key_id": hashlib.sha256(public_raw).hexdigest()[:16],
            "public_key": public_pem.decode("ascii"),
            "signed_digest": hashlib.sha256(_canonical(payload)).hexdigest(),
            "signature": base64.b64encode(signature).decode("ascii"),
            "scope": "every manifest field except this signature object",
            "note": (
                "Local signature only. It does not establish authorship, identity, time, or "
                "external registration."
            ),
        },
    }


def verify_manifest(manifest: dict[str, Any], sbom_path: Path | None = None) -> dict[str, Any]:
    signature = manifest.get("signature")
    if not isinstance(signature, dict):
        return {"valid": False, "reason": "manifest is unsigned"}
    payload = {key: value for key, value in manifest.items() if key != "signature"}
    try:
        public = serialization.load_pem_public_key(str(signature["public_key"]).encode("ascii"))
        if not isinstance(public, Ed25519PublicKey):
            return {"valid": False, "reason": "embedded key is not Ed25519"}
        public.verify(
            base64.b64decode(str(signature["signature"]), validate=True),
            _canonical(payload),
        )
    except Exception:  # noqa: BLE001 - verification reports one stable failure
        return {"valid": False, "reason": "signature could not be verified"}
    raw = public.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    key_id = hashlib.sha256(raw).hexdigest()[:16]
    if key_id != signature.get("key_id"):
        return {"valid": False, "reason": "key_id does not match the embedded key"}
    result: dict[str, Any] = {
        "valid": True,
        "reason": "signature matches the manifest",
        "key_id": key_id,
        "signed_digest": hashlib.sha256(_canonical(payload)).hexdigest(),
    }
    if sbom_path is not None:
        actual = _sha256(sbom_path)
        if actual != manifest.get("sbom", {}).get("sha256"):
            return {"valid": False, "reason": "SBOM digest does not match the manifest"}
        result["sbom_sha256"] = actual
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create or verify an IMAGINA release manifest")
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create")
    create.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    create.add_argument("--sbom", type=Path, required=True)
    create.add_argument("--output", type=Path, default=Path("data/exports/imagina-release.json"))
    create.add_argument("--signing-key", type=Path)
    create.add_argument("--timestamp")
    verify = sub.add_parser("verify")
    verify.add_argument("manifest", type=Path)
    verify.add_argument("--sbom", type=Path)
    args = parser.parse_args(argv)

    if args.command == "create":
        root = args.root.resolve()
        sbom_path = args.sbom if args.sbom.is_absolute() else root / args.sbom
        output = args.output if args.output.is_absolute() else root / args.output
        try:
            manifest = build_manifest(root, sbom_path, args.timestamp)
            key = args.signing_key or (
                Path(os.environ[KEY_ENV]) if os.environ.get(KEY_ENV) else None
            )
            if key is not None:
                manifest = _sign(manifest, key)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(
                json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
        except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        print(
            f"Wrote {output} "
            f"({'signed' if 'signature' in manifest else 'unsigned'})."
        )
        return 0

    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        sbom_path = args.sbom.resolve() if args.sbom else None
        result = verify_manifest(manifest, sbom_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "reason": str(exc)}))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
