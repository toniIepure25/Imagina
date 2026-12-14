from __future__ import annotations

import uuid
from pathlib import Path

import pytest

from app.core.platform.trial_analysis import (
    REPORT_VERSION,
    load_trials_csv,
    render_markdown,
    summarize_trials,
)


def _row(**overrides):
    base = {
        "trial_id": "t1",
        "phase": "training",
        "dimension": "spatial",
        "status": "answered",
        "score": "0.8",
        "confidence": "4",
        "latency_ms": "1200",
    }
    base.update(overrides)
    return base


def test_summary_is_deterministic_and_descriptive():
    rows = [
        _row(trial_id=f"t{index}", score=str(score), dimension="spatial")
        for index, score in enumerate([1.0, 0.75, 0.5, 0.25, 1.0, 0.0])
    ]
    first = summarize_trials(rows, bootstrap_samples=500, seed=7)
    second = summarize_trials(rows, bootstrap_samples=500, seed=7)
    assert first == second
    assert first["report_version"] == REPORT_VERSION
    assert first["method"]["hypothesis_tests"] is False
    assert first["method"]["causal_inference"] is False
    assert first["counts"]["answered_with_valid_score"] == 6
    item = first["dimensions"]["spatial"]
    assert item["observations"] == 6
    assert item["mean_score"] == pytest.approx(0.583333, abs=1e-6)
    low, high = item["mean_ci_95"]
    assert low <= item["mean_score"] <= high
    assert item["small_sample"] is False
    assert first["overall"]["observations"] == 6


def test_quality_warnings_and_exclusions():
    rows = [
        _row(trial_id="a", score="1.0", dimension="spatial"),
        _row(trial_id="a", score="0.5", dimension="spatial"),
        _row(trial_id="b", score="1.5", dimension="spatial"),
        _row(trial_id="c", score="", status="assigned", dimension="spatial"),
        _row(trial_id="d", score="0.5", latency_ms="-20", confidence="", dimension="rotation"),
    ]
    report = summarize_trials(rows, bootstrap_samples=200, seed=3)
    counts = report["counts"]
    assert counts["rows_total"] == 5
    assert counts["answered_with_valid_score"] == 3
    assert counts["unanswered"] == 1
    assert counts["invalid_scores"] == 1
    assert counts["duplicate_trial_ids"] == 1
    assert counts["missing_confidence"] == 1
    assert counts["invalid_latency"] == 1
    warnings = " ".join(report["warnings"])
    assert "unanswered" in warnings
    assert "out-of-range" in warnings
    assert "duplicate" in warnings
    assert "negative latency" in warnings
    assert "Fewer than five" in warnings
    assert report["dimensions"]["spatial"]["small_sample"] is True
    assert report["dimensions"]["rotation"]["observations"] == 1


def test_confidence_calibration_is_descriptive_and_excludes_invalid():
    rows = [
        _row(trial_id="a", score="1.0", confidence="10"),
        _row(trial_id="b", score="0.0", confidence="0"),
        _row(trial_id="c", score="1.0", confidence="0"),
        _row(trial_id="d", score="0.0", confidence="10"),
        _row(trial_id="e", score="0.5", confidence="11"),
    ]
    report = summarize_trials(rows, bootstrap_samples=200, seed=3)
    calibration = report["overall"]["calibration"]
    assert calibration["n"] == 4
    assert calibration["brier_score"] == pytest.approx(0.5, abs=1e-6)
    assert calibration["ece"] == pytest.approx(0.5, abs=1e-6)
    assert report["counts"]["invalid_confidence"] == 1
    assert "outside 0-10" in " ".join(report["warnings"])


def test_empty_rows_produce_no_effect():
    report = summarize_trials([], bootstrap_samples=200)
    assert report["overall"] is None
    assert report["dimensions"] == {}
    assert report["counts"]["answered_with_valid_score"] == 0
    assert "No answered trials" in " ".join(report["warnings"])


def test_bootstrap_bounds():
    with pytest.raises(ValueError, match="bootstrap_samples"):
        summarize_trials([], bootstrap_samples=10)
    with pytest.raises(ValueError, match="bootstrap_samples"):
        summarize_trials([], bootstrap_samples=50_000)


def test_csv_loading_and_markdown():
    root = Path(__file__).resolve().parents[3] / ".pytest_tmp2" / "analysis" / uuid.uuid4().hex
    root.mkdir(parents=True, exist_ok=True)
    path = root / "trials.csv"
    path.write_text(
        "trial_id,phase,dimension,status,score,confidence,latency_ms\n"
        "t1,training,spatial,answered,0.8,4,1200\n"
        "t2,training,spatial,assigned,,,\n",
        encoding="utf-8",
    )
    rows = load_trials_csv(path)
    assert len(rows) == 2
    report = summarize_trials(rows, bootstrap_samples=200)
    markdown = render_markdown(report)
    assert "Descriptive only" in markdown
    assert "| spatial | 1 |" in markdown
    assert "Confidence calibration" in markdown
    assert "Warnings" in markdown

    bad = root / "bad.csv"
    bad.write_text("trial_id,score\n1,0.5\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing columns"):
        load_trials_csv(bad)
