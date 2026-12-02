"""APIT: Adaptive Perception-to-Imagination Transfer research infrastructure.

This module implements the experimental scaffold, not a finding. Conditions are balanced in
permuted blocks, training and transfer stimulus ranges are separated, and the export is
analysis-ready but contains no effect estimate. A null result is a valid outcome.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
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
from app.core.platform.tasks import EXERCISES_BY_ID, generate_item, score_item

PROTOCOL_VERSION = "apit-v2.2"
DEFAULT_EXPERIMENT_ID = "apit-pilot-v1"
RETENTION_DELAY_HOURS = 24

STAGES: tuple[dict[str, Any], ...] = (
    {
        "stage": "baseline",
        "title": "Baseline",
        "purpose": "Measure the participant's untrained task performance.",
        "seed_range": [100, 199],
        "held_out": False,
    },
    {
        "stage": "supported_reconstruction",
        "title": "Supported reconstruction",
        "purpose": "Reconstruct a scene while the external scaffold is visible.",
        "seed_range": [1000, 1999],
        "held_out": False,
    },
    {
        "stage": "independent_reconstruction",
        "title": "Independent reconstruction",
        "purpose": "Reconstruct without the scaffold, using practice stimuli.",
        "seed_range": [1000, 1999],
        "held_out": False,
    },
    {
        "stage": "transfer",
        "title": "Novel-task transfer",
        "purpose": "Perform a task family not used in practice, with unseen stimuli.",
        "seed_range": [9000, 9999],
        "held_out": True,
    },
    {
        "stage": "retention",
        "title": "Delayed retention",
        "purpose": "Repeat the independent assessment after a delay.",
        "seed_range": [1000, 1999],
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
    "spatial_navigation",
    "source_attribution",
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


def _difference_ci(
    first: list[float], second: list[float], seed: int, iterations: int = 2000
) -> list[float] | None:
    if not first or not second:
        return None
    generator = random.Random(seed)
    differences = []
    for _ in range(iterations):
        a = statistics.fmean(generator.choices(first, k=len(first)))
        b = statistics.fmean(generator.choices(second, k=len(second)))
        differences.append(a - b)
    differences.sort()
    return [
        round(differences[int(0.025 * (iterations - 1))], 4),
        round(differences[int(0.975 * (iterations - 1))], 4),
    ]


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
    generator = random.Random(seed)
    draws = [
        statistics.fmean(generator.choices(changes, k=len(changes)))
        for _ in range(iterations)
    ]
    return {
        "n": len(pairs),
        "mean_change": round(statistics.fmean(changes), 4),
        "ci95": _percentile(draws),
        "reason": None,
    }


def _adjusted_difference(
    rows: list[tuple[float, float, int]],
    seed: int = 20261125,
    iterations: int = 2000,
) -> dict[str, Any] | None:
    """Baseline-adjusted adaptive-minus-control difference with one covariate."""
    treatment = [(baseline, transfer) for baseline, transfer, group in rows if group == 1]
    control = [(baseline, transfer) for baseline, transfer, group in rows if group == 0]
    if len(treatment) < 3 or len(control) < 3:
        return None

    def fit(sample: list[tuple[float, float, int]]) -> tuple[float, float] | None:
        x = [row[0] for row in sample]
        y = [row[1] for row in sample]
        group = [row[2] for row in sample]
        sxx = 0.0
        sxy = 0.0
        for arm in (0, 1):
            xs = [x[i] for i in range(len(x)) if group[i] == arm]
            ys = [y[i] for i in range(len(y)) if group[i] == arm]
            if not xs:
                return None
            xbar = statistics.fmean(xs)
            ybar = statistics.fmean(ys)
            for xi, yi in zip(xs, ys, strict=True):
                sxx += (xi - xbar) ** 2
                sxy += (xi - xbar) * (yi - ybar)
        if sxx <= 1e-12:
            return None
        beta = sxy / sxx
        adjusted = {}
        for arm in (0, 1):
            xs = [x[i] for i in range(len(x)) if group[i] == arm]
            ys = [y[i] for i in range(len(y)) if group[i] == arm]
            adjusted[arm] = statistics.fmean(ys) - beta * statistics.fmean(xs)
        return adjusted[1] - adjusted[0], beta

    point = fit(rows)
    if point is None:
        return None
    generator = random.Random(seed)
    draws: list[float] = []
    for _ in range(iterations):
        sample: list[tuple[float, float, int]] = []
        for arm in (0, 1):
            arm_rows = [row for row in rows if row[2] == arm]
            sample.extend(generator.choices(arm_rows, k=len(arm_rows)))
        estimate = fit(sample)
        if estimate is not None:
            draws.append(estimate[0])
    return {
        "method": "single-covariate baseline adjustment (ANCOVA-style OLS)",
        "difference": round(point[0], 4),
        "baseline_coefficient": round(point[1], 4),
        "ci95": _percentile(draws) if len(draws) >= 100 else None,
        "n_adaptive": len(treatment),
        "n_control": len(control),
        "interpretation": (
            "Exploratory baseline-adjusted contrast with a percentile bootstrap interval. "
            "It assumes a common within-arm baseline slope, is sensitive to small samples and "
            "model misspecification, and is not causal or replicated."
        ),
    }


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
    covered = 0
    widths: list[float] = []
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
                    {"participant_id": participant, "stage": "transfer", "score": transfer}
                )
        summary = analysis_summary(enrollments, assessments)
        estimate = summary["effect_estimate"]
        if estimate is None:
            continue
        estimates.append(estimate["difference"])
        interval = estimate["ci95"]
        if interval and interval[0] <= effect <= interval[1]:
            covered += 1
        if interval:
            widths.append(interval[1] - interval[0])
    estimable = len(estimates)
    return {
        "schema_version": "imagina-apit-recovery-v1",
        "simulated": True,
        "assumptions": (
            "Synthetic baseline ~ N(0.55, 0.15), transfer = baseline + arm effect + N(0, 0.18), "
            "clipped to [0, 1], with independent participants. Real data will violate these "
            "assumptions."
        ),
        "seed": seed,
        "replicates": replicates,
        "n_per_arm": n_per_arm,
        "true_effect": effect,
        "estimable": estimable,
        "estimable_rate": round(estimable / replicates, 4),
        "mean_estimate": round(statistics.fmean(estimates), 4) if estimates else None,
        "bias": round(statistics.fmean(estimates) - effect, 4) if estimates else None,
        "coverage95": round(covered / estimable, 4) if estimable else None,
        "mean_ci_width": round(statistics.fmean(widths), 4) if widths else None,
        "warning": (
            "Pipeline sanity check only. It does not estimate power for a real study, does not "
            "validate the task, and is not evidence for or against APIT."
        ),
    }


def sample_monitoring(
    arms: list[dict[str, Any]], plan: Mapping[str, Any] | None
) -> dict[str, Any]:
    """Describe sample-size position without implying alpha control or stopping authority."""
    primary = {
        arm["condition_id"]: int(arm["complete"])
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
            "complete_per_arm": primary,
            "next_look": None,
            "looks_crossed": [],
            "maturity": "unplanned",
            "note": (
                "No planned sample size is registered. The analysis cannot say whether these data "
                "are interim, final, or sufficient."
            ),
        }
    planned = int(planned)
    position = min(primary.values()) if primary else 0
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
        "complete_per_arm": primary,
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


def analysis_summary(
    enrollments: list[dict[str, Any]], assessments: list[dict[str, Any]]
) -> dict[str, Any]:
    by_participant: dict[str, dict[str, float]] = {}
    condition_of: dict[str, str] = {}
    for enrollment in enrollments:
        participant = enrollment["participant_id"]
        condition_of[participant] = enrollment["condition"]
        by_participant.setdefault(participant, {})
    for assessment in assessments:
        participant = assessment["participant_id"]
        if participant not in by_participant:
            continue
        by_participant[participant][assessment["stage"]] = float(assessment["score"])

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
    eligible = len(adaptive_scores) >= 3 and len(control_scores) >= 3
    effect: dict[str, Any] | None = None
    if eligible:
        difference = statistics.fmean(adaptive_scores) - statistics.fmean(control_scores)
        effect = {
            "contrast": "adaptive_scaffold minus active_control",
            "metric": "novel-task transfer score",
            "difference": round(difference, 4),
            "ci95": _difference_ci(adaptive_scores, control_scores, seed=20261125),
            "n_adaptive": len(adaptive_scores),
            "n_control": len(control_scores),
            "interpretation": (
                "Exploratory between-group difference with a percentile bootstrap interval. "
                "It is not causal evidence and has not been replicated."
            ),
        }

    protocol_versions = sorted(
        {str(enrollment.get("protocol_version", "")) for enrollment in enrollments} - {""}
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

    return {
        "schema_version": "imagina-apit-analysis-v1",
        "generated_at": iso(utcnow()),
        "minimum_complete_per_arm": 3,
        "eligible": eligible,
        "eligibility_reason": (
            "Both primary arms have at least three transfer scores."
            if eligible
            else (
                "Not estimated: the adaptive and active-control arms each need at least three "
                "transfer scores. No effect is reported from smaller samples."
            )
        ),
        "primary_contrast": "adaptive_scaffold vs active_control on transfer",
        "effect_estimate": effect,
        "baseline_adjusted_contrast": _adjusted_difference(adjusted_rows),
        "arms": arms,
        "data_quality": {
            "enrolled": len(condition_of),
            "with_baseline": stage_presence["baseline"],
            "with_transfer": stage_presence["transfer"],
            "with_retention": stage_presence["retention"],
            "expectancy_recorded": sum(
                1 for enrollment in enrollments if enrollment.get("expectancy") is not None
            ),
            "expectancy_missing": sum(
                1 for enrollment in enrollments if enrollment.get("expectancy") is None
            ),
            "missing_stage_counts": {
                stage: len(condition_of) - count for stage, count in stage_presence.items()
            },
            "protocol_versions": protocol_versions,
            "mixed_protocol_versions": len(protocol_versions) > 1,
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
            "retention. Training and transfer stimulus ranges are separated. The fixed and adaptive "
            "arms differ only in staircase difficulty; the active control practises navigation "
            "during the practice stages."
        ),
        "stages": [
            {**stage, "seed_range": list(stage["seed_range"])} for stage in STAGES
        ],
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


def _block_order(experiment_id: str, block_index: int) -> list[str]:
    arms = sorted(CONDITIONS)
    return sorted(
        arms,
        key=lambda arm: hashlib.sha256(
            f"{PROTOCOL_VERSION}|{experiment_id}|{block_index}|{arm}".encode()
        ).hexdigest(),
    )


def condition_for_position(experiment_id: str, position: int) -> tuple[str, int, int]:
    """Legacy derivable allocation retained for reading pre-v2.2 designs."""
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
    stage: str, exercise_id: str, score: float, confidence: float | None
) -> str:
    known = {item["stage"] for item in STAGES}
    if stage not in known:
        raise PlatformInvalid(f"unknown APIT stage: {stage}")
    exercise = EXERCISES_BY_ID.get(exercise_id)
    if exercise is None:
        raise PlatformInvalid(f"unknown exercise: {exercise_id}")
    if not 0.0 <= score <= 1.0:
        raise PlatformInvalid("score must be between 0 and 1")
    if confidence is not None and not 0.0 <= confidence <= 1.0:
        raise PlatformInvalid("confidence must be between 0 and 1")
    if stage == "transfer" and exercise_id != TRANSFER_EXERCISE_ID:
        raise PlatformInvalid(
            f"transfer stage must use the held-out task {TRANSFER_EXERCISE_ID}"
        )
    return exercise.dimension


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
        participant = participant_id.strip()
        if not experiment or len(experiment) > 100:
            raise PlatformInvalid("experiment_id must be 1-100 characters")
        if not participant or len(participant) > 100:
            raise PlatformInvalid("participant_id must be a 1-100 character local pseudonym")
        if expectation is None or not 1 <= expectation <= 7:
            raise PlatformInvalid("expectation must be an integer from 1 to 7")
        try:
            consent.require()
        except PermissionError as exc:
            raise PlatformForbidden(str(exc)) from exc
        existing = await self.store.get_enrollment(participant)
        if existing is not None:
            raise PlatformConflict("participant is already enrolled")
        count = await self.store.count_enrollments(experiment)
        block_index, block_position = divmod(count, len(CONDITIONS))
        order = await self.store.get_or_create_block_allocation(
            experiment_id=experiment,
            protocol_version=PROTOCOL_VERSION,
            block_index=block_index,
            proposed_order=sealed_block_order(),
            created_at=iso(utcnow()),
        )
        condition = order[block_position]
        enrollment = await self.store.create_enrollment(
            participant_id=participant,
            experiment_id=experiment,
            protocol_version=PROTOCOL_VERSION,
            condition=condition,
            block_index=block_index,
            block_position=block_position,
            consented_at=iso(utcnow()),
            expectation=expectation,
            expectancy_prompt_version="expectancy-v1",
            allocation_method="sealed_block_v1",
        )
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
    ) -> dict[str, Any]:
        enrollment = await self.store.get_enrollment(participant_id)
        if enrollment is None:
            raise PlatformNotFound("participant is not enrolled")
        dimension = validate_assessment(stage, exercise_id, score, confidence)
        if session_id is not None and await self.store.get_session(session_id) is None:
            raise PlatformNotFound("unknown platform session")
        return await self.store.add_apit_assessment(
            assessment_id=f"apit_{uuid.uuid4().hex}",
            participant_id=participant_id,
            stage=stage,
            exercise_id=exercise_id,
            dimension=dimension,
            score=score,
            confidence=confidence,
            session_id=session_id,
            metadata=metadata or {},
            recorded_at=iso(utcnow()),
        )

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
        enrollment = await self.store.get_enrollment(participant_id)
        if enrollment is None:
            raise PlatformNotFound("participant is not enrolled")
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
        if CONDITIONS[enrollment["condition"]]["adaptive"]:
            difficulty = next_adaptive_difficulty(all_trials)
        else:
            difficulty = 0.5
        item, answer = generate_item(exercise_id, difficulty, seed)
        item["condition"] = enrollment["condition"]
        item["difficulty"] = difficulty
        item["scaffold_visible"] = stage == "supported_reconstruction"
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
        trial = await self.store.get_apit_trial(trial_id)
        if trial is None or trial["participant_id"] != participant_id:
            raise PlatformNotFound("unknown trial for this participant")
        if trial["status"] != "assigned":
            raise PlatformConflict("trial is already answered")
        score, correct, feedback = score_item(trial["exercise_id"], trial["answer"], response)
        answered_at = iso(utcnow())
        await self.store.answer_apit_trial(
            trial_id,
            response=response,
            score=score,
            correct=correct,
            confidence=confidence,
            answered_at=answered_at,
        )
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
        if stage not in STAGE_EXERCISES:
            raise PlatformInvalid(f"unknown APIT stage: {stage}")
        if await self._stage_assessment(participant_id, stage) is not None:
            raise PlatformConflict("stage result is already recorded")
        trials = await self.store.list_apit_trials(participant_id, stage)
        answered = [trial for trial in trials if trial["status"] == "answered"]
        if len(answered) < TRIALS_PER_STAGE:
            raise PlatformConflict(f"answer {TRIALS_PER_STAGE} trials before recording the stage")
        scores = [float(trial["score"]) for trial in answered[:TRIALS_PER_STAGE]]
        exercise_ids = {trial["exercise_id"] for trial in answered[:TRIALS_PER_STAGE]}
        if len(exercise_ids) != 1:
            raise PlatformConflict("stage trials do not share one exercise")
        exercise_id = exercise_ids.pop()
        confidences = [
            float(trial["confidence"])
            for trial in answered[:TRIALS_PER_STAGE]
            if trial["confidence"] is not None
        ]
        session_links = {
            trial.get("session_id")
            for trial in answered[:TRIALS_PER_STAGE]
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
            metadata={
                "source": "apit_trial_runner",
                "trial_ids": [trial["trial_id"] for trial in answered[:TRIALS_PER_STAGE]],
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
        enrollment = await self.store.get_enrollment(participant_id)
        if enrollment is None:
            raise PlatformNotFound("participant is not enrolled")
        if confirmation.strip() != participant_id:
            raise PlatformForbidden("confirmation must repeat the participant pseudonym exactly")
        deleted = await self.store.delete_apit_participant(participant_id)
        return {
            "participant_id": participant_id,
            "withdrawn_at": iso(utcnow()),
            "deleted": deleted,
            "note": (
                "APIT enrollment, assessments, and trial rows were removed. Platform sessions and "
                "their observations are separate and are not deleted by this action."
            ),
        }

    async def participant_summary(self, participant_id: str) -> dict[str, Any]:
        enrollment = await self.store.get_enrollment(participant_id)
        if enrollment is None:
            raise PlatformNotFound("participant is not enrolled")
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
        registration = await self.store.get_apit_registration(
            self.experiment_id, protocol_version or PROTOCOL_VERSION
        )
        plan = json.loads(registration["plan_json"]) if registration else None
        monitoring = sample_monitoring(summary["arms"], plan)
        summary["sample_monitoring"] = monitoring
        if summary.get("effect_estimate") is not None:
            summary["effect_estimate"]["maturity"] = monitoring["maturity"]
            summary["effect_estimate"]["maturity_note"] = monitoring["note"]
        summary["analysis_registration"] = (
            {
                "registered": True,
                "registration_id": registration["registration_id"],
                "plan_digest": registration["plan_digest"],
                "protocol_digest": registration["protocol_digest"],
                "created_at": registration["created_at"],
                "planned_sample_per_arm": (plan or {}).get("planned_sample_per_arm"),
                "interim_looks": (plan or {}).get("interim_looks", []),
            }
            if registration
            else {
                "registered": False,
                "note": (
                    "No local analysis plan is locked for this protocol. Treat the contrast as "
                    "exploratory and lock a plan before collecting confirmatory data."
                ),
            }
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
            "assessments": assessments,
            "trials": self._trial_rows(enrollments, trials),
            "linked_sessions": await self._linked_sessions(assessments),
            "registrations": registrations,
            "analysis_notes": [
                "Balance is within complete blocks; incomplete blocks must be reported.",
                "Compare transfer and retention against baseline, not against practice gains.",
                "Trial rows contain the presented item, response, score, and optional session "
                "link but not the answer key.",
                "Linked sessions are joins by recorded session id, not part of condition assignment.",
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
                "Trial-level APIT rows; answer keys excluded. Stage summaries remain in the "
                "assessment export."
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
