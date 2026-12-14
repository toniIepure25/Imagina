"""Descriptive analysis of exported behavioural trial rows.

This module deliberately reports only observed summaries and percentile bootstrap
intervals. It does not test hypotheses, estimate causal effects, or treat a
practised-task change as evidence of generalized imagination improvement.
"""
from __future__ import annotations

import csv
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable, Mapping

REPORT_VERSION = "imagina-trial-analysis-v2"
CONFIDENCE_MAX = 10.0
CALIBRATION_BINS = 5
MAX_BOOTSTRAP = 20_000
MIN_BOOTSTRAP = 100


def _number(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) else None


def _percentile(values: list[float], fraction: float) -> float:
    if not values:
        raise ValueError("percentile requires at least one value")
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def _bootstrap_ci(values: list[float], samples: int, rng: random.Random) -> list[float]:
    means = [statistics.fmean(rng.choices(values, k=len(values))) for _ in range(samples)]
    return [_percentile(means, 0.025), _percentile(means, 0.975)]


def _calibration(pairs: list[tuple[float, float]]) -> dict[str, Any] | None:
    """Descriptive confidence calibration on the 0-1 score scale.

    Confidence is stored as an integer 0-10 and divided by 10 here. Brier score is
    the mean squared difference between normalised confidence and score; ECE is the
    sample-weighted mean absolute bin gap over five fixed bins. Neither is a
    validated measure of metacognitive ability.
    """
    if not pairs:
        return None
    brier = statistics.fmean((confidence - score) ** 2 for confidence, score in pairs)
    bins: list[list[tuple[float, float]]] = [[] for _ in range(CALIBRATION_BINS)]
    for confidence, score in pairs:
        index = min(int(confidence * CALIBRATION_BINS), CALIBRATION_BINS - 1)
        bins[index].append((confidence, score))
    ece = 0.0
    populated = []
    for index, bucket in enumerate(bins):
        if not bucket:
            continue
        mean_confidence = statistics.fmean(item[0] for item in bucket)
        mean_score = statistics.fmean(item[1] for item in bucket)
        gap = abs(mean_confidence - mean_score)
        ece += len(bucket) / len(pairs) * gap
        populated.append(
            {
                "bin": f"{index / CALIBRATION_BINS:.1f}-{(index + 1) / CALIBRATION_BINS:.1f}",
                "n": len(bucket),
                "mean_confidence": round(mean_confidence, 4),
                "mean_score": round(mean_score, 4),
                "gap": round(gap, 4),
            }
        )
    return {
        "n": len(pairs),
        "bins": CALIBRATION_BINS,
        "brier_score": round(brier, 6),
        "ece": round(ece, 6),
        "reliability": populated,
    }


def _dimension_summary(
    values: list[float],
    rows: list[Mapping[str, Any]],
    *,
    samples: int,
    rng: random.Random,
) -> dict[str, Any]:
    confidence = [
        number
        for row in rows
        if (number := _number(row.get("confidence"))) is not None
    ]
    latency = [
        number
        for row in rows
        if (number := _number(row.get("latency_ms"))) is not None
    ]
    phases: dict[str, int] = defaultdict(int)
    for row in rows:
        phases[str(row.get("phase") or "unknown")] += 1
    calibration_pairs = []
    for row in rows:
        raw = _number(row.get("confidence"))
        score = _number(row.get("score"))
        if raw is not None and score is not None and 0.0 <= raw <= CONFIDENCE_MAX:
            calibration_pairs.append((raw / CONFIDENCE_MAX, score))
    return {
        "observations": len(values),
        "mean_score": round(statistics.fmean(values), 6),
        "calibration": _calibration(calibration_pairs),
        "median_score": round(statistics.median(values), 6),
        "sd_score": round(statistics.pstdev(values), 6) if len(values) > 1 else 0.0,
        "observed_min": round(min(values), 6),
        "observed_max": round(max(values), 6),
        "mean_ci_95": [round(bound, 6) for bound in _bootstrap_ci(values, samples, rng)],
        "mean_confidence": round(statistics.fmean(confidence), 4) if confidence else None,
        "mean_latency_ms": round(statistics.fmean(latency), 2) if latency else None,
        "phases": dict(sorted(phases.items())),
        "small_sample": len(values) < 5,
    }


