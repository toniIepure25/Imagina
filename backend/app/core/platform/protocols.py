"""N-of-1 design templates for a single consenting user.

These plans describe a repeated-measures comparison with a fixed number of sessions and a delayed
transfer check. They are design records only: the platform does not schedule, attach, or analyse the
sessions, and no registration is evidence for or against any effect.
"""
from __future__ import annotations

import hashlib
import json
import random
import statistics
from typing import Any

from app.core.platform.contracts import iso, utcnow
from app.core.platform.errors import PlatformInvalid
from app.core.platform.tasks import DIMENSIONS

CONTRASTS: dict[str, dict[str, str]] = {
    "guided_vs_rehearsal": {
        "label": "Guided preparation vs rehearsal only",
        "arm_a": "Guided preparation, then rehearsal",
        "arm_b": "Rehearsal only, matched duration",
        "note": (
            "Both arms rehearse the same scenario. Only the preceding preparation differs."
        ),
    },
    "adaptive_vs_fixed": {
        "label": "Adaptive difficulty vs fixed difficulty",
        "arm_a": "Adaptive difficulty",
        "arm_b": "Fixed difficulty",
        "note": (
            "Both arms practise the same task family; only the difficulty rule differs."
        ),
    },
    "imagery_vs_active_control": {
        "label": "Scene imagery practice vs spatial active control",
        "arm_a": "Scene imagery practice",
        "arm_b": "Spatial navigation active control",
        "note": (
            "The active control matches time and device use without scene imagery practice."
        ),
    },
}

ANALYSIS_PLAN = (
    "Primary: paired within-person difference in the primary dimension score between arms "
    "(arm A minus arm B), reported as a median difference with a fixed-seed percentile bootstrap "
    "interval. Secondary: delayed transfer score at the retention check, described separately and "
    "not pooled with practice scores. No p-value is planned and no causal claim is permitted."
)

ATTACHMENT_BOUNDARY = (
    "Attachments are chosen by the participant in the fixed planned order. A session score is the "
    "mean of that session's answered training trials in the primary dimension. Attachments do not "
    "verify adherence to the assigned preparation, randomise session content, or constitute "
    "evidence for or against an effect."
)

STOPPING_RULE = (
    "Stop at the planned number of sessions per arm. Do not stop early because an interim "
    "difference looks promising or disappointing. Stop immediately for discomfort, distress, or "
    "any safety concern, and record the reason."
)

BLINDING_NOTE = (
    "Allocation cannot be blinded: the participant knows whether preparation or adaptation was "
    "present. Expectancy should be recorded before the first session."
)


def contrast_options() -> list[dict[str, str]]:
    return [{"contrast": key, **value} for key, value in CONTRASTS.items()]


def _validate(
    contrast: str,
    primary_dimension: str,
    sessions_per_arm: int,
    retention_days: int,
) -> None:
    if contrast not in CONTRASTS:
        raise PlatformInvalid(f"contrast must be one of {sorted(CONTRASTS)}")
    if primary_dimension not in DIMENSIONS:
        raise PlatformInvalid(f"primary_dimension must be one of {list(DIMENSIONS)}")
    if sessions_per_arm < 3 or sessions_per_arm > 10:
        raise PlatformInvalid("sessions_per_arm must be between 3 and 10")
    if retention_days < 7 or retention_days > 30:
        raise PlatformInvalid("retention_days must be between 7 and 30")


def _schedule(contrast: str, sessions_per_arm: int, seed: int) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    order: list[str] = []
    for _ in range(sessions_per_arm):
        block = ["A", "B"]
        rng.shuffle(block)
        order.extend(block)
    schedule = []
    for index, arm in enumerate(order):
        schedule.append(
            {
                "session_index": index + 1,
                "arm": arm,
                "arm_label": CONTRASTS[contrast][f"arm_{arm.lower()}"],
                "planned_interval_hours": 24,
            }
        )
    return schedule


def build_plan(
    *,
    contrast: str,
    primary_dimension: str,
    sessions_per_arm: int,
    retention_days: int,
    seed: int,
) -> dict[str, Any]:
    _validate(contrast, primary_dimension, sessions_per_arm, retention_days)
    schedule = _schedule(contrast, sessions_per_arm, seed)
    total_sessions = len(schedule)
    return {
        "design": "single_participant_alternating_repeated_measures",
        "contrast": contrast,
        "contrast_label": CONTRASTS[contrast]["label"],
        "arms": {
            "A": CONTRASTS[contrast]["arm_a"],
            "B": CONTRASTS[contrast]["arm_b"],
        },
        "primary_dimension": primary_dimension,
        "sessions_per_arm": sessions_per_arm,
        "total_sessions": total_sessions,
        "retention_days": retention_days,
        "schedule": schedule,
        "analysis_plan": ANALYSIS_PLAN,
        "stopping_rule": STOPPING_RULE,
        "blinding": BLINDING_NOTE,
        "minimum_pairs_for_description": 3,
        "limitations": [
            "Design record only. This platform does not schedule or attach sessions.",
            "One participant cannot support a population-level or causal claim.",
            "Expectancy, practice, and order effects are plausible and are not removed by alternation.",
            "Delayed transfer is a single untrained check, not a validated measure of generalisation.",
            "Do not begin if the plan cannot be completed as registered; register a new plan instead.",
        ],
    }


