"""Generate a CycloneDX 1.5 software bill of materials for IMAGINA.

The SBOM covers declared direct Python dependencies and every production package in the frontend
lockfile, with licence metadata where the package declares it. It is an inventory, not a security
audit, a transitive resolution, or a claim of licence compliance.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import sys
import uuid
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path
from typing import Any

import tomllib

SCHEMA_VERSION = "1.5"
SERIAL_NAMESPACE = uuid.UUID("d0f6f5e0-3e34-4a06-9f1e-2f9d8a0c7b61")
_REQUIREMENT = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def _project(root: Path) -> dict[str, Any]:
    with (root / "backend" / "pyproject.toml").open("rb") as handle:
        return tomllib.load(handle)["project"]


def _python_license(name: str) -> str | None:
    try:
        meta = metadata.metadata(name)
    except metadata.PackageNotFoundError:
        return None
    expression = meta.get("License-Expression")
    if expression:
        return expression
    declared = meta.get("License")
    if declared and len(declared) <= 120 and "\n" not in declared:
        return declared
    for classifier in meta.get_all("Classifier") or []:
        if classifier.startswith("License :: OSI Approved ::"):
            return classifier.rsplit("::", 1)[-1].strip()
    return None


def _python_components(root: Path) -> list[dict[str, Any]]:
    components = []
    for requirement in _project(root).get("dependencies", []):
        match = _REQUIREMENT.match(requirement)
        if not match:
            raise ValueError(f"cannot parse Python requirement: {requirement}")
        name = match.group(1)
        try:
            version = metadata.version(name)
        except metadata.PackageNotFoundError as exc:
            raise RuntimeError(
                f"declared Python dependency is not installed: {name}"
            ) from exc
        purl = f"pkg:pypi/{name.lower().replace('_', '-')}@{version}"
        component = {
            "type": "library",
            "bom-ref": purl,
            "name": name,
            "version": version,
            "purl": purl,
            "scope": "required",
            "properties": [
                {"name": "imagina:ecosystem", "value": "python"},
                {"name": "imagina:declared", "value": requirement},
            ],
        }
        license_name = _python_license(name)
        if license_name:
            component["licenses"] = [{"license": {"name": license_name}}]
        components.append(component)
    return components


def _npm_integrity(value: str | None) -> list[dict[str, str]]:
    if not value or not value.startswith("sha512-"):
        return []
    try:
        digest = base64.b64decode(value.removeprefix("sha512-"), validate=True)
    except ValueError:
        return []
    return [{"alg": "SHA-512", "content": digest.hex()}]


def _npm_license(root: Path, package_path: str, package: dict[str, Any]) -> str | None:
    declared = package.get("license")
    if isinstance(declared, str) and declared:
        return declared
    if isinstance(declared, dict) and declared.get("type"):
        return str(declared["type"])
    manifest = root / "frontend" / package_path / "package.json"
    if not manifest.is_file():
        return None
    try:
        installed = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    value = installed.get("license")
    if isinstance(value, str) and value:
        return value
    if isinstance(value, dict) and value.get("type"):
        return str(value["type"])
    return None


def _npm_components(root: Path) -> list[dict[str, Any]]:
    lock = json.loads((root / "frontend" / "package-lock.json").read_text(encoding="utf-8"))
    components = []
    for path, package in sorted(lock.get("packages", {}).items()):
        if not path or not path.startswith("node_modules/"):
            continue
        if package.get("dev") or package.get("link"):
            continue
        name = package.get("name") or path.rsplit("node_modules/", 1)[-1]
        version = package.get("version")
        if not version:
            continue
        purl = f"pkg:npm/{name}@{version}"
        component: dict[str, Any] = {
            "type": "library",
            "bom-ref": purl,
            "name": name,
            "version": version,
            "purl": purl,
            "scope": "required",
            "properties": [{"name": "imagina:ecosystem", "value": "npm"}],
        }
        license_name = _npm_license(root, path, package)
        if license_name:
            component["licenses"] = [{"license": {"name": license_name}}]
        hashes = _npm_integrity(package.get("integrity"))
        if hashes:
            component["hashes"] = hashes
        components.append(component)
    return components


def build_sbom(root: Path, timestamp: str | None = None) -> dict[str, Any]:
    project = _project(root)
    components = _python_components(root) + _npm_components(root)
    refs = [component["bom-ref"] for component in components]
    if len(refs) != len(set(refs)):
        raise RuntimeError("duplicate component references in SBOM")
    application_ref = f"pkg:pypi/imagina-backend@{project['version']}"
    digest = hashlib.sha256(
        json.dumps(refs, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return {
        "bomFormat": "CycloneDX",
        "specVersion": SCHEMA_VERSION,
        "serialNumber": f"urn:uuid:{uuid.uuid5(SERIAL_NAMESPACE, digest)}",
        "version": 1,
        "metadata": {
            "timestamp": timestamp
            or datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "tools": [
                {
                    "vendor": "IMAGINA",
                    "name": "generate_sbom.py",
                    "version": "1.0.0",
                }
            ],
            "component": {
                "type": "application",
                "bom-ref": application_ref,
                "name": project["name"],
                "version": project["version"],
            },
            "properties": [
                {
                    "name": "imagina:coverage",
                    "value": "declared direct Python dependencies and production npm lock entries",
                },
                {
                    "name": "imagina:limitation",
                    "value": "not a security audit, licence determination, or completeness proof",
                },
            ],
        },
        "components": components,
        "dependencies": [
            {"ref": application_ref, "dependsOn": refs},
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate the IMAGINA CycloneDX SBOM")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/exports/imagina-sbom.cdx.json"),
    )
    parser.add_argument("--timestamp", help="fixed ISO-8601 timestamp for reproducible output")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        sbom = build_sbom(root, args.timestamp)
    except (OSError, ValueError, RuntimeError, tomllib.TOMLDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    output = args.output if args.output.is_absolute() else root / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(sbom, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"Wrote {output} with {len(sbom['components'])} components "
        f"({sbom['serialNumber']})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
