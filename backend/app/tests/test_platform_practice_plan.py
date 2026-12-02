"""Tests for the transparent HYPERION spacing heuristic."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.core.platform import adaptive

NOW = datetime(2026, 11, 26, 12, 0, tzinfo=timezone.utc)


def _trial(dimension: str, answered_at: datetime, score: float = 0.7) -> dict:
    return {
        "dimension": dimension,
        "score": score,
        "answered_at": answered_at.isoformat(),
    }


def test_empty_history_marks_every_dimension_new():
    plan = adaptive.practice_plan([], now=NOW)

    assert plan["policy_version"] == "spacing-v1"
    assert plan["total_answered"] == 0
    assert {item["status"] for item in plan["dimensions"]} == {"new"}
    assert plan["next_practice"]["dimension"] == "mental_rotation"
    assert plan["rest_suggested"] is False
    assert "not an optimized" in plan["note"].lower()


def test_goal_selected_overdue_dimension_is_scheduled_first():
    trials = [
        _trial("mental_rotation", NOW - timedelta(days=10)),
        _trial("mental_rotation", NOW - timedelta(days=20)),
        _trial("scene_reconstruction", NOW - timedelta(days=2)),
    ]
    sessions = [{"context": {"user_goal_dimensions": ["scene_reconstruction"]}}]

    plan = adaptive.practice_plan(trials, sessions, now=NOW)
    by_dimension = {item["dimension"]: item for item in plan["dimensions"]}

    assert plan["goal_dimensions"] == ["scene_reconstruction"]
    assert by_dimension["scene_reconstruction"]["status"] == "due"
    assert by_dimension["scene_reconstruction"]["interval_days"] == 1
    assert by_dimension["mental_rotation"]["interval_days"] == 2
    assert plan["next_practice"]["dimension"] == "scene_reconstruction"
    assert plan["next_practice"]["goal_selected"] is True


def test_spacing_intervals_expand_to_seven_days_and_today_is_rest():
    trials = [
        _trial("mental_rotation", NOW - timedelta(hours=1)),
        _trial("mental_rotation", NOW - timedelta(days=3)),
        _trial("mental_rotation", NOW - timedelta(days=8)),
        _trial("mental_rotation", NOW - timedelta(days=15)),
    ]

    plan = adaptive.practice_plan(trials, now=NOW)
    rotation = next(
        item for item in plan["dimensions"] if item["dimension"] == "mental_rotation"
    )

    assert rotation["status"] == "practised_today"
    assert rotation["interval_days"] == 7
    assert rotation["answered"] == 4
    assert plan["rest_suggested"] is True
    assert "legitimate choice" in plan["rest_note"]


def test_upcoming_dimension_exposes_next_due_after_one_day():
    trials = [_trial("scene_reconstruction", NOW - timedelta(hours=6))]

    plan = adaptive.practice_plan(trials, now=NOW)
    scene = next(
        item for item in plan["dimensions"] if item["dimension"] == "scene_reconstruction"
    )

    assert scene["status"] == "practised_today"
    assert scene["next_due_at"] is not None
    assert scene["suggested_difficulty"] >= 0.05


def test_malformed_timestamp_does_not_crash_plan():
    plan = adaptive.practice_plan(
        [{"dimension": "mental_rotation", "score": 0.5, "answered_at": "not-a-date"}],
        now=NOW,
    )
    rotation = next(
        item for item in plan["dimensions"] if item["dimension"] == "mental_rotation"
    )

    assert rotation["status"] == "new"
    assert rotation["answered"] == 1
    assert rotation["last_practised_at"] is None