def summarize_trials(
    rows: Iterable[Mapping[str, Any]],
    *,
    bootstrap_samples: int = 2000,
    seed: int = 20261127,
) -> dict[str, Any]:
    if not MIN_BOOTSTRAP <= bootstrap_samples <= MAX_BOOTSTRAP:
        raise ValueError(
            f"bootstrap_samples must be between {MIN_BOOTSTRAP} and {MAX_BOOTSTRAP}"
        )
    materialized = list(rows)
    rng = random.Random(seed)
    seen: set[str] = set()
    duplicate_ids = 0
    unanswered = 0
    invalid_scores = 0
    missing_confidence = 0
    invalid_latency = 0
    invalid_confidence = 0
    phase_counts: dict[str, int] = defaultdict(int)
    grouped: dict[str, list[tuple[Mapping[str, Any], float]]] = defaultdict(list)
    calibration_pairs: list[tuple[float, float]] = []

    for row in materialized:
        trial_id = str(row.get("trial_id") or "")
        if trial_id:
            if trial_id in seen:
                duplicate_ids += 1
            seen.add(trial_id)
        if str(row.get("status") or "") != "answered":
            unanswered += 1
            continue
        score = _number(row.get("score"))
        if score is None or not 0.0 <= score <= 1.0:
            invalid_scores += 1
            continue
        confidence = _number(row.get("confidence"))
        if confidence is None:
            missing_confidence += 1
        elif not 0.0 <= confidence <= CONFIDENCE_MAX:
            invalid_confidence += 1
        else:
            calibration_pairs.append((confidence / CONFIDENCE_MAX, score))
        latency = _number(row.get("latency_ms"))
        if latency is not None and latency < 0:
            invalid_latency += 1
        dimension = str(row.get("dimension") or "unknown")
        grouped[dimension].append((row, score))
        phase_counts[str(row.get("phase") or "unknown")] += 1

    dimensions = {}
    all_values: list[float] = []
    for dimension in sorted(grouped):
        pairs = grouped[dimension]
        values = [score for _, score in pairs]
        all_values.extend(values)
        dimensions[dimension] = _dimension_summary(
            values,
            [row for row, _ in pairs],
            samples=bootstrap_samples,
            rng=rng,
        )

    warnings: list[str] = [
        "Descriptive summary only. Intervals describe this sample and are not hypothesis tests.",
        "A change on a practised task is not evidence of generalized imagination improvement.",
    ]
    if not all_values:
        warnings.append("No answered trials with a valid score were available.")
    if unanswered:
        warnings.append(f"{unanswered} assigned trial(s) were unanswered and excluded from summaries.")
    if invalid_scores:
        warnings.append(
            f"{invalid_scores} answered trial(s) had a missing or out-of-range score and were excluded."
        )
    if duplicate_ids:
        warnings.append(f"{duplicate_ids} duplicate trial identifier(s) were present.")
    if missing_confidence:
        warnings.append(f"{missing_confidence} answered trial(s) lacked confidence.")
    if invalid_latency:
        warnings.append(f"{invalid_latency} answered trial(s) had a negative latency.")
    if invalid_confidence:
        warnings.append(
            f"{invalid_confidence} answered trial(s) had confidence outside 0-10 and were "
            "excluded from calibration."
        )
    small = sorted(name for name, item in dimensions.items() if item["small_sample"])
    if small:
        warnings.append(
            "Fewer than five observations for: " + ", ".join(small) + "; intervals are unstable."
        )

    overall = None
    if all_values:
        overall = {
            "observations": len(all_values),
            "mean_score": round(statistics.fmean(all_values), 6),
            "mean_ci_95": [
                round(bound, 6)
                for bound in _bootstrap_ci(all_values, bootstrap_samples, rng)
            ],
            "phases": dict(sorted(phase_counts.items())),
            "calibration": _calibration(calibration_pairs),
        }

    return {
        "report_version": REPORT_VERSION,
        "method": {
            "summary": "per-dimension arithmetic mean with percentile bootstrap interval",
            "bootstrap_samples": bootstrap_samples,
            "seed": seed,
            "interval": "95% percentile",
            "hypothesis_tests": False,
            "causal_inference": False,
            "calibration": (
                "Brier score and five-bin ECE between score and self-reported confidence/10; "
                "descriptive only, not a validated metacognitive measure"
            ),
        },
        "counts": {
            "rows_total": len(materialized),
            "answered_with_valid_score": len(all_values),
            "unanswered": unanswered,
            "invalid_scores": invalid_scores,
            "missing_confidence": missing_confidence,
            "invalid_latency": invalid_latency,
            "invalid_confidence": invalid_confidence,
            "duplicate_trial_ids": duplicate_ids,
            "dimensions": len(dimensions),
        },
        "overall": overall,
        "dimensions": dimensions,
        "warnings": warnings,
    }


