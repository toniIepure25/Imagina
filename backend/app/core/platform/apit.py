"""APIT: Adaptive Perception-to-Imagination Transfer research infrastructure.

This module implements the experimental scaffold, not a finding. Conditions are balanced in
permuted blocks, training and transfer stimulus ranges are separated, and the export is
analysis-ready but contains no effect estimate. A null result is a valid outcome.
"""
from __future__ import annotations

import asyncio
import csv
import hashlib
import io
import json
import math
import random
import secrets
import statistics
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Mapping

from app.core.platform.contracts import iso, utcnow
from app.core.platform.errors import (
    PlatformConflict,
    PlatformForbidden,
    PlatformInvalid,
    PlatformNotFound,
)
from app.core.platform.json_bounds import bounded_json_mapping
from app.core.platform.tasks import EXERCISES_BY_ID, generate_item, score_item

PROTOCOL_VERSION = "apit-v2.2"
DEFAULT_EXPERIMENT_ID = "apit-pilot-v1"
RETENTION_DELAY_HOURS = 24

STAGES: tuple[dict[str, Any], ...] = (
    {
        "stage": "baseline",
        "title": "Baseline",
        "purpose": "Measure the participant's untrained task performance.",
        "seed_strategy": "participant_stage_index_sha256",
        "held_out": False,
    },
    {
        "stage": "supported_reconstruction",
        "title": "Supported reconstruction",
        "purpose": "Reconstruct a scene while the external scaffold is visible.",
        "seed_strategy": "participant_stage_index_sha256",
        "held_out": False,
    },
    {
        "stage": "independent_reconstruction",
        "title": "Independent reconstruction",
        "purpose": "Reconstruct without the scaffold, using practice stimuli.",
        "seed_strategy": "participant_stage_index_sha256",
        "held_out": False,
    },
    {
        "stage": "transfer",
        "title": "Novel-task transfer",
        "purpose": "Perform a task family not used in practice, with unseen stimuli.",
        "seed_strategy": "participant_stage_index_sha256",
        "held_out": True,
    },
    {
        "stage": "retention",
        "title": "Delayed retention",
        "purpose": "Repeat an independent scene assessment with different stimuli after a delay.",
        "seed_strategy": "participant_stage_index_sha256",
        "held_out": True,
    },
)

CONDITIONS: dict[str, dict[str, Any]] = {
    "static_perception": {
        "label": "Fixed external presentation",
        "scaffold": (
            "The same scene task at a fixed difficulty of 0.5. As in every arm, the scene is "
            "shown during supported reconstruction and hidden before the independent response."
        ),
        "adaptive": False,
        "practice_exercise_id": "scene-recall-v1",
    },
    "adaptive_scaffold": {
        "label": "Adaptive external presentation",
        "scaffold": (
            "The same scene task, with difficulty following a deterministic staircase from the "
            "participant's earlier scene scores."
        ),
        "adaptive": True,
        "practice_exercise_id": "scene-recall-v1",
    },
    "active_control": {
        "label": "Active spatial control",
        "scaffold": (
            "Spatial navigation practice controls for time, attention, and device use; baseline, "
            "transfer, and retention remain common."
        ),
        "adaptive": False,
        "practice_exercise_id": "navigation-v1",
    },
}

TRANSFER_EXERCISE_ID = "sequence-order-v1"
TRIALS_PER_STAGE = 3
STAGE_EXERCISES = {
    "baseline": "scene-recall-v1",
    "supported_reconstruction": "scene-recall-v1",
    "independent_reconstruction": "scene-recall-v1",
    "transfer": TRANSFER_EXERCISE_ID,
    "retention": "scene-recall-v1",
}
PRACTICE_STAGES = ("supported_reconstruction", "independent_reconstruction")
ADAPTIVE_MIN = 0.2
ADAPTIVE_MAX = 0.8
ADAPTIVE_START = 0.4
ADAPTIVE_STEP = 0.15


def stage_exercise(stage: str, condition: str) -> str:
    if stage not in STAGE_EXERCISES:
        raise PlatformInvalid(f"unknown APIT stage: {stage}")
    entry = CONDITIONS.get(condition)
    if entry is None:
        raise PlatformInvalid(f"unknown APIT condition: {condition}")
    if stage in PRACTICE_STAGES:
        return str(entry["practice_exercise_id"])
    return STAGE_EXERCISES[stage]


def next_adaptive_difficulty(trials: list[dict[str, Any]]) -> float:
    answered = [
        trial
        for trial in trials
        if trial.get("status") == "answered"
        and trial.get("exercise_id") == "scene-recall-v1"
        and trial.get("score") is not None
    ]
    difficulty = ADAPTIVE_START
    for trial in sorted(answered, key=lambda row: str(row.get("answered_at") or "")):
        score = float(trial["score"])
        if score >= 0.75:
            difficulty = min(ADAPTIVE_MAX, difficulty + ADAPTIVE_STEP)
        elif score <= 0.5:
            difficulty = max(ADAPTIVE_MIN, difficulty - ADAPTIVE_STEP)
    return round(difficulty, 2)
OUTCOME_DIMENSIONS = (
    "scene_reconstruction",
    "temporal_stability",
)
PLAN_VERSION = "apit-analysis-plan-v1.1"
PRIMARY_CONTRAST = "adaptive_scaffold vs active_control"
PRIMARY_STAGE = "transfer"
PLAN_FIELDS = (
    "primary_contrast",
    "primary_stage",
    "secondary_outcomes",
    "missing_data",
    "multiplicity",
    "exclusions",
)
OPTIONAL_PLAN_FIELDS = ("planned_sample_per_arm", "interim_looks")
PROHIBITED_CLAIMS = (
    "APIT is not evidence that perception training improves imagination.",
    "A practice gain is not a transfer gain.",
    "Confidence is not an ability measure.",
    "No clinical, diagnostic, or guaranteed-enhancement claim is supported.",
)


SE_TOLERANCE = 1e-9