def plan_digest(plan: dict[str, Any]) -> str:
    canonical = json.dumps(plan, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def registration_record(
    *,
    registration_id: str,
    user_id: str,
    contrast: str,
    primary_dimension: str,
    sessions_per_arm: int,
    retention_days: int,
    seed: int,
) -> dict[str, Any]:
    plan = build_plan(
        contrast=contrast,
        primary_dimension=primary_dimension,
        sessions_per_arm=sessions_per_arm,
        retention_days=retention_days,
        seed=seed,
    )
    digest = plan_digest(plan)
    return {
        "registration_id": registration_id,
        "user_id": user_id,
        "title": f"N-of-1: {plan['contrast_label']}",
        "contrast": contrast,
        "primary_dimension": primary_dimension,
        "sessions_per_arm": sessions_per_arm,
        "retention_days": retention_days,
        "seed": seed,
        "plan": plan,
        "content_digest": digest,
        "status": "registered",
        "created_at": iso(utcnow()),
        "boundary": (
            "Registered design only. No sessions are attached and no outcome is computed. "
            "This record is not evidence and must not be cited as a finding."
        ),
    }


def _percentile(values: list[float], fraction: float) -> float:
    if not values:
        raise ValueError("percentile of an empty sample")
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def paired_summary(
    plan: dict[str, Any], links: list[dict[str, Any]], *, resamples: int = 4000
) -> dict[str, Any]:
    by_slot = {int(link["slot_index"]): link for link in links}
    schedule = plan["schedule"]
    pairs = []
    for start in range(0, len(schedule), 2):
        slots = schedule[start : start + 2]
        slot_a = next((item for item in slots if item["arm"] == "A"), None)
        slot_b = next((item for item in slots if item["arm"] == "B"), None)
        if slot_a is None or slot_b is None:
            continue
        link_a = by_slot.get(slot_a["session_index"])
        link_b = by_slot.get(slot_b["session_index"])
        pairs.append(
            {
                "pair_index": start // 2 + 1,
                "slot_a": slot_a["session_index"],
                "slot_b": slot_b["session_index"],
                "session_a": link_a["session_id"] if link_a else None,
                "session_b": link_b["session_id"] if link_b else None,
                "score_a": link_a["score"] if link_a else None,
                "score_b": link_b["score"] if link_b else None,
                "difference": (
                    round(float(link_a["score"]) - float(link_b["score"]), 6)
                    if link_a and link_b
                    else None
                ),
                "complete": bool(link_a and link_b),
            }
        )
    complete = [pair["difference"] for pair in pairs if pair["difference"] is not None]
    minimum = int(plan.get("minimum_pairs_for_description", 3))
    result: dict[str, Any] = {
        "primary_dimension": plan["primary_dimension"],
        "contrast": plan["contrast"],
        "planned_sessions": len(schedule),
        "attached_sessions": len(by_slot),
        "complete_pairs": len(complete),
        "minimum_pairs_for_description": minimum,
        "pairs": pairs,
        "median_difference": None,
        "mean_difference": None,
        "bootstrap_interval": None,
        "bootstrap_resamples": 0,
        "status": "insufficient_pairs",
        "warnings": [
            "Descriptive single-person summary only; no p-value and no causal claim.",
            "Attachments are self-selected in planned order and do not prove adherence.",
            "Session score is the mean of answered training trials in the primary dimension.",
            "A session may contain trials from other dimensions; those are excluded.",
            "The interval is a fixed-seed percentile bootstrap over observed pairs, not a "
            "confirmatory interval.",
        ],
        "boundary": (
            "This summary describes the attached observations. It is not evidence of efficacy, "
            "transfer, or generalisation, and it cannot be used as a scientific finding."
        ),
    }
    if len(complete) < minimum:
        return result
    result["median_difference"] = round(float(statistics.median(complete)), 6)
    result["mean_difference"] = round(float(statistics.fmean(complete)), 6)
    rng = random.Random(int(plan.get("seed", 0)) ^ 0x5EED)
    boot = []
    for _ in range(max(200, min(int(resamples), 10000))):
        sample = [complete[rng.randrange(len(complete))] for _ in complete]
        boot.append(statistics.median(sample))
    result["bootstrap_interval"] = [
        round(_percentile(boot, 0.025), 6),
        round(_percentile(boot, 0.975), 6),
    ]
    result["bootstrap_resamples"] = len(boot)
    result["status"] = "descriptive_only"
    return result
