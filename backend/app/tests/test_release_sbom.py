"""Tests for the CycloneDX SBOM generator."""
from __future__ import annotations

import importlib.util
import json
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "generate_sbom.py"
spec = importlib.util.spec_from_file_location("generate_sbom", SCRIPT)
generate_sbom = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(generate_sbom)


def test_sbom_inventory_is_cyclonedx_and_covers_both_ecosystems():
    sbom = generate_sbom.build_sbom(ROOT, "2026-12-02T00:00:00+00:00")
    assert sbom["bomFormat"] == "CycloneDX"
    assert sbom["specVersion"] == "1.5"
    assert sbom["metadata"]["timestamp"] == "2026-12-02T00:00:00+00:00"
    names = {component["name"] for component in sbom["components"]}
    assert {"fastapi", "cryptography", "react", "next"} <= names
    assert "vitest" not in names
    refs = [component["bom-ref"] for component in sbom["components"]]
    assert len(refs) == len(set(refs))
    assert len(refs) > 50
    assert sbom["serialNumber"].startswith("urn:uuid:")
    uuid.UUID(sbom["serialNumber"].removeprefix("urn:uuid:"))
    assert sbom["dependencies"][0]["dependsOn"] == refs
    npm_react = next(component for component in sbom["components"] if component["name"] == "react")
    assert npm_react["purl"].startswith("pkg:npm/react@")
    python_fastapi = next(
        component for component in sbom["components"] if component["name"] == "fastapi"
    )
    assert python_fastapi["purl"].startswith("pkg:pypi/fastapi@")
    assert python_fastapi["licenses"][0]["license"]["name"]
    assert npm_react["licenses"][0]["license"]["name"] == "MIT"


def test_sbom_is_reproducible_for_a_fixed_timestamp():
    first = generate_sbom.build_sbom(ROOT, "2026-12-02T00:00:00+00:00")
    second = generate_sbom.build_sbom(ROOT, "2026-12-02T00:00:00+00:00")
    assert first == second


def test_sbom_cli_writes_output():
    output = ROOT / ".pytest_tmp2" / "sbom" / f"{uuid.uuid4().hex}.json"
    code = generate_sbom.main(
        [
            "--root",
            str(ROOT),
            "--output",
            str(output),
            "--timestamp",
            "2026-12-02T00:00:00+00:00",
        ]
    )
    assert code == 0
    assert json.loads(output.read_text(encoding="utf-8"))["specVersion"] == "1.5"


def test_sbom_reports_missing_declared_dependency(monkeypatch):
    def missing(name: str) -> str:
        raise generate_sbom.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(generate_sbom.metadata, "version", missing)
    with pytest.raises(RuntimeError, match="not installed"):
        generate_sbom.build_sbom(ROOT)
