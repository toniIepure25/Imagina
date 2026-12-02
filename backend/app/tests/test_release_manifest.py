"""Tests for release manifest creation and offline verification."""
from __future__ import annotations

import importlib.util
import json
import uuid
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parents[3]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


generator = _load("generate_sbom")
release = _load("release_manifest")


def _workspace() -> Path:
    root = ROOT / ".pytest_tmp2" / "release" / uuid.uuid4().hex
    root.mkdir(parents=True, exist_ok=True)
    return root


def _sbom(root: Path) -> Path:
    path = root / "sbom.json"
    path.write_text(
        json.dumps(generator.build_sbom(ROOT, "2026-12-02T00:00:00+00:00")),
        encoding="utf-8",
    )
    return path


def _key(root: Path) -> Path:
    path = root / "key.pem"
    private = Ed25519PrivateKey.generate()
    path.write_bytes(
        private.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    return path


def test_manifest_records_versions_and_does_not_claim_verification():
    root = _workspace()
    manifest = release.build_manifest(
        ROOT, _sbom(root), created_at="2026-12-02T00:00:00+00:00"
    )
    assert manifest["schema_version"] == "imagina-release-manifest-v1"
    assert manifest["project"]["claim_ceiling"] == "L1_BEHAVIORAL_ASSISTED"
    assert manifest["sbom"]["components"] > 50
    assert len(manifest["sbom"]["sha256"]) == 64
    assert manifest["verification"]["quick_gate"] == "not_run_by_this_script"
    assert manifest["git"]["dirty"] in {True, False}
    assert "signature" not in manifest


def test_signature_verifies_and_detects_tampering_and_sbom_mismatch():
    root = _workspace()
    sbom = _sbom(root)
    manifest = release.build_manifest(ROOT, sbom, created_at="2026-12-02T00:00:00+00:00")
    signed = release._sign(manifest, _key(root))
    assert release.verify_manifest(signed, sbom)["valid"] is True
    tampered = {**signed, "project": {**signed["project"], "version": "9.9.9"}}
    assert release.verify_manifest(tampered, sbom)["valid"] is False
    other_sbom = root / "other.json"
    other_sbom.write_text("{}", encoding="utf-8")
    assert release.verify_manifest(signed, other_sbom)["valid"] is False
    assert release.verify_manifest(manifest)["valid"] is False


def test_cli_create_and_verify_round_trip(capsys):
    root = _workspace()
    sbom = _sbom(root)
    output = root / "release.json"
    code = release.main(
        [
            "create",
            "--root",
            str(ROOT),
            "--sbom",
            str(sbom),
            "--output",
            str(output),
            "--signing-key",
            str(_key(root)),
            "--timestamp",
            "2026-12-02T00:00:00+00:00",
        ]
    )
    assert code == 0
    assert "signature" in json.loads(output.read_text(encoding="utf-8"))
    code = release.main(["verify", str(output), "--sbom", str(sbom)])
    assert code == 0
    result = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert result["valid"] is True
    assert result["sbom_sha256"] == json.loads(output.read_text(encoding="utf-8"))["sbom"]["sha256"]
