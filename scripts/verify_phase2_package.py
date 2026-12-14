#!/usr/bin/env python3
"""Check the Phase II evidence package for internal drift.

This does not re-run tests. It verifies that the register is well formed, the required
deliverables exist, and the ledger and benchmark report the same current gate count.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PHASE2 = ROOT / "docs" / "phase2"
SCIENCE = ROOT / "docs" / "science"

REQUIRED = [
    PHASE2 / "MASTER_VALIDATION_REPORT.md",
    PHASE2 / "EXECUTION_LEDGER.md",
    PHASE2 / "CAPABILITY_MATRIX.md",
    PHASE2 / "GAP_REGISTER.json",
    PHASE2 / "SCIENTIFIC_VALIDATION_REPORT.md",
    PHASE2 / "SECURITY_AUDIT.md",
    PHASE2 / "ARCHITECTURE_REVIEW.md",
    PHASE2 / "BENCHMARK_RESULTS.md",
    PHASE2 / "REPRODUCIBILITY_REPORT.md",
    PHASE2 / "HUMAN_VALIDATION_PROTOCOL.md",
    PHASE2 / "DEEPTECH_DIFFERENTIATION.md",
    PHASE2 / "FUNDING_READINESS_REPORT.md",
    PHASE2 / "NEXT_PHASE_ROADMAP.md",
    SCIENCE / "COGNITIVE_CONSTRUCT_REGISTRY.md",
    SCIENCE / "MEASUREMENT_VALIDITY_MATRIX.md",
    SCIENCE / "SCIENTIFIC_CLAIM_AUDIT.md",
]

VALID_STATUS = {"repaired", "mitigated", "open", "blocked_external", "accepted_risk"}
REQUIRED_GAP_FIELDS = {
    "id", "title", "area", "severity", "status", "affected_components",
    "evidence", "proposed_repair", "acceptance_criteria", "blocking",
}
FAILURES: list[str] = []


def fail(message: str) -> None:
    FAILURES.append(message)


def check_files() -> None:
    for path in REQUIRED:
        if not path.is_file():
            fail(f"missing deliverable: {path.relative_to(ROOT)}")


def check_register() -> Counter:
    path = PHASE2 / "GAP_REGISTER.json"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        fail(f"cannot read GAP_REGISTER.json: {exc}")
        return Counter()
    gaps = payload.get("gaps")
    if not isinstance(gaps, list):
        fail("GAP_REGISTER.json has no gaps list")
        return Counter()
    seen: set[str] = set()
    for gap in gaps:
        if not isinstance(gap, dict):
            fail("GAP_REGISTER.json contains a non-object gap")
            continue
        missing = REQUIRED_GAP_FIELDS - set(gap)
        if missing:
            fail(f"{gap.get('id', '?')}: missing fields {sorted(missing)}")
        gap_id = gap.get("id")
        if not isinstance(gap_id, str) or not re.fullmatch(r"G-\d{3}", gap_id):
            fail(f"invalid gap id: {gap_id!r}")
            continue
        if gap_id in seen:
            fail(f"duplicate gap id: {gap_id}")
        seen.add(gap_id)
        if gap.get("status") not in VALID_STATUS:
            fail(f"{gap_id}: invalid status {gap.get('status')!r}")
        if not str(gap.get("evidence", "")).strip():
            fail(f"{gap_id}: empty evidence")
        if not str(gap.get("proposed_repair", "")).strip():
            fail(f"{gap_id}: empty proposed_repair")
        if not isinstance(gap.get("affected_components"), list) or not gap["affected_components"]:
            fail(f"{gap_id}: affected_components must be a non-empty list")
        if gap.get("status") == "repaired" and gap.get("blocking"):
            fail(f"{gap_id}: repaired gap is marked blocking")
    return Counter(gap.get("status") for gap in gaps)


def _duration(value: str) -> float:
    if ":" not in value:
        return float(value.replace(",", ""))
    return _seconds(value)


def _seconds(value: str) -> float:
    parts = [float(part) for part in value.split(":")]
    total = 0.0
    for part in parts:
        total = total * 60 + part
    return total


def check_gate_consistency() -> None:
    ledger = (PHASE2 / "EXECUTION_LEDGER.md").read_text(encoding="utf-8")
    benchmark = (PHASE2 / "BENCHMARK_RESULTS.md").read_text(encoding="utf-8")

    header = re.search(
        r"R(\d+) is the current gate: \*\*([\d,]+) tests in ([\d,.]+) s\*\*", ledger
    )
    if not header:
        fail("EXECUTION_LEDGER.md has no current-gate header")
        return
    round_number, count, runtime = (
        header.group(1),
        int(header.group(2).replace(",", "")),
        float(header.group(3).replace(",", "")),
    )

    gate = re.search(
        r"Merge gate \(`core or research`\).*?\*\*([\d,]+) passed, 0 failed.*?in ([\d:.]+)",
        benchmark,
    )
    if not gate:
        fail("BENCHMARK_RESULTS.md has no merge-gate row")
        return
    bench_count = int(gate.group(1).replace(",", ""))
    bench_runtime = _seconds(gate.group(2))
    if bench_count != count:
        fail(f"gate count drift: ledger {count}, benchmark {bench_count}")
    if abs(bench_runtime - runtime) > 0.05:
        fail(f"gate runtime drift: ledger {runtime}s, benchmark {bench_runtime}s")

    check_document_gate_counts(count, runtime)

    wrapper = re.search(r"Round 231: \*\*10 passed", benchmark)
    if wrapper and round_number != "231":
        fail("BENCHMARK_RESULTS.md wrapper row still says Round 231")


def check_supporting_doc_counts(count: int) -> None:
    capability = (PHASE2 / "CAPABILITY_MATRIX.md").read_text(encoding="utf-8")
    capability_gate = re.search(
        r"Full regression \| GO \(merge gate\) \| ([\d,]+) `core or research` tests pass",
        capability,
    )
    if not capability_gate:
        fail("CAPABILITY_MATRIX.md has no current full-regression row")
    elif int(capability_gate.group(1).replace(",", "")) != count:
        fail(f"CAPABILITY_MATRIX gate count drift: {capability_gate.group(1)} vs {count}")

    classification = (PHASE2 / "TEST_GATE_CLASSIFICATION.md").read_text(encoding="utf-8")
    classification_gate = re.search(r"this collects ([\d,]+) tests", classification)
    if not classification_gate:
        fail("TEST_GATE_CLASSIFICATION.md has no current collection sentence")
    elif int(classification_gate.group(1).replace(",", "")) != count:
        fail(f"TEST_GATE_CLASSIFICATION count drift: {classification_gate.group(1)} vs {count}")


def check_document_gate_counts(count: int, runtime: float) -> None:
    check_supporting_doc_counts(count)
    master = (PHASE2 / "MASTER_VALIDATION_REPORT.md").read_text(encoding="utf-8")
    master_gate = re.search(
        r"backend gate \*\*0 failed in ([\d,.]+) s\*\*, ([\d,]+) collected", master
    )
    if not master_gate:
        fail("MASTER_VALIDATION_REPORT.md has no current gate row")
    else:
        if abs(_duration(master_gate.group(1)) - runtime) > 0.05:
            fail(f"MASTER gate runtime drift: {master_gate.group(1)} vs {runtime}")
        if int(master_gate.group(2).replace(",", "")) != count:
            fail(f"MASTER gate count drift: {master_gate.group(2)} vs {count}")

    repro = (PHASE2 / "REPRODUCIBILITY_REPORT.md").read_text(encoding="utf-8")
    repro_gate = re.findall(r"([\d,]+) tests, 0 failed, ([\d,.]+) s", repro)
    if not repro_gate:
        fail("REPRODUCIBILITY_REPORT.md has no current gate sentence")
    elif int(repro_gate[-1][0].replace(",", "")) != count or abs(
        _duration(repro_gate[-1][1]) - runtime
    ) > 0.05:
        fail(f"REPRODUCIBILITY gate drift: {repro_gate[-1]} vs {count} / {runtime}")

    session = (ROOT / "docs" / "ai" / "SESSION_LOG.md").read_text(encoding="utf-8")
    session_gate = re.findall(
        r"backend \*\*([\d,]+) tests, 0 failed in ([\d,.]+) s\*\*", session
    )
    if not session_gate:
        fail("SESSION_LOG.md has no current gate sentence")
    elif int(session_gate[-1][0].replace(",", "")) != count or abs(
        _duration(session_gate[-1][1]) - runtime
    ) > 0.05:
        fail(f"SESSION_LOG gate drift: {session_gate[-1]} vs {count} / {runtime}")


def main() -> int:
    check_files()
    counts = check_register()
    check_gate_consistency()
    print(f"phase2 package: {sum(counts.values())} gaps {dict(sorted(counts.items()))}")
    if FAILURES:
        for message in FAILURES:
            print(f"FAIL {message}")
        return 1
    print("phase2 package: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
