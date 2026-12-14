"""Descriptive phase-level summaries and within-session contrasts.

Phases are sequential and use different item families and difficulty, so a phase contrast is not a
treatment effect. These summaries exist to expose missingness, order, and practice confounds rather
than to estimate efficacy.
"""
from __future__ import annotations

from collections import defaultdict
from statistics import mean
from typing import Any, Iterable, Mapping

MIN_PAIRS = 3
WARNINGS = (
    "Phases run in a fixed order; this is not a randomized or counterbalanced comparison.",
    "Baseline, training, and experience phases use different items, difficulty, and repetition.",
    "Only answered trials with a numeric score are included; missing trials are not imputed.",
    "No causal, efficacy, or transfer claim follows from a phase difference.",
)


def _answered(trials: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for trial in trials:
        score = trial.get("score")
        if score is None or not trial.get("answered_at"):
            continue
        rows.append(dict(trial))
    return rows


def summarize_phases(trials: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for trial in _answered(trials):
        buckets[str(trial.get("phase") or "unknown")].append(trial)
    phases = []
    for phase in sorted(buckets):
        rows = buckets[phase]
        scores = [float(row["score"]) for row in rows]
        confidences = [
            float(row["confidence"]) for row in rows if row.get("confidence") is not None
        ]
        latencies = [
            float(row["latency_ms"]) for row in rows if row.get("latency_ms") is not None
        ]
        correctness = [bool(row["correct"]) for row in rows if row.get("correct") is not None]
        phases.append(
            {
                "phase": phase,
                "answered_trials": len(rows),
                "sessions": len({row.get("session_id") for row in rows}),
                "mean_score": round(mean(scores), 4),
                "accuracy": (
                    round(sum(correctness) / len(correctness), 4) if correctness else None
                ),
                "mean_confidence": (
                    round(mean(confidences), 4) if confidences else None
                ),
                "mean_latency_ms": (
                    round(mean(latencies), 1) if latencies else None
                ),
                "status": (
                    "insufficient_data"
                    if len(rows) < MIN_PAIRS
                    else "descriptive_only"
                ),
            }
        )
    return {
        "phases": phases,
        "warnings": list(WARNINGS),
        "note": (
            "Phase summaries describe observed task performance in this local dataset. They are "
            "not measures of imagery ability, learning, or transfer."
        ),
    }


def within_session_contrast(
    trials: Iterable[Mapping[str, Any]],
    phase_a: str = "baseline",
    phase_b: str = "training",
) -> dict[str, Any]:
    by_session: dict[str, dict[str, dict[str, list[float]]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(list))
    )
    for trial in _answered(trials):
        phase = str(trial.get("phase") or "")
        if phase not in {phase_a, phase_b}:
            continue
        session_id = trial.get("session_id")
        exercise_id = trial.get("exercise_id")
        if not session_id or not exercise_id:
            continue
        by_session[str(session_id)][phase][str(exercise_id)].append(float(trial["score"]))
    pairs = []
    for session_id, phases in by_session.items():
        a_by_exercise = phases.get(phase_a) or {}
        b_by_exercise = phases.get(phase_b) or {}
        common = sorted(set(a_by_exercise) & set(b_by_exercise))
        if not common:
            continue
        exercise_id = max(common, key=lambda item: len(a_by_exercise[item]))
        a = mean(a_by_exercise[exercise_id])
        b = mean(b_by_exercise[exercise_id])
        pairs.append(
            {
                "session_id": session_id,
                "exercise_id": exercise_id,
                "phase_a_mean": round(a, 4),
                "phase_b_mean": round(b, 4),
                "difference_b_minus_a": round(b - a, 4),
                "phase_a_n": len(a_by_exercise[exercise_id]),
                "phase_b_n": len(b_by_exercise[exercise_id]),
            }
        )
    differences = [pair["difference_b_minus_a"] for pair in pairs]
    eligible = len(pairs) >= MIN_PAIRS
    return {
        "phase_a": phase_a,
        "phase_b": phase_b,
        "paired_sessions": len(pairs),
        "mean_difference": round(mean(differences), 4) if eligible else None,
        "minimum_difference": round(min(differences), 4) if eligible else None,
        "maximum_difference": round(max(differences), 4) if eligible else None,
        "positive_sessions": (
            sum(1 for value in differences if value > 0) if eligible else None
        ),
        "negative_sessions": (
            sum(1 for value in differences if value < 0) if eligible else None
        ),
        "sessions": pairs,
        "status": "descriptive_only" if eligible else "insufficient_data",
        "note": (
            "Paired within-session difference between mean scores on the same exercise family in "
            "both phases. Fixed order and differing item difficulty still make this unsuitable as "
            "an effect estimate."
        ),
        "warnings": [
            "Contrasts are restricted to a shared exercise family to avoid composition artifacts.",
            *WARNINGS,
        ],
    }


def phase_contrast(trials: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    rows = list(trials)
    return {
        "phase_summary": summarize_phases(rows),
        "baseline_vs_training": within_session_contrast(rows),
        "minimum_pairs": MIN_PAIRS,
    }