def _mean_se(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    count = len(values)
    mean = math.fsum(values) / count
    variance = math.fsum((value - mean) ** 2 for value in values) / (count - 1)
    standard_error = math.sqrt(max(variance, 0.0) / count)
    if not math.isfinite(standard_error) or standard_error <= SE_TOLERANCE:
        return 0.0
    return standard_error


def _difference_interval(
    first: list[float], second: list[float], seed: int, iterations: int = 2000
) -> tuple[list[float] | None, str, bool]:
    """Studentized bootstrap interval and how it was produced.

    The percentile bootstrap undercovers with small, skewed, bounded samples. Studentizing
    reduces that error without assuming normality. Scores are in [0, 1], so a standard error
    below ``SE_TOLERANCE`` carries no usable within-arm variability and the interval collapses
    to the observed difference. Bounds outside [-1, 1] are impossible for a difference of two
    bounded scores and trigger the percentile fallback.
    """
    if not first or not second:
        return None, "not estimable", False
    observed = statistics.fmean(first) - statistics.fmean(second)
    observed_se = math.sqrt(_mean_se(first) ** 2 + _mean_se(second) ** 2)
    if observed_se == 0:
        point = round(observed, 4)
        return [point, point], "degenerate (no bootstrap)", True
    generator = random.Random(seed)
    differences: list[float] = []
    studentized: list[float] = []
    for _ in range(iterations):
        a = generator.choices(first, k=len(first))
        b = generator.choices(second, k=len(second))
        difference = statistics.fmean(a) - statistics.fmean(b)
        differences.append(difference)
        boot_se = math.sqrt(_mean_se(a) ** 2 + _mean_se(b) ** 2)
        if boot_se > 0:
            studentized.append((difference - observed) / boot_se)
    if len(studentized) < int(iterations * 0.9):
        return _percentile(differences), "percentile bootstrap (studentized fallback)", False
    studentized.sort()
    low = observed - studentized[int(0.975 * (len(studentized) - 1))] * observed_se
    high = observed - studentized[int(0.025 * (len(studentized) - 1))] * observed_se
    if low > high:
        low, high = high, low
    if not (math.isfinite(low) and math.isfinite(high)) or low < -1.0 or high > 1.0:
        return _percentile(differences), "percentile bootstrap (studentized fallback)", False
    return [round(low, 4), round(high, 4)], "studentized bootstrap-t", False


def _difference_ci(
    first: list[float], second: list[float], seed: int, iterations: int = 2000
) -> list[float] | None:
    return _difference_interval(first, second, seed, iterations)[0]


def _percentile(values: list[float], low: float = 0.025, high: float = 0.975) -> list[float]:
    ordered = sorted(values)
    return [
        round(ordered[int(low * (len(ordered) - 1))], 4),
        round(ordered[int(high * (len(ordered) - 1))], 4),
    ]


def _paired_change_summary(
    pairs: list[tuple[float, float]], seed: int = 20261125, iterations: int = 2000
) -> dict[str, Any]:
    if len(pairs) < 3:
        return {
            "n": len(pairs),
            "mean_change": None,
            "ci95": None,
            "reason": "Fewer than three participants have both baseline and transfer scores.",
        }
    changes = [transfer - baseline for baseline, transfer in pairs]
    observed = statistics.fmean(changes)
    observed_se = _mean_se(changes)
    degenerate = observed_se == 0
    if degenerate:
        point = round(observed, 4)
        interval = [point, point]
        method = "degenerate (no bootstrap)"
    else:
        generator = random.Random(seed)
        studentized = []
        for _ in range(iterations):
            resample = generator.choices(changes, k=len(changes))
            boot_se = _mean_se(resample)
            if boot_se > 0:
                studentized.append((statistics.fmean(resample) - observed) / boot_se)
        if len(studentized) < int(iterations * 0.9):
            interval = _percentile(
                [
                    statistics.fmean(generator.choices(changes, k=len(changes)))
                    for _ in range(iterations)
                ]
            )
            method = "percentile bootstrap (studentized fallback)"
        else:
            studentized.sort()
            low = observed - studentized[int(0.975 * (len(studentized) - 1))] * observed_se
            high = observed - studentized[int(0.025 * (len(studentized) - 1))] * observed_se
            if low > high:
                low, high = high, low
            if not (math.isfinite(low) and math.isfinite(high)) or low < -1.0 or high > 1.0:
                interval = _percentile(
                    [
                        statistics.fmean(generator.choices(changes, k=len(changes)))
                        for _ in range(iterations)
                    ]
                )
                method = "percentile bootstrap (studentized fallback)"
            else:
                interval = [round(low, 4), round(high, 4)]
                method = "studentized bootstrap-t"
    result = {
        "n": len(pairs),
        "mean_change": round(observed, 4),
        "ci95": interval,
        "interval_method": method,
        "reason": None,
    }
    if degenerate:
        result["interval_note"] = (
            "Degenerate interval: every paired change is identical, so the bootstrap "
            "interval is a point and does not quantify uncertainty."
        )
    return result


def _adjusted_difference(
    rows: list[tuple[float, float, int]],
    seed: int = 20261125,
    iterations: int = 2000,
) -> dict[str, Any] | None:
    """Baseline-adjusted adaptive-minus-control difference with one covariate."""

    def fit(sample: list[tuple[float, float, int]]) -> tuple[float, float, float] | None:
        arms = (0, 1)
        n = len(sample)
        if n <= 3:
            return None
        means: dict[int, tuple[float, float, int]] = {}
        for arm in arms:
            xs = [row[0] for row in sample if row[2] == arm]
            ys = [row[1] for row in sample if row[2] == arm]
            if not xs:
                return None
            means[arm] = (statistics.fmean(xs), statistics.fmean(ys), len(xs))
        sxx = 0.0
        sxy = 0.0
        for arm in arms:
            xbar, ybar, _ = means[arm]
            for xi, yi, group in sample:
                if group != arm:
                    continue
                sxx += (xi - xbar) ** 2
                sxy += (xi - xbar) * (yi - ybar)
        if sxx <= 1e-12:
            return None
        beta = sxy / sxx
        adjusted = {arm: means[arm][1] - beta * means[arm][0] for arm in arms}
        rss = 0.0
        for xi, yi, group in sample:
            rss += (yi - adjusted[group] - beta * xi) ** 2
        variance = (rss / (n - 3)) * (
            1 / means[1][2]
            + 1 / means[0][2]
            + (means[1][0] - means[0][0]) ** 2 / sxx
        )
        standard_error = math.sqrt(max(variance, 0.0))
        if not math.isfinite(standard_error):
            return None
        if standard_error <= SE_TOLERANCE:
            standard_error = 0.0
        return adjusted[1] - adjusted[0], beta, standard_error

    point = fit(rows)
    if point is None:
        return None
    generator = random.Random(seed)
    draws: list[float] = []
    studentized: list[float] = []
    for _ in range(iterations):
        sample: list[tuple[float, float, int]] = []
        for arm in (0, 1):
            arm_rows = [row for row in rows if row[2] == arm]
            sample.extend(generator.choices(arm_rows, k=len(arm_rows)))
        estimate = fit(sample)
        if estimate is None:
            continue
        draws.append(estimate[0])
        if estimate[2] > 0:
            studentized.append((estimate[0] - point[0]) / estimate[2])
    if len(draws) < 100:
        interval = None
        method = "not estimable"
    elif len(studentized) < int(iterations * 0.9) or point[2] == 0:
        interval = _percentile(draws)
        method = (
            "degenerate (no bootstrap)"
            if point[2] == 0
            else "percentile bootstrap (studentized fallback)"
        )
    else:
        studentized.sort()
        low = point[0] - studentized[int(0.975 * (len(studentized) - 1))] * point[2]
        high = point[0] - studentized[int(0.025 * (len(studentized) - 1))] * point[2]
        if low > high:
            low, high = high, low
        if not (math.isfinite(low) and math.isfinite(high)) or low < -1.0 or high > 1.0:
            interval = _percentile(draws)
            method = "percentile bootstrap (studentized fallback)"
        else:
            interval = [round(low, 4), round(high, 4)]
            method = "studentized bootstrap-t"
    result = {
        "method": "single-covariate baseline adjustment (ANCOVA-style OLS)",
        "difference": round(point[0], 4),
        "baseline_coefficient": round(point[1], 4),
        "ci95": interval,
        "interval_method": method,
        "n_adaptive": sum(1 for row in rows if row[2] == 1),
        "n_control": sum(1 for row in rows if row[2] == 0),
        "interpretation": (
            "Exploratory baseline-adjusted contrast with a bootstrap interval; the actual "
            "method is reported separately. It assumes a common within-arm baseline slope, "
            "is sensitive to small samples and model misspecification, and is not causal or "
            "replicated."
        ),
    }
    if point[2] == 0 and interval is not None and interval[0] == interval[1]:
        result["interval_note"] = (
            "Degenerate interval: the fitted residual variance is zero, so the bootstrap "
            "interval is a point and does not quantify uncertainty."
        )
    return result


def _wilson_interval(successes: int, total: int, z: float = 1.959963984540054) -> list[float] | None:
    """Two-sided 95% Wilson score interval for a binomial proportion."""
    if total <= 0:
        return None
    proportion = successes / total
    denominator = 1.0 + z * z / total
    centre = (proportion + z * z / (2.0 * total)) / denominator
    margin = (
        z
        * math.sqrt(proportion * (1.0 - proportion) / total + z * z / (4.0 * total * total))
        / denominator
    )
    return [round(max(0.0, centre - margin), 4), round(min(1.0, centre + margin), 4)]


def simulate_recovery(
    effect: float = 0.0,
    n_per_arm: int = 8,
    replicates: int = 50,
    seed: int = 20261127,
) -> dict[str, Any]:
    """Exercise the analysis pipeline on synthetic data with a known effect.

    This is a code-path sanity check. It is not a power analysis, does not model real
    participants, and cannot validate the scientific hypothesis.
    """
    if not 0.0 <= effect <= 1.0:
        raise PlatformInvalid("effect must be between 0 and 1")
    if not 3 <= n_per_arm <= 30:
        raise PlatformInvalid("n_per_arm must be between 3 and 30")
    if not 10 <= replicates <= 200:
        raise PlatformInvalid("replicates must be between 10 and 200")
    generator = random.Random(seed)
    estimates: list[float] = []
    adjusted_estimates: list[float] = []
    covered = 0
    adjusted_covered = 0
    raw_excludes_zero = 0
    adjusted_excludes_zero = 0
    widths: list[float] = []
    adjusted_widths: list[float] = []
    ci_estimable = 0
    adjusted_ci_estimable = 0
    degenerate = 0
    adjusted_degenerate = 0
    for replicate in range(replicates):
        enrollments = []
        assessments = []
        for arm in ("adaptive_scaffold", "active_control"):
            for index in range(n_per_arm):
                participant = f"sim-{replicate}-{arm}-{index}"
                enrollments.append(
                    {
                        "participant_id": participant,
                        "condition": arm,
                        "protocol_version": PROTOCOL_VERSION,
                    }
                )
                baseline = min(1.0, max(0.0, generator.gauss(0.55, 0.15)))
                shift = effect if arm == "adaptive_scaffold" else 0.0
                transfer = min(1.0, max(0.0, baseline + shift + generator.gauss(0.0, 0.18)))
                assessments.append(
                    {"participant_id": participant, "stage": "baseline", "score": baseline}
                )
                assessments.append(
                    {"participant_id": participant, "stage": "transfer", "score": transfer}
                )
        summary = analysis_summary(enrollments, assessments)
        estimate = summary["effect_estimate"]
        if estimate is not None:
            estimates.append(estimate["difference"])
            if estimate.get("interval_note"):
                degenerate += 1
            else:
                ci_estimable += 1
                interval = estimate["ci95"]
                if interval and interval[0] <= 0.0 <= interval[1]:
                    covered += 1
                if interval and (interval[0] > 0.0 or interval[1] < 0.0):
                    raw_excludes_zero += 1
                if interval:
                    widths.append(interval[1] - interval[0])
        adjusted = summary["baseline_adjusted_contrast"]
        if adjusted is not None:
            adjusted_estimates.append(adjusted["difference"])
            if adjusted.get("interval_note"):
                adjusted_degenerate += 1
            else:
                adjusted_ci_estimable += 1
                adjusted_interval = adjusted["ci95"]
                if adjusted_interval and adjusted_interval[0] <= 0.0 <= adjusted_interval[1]:
                    adjusted_covered += 1
                if adjusted_interval and (
                    adjusted_interval[0] > 0.0 or adjusted_interval[1] < 0.0
                ):
                    adjusted_excludes_zero += 1
                if adjusted_interval:
                    adjusted_widths.append(adjusted_interval[1] - adjusted_interval[0])
    estimable = len(estimates)
    adjusted_estimable = len(adjusted_estimates)
    return {
        "schema_version": "imagina-apit-recovery-v3",
        "simulated": True,
        "assumptions": (
            "Synthetic baseline ~ N(0.55, 0.15), transfer = baseline + arm effect + N(0, 0.18), "
            "clipped to [0, 1], with independent participants. Real data will violate these "
            "assumptions."
        ),
        "seed": seed,
        "replicates": replicates,
        "n_per_arm": n_per_arm,
        "interval_method": (
            "studentized bootstrap-t with percentile fallback; degenerate intervals are excluded"
        ),
        "true_effect": effect,
        "estimable": estimable,
        "estimable_rate": round(estimable / replicates, 4),
        "ci_estimable": ci_estimable,
        "degenerate_intervals": degenerate,
        "mean_estimate": round(statistics.fmean(estimates), 4) if estimates else None,
        "bias": round(statistics.fmean(estimates) - effect, 4) if estimates else None,
        "ci_covers_zero_rate": round(covered / ci_estimable, 4) if ci_estimable else None,
        "ci_excludes_zero_rate": round(raw_excludes_zero / ci_estimable, 4)
        if ci_estimable
        else None,
        "ci_covers_zero_ci95": _wilson_interval(covered, ci_estimable),
        "ci_excludes_zero_ci95": _wilson_interval(raw_excludes_zero, ci_estimable),
        "mean_ci_width": round(statistics.fmean(widths), 4) if widths else None,
        "adjusted_estimable": adjusted_estimable,
        "adjusted_estimable_rate": round(adjusted_estimable / replicates, 4),
        "adjusted_ci_estimable": adjusted_ci_estimable,
        "adjusted_degenerate_intervals": adjusted_degenerate,
        "adjusted_mean_estimate": round(statistics.fmean(adjusted_estimates), 4)
        if adjusted_estimates
        else None,
        "adjusted_bias": round(statistics.fmean(adjusted_estimates) - effect, 4)
        if adjusted_estimates
        else None,
        "adjusted_ci_covers_zero_rate": round(adjusted_covered / adjusted_ci_estimable, 4)
        if adjusted_ci_estimable
        else None,
        "adjusted_ci_excludes_zero_rate": round(
            adjusted_excludes_zero / adjusted_ci_estimable, 4
        )
        if adjusted_ci_estimable
        else None,
        "adjusted_ci_covers_zero_ci95": _wilson_interval(
            adjusted_covered, adjusted_ci_estimable
        ),
        "adjusted_ci_excludes_zero_ci95": _wilson_interval(
            adjusted_excludes_zero, adjusted_ci_estimable
        ),
        "adjusted_mean_ci_width": round(statistics.fmean(adjusted_widths), 4)
        if adjusted_widths
        else None,
        "warning": (
            "Pipeline sanity check only. It does not estimate power for a real study, does not "
            "validate the task, and is not evidence for or against APIT. ci_covers_zero_rate is "
            "the fraction of intervals containing zero: under a true null it estimates 95% "
            "coverage, and under a positive effect it estimates one minus the detection rate. "
            "Degenerate point intervals are counted separately and excluded from coverage, "
            "detection, and width summaries because they do not quantify uncertainty."
        ),
    }


def simulate_missingness(
    effect: float = 0.35,
    n_per_arm: int = 15,
    replicates: int = 50,
    dropout: float = 0.2,
    mechanism: str = "mar",
    seed: int = 20261130,
) -> dict[str, Any]:
    """Exercise complete-case and baseline-adjusted contrasts under synthetic attrition.

    This is a computational sensitivity check, not a power analysis or human evidence.
    Interval coverage is against the nominal ``effect``; bias is against the realized finite-sample
    effect, which is reported separately.
    """
    if not 0.0 <= effect <= 1.0:
        raise PlatformInvalid("effect must be between 0 and 1")
    if not 3 <= n_per_arm <= 30:
        raise PlatformInvalid("n_per_arm must be between 3 and 30")
    if not 10 <= replicates <= 200:
        raise PlatformInvalid("replicates must be between 10 and 200")
    if not 0.0 <= dropout <= 0.6:
        raise PlatformInvalid("dropout must be between 0 and 0.6")
    if mechanism not in {"mcar", "mar"}:
        raise PlatformInvalid("mechanism must be mcar or mar")
    generator = random.Random(seed)
    estimates: list[float] = []
    adjusted_estimates: list[float] = []
    covered_true = 0
    covered_zero = 0
    adjusted_covered_true = 0
    adjusted_covered_zero = 0
    observed_transfer = 0
    eligible_replicates = 0
    ci_eligible_replicates = 0
    degenerate_intervals = 0
    adjusted_ci_eligible = 0
    adjusted_degenerate = 0
    realized_effects: list[float] = []
    for replicate in range(replicates):
        enrollments = []
        assessments = []
        replicate_adaptive: list[float] = []
        replicate_control: list[float] = []
        for arm in ("adaptive_scaffold", "active_control"):
            for index in range(n_per_arm):
                participant = f"miss-{replicate}-{arm}-{index}"
                enrollments.append(
                    {
                        "participant_id": participant,
                        "condition": arm,
                        "protocol_version": PROTOCOL_VERSION,
                    }
                )
                baseline = min(1.0, max(0.0, generator.gauss(0.55, 0.15)))
                shift = effect if arm == "adaptive_scaffold" else 0.0
                transfer = min(1.0, max(0.0, baseline + shift + generator.gauss(0.0, 0.18)))
                (replicate_adaptive if arm == "adaptive_scaffold" else replicate_control).append(
                    transfer
                )
                assessments.append(
                    {"participant_id": participant, "stage": "baseline", "score": baseline}
                )
                if mechanism == "mcar":
                    missing_probability = dropout
                else:
                    missing_probability = min(
                        0.95, max(0.02, dropout + 1.5 * (0.55 - baseline))
                    )
                if generator.random() >= missing_probability:
                    assessments.append(
                        {"participant_id": participant, "stage": "transfer", "score": transfer}
                    )
                    observed_transfer += 1
        replicate_realized = statistics.fmean(replicate_adaptive) - statistics.fmean(
            replicate_control
        )
        realized_effects.append(replicate_realized)
        summary = analysis_summary(enrollments, assessments)
        estimate = summary["effect_estimate"]
        if estimate is not None:
            eligible_replicates += 1
            estimates.append(estimate["difference"])
            if estimate.get("interval_note"):
                degenerate_intervals += 1
            else:
                ci_eligible_replicates += 1
                interval = estimate["ci95"]
                if interval and interval[0] <= effect <= interval[1]:
                    covered_true += 1
                if interval and interval[0] <= 0.0 <= interval[1]:
                    covered_zero += 1
        adjusted = summary["baseline_adjusted_contrast"]
        if adjusted is not None:
            adjusted_estimates.append(adjusted["difference"])
            if adjusted.get("interval_note"):
                adjusted_degenerate += 1
            else:
                adjusted_ci_eligible += 1
                adjusted_interval = adjusted["ci95"]
                if adjusted_interval and adjusted_interval[0] <= effect <= adjusted_interval[1]:
                    adjusted_covered_true += 1
                if adjusted_interval and adjusted_interval[0] <= 0.0 <= adjusted_interval[1]:
                    adjusted_covered_zero += 1
    total = 2 * n_per_arm * replicates
    realized_effect = statistics.fmean(realized_effects) if realized_effects else None
    return {
        "schema_version": "imagina-apit-missingness-v2",
        "simulated": True,
        "assumptions": (
            "Synthetic baseline ~ N(0.55, 0.15), transfer = baseline + arm effect + N(0, 0.18), "
            "clipped to [0, 1]. MCAR drops transfer with a constant probability. MAR increases the "
            "dropout probability by 1.5 per unit below baseline 0.55. Baseline is always observed."
        ),
        "seed": seed,
        "replicates": replicates,
        "n_per_arm": n_per_arm,
        "dropout": dropout,
        "mechanism": mechanism,
        "true_effect": effect,
        "coverage_target": "true_effect",
        "bias_target": "realized_effect",
        "realized_effect": round(realized_effect, 4) if realized_effect is not None else None,
        "observed_transfer": observed_transfer,
        "completion_rate": round(observed_transfer / total, 4) if total else None,
        "eligible_replicates": eligible_replicates,
        "estimable_rate": round(eligible_replicates / replicates, 4),
        "ci_eligible_replicates": ci_eligible_replicates,
        "degenerate_intervals": degenerate_intervals,
        "adjusted_ci_eligible": adjusted_ci_eligible,
        "adjusted_degenerate_intervals": adjusted_degenerate,
        "mean_estimate": round(statistics.fmean(estimates), 4) if estimates else None,
        "bias": round(statistics.fmean(estimates) - realized_effect, 4)
        if estimates and realized_effect is not None
        else None,
        "ci_covers_true_effect_rate": round(covered_true / ci_eligible_replicates, 4)
        if ci_eligible_replicates
        else None,
        "ci_covers_true_effect_ci95": _wilson_interval(covered_true, ci_eligible_replicates),
        "ci_covers_zero_rate": round(covered_zero / ci_eligible_replicates, 4)
        if ci_eligible_replicates
        else None,
        "adjusted_mean_estimate": round(statistics.fmean(adjusted_estimates), 4)
        if adjusted_estimates
        else None,
        "adjusted_bias": round(statistics.fmean(adjusted_estimates) - realized_effect, 4)
        if adjusted_estimates and realized_effect is not None
        else None,
        "adjusted_ci_covers_true_effect_rate": round(
            adjusted_covered_true / adjusted_ci_eligible, 4
        )
        if adjusted_ci_eligible
        else None,
        "adjusted_ci_covers_zero_rate": round(
            adjusted_covered_zero / adjusted_ci_eligible, 4
        )
        if adjusted_ci_eligible
        else None,
        "warning": (
            "Computational sensitivity check only. The MCAR/MAR mechanisms are simplified and the "
            "MAR model depends only on observed baseline. Complete-case and baseline-adjusted "
            "contrasts can both be biased under MAR; this does not validate APIT or estimate power."
        ),
    }


def sample_monitoring(
    arms: list[dict[str, Any]], plan: Mapping[str, Any] | None
) -> dict[str, Any]:
    """Describe sample-size position without implying alpha control or stopping authority."""
    complete_primary = {
        arm["condition_id"]: int(arm["complete"])
        for arm in arms
        if arm["condition_id"] in {"adaptive_scaffold", "active_control"}
    }
    primary = {
        arm["condition_id"]: int(
            arm.get("complete_full_protocol", arm["complete"])
        )
        for arm in arms
        if arm["condition_id"] in {"adaptive_scaffold", "active_control"}
    }
    planned = plan.get("planned_sample_per_arm") if plan else None
    looks = [int(value) for value in (plan.get("interim_looks") or [])] if plan else []
    if not planned:
        return {
            "status": "no_planned_sample",
            "planned_sample_per_arm": None,
            "interim_looks": [],
            "complete_per_arm": complete_primary,
            "complete_full_protocol_per_arm": primary,
            "next_look": None,
            "looks_crossed": [],
            "maturity": "unplanned",
            "note": (
                "No planned sample size is registered. The analysis cannot say whether these data "
                "are interim, final, or sufficient."
            ),
        }
    planned = int(planned)
    position = min(
        primary.get("adaptive_scaffold", 0), primary.get("active_control", 0)
    )
    crossed = [look for look in looks if position >= look]
    next_look = next((look for look in looks if look > position), None)
    final_reached = position >= planned
    maturity = (
        "planned_final_reached"
        if final_reached
        else ("interim" if crossed else "pre_interim")
    )
    return {
        "status": "planned",
        "planned_sample_per_arm": planned,
        "interim_looks": looks,
        "complete_per_arm": complete_primary,
        "complete_full_protocol_per_arm": primary,
        "minimum_complete_primary_arm": position,
        "next_look": next_look,
        "looks_crossed": crossed,
        "maturity": maturity,
        "note": (
            "Maturity is based on completed primary-arm participants only. It does not implement "
            "alpha spending or authorize stopping; any interim decision needs a prespecified "
            "boundary and independent oversight."
        ),
    }


STAGE_PREREQUISITES = {
    "baseline": (),
    "supported_reconstruction": ("baseline",),
    "independent_reconstruction": ("supported_reconstruction",),
    "transfer": ("independent_reconstruction",),
    "retention": ("independent_reconstruction",),
}


def analysis_summary(
    enrollments: list[dict[str, Any]], assessments: list[dict[str, Any]]
) -> dict[str, Any]:
    by_participant: dict[str, dict[str, float]] = {}
    stage_sequence: dict[str, list[str]] = {}
    condition_of: dict[str, str] = {}
    for enrollment in enrollments:
        participant = enrollment["participant_id"]
        condition_of[participant] = enrollment["condition"]
        by_participant.setdefault(participant, {})
        stage_sequence.setdefault(participant, [])
    for assessment in assessments:
        participant = assessment["participant_id"]
        if participant not in by_participant:
            continue
        by_participant[participant][assessment["stage"]] = float(assessment["score"])
        stage_sequence[participant].append(assessment["stage"])

    prerequisite_details: list[dict[str, Any]] = []
    for sequence in stage_sequence.values():
        seen: set[str] = set()
        for stage in sequence:
            missing = [
                required
                for required in STAGE_PREREQUISITES.get(stage, ())
                if required not in seen
            ]
            if missing:
                prerequisite_details.append({"stage": stage, "missing": missing})
            seen.add(stage)
    arms: list[dict[str, Any]] = []
    stage_presence = {stage: 0 for stage in STAGE_EXERCISES}
    for condition_id, condition in CONDITIONS.items():
        members = [p for p, c in condition_of.items() if c == condition_id]
        baseline = [
            by_participant[p]["baseline"]
            for p in members
            if "baseline" in by_participant[p]
        ]
        transfer = [
            by_participant[p]["transfer"]
            for p in members
            if "transfer" in by_participant[p]
        ]
        retention = [
            by_participant[p]["retention"]
            for p in members
            if "retention" in by_participant[p]
        ]
        expectancy = [
            float(enrollment["expectancy"])
            for enrollment in enrollments
            if enrollment["condition"] == condition_id
            and enrollment.get("expectancy") is not None
        ]
        complete = [
            p
            for p in members
            if {"baseline", "transfer", "retention"} <= set(by_participant[p])
        ]
        complete_full = [
            p
            for p in members
            if set(STAGE_EXERCISES) <= set(by_participant[p])
        ]
        for stage in STAGE_EXERCISES:
            stage_presence[stage] += sum(1 for p in members if stage in by_participant[p])
        paired = [
            (by_participant[p]["baseline"], by_participant[p]["transfer"])
            for p in members
            if "baseline" in by_participant[p] and "transfer" in by_participant[p]
        ]
        arms.append(
            {
                "condition_id": condition_id,
                "label": condition["label"],
                "enrolled": len(members),
                "complete": len(complete),
                "complete_full_protocol": len(complete_full),
                "baseline_n": len(baseline),
                "baseline_mean": round(statistics.fmean(baseline), 4) if baseline else None,
                "expectancy_n": len(expectancy),
                "expectancy_mean": round(statistics.fmean(expectancy), 4)
                if expectancy
                else None,
                "transfer_n": len(transfer),
                "transfer_mean": round(statistics.fmean(transfer), 4) if transfer else None,
                "retention_n": len(retention),
                "retention_mean": round(statistics.fmean(retention), 4) if retention else None,
                "baseline_transfer_change": _paired_change_summary(paired),
            }
        )

    adaptive_scores = [
        by_participant[p]["transfer"]
        for p, c in condition_of.items()
        if c == "adaptive_scaffold" and "transfer" in by_participant[p]
    ]
    control_scores = [
        by_participant[p]["transfer"]
        for p, c in condition_of.items()
        if c == "active_control" and "transfer" in by_participant[p]
    ]
    protocol_versions = sorted(
        {str(enrollment.get("protocol_version", "")) for enrollment in enrollments} - {""}
    )
    mixed_protocols = len(protocol_versions) > 1
    sample_eligible = len(adaptive_scores) >= 3 and len(control_scores) >= 3
    eligible = sample_eligible and not mixed_protocols
    effect: dict[str, Any] | None = None
    if eligible:
        difference = statistics.fmean(adaptive_scores) - statistics.fmean(control_scores)
        interval, method, degenerate = _difference_interval(
            adaptive_scores, control_scores, seed=20261125
        )
        effect = {
            "contrast": "adaptive_scaffold minus active_control",
            "metric": "novel-task transfer score",
            "difference": round(difference, 4),
            "ci95": interval,
            "interval_method": method,
            "n_adaptive": len(adaptive_scores),
            "n_control": len(control_scores),
            "interpretation": (
                "Exploratory between-group difference with a bootstrap interval; the actual "
                "method is reported separately. It is not causal evidence and has not been replicated."
            ),
        }
        if degenerate:
            effect["interval_note"] = (
                "Degenerate interval: both arms have zero within-arm variability, so the "
                "bootstrap interval is a point and does not quantify uncertainty."
            )

    adjusted_rows: list[tuple[float, float, int]] = []
    for participant, condition in condition_of.items():
        scores = by_participant[participant]
        if condition not in {"adaptive_scaffold", "active_control"}:
            continue
        if "baseline" in scores and "transfer" in scores:
            adjusted_rows.append(
                (
                    scores["baseline"],
                    scores["transfer"],
                    1 if condition == "adaptive_scaffold" else 0,
                )
            )

    adjusted_adaptive = sum(1 for row in adjusted_rows if row[2] == 1)
    adjusted_control = sum(1 for row in adjusted_rows if row[2] == 0)
    adjusted_eligible = eligible and adjusted_adaptive >= 3 and adjusted_control >= 3

    return {
        "schema_version": "imagina-apit-analysis-v1",
        "generated_at": iso(utcnow()),
        "minimum_complete_per_arm": 3,
        "eligible": eligible,
        "eligibility_reason": (
            "Both primary arms have at least three transfer scores and one protocol version."
            if eligible
            else (
                "Not estimated: the export contains more than one APIT protocol version. "
                "Filter to a single protocol_version before estimating an effect."
                if mixed_protocols
                else (
                    "Not estimated: the adaptive and active-control arms each need at least three "
                    "transfer scores. No effect is reported from smaller samples."
                )
            )
        ),
        "primary_contrast": "adaptive_scaffold vs active_control on transfer",
        "effect_estimate": effect,
        "baseline_adjusted_contrast": (
            _adjusted_difference(adjusted_rows) if adjusted_eligible else None
        ),
        "baseline_adjusted_note": (
            None
            if adjusted_eligible
            else (
                "Not estimated: the adjusted contrast needs at least three paired "
                "baseline and transfer scores in each primary arm."
                if eligible
                else "Not estimated: the primary contrast is not eligible."
            )
        ),
        "arms": arms,
        "data_quality": {
            "enrolled": len(condition_of),
            "with_baseline": stage_presence["baseline"],
            "with_transfer": stage_presence["transfer"],
            "with_retention": stage_presence["retention"],
            "assessment_origins": {
                origin: sum(
                    1
                    for assessment in assessments
                    if str(assessment.get("metadata", {}).get("origin", "unrecorded"))
                    == origin
                )
                for origin in sorted(
                    {
                        str(assessment.get("metadata", {}).get("origin", "unrecorded"))
                        for assessment in assessments
                    }
                )
            },
            "expectancy_recorded": sum(
                1 for enrollment in enrollments if enrollment.get("expectancy") is not None
            ),
            "expectancy_missing": sum(
                1 for enrollment in enrollments if enrollment.get("expectancy") is None
            ),
            "missing_stage_counts": {
                stage: len(condition_of) - count for stage, count in stage_presence.items()
            },
            "stage_prerequisite_violations": len(prerequisite_details),
            "stage_prerequisite_details": prerequisite_details[:20],
            "stage_prerequisite_note": (
                "Counts assessments whose declared stage appeared before its prerequisite stage "
                "in the assessment sequence returned by the store. Order is not blocked at "
                "collection time; this is a descriptive protocol-deviation signal."
            ),
            "protocol_versions": protocol_versions,
            "mixed_protocol_versions": mixed_protocols,
            "allocation_methods": sorted(
                {
                    str(enrollment.get("allocation_method") or "derived_block_v1")
                    for enrollment in enrollments
                }
            ),
            "mixed_allocation_methods": len(
                {
                    str(enrollment.get("allocation_method") or "derived_block_v1")
                    for enrollment in enrollments
                }
            )
            > 1,
        },
        "notes": [
            "Descriptive counts include enrolled participants only.",
            "No p-value is reported; the interval is exploratory and not adjusted for multiplicity.",
            "Expectancy is one unvalidated 1-7 item. Arm means are descriptive and are not adjusted "
            "for in the effect estimate.",
            "The baseline-adjusted contrast is secondary, assumes a common within-arm baseline "
            "slope, and is not causal evidence.",
            "A null or negative difference is reportable.",
        ],
    }


def protocol_public() -> dict[str, Any]:
    body = _protocol_body()
    body["protocol_digest"] = protocol_digest()
    return body


def protocol_digest() -> str:
    canonical = json.dumps(_protocol_body(), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def canonical_digest(payload: Any) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def bundle_digest(bundle: dict[str, Any]) -> str:
    payload = {
        key: value
        for key, value in bundle.items()
        if key not in {"export_digest", "exported_at"}
    }
    return canonical_digest(payload)


def _protocol_body() -> dict[str, Any]:
    return {
        "experiment_id": DEFAULT_EXPERIMENT_ID,
        "protocol_version": PROTOCOL_VERSION,
        "title": "Adaptive Perception-to-Imagination Transfer (APIT)",
        "design": (
            "Balanced permuted-block assignment across three implemented conditions; baseline, "
            "supported reconstruction, independent reconstruction, novel-task transfer, and delayed "
            "retention. Transfer uses a different task family from practice. The fixed and adaptive "
            "arms differ only in practice-stage staircase difficulty; baseline, transfer, and "
            "retention use a common fixed difficulty. The active control practises navigation "
            "during the practice stages."
        ),
        "stages": [dict(stage) for stage in STAGES],
        "conditions": [
            {"condition_id": key, **value} for key, value in CONDITIONS.items()
        ],
        "transfer_exercise_id": TRANSFER_EXERCISE_ID,
        "trials_per_stage": TRIALS_PER_STAGE,
        "stage_exercises": dict(STAGE_EXERCISES),
        "stage_exercises_by_condition": {
            condition: {
                stage: stage_exercise(stage, condition) for stage in STAGE_EXERCISES
            }
            for condition in CONDITIONS
        },
        "difficulty_policy": {
            "fixed": 0.5,
            "adaptive_start": ADAPTIVE_START,
            "adaptive_step": ADAPTIVE_STEP,
            "adaptive_bounds": [ADAPTIVE_MIN, ADAPTIVE_MAX],
            "rule": "raise after a scene score >= 0.75, lower after <= 0.50, else hold",
        },
        "condition_delivery": {
            "implemented": list(CONDITIONS),
            "not_offered": {
                "interactive_perception": "No interactive cue inspection is implemented.",
                "imagery_practice": "No scene-free imagery practice procedure is implemented.",
            },
        },
        "outcome_dimensions": list(OUTCOME_DIMENSIONS),
        "randomization": {
            "method": "sealed_permuted_blocks",
            "block_size": len(CONDITIONS),
            "deterministic": False,
            "order_persisted_before_block_opens": True,
            "allocation_revealed_after_enrollment": True,
        },
        "expectancy": {
            "instrument": "expectancy-v1",
            "prompt": (
                "Before assignment, how much improvement do you expect from this program?"
            ),
            "range": [1, 7],
            "anchors": {"1": "none", "4": "uncertain", "7": "a great deal"},
            "recorded_before_assignment": True,
            "use": "Descriptive covariate only; not an outcome and not a prediction.",
        },
        "retention_policy": {
            "minimum_delay_hours": RETENTION_DELAY_HOURS,
            "anchor_stage": "independent_reconstruction",
            "enforcement": "server",
        },
        "limitations": (
            "This is research infrastructure. No participants have been enrolled, no effect has "
            "been estimated, and no condition is claimed to be superior. Only three conditions are "
            "offered because only their procedures are implemented; interactive presentation and "
            "scene-free imagery practice remain planned and are not assignable."
        ),
        "prohibited_claims": list(PROHIBITED_CLAIMS),
    }


def _csv_safe(value: Any) -> Any:
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def _block_order(experiment_id: str, block_index: int) -> list[str]:
    arms = sorted(CONDITIONS)
    return sorted(
        arms,
        key=lambda arm: hashlib.sha256(
            f"{PROTOCOL_VERSION}|{experiment_id}|{block_index}|{arm}".encode()
        ).hexdigest(),
    )


def condition_for_position(experiment_id: str, position: int) -> tuple[str, int, int]:
    """Derive the current v2.2 arm for a block position.

    Legacy designs used a different condition set and hash input, so this helper
    cannot reconstruct their assignment.
    """
    block_size = len(CONDITIONS)
    block_index, block_position = divmod(position, block_size)
    return _block_order(experiment_id, block_index)[block_position], block_index, block_position


def sealed_block_order() -> list[str]:
    """Return a system-random arm order to be persisted before the block opens."""
    arms = sorted(CONDITIONS)
    secrets.SystemRandom().shuffle(arms)
    return arms


@dataclass(frozen=True)
class ApitConsent:
    voluntary_participation: bool
    local_data_processing: bool
    withdrawal_acknowledged: bool

    def require(self) -> None:
        missing = [
            name
            for name, value in (
                ("voluntary_participation", self.voluntary_participation),
                ("local_data_processing", self.local_data_processing),
                ("withdrawal_acknowledged", self.withdrawal_acknowledged),
            )
            if not value
        ]
        if missing:
            raise PermissionError("APIT consent is incomplete: " + ", ".join(missing))


def canonical_analysis_plan(plan: dict[str, Any]) -> tuple[dict[str, Any], str]:
    if not isinstance(plan, dict):
        raise PlatformInvalid("analysis plan must be an object")
    unknown = set(plan) - set(PLAN_FIELDS) - set(OPTIONAL_PLAN_FIELDS)
    if unknown:
        raise PlatformInvalid("unknown analysis plan fields: " + ", ".join(sorted(unknown)))
    missing = [field for field in PLAN_FIELDS if field not in plan]
    if missing:
        raise PlatformInvalid("missing analysis plan fields: " + ", ".join(missing))
    for field in ("primary_contrast", "primary_stage", "missing_data", "multiplicity", "exclusions"):
        value = plan[field]
        if not isinstance(value, str) or not value.strip() or len(value) > 1000:
            raise PlatformInvalid(f"{field} must be a non-empty string of at most 1000 characters")
    secondary = plan["secondary_outcomes"]
    if (
        not isinstance(secondary, list)
        or not 1 <= len(secondary) <= 5
        or not all(isinstance(item, str) and item.strip() for item in secondary)
    ):
        raise PlatformInvalid("secondary_outcomes must be a list of 1-5 non-empty strings")
    if plan["primary_contrast"].strip() != PRIMARY_CONTRAST:
        raise PlatformInvalid(f"primary_contrast must be {PRIMARY_CONTRAST!r}")
    if plan["primary_stage"].strip() != PRIMARY_STAGE:
        raise PlatformInvalid(f"primary_stage must be {PRIMARY_STAGE!r}")
    planned = plan.get("planned_sample_per_arm")
    if planned is not None and (
        isinstance(planned, bool)
        or not isinstance(planned, int)
        or not 3 <= planned <= 500
    ):
        raise PlatformInvalid("planned_sample_per_arm must be an integer from 3 to 500")
    looks = plan.get("interim_looks", [])
    if not isinstance(looks, list) or len(looks) > 5:
        raise PlatformInvalid("interim_looks must be a list of at most five integers")
    if looks:
        if planned is None:
            raise PlatformInvalid("interim looks require a planned sample per arm")
        if any(isinstance(look, bool) or not isinstance(look, int) for look in looks):
            raise PlatformInvalid("interim looks must be integers")
        if looks != sorted(set(looks)):
            raise PlatformInvalid("interim looks must be strictly increasing")
        if any(look < 1 or look >= planned for look in looks):
            raise PlatformInvalid("each interim look must be below the planned sample per arm")
    cleaned = {
        "primary_contrast": PRIMARY_CONTRAST,
        "primary_stage": PRIMARY_STAGE,
        "secondary_outcomes": [item.strip() for item in secondary],
        "missing_data": plan["missing_data"].strip(),
        "multiplicity": plan["multiplicity"].strip(),
        "exclusions": plan["exclusions"].strip(),
        "planned_sample_per_arm": planned,
        "interim_looks": looks,
    }
    digest = hashlib.sha256(
        json.dumps(cleaned, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return cleaned, digest


def validate_assessment(
    stage: str,
    exercise_id: str,
    score: float,
    confidence: float | None,
    condition: str,
) -> str:
    known = {item["stage"] for item in STAGES}
    if stage not in known:
        raise PlatformInvalid(f"unknown APIT stage: {stage}")
    exercise = EXERCISES_BY_ID.get(exercise_id)
    if exercise is None:
        raise PlatformInvalid(f"unknown exercise: {exercise_id}")
    if isinstance(score, bool) or not isinstance(score, (int, float)):
        raise PlatformInvalid("score must be a number")
    if not 0.0 <= score <= 1.0:
        raise PlatformInvalid("score must be between 0 and 1")
    if confidence is not None and (
        isinstance(confidence, bool) or not isinstance(confidence, (int, float))
    ):
        raise PlatformInvalid("confidence must be a number")
    if confidence is not None and not 0.0 <= confidence <= 1.0:
        raise PlatformInvalid("confidence must be between 0 and 1")
    required_exercise = stage_exercise(stage, condition)
    if exercise_id != required_exercise:
        raise PlatformInvalid(f"{stage} stage must use {required_exercise}")
    return exercise.dimension


_START_TRIAL_LOCK = asyncio.Lock()


class ApitService:
    def __init__(
        self,
        store: Any,
        experiment_id: str = DEFAULT_EXPERIMENT_ID,
        clock: Callable[[], datetime] | None = None,
    ):
        self.store = store
        self.experiment_id = experiment_id
        self._clock = clock or utcnow

    async def enroll(
        self,
        participant_id: str,
        consent: ApitConsent,
        experiment_id: str | None = None,
        expectation: int | None = None,
    ) -> dict[str, Any]:
        experiment = (experiment_id or self.experiment_id).strip()
        if experiment != self.experiment_id:
            raise PlatformInvalid(
                "enrollment experiment must match the service experiment; bind a service "
                "to that experiment instead"
            )
        if participant_id != participant_id.strip():
            raise PlatformInvalid("participant_id must not have surrounding whitespace")
        participant = participant_id
        if not experiment or len(experiment) > 100:
            raise PlatformInvalid("experiment_id must be 1-100 characters")
        if not participant or len(participant) > 100:
            raise PlatformInvalid("participant_id must be a 1-100 character local pseudonym")
        if (
            expectation is None
            or isinstance(expectation, bool)
            or not isinstance(expectation, int)
            or not 1 <= expectation <= 7
        ):
            raise PlatformInvalid("expectation must be an integer from 1 to 7")
        try:
            consent.require()
        except PermissionError as exc:
            raise PlatformForbidden(str(exc)) from exc
        enrollment = await self.store.create_block_enrollment(
            participant_id=participant,
            experiment_id=experiment,
            protocol_version=PROTOCOL_VERSION,
            block_size=len(CONDITIONS),
            order_factory=lambda _block_index: sealed_block_order(),
            consented_at=iso(utcnow()),
            expectation=expectation,
            expectancy_prompt_version="expectancy-v1",
            allocation_method="sealed_block_v1",
        )
        if enrollment is None:
            existing = await self.store.get_enrollment(participant)
            if existing is not None and existing["experiment_id"] != experiment:
                raise PlatformConflict(
                    "participant pseudonym is already enrolled in an APIT experiment; "
                    "pseudonyms are globally unique"
                )
            raise PlatformConflict("participant is already enrolled")
        condition = enrollment["condition"]
        return {
            "enrollment": enrollment,
            "assignment": {
                "condition_id": condition,
                "label": CONDITIONS[condition]["label"],
                "scaffold": CONDITIONS[condition]["scaffold"],
                "adaptive": CONDITIONS[condition]["adaptive"],
                "practice_exercise_id": CONDITIONS[condition]["practice_exercise_id"],
            },
            "protocol_version": PROTOCOL_VERSION,
            "note": (
                "Condition assignment is open-label after enrollment. It is not a prediction "
                "of benefit; the study tests whether any condition differs."
            ),
        }

    async def _enrollment(self, participant_id: str) -> dict[str, Any]:
        enrollment = await self.store.get_experiment_enrollment(
            self.experiment_id, participant_id
        )
        if enrollment is None:
            raise PlatformNotFound("participant is not enrolled in this experiment")
        return enrollment

    async def record_assessment(
        self,
        participant_id: str,
        *,
        stage: str,
        exercise_id: str,
        score: float,
        confidence: float | None = None,
        session_id: str | None = None,
        metadata: dict[str, Any] | None = None,
        origin: str = "manual",
    ) -> dict[str, Any]:
        enrollment = await self._enrollment(participant_id)
        if stage not in STAGE_EXERCISES:
            raise PlatformInvalid(f"unknown APIT stage: {stage}")
        if await self._stage_assessment(participant_id, stage) is not None:
            raise PlatformConflict("stage result is already recorded")
        if stage == "retention":
            await self._retention_ready(participant_id)
        dimension = validate_assessment(
            stage, exercise_id, score, confidence, enrollment["condition"]
        )
        if metadata is not None and not isinstance(metadata, dict):
            raise PlatformInvalid("metadata must be an object")
        try:
            clean_metadata = (
                bounded_json_mapping(metadata, "metadata") if metadata is not None else {}
            )
        except ValueError as exc:
            raise PlatformInvalid(str(exc)) from exc
        clean_metadata["origin"] = origin
        linked_session = await self._session_link(session_id)
        assessment = await self.store.add_apit_assessment(
            assessment_id=f"apit_{uuid.uuid4().hex}",
            participant_id=participant_id,
            stage=stage,
            exercise_id=exercise_id,
            dimension=dimension,
            score=score,
            confidence=confidence,
            session_id=linked_session,
            metadata=clean_metadata,
            recorded_at=iso(utcnow()),
        )
        if assessment is None:
            raise PlatformConflict("stage result is already recorded")
        return assessment

    async def _session_link(self, session_id: str | None) -> str | None:
        if session_id is None:
            return None
        cleaned = session_id.strip()
        if not cleaned:
            return None
        if len(cleaned) > 80 or any(
            character not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"
            for character in cleaned
        ):
            raise PlatformInvalid("session_id must use letters, digits, underscore, or hyphen")
        if await self.store.get_session(cleaned) is None:
            raise PlatformNotFound("unknown platform session")
        return cleaned

    async def start_trial(
        self, participant_id: str, stage: str, session_id: str | None = None
    ) -> dict[str, Any]:
        async with _START_TRIAL_LOCK:
            return await self._start_trial(participant_id, stage, session_id)

    async def _start_trial(
        self, participant_id: str, stage: str, session_id: str | None = None
    ) -> dict[str, Any]:
        enrollment = await self._enrollment(participant_id)
        if stage not in STAGE_EXERCISES:
            raise PlatformInvalid(f"unknown APIT stage: {stage}")
        if await self._stage_assessment(participant_id, stage) is not None:
            raise PlatformConflict("stage result is already recorded")
        if stage == "retention":
            await self._retention_ready(participant_id)
        linked_session = await self._session_link(session_id)
        open_trial = await self.store.get_open_apit_trial(participant_id, stage)
        if open_trial is not None:
            if linked_session is not None and linked_session != open_trial.get("session_id"):
                raise PlatformConflict("open trial is linked to a different session")
            return {
                "trial_id": open_trial["trial_id"],
                "stage": stage,
                "exercise_id": open_trial["exercise_id"],
                "trial_index": open_trial["trial_index"],
                "trials_per_stage": TRIALS_PER_STAGE,
                "condition": open_trial["item"].get("condition"),
                "difficulty": open_trial["item"].get("difficulty"),
                "scaffold_visible": open_trial["item"].get("scaffold_visible"),
                "item": open_trial["item"],
                "session_id": open_trial.get("session_id"),
                "resumed": True,
            }
        trials = await self.store.list_apit_trials(participant_id, stage)
        if len(trials) >= TRIALS_PER_STAGE:
            raise PlatformConflict("all trials for this stage are answered; record the stage result")
        if trials:
            previous_link = trials[0].get("session_id")
            if linked_session is None:
                linked_session = previous_link
            elif linked_session != previous_link:
                raise PlatformConflict("stage trials are linked to a different session")
        exercise_id = stage_exercise(stage, enrollment["condition"])
        family = EXERCISES_BY_ID[exercise_id]
        index = len(trials)
        seed = int.from_bytes(
            hashlib.sha256(f"{PROTOCOL_VERSION}|{participant_id}|{stage}|{index}".encode()).digest()[:8],
            "big",
        )
        all_trials = await self.store.list_apit_trials(participant_id)
        practice_trials = [trial for trial in all_trials if trial["stage"] in PRACTICE_STAGES]
        if CONDITIONS[enrollment["condition"]]["adaptive"] and stage in PRACTICE_STAGES:
            difficulty = next_adaptive_difficulty(practice_trials)
        else:
            difficulty = 0.5
        item, answer = generate_item(exercise_id, difficulty, seed)
        item["condition"] = enrollment["condition"]
        item["difficulty"] = difficulty
        item["scaffold_visible"] = (
            stage == "supported_reconstruction" and exercise_id == "scene-recall-v1"
        )
        trial = await self.store.create_apit_trial(
            trial_id=f"apit_trial_{uuid.uuid4().hex}",
            participant_id=participant_id,
            stage=stage,
            exercise_id=exercise_id,
            dimension=family.dimension,
            trial_index=index,
            item=item,
            answer=answer,
            assigned_at=iso(utcnow()),
            session_id=linked_session,
        )
        if trial is None:
            raise PlatformConflict("trial slot was assigned concurrently; retry the start request")
        return {
            "trial_id": trial["trial_id"],
            "stage": stage,
            "exercise_id": exercise_id,
            "trial_index": index,
            "trials_per_stage": TRIALS_PER_STAGE,
            "condition": enrollment["condition"],
            "difficulty": difficulty,
            "scaffold_visible": item["scaffold_visible"],
            "item": item,
            "session_id": linked_session,
            "resumed": False,
        }

    async def answer_trial(
        self,
        participant_id: str,
        trial_id: str,
        response: dict[str, Any],
        confidence: float | None = None,
    ) -> dict[str, Any]:
        await self._enrollment(participant_id)
        if not isinstance(response, dict):
            raise PlatformInvalid("trial response must be an object")
        if confidence is not None and (
            isinstance(confidence, bool) or not isinstance(confidence, (int, float))
        ):
            raise PlatformInvalid("confidence must be a number")
        if confidence is not None and not 0.0 <= confidence <= 1.0:
            raise PlatformInvalid("confidence must be between 0 and 1")
        trial = await self.store.get_apit_trial(trial_id)
        if trial is None or trial["participant_id"] != participant_id:
            raise PlatformNotFound("unknown trial for this participant")
        if trial["status"] != "assigned":
            raise PlatformConflict("trial is already answered")
        if await self._stage_assessment(participant_id, trial["stage"]) is not None:
            raise PlatformConflict("stage result is already recorded; this trial is frozen")
        score, correct, feedback = score_item(trial["exercise_id"], trial["answer"], response)
        answered_at = iso(utcnow())
        updated = await self.store.answer_apit_trial(
            trial_id,
            participant_id=participant_id,
            stage=trial["stage"],
            response=response,
            score=score,
            correct=correct,
            confidence=confidence,
            answered_at=answered_at,
        )
        if not updated:
            raise PlatformConflict("trial is already answered")
        remaining = max(0, TRIALS_PER_STAGE - (trial["trial_index"] + 1))
        return {
            "trial_id": trial_id,
            "stage": trial["stage"],
            "score": score,
            "correct": correct,
            "feedback": feedback,
            "remaining": remaining,
            "ready_to_record": remaining == 0,
        }

    async def complete_stage(self, participant_id: str, stage: str) -> dict[str, Any]:
        await self._enrollment(participant_id)
        if stage not in STAGE_EXERCISES:
            raise PlatformInvalid(f"unknown APIT stage: {stage}")
        if await self._stage_assessment(participant_id, stage) is not None:
            raise PlatformConflict("stage result is already recorded")
        trials = await self.store.list_apit_trials(participant_id, stage)
        answered = [trial for trial in trials if trial["status"] == "answered"]
        if len(answered) != TRIALS_PER_STAGE:
            raise PlatformConflict(
                f"stage must contain exactly {TRIALS_PER_STAGE} answered trials"
            )
        scores = [float(trial["score"]) for trial in answered]
        exercise_ids = {trial["exercise_id"] for trial in answered}
        if len(exercise_ids) != 1:
            raise PlatformConflict("stage trials do not share one exercise")
        exercise_id = exercise_ids.pop()
        confidences = [
            float(trial["confidence"])
            for trial in answered
            if trial["confidence"] is not None
        ]
        session_links = {
            trial.get("session_id")
            for trial in answered
            if trial.get("session_id")
        }
        if len(session_links) > 1:
            raise PlatformConflict("stage trials link to more than one session")
        return await self.record_assessment(
            participant_id,
            stage=stage,
            exercise_id=exercise_id,
            score=sum(scores) / len(scores),
            confidence=(sum(confidences) / len(confidences)) if confidences else None,
            session_id=next(iter(session_links)) if session_links else None,
            origin="trial_runner",
            metadata={
                "source": "apit_trial_runner",
                "trial_ids": [trial["trial_id"] for trial in answered],
                "scores": scores,
                "protocol_version": PROTOCOL_VERSION,
            },
        )

    async def _retention_ready(self, participant_id: str) -> None:
        assessments = await self.store.list_apit_assessments(participant_id)
        independent = [
            item for item in assessments if item["stage"] == "independent_reconstruction"
        ]
        if not independent:
            raise PlatformConflict(
                "complete independent reconstruction before the delayed retention stage"
            )
        latest = max(
            datetime.fromisoformat(item["recorded_at"].replace("Z", "+00:00"))
            for item in independent
        )
        if latest.tzinfo is None:
            latest = latest.replace(tzinfo=timezone.utc)
        due = latest + timedelta(hours=RETENTION_DELAY_HOURS)
        if self._clock() < due:
            raise PlatformConflict(
                f"retention opens at {iso(due)}; the minimum delay is "
                f"{RETENTION_DELAY_HOURS} hours after independent reconstruction"
            )

    async def _stage_assessment(self, participant_id: str, stage: str) -> dict[str, Any] | None:
        assessments = await self.store.list_apit_assessments(participant_id)
        return next((item for item in assessments if item["stage"] == stage), None)

    async def register_analysis(
        self,
        plan: dict[str, Any],
        note: str = "",
        protocol_version: str | None = None,
        protocol_digest_value: str | None = None,
    ) -> dict[str, Any]:
        protocol = protocol_public()
        cleaned, plan_digest = canonical_analysis_plan(plan)
        if protocol_version is not None and protocol_version != protocol["protocol_version"]:
            raise PlatformConflict("protocol version changed; reload the current protocol")
        if (
            protocol_digest_value is not None
            and protocol_digest_value != protocol["protocol_digest"]
        ):
            raise PlatformConflict("protocol digest changed; reload the current protocol")
        if note and len(note) > 1000:
            raise PlatformInvalid("note must be at most 1000 characters")
        existing = await self.store.get_apit_registration(
            self.experiment_id, protocol["protocol_version"]
        )
        if existing is not None:
            raise PlatformConflict("an analysis plan is already registered for this protocol")
        registration = await self.store.create_apit_registration(
            {
                "registration_id": f"apit_reg_{uuid.uuid4().hex}",
                "experiment_id": self.experiment_id,
                "protocol_version": protocol["protocol_version"],
                "protocol_digest": protocol["protocol_digest"],
                "plan_version": PLAN_VERSION,
                "plan_json": json.dumps(cleaned, sort_keys=True, separators=(",", ":")),
                "plan_digest": plan_digest,
                "note": note.strip(),
                "created_at": iso(utcnow()),
            }
        )
        if registration is None:
            raise PlatformConflict("an analysis plan is already registered for this protocol")
        return {
            "registration": registration,
            "analysis_plan": cleaned,
            "note": (
                "Local pre-analysis registration only. It is not external preregistration, "
                "ethics approval, or a study result."
            ),
        }

    async def registrations(self) -> list[dict[str, Any]]:
        return await self.store.list_apit_registrations()

    async def withdraw(self, participant_id: str, confirmation: str) -> dict[str, Any]:
        if confirmation.strip() != participant_id:
            raise PlatformForbidden("confirmation must repeat the participant pseudonym exactly")
        await self._enrollment(participant_id)
        withdrawn_at = iso(utcnow())
        result = await self.store.withdraw_apit_participant(
            participant_id,
            withdrawn_at=withdrawn_at,
            experiment_id=self.experiment_id,
        )
        if result is None:
            raise PlatformNotFound("participant is not enrolled")
        deleted = result["counts"]
        return {
            "participant_id": participant_id,
            "withdrawn_at": result["withdrawn_at"],
            "deleted": deleted,
            "note": (
                "APIT enrollment, assessments, and trial rows were removed. Platform sessions and "
                "their observations are separate and are not deleted by this action."
            ),
        }

    async def participant_summary(self, participant_id: str) -> dict[str, Any]:
        enrollment = await self._enrollment(participant_id)
        assessments = await self.store.list_apit_assessments(participant_id)
        by_stage: dict[str, list[dict[str, Any]]] = {}
        for item in assessments:
            by_stage.setdefault(item["stage"], []).append(item)
        stage_rows = []
        for stage in STAGES:
            rows = by_stage.get(stage["stage"], [])
            scores = [row["score"] for row in rows]
            stage_rows.append(
                {
                    "stage": stage["stage"],
                    "assessments": len(rows),
                    "mean_score": (sum(scores) / len(scores)) if scores else None,
                    "held_out": stage["held_out"],
                }
            )
        return {
            "participant_id": participant_id,
            "experiment_id": enrollment["experiment_id"],
            "condition": enrollment["condition"],
            "protocol_version": enrollment["protocol_version"],
            "stages": stage_rows,
            "missing_stages": [row["stage"] for row in stage_rows if row["assessments"] == 0],
            "interpretation": (
                "Descriptive stage summaries only. A single participant cannot establish "
                "transfer, and no effect estimate is reported here."
            ),
        }

    async def analysis(self, protocol_version: str | None = None) -> dict[str, Any]:
        enrollments = await self.store.list_experiment_enrollments(self.experiment_id)
        if protocol_version is not None:
            enrollments = [
                row for row in enrollments if row["protocol_version"] == protocol_version
            ]
        selected = {row["participant_id"] for row in enrollments}
        assessments: list[dict[str, Any]] = []
        for enrollment in enrollments:
            assessments.extend(await self.store.list_apit_assessments(enrollment["participant_id"]))
        if protocol_version is not None:
            assessments = [row for row in assessments if row["participant_id"] in selected]
        summary = analysis_summary(enrollments, assessments)
        versions = summary["data_quality"]["protocol_versions"]
        registration_version = protocol_version
        if registration_version is None:
            if not versions:
                registration_version = PROTOCOL_VERSION
            elif len(versions) == 1:
                registration_version = versions[0]
        registration = (
            await self.store.get_apit_registration(self.experiment_id, registration_version)
            if registration_version is not None
            else None
        )
        plan = json.loads(registration["plan_json"]) if registration else None
        monitoring = sample_monitoring(summary["arms"], plan)
        summary["sample_monitoring"] = monitoring
        if summary.get("effect_estimate") is not None:
            summary["effect_estimate"]["maturity"] = monitoring["maturity"]
            summary["effect_estimate"]["maturity_note"] = monitoring["note"]
        def parsed_time(value: Any) -> datetime | None:
            text = str(value or "").strip()
            if not text:
                return None
            try:
                parsed = datetime.fromisoformat(text.replace("Z", "+00:00").replace(" ", "T"))
            except ValueError:
                return None
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed

        data_times = [
            parsed
            for enrollment in enrollments
            for parsed in (
                parsed_time(enrollment.get("created_at")),
                parsed_time(enrollment.get("consented_at")),
            )
            if parsed is not None
        ] + [
            parsed
            for assessment in assessments
            if (parsed := parsed_time(assessment.get("recorded_at"))) is not None
        ]
        first_data_at = min(data_times) if data_times else None
        registered_at = parsed_time(registration["created_at"]) if registration else None
        registered_before_data = (
            registered_at is not None
            and (first_data_at is None or registered_at <= first_data_at)
        )
        summary["analysis_registration"] = (
            {
                "registered": True,
                "registration_id": registration["registration_id"],
                "plan_digest": registration["plan_digest"],
                "protocol_digest": registration["protocol_digest"],
                "created_at": registration["created_at"],
                "first_data_at": first_data_at.isoformat() if first_data_at else None,
                "registered_before_data": registered_before_data,
                "timing_warning": (
                    None
                    if registered_before_data
                    else "Registration postdates data collection; it is not a preregistration."
                ),
                "planned_sample_per_arm": (plan or {}).get("planned_sample_per_arm"),
                "interim_looks": (plan or {}).get("interim_looks", []),
            }
            if registration
            else {
                "registered": False,
                "note": (
                    "No local analysis plan is attached. This occurs when no plan is locked for "
                    "the selected protocol or when an unfiltered pool contains more than one "
                    "protocol version. A mixed pool withholds the contrast; otherwise treat it as "
                    "exploratory."
                ),
            }
        )
        withdrawn = await self.store.count_apit_withdrawals(self.experiment_id, protocol_version)
        summary["data_quality"]["withdrawn"] = withdrawn
        summary["data_quality"]["withdrawal_note"] = (
            "Withdrawn participants are excluded from arm counts; their allocation slots remain "
            "consumed and are listed in the export."
        )
        summary["filtered_protocol_version"] = protocol_version
        return summary

    async def _linked_sessions(self, assessments: list[dict[str, Any]]) -> list[dict[str, Any]]:
        session_ids = sorted(
            {
                str(item["session_id"])
                for item in assessments
                if item.get("session_id")
            }
        )
        linked = []
        for session_id in session_ids:
            session = await self.store.get_session(session_id)
            if session is None:
                continue
            retention = []
            for followup in await self.store.list_followups(session_id):
                try:
                    payload = json.loads(followup.get("payload_json") or "{}")
                except (TypeError, ValueError):
                    payload = {}
                retention.append(
                    {
                        "followup_id": followup["followup_id"],
                        "status": followup["status"],
                        "due_at": followup.get("due_at"),
                        "completed_at": followup.get("completed_at"),
                        "objective_score": payload.get("objective_score"),
                        "objective_scores": payload.get("objective_scores"),
                        "parallel_form": payload.get("parallel_form"),
                    }
                )
            linked.append(
                {
                    "session_id": session_id,
                    "link_provenance": "operator_entered_unverified",
                    "verified_participant_link": False,
                    "workflow_id": session.get("workflow_id"),
                    "phase": session.get("phase"),
                    "status": session.get("status"),
                    "completed_at": session.get("completed_at"),
                    "retention_checks": retention,
                }
            )
        return linked

    def _trial_rows(
        self, enrollments: list[dict[str, Any]], trials: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        enrollment_by_participant = {
            row["participant_id"]: row for row in enrollments
        }
        rows = []
        for trial in trials:
            enrollment = enrollment_by_participant.get(trial["participant_id"], {})
            rows.append(
                {
                    "trial_id": trial["trial_id"],
                    "participant_id": trial["participant_id"],
                    "protocol_version": enrollment.get("protocol_version"),
                    "condition": enrollment.get("condition"),
                    "block_index": enrollment.get("block_index"),
                    "block_position": enrollment.get("block_position"),
                    "stage": trial["stage"],
                    "exercise_id": trial["exercise_id"],
                    "dimension": trial["dimension"],
                    "trial_index": trial["trial_index"],
                    "difficulty": trial["item"].get("difficulty"),
                    "scaffold_visible": trial["item"].get("scaffold_visible"),
                    "response": trial["response"],
                    "score": trial["score"],
                    "correct": trial["correct"],
                    "confidence": trial["confidence"],
                    "status": trial["status"],
                    "assigned_at": trial["assigned_at"],
                    "answered_at": trial["answered_at"],
                    "session_id": trial.get("session_id"),
                }
            )
        return rows

    async def export(self, experiment_id: str | None = None) -> dict[str, Any]:
        experiment = experiment_id or self.experiment_id
        enrollments = await self.store.list_experiment_enrollments(experiment)
        assessments: list[dict[str, Any]] = []
        trials: list[dict[str, Any]] = []
        for enrollment in enrollments:
            assessments.extend(await self.store.list_apit_assessments(enrollment["participant_id"]))
            trials.extend(await self.store.list_apit_trials(enrollment["participant_id"]))
        registrations = [
            {
                "registration_id": row["registration_id"],
                "experiment_id": row["experiment_id"],
                "protocol_version": row["protocol_version"],
                "protocol_digest": row["protocol_digest"],
                "plan_version": row["plan_version"],
                "analysis_plan": json.loads(row["plan_json"]),
                "plan_digest": row["plan_digest"],
                "note": row["note"],
                "created_at": row["created_at"],
            }
            for row in await self.store.list_apit_registrations()
            if row["experiment_id"] == experiment
        ]
        bundle = {
            "schema_version": "imagina-apit-export-v1",
            "protocol": protocol_public(),
            "exported_at": iso(utcnow()),
            "experiment_id": experiment,
            "confidence_scale": "proportion_0_1",
            "enrollments": [
                {
                    "participant_id": row["participant_id"],
                    "condition": row["condition"],
                    "block_index": row["block_index"],
                    "block_position": row["block_position"],
                    "protocol_version": row["protocol_version"],
                    "consented_at": row["consented_at"],
                    "expectancy": row.get("expectancy"),
                    "expectancy_prompt_version": row.get("expectancy_prompt_version"),
                    "allocation_method": row.get("allocation_method"),
                }
                for row in enrollments
            ],
            "block_allocations": await self.store.list_block_allocations(experiment),
            "withdrawals": await self.store.list_apit_withdrawals(experiment),
            "assessments": assessments,
            "trials": self._trial_rows(enrollments, trials),
            "linked_sessions": await self._linked_sessions(assessments),
            "registrations": registrations,
            "analysis_notes": [
                "Balance is within complete blocks; incomplete blocks must be reported.",
                "Compare transfer and retention against baseline, not against practice gains.",
                "Trial rows contain the presented item, response, score, and optional session "
                "link but not the answer key.",
                "APIT confidence is a proportion from 0 to 1, not the 0-10 scale used by some "
                "platform surfaces; do not pool confidence columns without rescaling.",
                "Linked sessions are operator-entered joins by recorded session id, not part of "
                "condition assignment, and are not verified to belong to the APIT participant; do not "
                "treat them as identity linkage.",
                "Withdrawals are listed by allocation slot; their participant rows are deleted.",
                "A null or negative result is reportable.",
                "No neural, clinical, or commercial claim is supported by this schema.",
            ],
        }
        return {
            **bundle,
            "export_digest": bundle_digest(bundle),
        }

    async def export_trials_csv(self, experiment_id: str | None = None) -> dict[str, Any]:
        bundle = await self.export(experiment_id)
        headers = [
            "experiment_id",
            "participant_id",
            "protocol_version",
            "condition",
            "block_index",
            "block_position",
            "stage",
            "trial_index",
            "exercise_id",
            "dimension",
            "difficulty",
            "scaffold_visible",
            "response_json",
            "score",
            "correct",
            "confidence",
            "status",
            "session_id",
            "assigned_at",
            "answered_at",
        ]
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(headers)
        for row in bundle["trials"]:
            writer.writerow(
                _csv_safe(cell)
                for cell in
                [
                    bundle["experiment_id"],
                    row["participant_id"],
                    row["protocol_version"] or "",
                    row["condition"] or "",
                    row["block_index"] if row["block_index"] is not None else "",
                    row["block_position"] if row["block_position"] is not None else "",
                    row["stage"],
                    row["trial_index"],
                    row["exercise_id"],
                    row["dimension"],
                    row["difficulty"] if row["difficulty"] is not None else "",
                    (
                        "true"
                        if row["scaffold_visible"] is True
                        else "false"
                        if row["scaffold_visible"] is False
                        else ""
                    ),
                    (
                        json.dumps(row["response"], sort_keys=True, separators=(",", ":"))
                        if row["response"] is not None
                        else ""
                    ),
                    row["score"] if row["score"] is not None else "",
                    "" if row["correct"] is None else "true" if row["correct"] else "false",
                    row["confidence"] if row["confidence"] is not None else "",
                    row["status"],
                    row["session_id"] or "",
                    row["assigned_at"],
                    row["answered_at"] or "",
                ]
            )
        return {
            "content": buffer.getvalue(),
            "filename": "imagina-apit-trials.csv",
            "row_count": len(bundle["trials"]),
            "note": (
                "Trial-level APIT rows; answer keys excluded. Confidence is 0-1, not 0-10. "
                "Stage summaries remain in the assessment export."
            ),
        }

    async def export_manifest(self, experiment_id: str | None = None) -> dict[str, Any]:
        bundle = await self.export(experiment_id)
        return {
            "schema_version": "imagina-apit-manifest-v1",
            "generated_at": iso(utcnow()),
            "experiment_id": bundle["experiment_id"],
            "protocol_version": bundle["protocol"]["protocol_version"],
            "protocol_digest": bundle["protocol"]["protocol_digest"],
            "export_digest": bundle["export_digest"],
            "algorithm": "sha256 over canonical JSON (sorted keys, compact separators)",
            "counts": {
                "enrollments": len(bundle["enrollments"]),
                "assessments": len(bundle["assessments"]),
                "trials": len(bundle["trials"]),
                "withdrawals": len(bundle["withdrawals"]),
                "linked_sessions": len(bundle["linked_sessions"]),
                "registrations": len(bundle["registrations"]),
            },
            "registrations": [
                {
                    "registration_id": row["registration_id"],
                    "plan_digest": row["plan_digest"],
                    "protocol_digest": row["protocol_digest"],
                }
                for row in bundle["registrations"]
            ],
            "verification": (
                "Remove export_digest and exported_at from the downloaded bundle, serialize the "
                "remaining object as canonical JSON with sorted keys and no whitespace, and compare "
                "its SHA-256 to export_digest. This detects accidental or post-hoc content changes; "
                "it is not a signature and does not prove who produced the file."
            ),
        }


APIT_PROTOCOL = protocol_public()