def load_trials_csv(path: str | Path) -> list[dict[str, str]]:
    source = Path(path)
    with source.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError("CSV has no header row")
        missing = {
            "trial_id",
            "phase",
            "dimension",
            "status",
            "score",
            "confidence",
            "latency_ms",
        } - set(reader.fieldnames)
        if missing:
            raise ValueError("CSV is missing columns: " + ", ".join(sorted(missing)))
        return [dict(row) for row in reader]


def render_markdown(report: Mapping[str, Any]) -> str:
    counts = report["counts"]
    lines = [
        "# IMAGINA behavioural trial summary",
        "",
        "Descriptive only. No hypothesis test, causal claim, or evidence of generalized",
        "imagination improvement is implied.",
        "",
        f"- Rows: {counts['rows_total']}",
        f"- Answered with a valid score: {counts['answered_with_valid_score']}",
        f"- Unanswered: {counts['unanswered']}",
        f"- Invalid scores: {counts['invalid_scores']}",
        f"- Bootstrap samples: {report['method']['bootstrap_samples']} (seed {report['method']['seed']})",
        "",
        "| Dimension | n | Mean | 95% interval | Mean confidence | Mean latency (ms) |",
        "|---|---:|---:|---|---:|---:|",
    ]
    for name, item in report["dimensions"].items():
        low, high = item["mean_ci_95"]
        confidence = (
            f"{item['mean_confidence']:.2f}" if item["mean_confidence"] is not None else "—"
        )
        latency = (
            f"{item['mean_latency_ms']:.0f}" if item["mean_latency_ms"] is not None else "—"
        )
        lines.append(
            f"| {name} | {item['observations']} | {item['mean_score']:.3f} | "
            f"{low:.3f}–{high:.3f} | {confidence} | {latency} |"
        )
    if report["overall"] and report["overall"]["calibration"]:
        lines.extend(
            [
                "",
                "## Confidence calibration",
                "",
                "Confidence is a 0-10 self-report divided by 10. Brier and ECE are descriptive",
                "and are not validated metacognitive measures.",
                "",
                "| Dimension | Paired n | Brier (score) | ECE (5 bins) |",
                "|---|---:|---:|---:|",
            ]
        )
        for name, item in report["dimensions"].items():
            calibration = item.get("calibration")
            if calibration is None:
                continue
            lines.append(
                f"| {name} | {calibration['n']} | {calibration['brier_score']:.3f} | "
                f"{calibration['ece']:.3f} |"
            )
        overall_calibration = report["overall"]["calibration"]
        lines.append(
            f"| overall | {overall_calibration['n']} | {overall_calibration['brier_score']:.3f} | "
            f"{overall_calibration['ece']:.3f} |"
        )
    if report["warnings"]:
        lines.extend(["", "## Warnings", ""])
        lines.extend(f"- {warning}" for warning in report["warnings"])
    return "\n".join(lines) + "\n"
