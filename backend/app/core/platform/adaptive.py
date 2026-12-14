"""Bounded, explainable HYPERION adaptation and progress estimation.

The policy is deliberately simple and reproducible: a coverage floor first, then an
uncertainty-weighted goal match, then a deterministic tie-break. It never optimizes session
length, return frequency, or compliance. Progress is reported per dimension, with Beta intervals
and no composite score, because the repository has no validated composite imagination measure.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Mapping, Sequence

from app.core.platform.contracts import PolicyDecision
from app.core.platform.tasks import DIMENSIONS, EXERCISES_BY_ID, expected_chance

POLICY_VERSION = "adaptive-v1"
OPERATIONAL_DIFFICULTY_MAX = 0.9
SPACING_VERSION = "spacing-v1"
SPACING_INTERVALS_DAYS = (1, 2, 4, 7)
MIN_COVERAGE = 2
PRIOR_ALPHA = 0.5
PRIOR_BETA = 0.5


def _betacf(a: float, b: float, x: float) -> float:
    max_iterations = 200
    epsilon = 3e-14
    tiny = 1e-30
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < tiny:
        d = tiny
    d = 1.0 / d
    h = d
    for m in range(1, max_iterations + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < epsilon:
            break
    return h


def _reg_incomplete_beta(a: float, b: float, x: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_front = (
        math.lgamma(a + b)
        - math.lgamma(a)
        - math.lgamma(b)
        + a * math.log(x)
        + b * math.log1p(-x)
    )
    front = math.exp(log_front)
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def _beta_quantile(a: float, b: float, probability: float) -> float:
    low, high = 0.0, 1.0
    for _ in range(100):
        middle = (low + high) / 2.0
        if _reg_incomplete_beta(a, b, middle) < probability:
            low = middle
        else:
            high = middle
    return (low + high) / 2.0


@dataclass(frozen=True)
class DimensionStat:
    dimension: str
    n: int = 0
    successes: float = 0.0
    scores: tuple[float, ...] = ()
    confidences: tuple[float, ...] = ()
    binary_n: int | None = None
    calibration: tuple[tuple[float, float], ...] = ()

    @property
    def beta_n(self) -> int:
        return self.n if self.binary_n is None else self.binary_n

    @property
    def calibration_pairs(self) -> tuple[tuple[float, float], ...]:
        if self.calibration:
            return self.calibration
        if self.confidences and len(self.confidences) == len(self.scores):
            return tuple(zip(self.confidences, self.scores))
        return ()

    @property
    def mean(self) -> float | None:
        if not self.n:
            return None
        if self.scores:
            return sum(self.scores) / self.n
        return self.successes / self.n

    @property
    def beta_mean(self) -> float:
        return (self.successes + PRIOR_ALPHA) / (self.beta_n + PRIOR_ALPHA + PRIOR_BETA)

    @property
    def beta_sd(self) -> float:
        total = self.beta_n + PRIOR_ALPHA + PRIOR_BETA
        mean = self.beta_mean
        return math.sqrt(mean * (1 - mean) / (total + 1))

    def interval(self) -> tuple[float, float]:
        """Clopper-Pearson exact 95% interval for the binary correctness rate."""
        total = self.beta_n
        if total <= 0:
            return (0.0, 1.0)
        successes = min(total, max(0, int(round(self.successes))))
        low = 0.0 if successes == 0 else _beta_quantile(successes, total - successes + 1, 0.025)
        high = 1.0 if successes == total else _beta_quantile(successes + 1, total - successes, 0.975)
        return (round(low, 4), round(high, 4))


def stats_from_trials(
    trials: Iterable[Mapping[str, Any]], dimensions: Sequence[str] = DIMENSIONS
) -> dict[str, DimensionStat]:
    buckets: dict[str, list[dict[str, Any]]] = {d: [] for d in dimensions}
    for trial in trials:
        dimension = str(trial.get("dimension", ""))
        if dimension not in buckets:
            continue
        score = trial.get("score")
        if score is None:
            continue
        buckets[dimension].append(dict(trial))
    for rows in buckets.values():
        rows.sort(key=lambda row: str(row.get("answered_at") or ""))
    result: dict[str, DimensionStat] = {}
    for dimension, rows in buckets.items():
        scores = tuple(max(0.0, min(1.0, float(row["score"]))) for row in rows)
        binary = tuple(bool(row["correct"]) for row in rows if row.get("correct") is not None)
        calibration = tuple(
            (
                max(0.0, min(1.0, float(row["confidence"]) / 10.0)),
                1.0 if bool(row["correct"]) else 0.0,
            )
            for row in rows
            if row.get("confidence") is not None and row.get("correct") is not None
        )
        result[dimension] = DimensionStat(
            dimension=dimension,
            n=len(scores),
            successes=float(sum(binary)),
            scores=scores,
            confidences=tuple(pair[0] for pair in calibration),
            binary_n=len(binary),
            calibration=calibration,
        )
    return result


def choose_next(
    stats: Mapping[str, DimensionStat],
    goal_dimensions: Sequence[str],
    difficulty_cap: float = 1.0,
    dimension_allowlist: Sequence[str] | None = None,
) -> PolicyDecision:
    exercise_for = {family.dimension: family.exercise_id for family in EXERCISES_BY_ID.values()}
    candidates = [d for d in DIMENSIONS if d in exercise_for]
    if dimension_allowlist:
        candidates = [d for d in candidates if d in set(dimension_allowlist)]
    if not candidates:
        raise ValueError("no eligible dimensions")

    coverage = {d: stats.get(d, DimensionStat(d)).n for d in candidates}
    binary_coverage = {d: stats.get(d, DimensionStat(d)).beta_n for d in candidates}
    undercovered = [d for d in candidates if binary_coverage[d] < MIN_COVERAGE]

    if undercovered:
        def floor_key(dimension: str) -> tuple[int, int, float, str]:
            goal_rank = 0 if dimension in goal_dimensions else 1
            return (
                goal_rank,
                binary_coverage[dimension],
                -stats.get(dimension, DimensionStat(dimension)).beta_sd,
                dimension,
            )

        chosen = min(undercovered, key=floor_key)
        rationale = (
            f"Coverage floor: {chosen} has {binary_coverage[chosen]} of {MIN_COVERAGE} minimum "
            "binary observations, so it is sampled before optimizing goal fit."
        )
    else:
        def weight(dimension: str) -> float:
            return 1.0 if dimension in goal_dimensions else 0.35

        chosen = max(
            candidates,
            key=lambda d: (
                weight(d) * stats.get(d, DimensionStat(d)).beta_sd,
                -binary_coverage[d],
                d,
            ),
        )
        rationale = (
            f"Uncertainty-weighted goal fit: {chosen} has the largest weighted posterior "
            f"uncertainty ({stats.get(chosen, DimensionStat(chosen)).beta_sd:.3f})."
        )

    stat = stats.get(chosen, DimensionStat(chosen))
    difficulty = min(
        difficulty_cap,
        OPERATIONAL_DIFFICULTY_MAX,
        max(0.05, 0.85 * stat.beta_mean + 0.05),
    )
    return PolicyDecision(
        exercise_id=exercise_for[chosen],
        dimension=chosen,
        difficulty=round(difficulty, 4),
        rationale=rationale,
        evidence_count=stat.n,
        uncertainty=round(stat.beta_sd, 4),
        coverage=coverage,
        binary_coverage=binary_coverage,
    )


def next_difficulty(stat: DimensionStat, last_score: float | None = None) -> float:
    """Target roughly 70-80% success by nudging around the posterior mean."""
    base = stat.beta_mean
    if last_score is not None:
        if last_score >= 0.85:
            base = min(1.0, base + 0.08)
        elif last_score <= 0.4:
            base = max(0.0, base - 0.08)
    return round(
        min(OPERATIONAL_DIFFICULTY_MAX, max(0.05, 0.85 * base + 0.05)), 4
    )


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def practice_plan(
    trials: Iterable[Mapping[str, Any]],
    sessions: Iterable[Mapping[str, Any]] = (),
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """A transparent spacing heuristic, not an optimized or validated schedule."""
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    current = current.astimezone(timezone.utc)

    goals: list[str] = []
    for session in sessions:
        context = session.get("context") or {}
        for dimension in context.get("user_goal_dimensions") or []:
            if dimension in DIMENSIONS and dimension not in goals:
                goals.append(dimension)

    rows: dict[str, list[Mapping[str, Any]]] = {dimension: [] for dimension in DIMENSIONS}
    for trial in trials:
        dimension = str(trial.get("dimension", ""))
        if dimension in rows and trial.get("score") is not None:
            rows[dimension].append(trial)

    stats = stats_from_trials(trials)
    dimensions: list[dict[str, Any]] = []
    for dimension in DIMENSIONS:
        attempts = rows[dimension]
        parsed = sorted(
            (
                stamp
                for stamp in (_parse_timestamp(trial.get("answered_at")) for trial in attempts)
                if stamp is not None
            )
        )
        last = parsed[-1] if parsed else None
        count = len(attempts)
        if last is None:
            interval = None
            next_due = None
            status = "new"
            days_since = None
        else:
            interval = SPACING_INTERVALS_DAYS[min(max(count - 1, 0), len(SPACING_INTERVALS_DAYS) - 1)]
            next_due = last + timedelta(days=interval)
            days_since = round((current - last).total_seconds() / 86_400, 2)
            if current >= next_due:
                status = "due"
            elif last.date() == current.date():
                status = "practised_today"
            else:
                status = "upcoming"
        exercise = next(
            (family for family in EXERCISES_BY_ID.values() if family.dimension == dimension),
            None,
        )
        dimensions.append(
            {
                "dimension": dimension,
                "goal_selected": dimension in goals,
                "answered": count,
                "last_practised_at": last.isoformat() if last else None,
                "days_since": days_since,
                "interval_days": interval,
                "next_due_at": next_due.isoformat() if next_due else None,
                "status": status,
                "exercise_id": exercise.exercise_id if exercise else None,
                "exercise_title": exercise.title if exercise else None,
                "suggested_difficulty": next_difficulty(
                    stats.get(dimension, DimensionStat(dimension))
                ),
            }
        )

    priority = {"due": 0, "new": 0, "practised_today": 1, "upcoming": 2}
    ordered = sorted(
        dimensions,
        key=lambda item: (
            0 if item["goal_selected"] else 1,
            priority[item["status"]],
            item["next_due_at"] or "",
            DIMENSIONS.index(item["dimension"]),
        ),
    )
    actionable = next(
        (item for item in ordered if item["status"] in {"due", "new"}),
        ordered[0],
    )
    practised_today = any(item["status"] == "practised_today" for item in dimensions)

    return {
        "policy_version": SPACING_VERSION,
        "generated_at": current.isoformat(),
        "goal_dimensions": goals,
        "dimensions": dimensions,
        "next_practice": {
            "dimension": actionable["dimension"],
            "exercise_id": actionable["exercise_id"],
            "exercise_title": actionable["exercise_title"],
            "suggested_difficulty": actionable["suggested_difficulty"],
            "status": actionable["status"],
            "next_due_at": actionable["next_due_at"],
            "goal_selected": actionable["goal_selected"],
        },
        "rest_suggested": practised_today,
        "rest_note": (
            "You already practised today. Rest is a legitimate choice; the plan never requires "
            "daily use and does not optimize return frequency."
            if practised_today
            else "Rest days are allowed. The plan is a suggestion, not a requirement."
        ),
        "note": (
            "Transparent spacing heuristic: 1, 2, 4, then 7 days after each practised block, with "
            "user-selected goals ordered first. Not an optimized, validated, or clinically derived "
            "schedule."
        ),
        "total_answered": sum(len(rows[dimension]) for dimension in DIMENSIONS),
    }


def progress_report(
    stats: Mapping[str, DimensionStat], claim_ceiling: str
) -> dict[str, Any]:
    dimensions: list[dict[str, Any]] = []
    for dimension in DIMENSIONS:
        stat = stats.get(dimension, DimensionStat(dimension))
        exercise_id = next(
            (f.exercise_id for f in EXERCISES_BY_ID.values() if f.dimension == dimension),
            "",
        )
        chance_level = expected_chance(exercise_id)
        low, high = stat.interval()
        trend = None
        if stat.n >= 4:
            half = stat.n // 2
            early = sum(stat.scores[:half]) / half
            late = sum(stat.scores[-half:]) / half
            trend = round(late - early, 4)
        pairs = stat.calibration_pairs
        brier = None
        if pairs:
            brier = round(sum((c - s) ** 2 for c, s in pairs) / len(pairs), 4)
        dimensions.append(
            {
                "dimension": dimension,
                "observations": stat.n,
                "binary_observations": stat.beta_n,
                "mean_score": None if stat.mean is None else round(stat.mean, 4),
                "posterior_mean": round(stat.beta_mean, 4),
                "interval_95": [round(low, 4), round(high, 4)],
                "interval_method": "clopper_pearson_exact",
                "interval_interpretation": (
                    "descriptive only; assumes independent Bernoulli trials and ignores adaptive "
                    "selection and item dependence"
                ),
                "uncertainty": round(stat.beta_sd, 4),
                "trend_recent_minus_early": trend,
                "brier": brier,
                "brier_observations": len(pairs),
                "chance_level": chance_level,
                "chance_level_note": (
                    None
                    if chance_level is not None
                    else "No single chance level is defined; the blind floor depends on item size "
                    "and guessing strategy."
                ),
                "status": "insufficient_data"
                if stat.n < 2 or stat.beta_n < 2
                else "descriptive_only",
            }
        )
    return {
        "policy_version": POLICY_VERSION,
        "composite": None,
        "composite_note": (
            "No composite imagination score is computed. Dimensions are reported separately and "
            "are not validated measures of imagery ability."
        ),
        "claim_ceiling": claim_ceiling,
        "dimensions": dimensions,
        "total_observations": sum(d.n for d in stats.values()),
    }


def difficulty_for_dimension(stats: Mapping[str, DimensionStat], dimension: str) -> float:
    stat = stats.get(dimension, DimensionStat(dimension))
    return next_difficulty(stat)
