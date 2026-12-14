"""Tests for APIT randomization, assessment validation, and export."""
from __future__ import annotations

import asyncio
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.platform import store as store_module
from app.core.platform.apit import (
    CONDITIONS,
    PROTOCOL_VERSION,
    ApitConsent,
    ApitService,
    _adjusted_difference,
    _difference_ci,
    _difference_interval,
    _mean_se,
    analysis_summary,
    bundle_digest,
    canonical_analysis_plan,
    condition_for_position,
    next_adaptive_difficulty,
    protocol_public,
    sample_monitoring,
    simulate_missingness,
    simulate_recovery,
    stage_exercise,
)
from app.core.platform.contracts import ConsentIn, SessionCreate, TrainingAnswer
from app.core.platform.errors import PlatformConflict, PlatformForbidden, PlatformInvalid, PlatformNotFound
from app.core.platform.service import PlatformService
from app.core.platform.store import PlatformStore
from app.schemas.platform import (
    ApitAnalysisPlan,
    ApitAssessmentRequest,
    ApitEnrollRequest,
    ApitTrialAnswerRequest,
    ApitWithdrawRequest,
)


@pytest.fixture
async def apit():
    root = Path(__file__).resolve().parents[3] / ".pytest_tmp2" / "apit" / uuid.uuid4().hex
    root.mkdir(parents=True, exist_ok=True)
    store = PlatformStore(str(root / "apit.db"))
    await store.initialize()
    return ApitService(store)


def consent(**overrides):
    values = {
        "voluntary_participation": True,
        "local_data_processing": True,
        "withdrawal_acknowledged": True,
    }
    values.update(overrides)
    return ApitConsent(**values)


def test_baseline_adjusted_contrast_removes_measured_baseline_imbalance():
    enrollments = []
    assessments = []
    for index, (condition, baseline) in enumerate(
        [
            ("adaptive_scaffold", 0.6),
            ("adaptive_scaffold", 0.7),
            ("adaptive_scaffold", 0.8),
            ("active_control", 0.2),
            ("active_control", 0.3),
            ("active_control", 0.4),
        ]
    ):
        participant = f"adjusted{index}"
        enrollments.append(
            {
                "participant_id": participant,
                "condition": condition,
                "protocol_version": PROTOCOL_VERSION,
                "allocation_method": "sealed_block_v1",
            }
        )
        treatment = 0.1 if condition == "adaptive_scaffold" else 0.0
        transfer = 0.2 + 0.5 * baseline + treatment
        assessments.extend(
            [
                {"participant_id": participant, "stage": "baseline", "score": baseline},
                {"participant_id": participant, "stage": "transfer", "score": transfer},
            ]
        )
    summary = analysis_summary(enrollments, assessments)
    assert summary["effect_estimate"]["difference"] == pytest.approx(0.3)
    adjusted = summary["baseline_adjusted_contrast"]
    assert adjusted["difference"] == pytest.approx(0.1, abs=1e-6)
    assert adjusted["baseline_coefficient"] == pytest.approx(0.5, abs=1e-6)
    assert adjusted["n_adaptive"] == 3
    assert adjusted["n_control"] == 3
    assert adjusted["ci95"] is not None
    for arm in summary["arms"]:
        if arm["condition_id"] == "static_perception":
            assert arm["baseline_transfer_change"]["n"] == 0
            continue
        assert arm["baseline_transfer_change"]["n"] == 3
        assert arm["baseline_transfer_change"]["ci95"] is not None


def test_baseline_adjusted_contrast_is_withheld_below_three_per_arm():
    enrollments = [
        {
            "participant_id": "small-a",
            "condition": "adaptive_scaffold",
            "protocol_version": PROTOCOL_VERSION,
        },
        {
            "participant_id": "small-b",
            "condition": "active_control",
            "protocol_version": PROTOCOL_VERSION,
        },
    ]
    assessments = [
        {"participant_id": "small-a", "stage": "baseline", "score": 0.2},
        {"participant_id": "small-a", "stage": "transfer", "score": 0.4},
        {"participant_id": "small-b", "stage": "baseline", "score": 0.3},
        {"participant_id": "small-b", "stage": "transfer", "score": 0.3},
    ]
    summary = analysis_summary(enrollments, assessments)
    assert summary["baseline_adjusted_contrast"] is None


def test_protocol_is_research_infrastructure_not_a_finding():
    protocol = protocol_public()
    assert protocol["protocol_version"] == PROTOCOL_VERSION
    assert len(protocol["conditions"]) == len(CONDITIONS) == 3
    assert protocol["condition_delivery"]["implemented"] == list(CONDITIONS)
    assert "interactive_perception" in protocol["condition_delivery"]["not_offered"]
    assert protocol["protocol_version"] == "apit-v2.2"
    assert protocol["difficulty_policy"]["fixed"] == 0.5
    fixed = protocol["conditions"][0]
    assert fixed["condition_id"] == "static_perception"
    assert "hidden before the independent response" in fixed["scaffold"]
    assert protocol["retention_policy"]["minimum_delay_hours"] == 24
    assert protocol["retention_policy"]["enforcement"] == "server"
    assert protocol["stage_exercises_by_condition"]["active_control"]["supported_reconstruction"] == (
        "navigation-v1"
    )
    assert {stage["stage"] for stage in protocol["stages"]} == {
        "baseline",
        "supported_reconstruction",
        "independent_reconstruction",
        "transfer",
        "retention",
    }
    assert protocol["randomization"]["method"] == "sealed_permuted_blocks"
    assert protocol["randomization"]["order_persisted_before_block_opens"] is True
    assert "No participants" in protocol["limitations"]
    assert any("not evidence" in claim for claim in protocol["prohibited_claims"])


def test_permuted_blocks_are_balanced_and_reproducible():
    experiment = "apit-test"
    first = [condition_for_position(experiment, position) for position in range(15)]
    second = [condition_for_position(experiment, position) for position in range(15)]
    assert first == second
    for block in range(5):
        rows = [row for row in first if row[1] == block]
        assert len(rows) == 3
        assert len({row[0] for row in rows}) == 3
        assert {row[2] for row in rows} == {0, 1, 2}


async def test_enrollment_balances_five_participants_per_condition(apit):
    enrollments = []
    for index in range(15):
        result = await apit.enroll(f"p{index:02d}", consent(), expectation=(index % 7) + 1)
        enrollments.append(result)
    counts = {condition: 0 for condition in CONDITIONS}
    for result in enrollments:
        counts[result["enrollment"]["condition"]] += 1
    assert counts == {condition: 5 for condition in CONDITIONS}


async def test_duplicate_trial_slot_is_rejected(apit):
    await apit.enroll("duplicate-slot", consent(), expectation=4)
    first = await apit.store.create_apit_trial(
        trial_id="trial-a",
        participant_id="duplicate-slot",
        stage="baseline",
        exercise_id="scene-recall-v1",
        dimension="memory",
        trial_index=0,
        item={"kind": "test"},
        answer={"kind": "test"},
        assigned_at="2026-12-01T00:00:00+00:00",
    )
    second = await apit.store.create_apit_trial(
        trial_id="trial-b",
        participant_id="duplicate-slot",
        stage="baseline",
        exercise_id="scene-recall-v1",
        dimension="memory",
        trial_index=0,
        item={"kind": "test"},
        answer={"kind": "test"},
        assigned_at="2026-12-01T00:00:01+00:00",
    )
    assert first is not None
    assert second is None


async def test_new_protocol_version_starts_its_own_block(apit):
    for index, condition in enumerate(("static_perception", "adaptive_scaffold")):
        await apit.store.create_enrollment(
            participant_id=f"legacy-{index}",
            experiment_id=apit.experiment_id,
            protocol_version="apit-v2.1",
            condition=condition,
            block_index=0,
            block_position=index,
            consented_at="2026-11-01T00:00:00+00:00",
        )
    enrolled = await apit.enroll("new-version", consent(), expectation=4)
    assert enrolled["enrollment"]["protocol_version"] == PROTOCOL_VERSION
    assert enrolled["enrollment"]["block_index"] == 0
    assert enrolled["enrollment"]["block_position"] == 0
    allocation = await apit.store.get_or_create_block_allocation(
        experiment_id=apit.experiment_id,
        protocol_version=PROTOCOL_VERSION,
        block_index=0,
        proposed_order=["static_perception", "adaptive_scaffold", "active_control"],
        created_at="test",
    )
    assert enrolled["enrollment"]["condition"] == allocation[0]


async def test_enrollment_uses_a_persisted_sealed_block_order(apit):
    results = [
        await apit.enroll(f"sealed{index}", consent(), expectation=4) for index in range(3)
    ]
    enrolled = [item["enrollment"]["condition"] for item in results]
    assert sorted(enrolled) == sorted(CONDITIONS)
    assert all(
        item["enrollment"]["allocation_method"] == "sealed_block_v1" for item in results
    )
    stored = await apit.store.get_or_create_block_allocation(
        experiment_id=apit.experiment_id,
        protocol_version=PROTOCOL_VERSION,
        block_index=0,
        proposed_order=["static_perception", "adaptive_scaffold", "active_control"],
        created_at="test",
    )
    assert stored == enrolled
    bundle = await apit.export()
    assert bundle["block_allocations"][0]["order"] == enrolled
    assert {row["allocation_method"] for row in bundle["enrollments"]} == {"sealed_block_v1"}


async def test_condition_changes_practice_exercise_and_difficulty(apit):
    results = []
    for index in range(3):
        results.append(await apit.enroll(f"c{index}", consent(), expectation=4))
    by_condition = {item["enrollment"]["condition"]: item for item in results}
    static_id = by_condition["static_perception"]["enrollment"]["participant_id"]
    adaptive_id = by_condition["adaptive_scaffold"]["enrollment"]["participant_id"]
    control_id = by_condition["active_control"]["enrollment"]["participant_id"]

    static = await apit.start_trial(static_id, "supported_reconstruction")
    assert static["exercise_id"] == "scene-recall-v1"
    assert static["difficulty"] == pytest.approx(0.5)
    assert static["item"]["condition"] == "static_perception"
    assert static["scaffold_visible"] is True

    independent = await apit.start_trial(static_id, "independent_reconstruction")
    assert independent["scaffold_visible"] is False

    adaptive = await apit.start_trial(adaptive_id, "supported_reconstruction")
    assert adaptive["exercise_id"] == "scene-recall-v1"
    assert adaptive["difficulty"] == pytest.approx(0.4)
    assert adaptive["item"]["condition"] == "adaptive_scaffold"

    adaptive_baseline = await apit.start_trial(adaptive_id, "baseline")
    assert adaptive_baseline["difficulty"] == pytest.approx(0.5)

    control = await apit.start_trial(control_id, "supported_reconstruction")
    assert control["exercise_id"] == "navigation-v1"
    assert control["item"]["task"] == "navigation"

    assert stage_exercise("baseline", "active_control") == "scene-recall-v1"
    assert stage_exercise("transfer", "active_control") == "sequence-order-v1"
    assert next_adaptive_difficulty(
        [
            {
                "status": "answered",
                "exercise_id": "scene-recall-v1",
                "score": 1.0,
                "answered_at": "2026-01-01T00:00:00+00:00",
            },
            {
                "status": "answered",
                "exercise_id": "scene-recall-v1",
                "score": 0.0,
                "answered_at": "2026-01-01T00:01:00+00:00",
            },
        ]
    ) == pytest.approx(0.4)


async def test_adaptive_start_ignores_baseline_scores(apit):
    results = [
        await apit.enroll(f"baseline-adaptive{index}", consent(), expectation=4)
        for index in range(3)
    ]
    adaptive_id = next(
        item["enrollment"]["participant_id"]
        for item in results
        if item["enrollment"]["condition"] == "adaptive_scaffold"
    )
    for _ in range(3):
        trial = await apit.start_trial(adaptive_id, "baseline")
        assert trial["difficulty"] == pytest.approx(0.5)
        await apit.answer_trial(adaptive_id, trial["trial_id"], {}, confidence=0.5)
    await apit.complete_stage(adaptive_id, "baseline")
    supported = await apit.start_trial(adaptive_id, "supported_reconstruction")
    assert supported["difficulty"] == pytest.approx(0.4)


def test_float_dust_standard_error_does_not_explode_interval():
    adaptive = [0.8, 0.8, 0.5]
    control = [0.4, 0.4, 0.3]
    interval, method, degenerate = _difference_interval(
        adaptive, control, seed=20261125
    )
    assert interval is not None
    assert not degenerate
    assert method == "percentile bootstrap (studentized fallback)"
    assert -1.0 <= interval[0] <= interval[1] <= 1.0
    assert interval[0] <= 0.3333 <= interval[1]


def test_recovery_excludes_degenerate_intervals_from_interval_rates(monkeypatch):
    def fake_summary(enrollments, assessments):
        return {
            "effect_estimate": {
                "difference": 0.5,
                "ci95": [0.5, 0.5],
                "interval_note": "Degenerate interval",
            },
            "baseline_adjusted_contrast": None,
        }

    monkeypatch.setattr("app.core.platform.apit.analysis_summary", fake_summary)
    result = simulate_recovery(replicates=10, n_per_arm=3)
    assert result["estimable"] == 10
    assert result["degenerate_intervals"] == 10
    assert result["ci_estimable"] == 0
    assert result["ci_covers_zero_rate"] is None
    assert result["mean_ci_width"] is None


def test_missingness_excludes_degenerate_intervals_from_coverage(monkeypatch):
    def fake_summary(enrollments, assessments):
        return {
            "effect_estimate": {
                "difference": 0.5,
                "ci95": [0.5, 0.5],
                "interval_note": "Degenerate interval",
            },
            "baseline_adjusted_contrast": None,
        }

    monkeypatch.setattr("app.core.platform.apit.analysis_summary", fake_summary)
    result = simulate_missingness(replicates=10, n_per_arm=3, dropout=0.2)
    assert result["eligible_replicates"] == 10
    assert result["degenerate_intervals"] == 10
    assert result["ci_eligible_replicates"] == 0
    assert result["ci_covers_true_effect_rate"] is None
    assert result["ci_covers_zero_rate"] is None


def test_mean_se_treats_float_dust_as_zero():
    assert _mean_se([0.8, 0.8, 0.8]) == 0.0
    assert _mean_se([0.4, 0.4, 0.4]) == 0.0


def test_adjusted_float_dust_interval_stays_bounded():
    rows = [
        (0.2, 0.7, 0),
        (0.4, 0.9, 0),
        (0.6, 0.8, 0),
        (0.2, 0.5, 1),
        (0.4, 0.7, 1),
        (0.6, 0.9, 1),
    ]
    adjusted = _adjusted_difference(rows, seed=20261125)
    assert adjusted is not None
    interval = adjusted["ci95"]
    assert interval is not None
    assert -1.0 <= interval[0] <= interval[1] <= 1.0
    assert adjusted["interval_method"] in {
        "studentized bootstrap-t",
        "percentile bootstrap (studentized fallback)",
    }


def test_constant_decimal_arms_get_a_degenerate_note():
    summary = analysis_summary(
        [
            {"participant_id": f"p{i}", "condition": "adaptive_scaffold", "protocol_version": PROTOCOL_VERSION}
            for i in range(3)
        ]
        + [
            {"participant_id": f"c{i}", "condition": "active_control", "protocol_version": PROTOCOL_VERSION}
            for i in range(3)
        ],
        [
            {"participant_id": f"p{i}", "stage": "transfer", "score": 0.8}
            for i in range(3)
        ]
        + [
            {"participant_id": f"c{i}", "stage": "transfer", "score": 0.4}
            for i in range(3)
        ],
    )
    effect = summary["effect_estimate"]
    assert effect["ci95"] == [0.4, 0.4]
    assert effect["interval_method"] == "degenerate (no bootstrap)"
    assert "zero within-arm variability" in effect["interval_note"]


def test_tied_bootstrap_fallback_reports_percentile_method():
    interval, method, degenerate = _difference_interval(
        [0.75, 0.75, 0.5], [0.5, 0.5, 0.5], seed=20261125
    )
    assert interval == [0.0, 0.25]
    assert method == "percentile bootstrap (studentized fallback)"
    assert not degenerate


def test_degenerate_adjusted_interval_is_labelled():
    rows = [
        (0.0, 0.0, 0),
        (1.0, 1.0, 0),
        (0.0, 1.0, 1),
        (1.0, 2.0, 1),
    ]
    adjusted = _adjusted_difference(rows)
    assert adjusted is not None
    assert adjusted["ci95"] == [1.0, 1.0]
    assert "residual variance is zero" in adjusted["interval_note"]


def test_degenerate_paired_change_interval_is_labelled():
    enrollments = [
        {"participant_id": f"p{i}", "condition": "adaptive_scaffold", "protocol_version": PROTOCOL_VERSION}
        for i in range(3)
    ]
    assessments = []
    for i in range(3):
        assessments.append({"participant_id": f"p{i}", "stage": "baseline", "score": 0.2})
        assessments.append({"participant_id": f"p{i}", "stage": "transfer", "score": 0.7})
    summary = analysis_summary(enrollments, assessments)
    arm = next(
        row for row in summary["arms"] if row["condition_id"] == "adaptive_scaffold"
    )
    paired = arm["baseline_transfer_change"]
    assert paired["ci95"] == [0.5, 0.5]
    assert "every paired change is identical" in paired["interval_note"]


def test_degenerate_effect_interval_is_labelled():
    enrollments = [
        {"participant_id": f"p{i}", "condition": "adaptive_scaffold", "protocol_version": PROTOCOL_VERSION}
        for i in range(3)
    ] + [
        {"participant_id": f"c{i}", "condition": "active_control", "protocol_version": PROTOCOL_VERSION}
        for i in range(3)
    ]
    assessments = [
        {"participant_id": f"p{i}", "stage": "transfer", "score": 1.0}
        for i in range(3)
    ] + [
        {"participant_id": f"c{i}", "stage": "transfer", "score": 0.0}
        for i in range(3)
    ]
    effect = analysis_summary(enrollments, assessments)["effect_estimate"]
    assert effect["ci95"] == [1.0, 1.0]
    assert "zero within-arm variability" in effect["interval_note"]


def test_adaptive_staircase_moves_and_clamps():
    def answered(score, minute):
        return {
            "status": "answered",
            "exercise_id": "scene-recall-v1",
            "score": score,
            "answered_at": f"2026-01-01T00:{minute:02d}:00+00:00",
        }

    assert next_adaptive_difficulty([answered(1.0, 0)]) == pytest.approx(0.55)
    assert next_adaptive_difficulty([answered(1.0, 0), answered(1.0, 1)]) == pytest.approx(0.7)
    assert next_adaptive_difficulty(
        [answered(1.0, minute) for minute in range(5)]
    ) == pytest.approx(0.8)
    assert next_adaptive_difficulty([answered(0.0, 0)]) == pytest.approx(0.25)
    assert next_adaptive_difficulty(
        [answered(0.0, minute) for minute in range(5)]
    ) == pytest.approx(0.2)
    assert next_adaptive_difficulty(
        [answered(1.0, 0), answered(0.0, 1)]
    ) == pytest.approx(0.4)


async def test_duplicate_enrollment_and_incomplete_consent_are_rejected(apit):
    await apit.enroll("p1", consent(), expectation=4)
    with pytest.raises(PlatformConflict):
        await apit.enroll("p1", consent(), expectation=4)
    with pytest.raises(PlatformForbidden):
        await apit.enroll("p2", consent(voluntary_participation=False), expectation=4)


async def test_enrollment_rejects_padded_participant_id(apit):
    with pytest.raises(PlatformInvalid):
        await apit.enroll("  padded  ", consent(), expectation=4)
    with pytest.raises(PlatformNotFound):
        await apit.start_trial("  padded  ", "baseline")


async def test_withdrawal_does_not_reuse_a_block_slot(apit):
    enrolled = [await apit.enroll(f"slot-{index}", consent(), expectation=4) for index in range(3)]
    positions = {
        (item["enrollment"]["block_index"], item["enrollment"]["block_position"])
        for item in enrolled
    }
    assert len(positions) == 3
    await apit.withdraw("slot-1", "slot-1")
    replacement = await apit.enroll("slot-3", consent(), expectation=4)
    new_position = (
        replacement["enrollment"]["block_index"],
        replacement["enrollment"]["block_position"],
    )
    assert new_position not in positions


async def test_expectancy_is_recorded_before_assignment(apit):
    result = await apit.enroll("expectant", consent(), expectation=7)
    assert result["enrollment"]["expectancy"] == 7
    assert result["enrollment"]["expectancy_prompt_version"] == "expectancy-v1"
    stored = await apit.store.get_enrollment("expectant")
    assert stored["expectancy"] == 7
    with pytest.raises(PlatformInvalid):
        await apit.enroll("too-low", consent(), expectation=0)
    with pytest.raises(PlatformInvalid):
        await apit.enroll("too-high", consent(), expectation=8)
    with pytest.raises(PlatformInvalid):
        await apit.enroll("missing", consent())


async def test_assessment_validation_and_summary(apit):
    enrolled = await apit.enroll("p3", consent(), expectation=4)
    with pytest.raises(PlatformInvalid):
        await apit.record_assessment("p3", stage="nope", exercise_id="scene-recall-v1", score=0.5)
    with pytest.raises(PlatformInvalid):
        await apit.record_assessment("p3", stage="baseline", exercise_id="scene-recall-v1", score=1.5)
    with pytest.raises(PlatformInvalid):
        await apit.record_assessment(
            "p3", stage="transfer", exercise_id="scene-recall-v1", score=0.5
        )
    with pytest.raises(PlatformInvalid, match="baseline stage must use scene-recall-v1"):
        await apit.record_assessment(
            "p3", stage="baseline", exercise_id="navigation-v1", score=0.5
        )
    with pytest.raises(PlatformInvalid, match="unknown exercise"):
        await apit.record_assessment(
            "p3", stage="baseline", exercise_id="not-an-exercise", score=0.5
        )
    with pytest.raises(PlatformInvalid, match="confidence"):
        await apit.record_assessment(
            "p3", stage="baseline", exercise_id="scene-recall-v1", score=0.5, confidence=1.5
        )
    with pytest.raises(PlatformNotFound):
        await apit.record_assessment("nobody", stage="baseline", exercise_id="scene-recall-v1", score=0.5)

    baseline = await apit.record_assessment(
        "p3", stage="baseline", exercise_id="scene-recall-v1", score=0.4, confidence=0.5
    )
    assert baseline["dimension"] == "scene_reconstruction"
    with pytest.raises(PlatformConflict, match="already recorded"):
        await apit.record_assessment(
            "p3", stage="baseline", exercise_id="scene-recall-v1", score=0.9
        )
    await apit.record_assessment(
        "p3", stage="transfer", exercise_id="sequence-order-v1", score=0.6
    )
    summary = await apit.participant_summary("p3")
    assert summary["condition"] == enrolled["enrollment"]["condition"]
    assert summary["missing_stages"] == [
        "supported_reconstruction",
        "independent_reconstruction",
        "retention",
    ]
    transfer = next(row for row in summary["stages"] if row["stage"] == "transfer")
    assert transfer["held_out"] is True
    assert transfer["mean_score"] == pytest.approx(0.6)
    assert "cannot establish" in summary["interpretation"]


async def test_server_scored_trial_runner_records_transfer_assessment(apit):
    await apit.enroll("p5", consent(), expectation=4)
    for index in range(3):
        trial = await apit.start_trial("p5", "transfer")
        assert "answer" not in trial
        assert trial["exercise_id"] == "sequence-order-v1"
        assert trial["trial_index"] == index
        result = await apit.answer_trial(
            "p5",
            trial["trial_id"],
            {"sequence": trial["item"]["sequence"]},
            confidence=0.8,
        )
        assert result["score"] == pytest.approx(1.0)
        assert "answer" not in result
    with pytest.raises(PlatformConflict):
        await apit.start_trial("p5", "transfer")
    assessment = await apit.complete_stage("p5", "transfer")
    assert assessment["score"] == pytest.approx(1.0)
    assert assessment["metadata"]["source"] == "apit_trial_runner"
    assert len(assessment["metadata"]["trial_ids"]) == 3
    with pytest.raises(PlatformConflict):
        await apit.complete_stage("p5", "transfer")
    summary = await apit.participant_summary("p5")
    transfer = next(row for row in summary["stages"] if row["stage"] == "transfer")
    assert transfer["assessments"] == 1
    assert transfer["mean_score"] == pytest.approx(1.0)


async def test_enroll_rejects_a_different_experiment(apit):
    service = ApitService(apit.store, experiment_id="experiment-one")
    with pytest.raises(PlatformInvalid):
        await service.enroll(
            "wrong-experiment",
            consent(),
            experiment_id="experiment-two",
            expectation=4,
        )
    assert await apit.store.get_enrollment("wrong-experiment") is None


def test_apit_trial_answer_bounds_response_size():
    ApitTrialAnswerRequest(response={"objects": [{"object": "lamp", "attribute": "red"}]})
    with pytest.raises(ValidationError):
        ApitTrialAnswerRequest(response={"objects": "x" * 600})
    with pytest.raises(ValidationError):
        ApitTrialAnswerRequest(response={"objects": [{"object": "x"} for _ in range(65)]})
    with pytest.raises(ValidationError):
        ApitTrialAnswerRequest(response={"a": {"b": {"c": {"d": {"e": {"f": 1}}}}}})
    with pytest.raises(ValidationError):
        ApitTrialAnswerRequest(response={"objects": [{"object": "x" * 500} for _ in range(20)]})
    with pytest.raises(ValidationError):
        ApitAssessmentRequest(
            stage="baseline",
            exercise_id="scene-recall-v1",
            score=0.5,
            metadata={"note": "x" * 9000},
        )


async def test_apit_pseudonym_is_globally_unique_across_experiments(apit):
    first = ApitService(apit.store, experiment_id="unique-experiment-one")
    second = ApitService(apit.store, experiment_id="unique-experiment-two")
    await first.enroll("global-pseudonym", consent(), expectation=4)
    with pytest.raises(PlatformConflict, match="globally unique"):
        await second.enroll("global-pseudonym", consent(), expectation=4)
    assert await second.store.get_experiment_enrollment(
        "unique-experiment-two", "global-pseudonym"
    ) is None


async def test_apit_participant_is_scoped_to_its_experiment(apit):
    first = ApitService(apit.store, experiment_id="experiment-one")
    second = ApitService(apit.store, experiment_id="experiment-two")
    await first.enroll("scoped-participant", consent(), expectation=4)
    with pytest.raises(PlatformNotFound):
        await second.record_assessment(
            "scoped-participant",
            stage="baseline",
            exercise_id="scene-recall-v1",
            score=0.5,
        )
    with pytest.raises(PlatformNotFound):
        await second.start_trial("scoped-participant", "baseline")
    with pytest.raises(PlatformNotFound):
        await second.participant_summary("scoped-participant")
    with pytest.raises(PlatformNotFound):
        await second.withdraw("scoped-participant", "scoped-participant")
    assert await apit.store.withdraw_apit_participant(
        "scoped-participant",
        datetime.now(timezone.utc).isoformat(),
        experiment_id="experiment-two",
    ) is None
    summary = await first.participant_summary("scoped-participant")
    assert summary["participant_id"] == "scoped-participant"


async def test_active_control_navigation_trial_has_no_scene_scaffold(apit, monkeypatch):
    monkeypatch.setattr(
        "app.core.platform.apit.sealed_block_order",
        lambda: ["active_control", "static_perception", "adaptive_scaffold"],
    )
    await apit.enroll("control-scaffold", consent(), expectation=4)
    trial = await apit.start_trial("control-scaffold", "supported_reconstruction")
    assert trial["condition"] == "active_control"
    assert trial["exercise_id"] == "navigation-v1"
    assert trial["scaffold_visible"] is False


async def test_active_control_can_complete_its_practice_stages(apit, monkeypatch):
    monkeypatch.setattr(
        "app.core.platform.apit.sealed_block_order",
        lambda: ["active_control", "static_perception", "adaptive_scaffold"],
    )
    await apit.enroll("control-complete", consent(), expectation=4)
    for stage in ("supported_reconstruction", "independent_reconstruction"):
        for _ in range(3):
            trial = await apit.start_trial("control-complete", stage)
            assert trial["exercise_id"] == "navigation-v1"
            await apit.answer_trial(
                "control-complete",
                trial["trial_id"],
                {"cell": [0, 0]},
                confidence=0.5,
            )
        result = await apit.complete_stage("control-complete", stage)
        assert result["exercise_id"] == "navigation-v1"
        assert result["stage"] == stage
        assert result["metadata"]["origin"] == "trial_runner"
    manual = ApitService(apit.store, experiment_id="manual-control")
    await manual.enroll("control-manual", consent(), expectation=4)
    with pytest.raises(PlatformInvalid, match="navigation-v1"):
        await manual.record_assessment(
            "control-manual",
            stage="supported_reconstruction",
            exercise_id="scene-recall-v1",
            score=0.5,
        )
    direct = await manual.record_assessment(
        "control-manual",
        stage="supported_reconstruction",
        exercise_id="navigation-v1",
        score=0.5,
    )
    assert direct["dimension"] == "spatial_navigation"
    assert direct["metadata"]["origin"] == "manual"
    forged = await manual.record_assessment(
        "control-manual",
        stage="independent_reconstruction",
        exercise_id="navigation-v1",
        score=0.5,
        metadata={"origin": "trial_runner"},
    )
    assert forged["metadata"]["origin"] == "manual"


async def test_active_control_can_complete_the_full_protocol(apit, monkeypatch):
    monkeypatch.setattr(
        "app.core.platform.apit.sealed_block_order",
        lambda: ["active_control", "static_perception", "adaptive_scaffold"],
    )
    now = datetime.now(timezone.utc)
    await apit.enroll("control-full", consent(), expectation=4)
    for stage in (
        "baseline",
        "supported_reconstruction",
        "independent_reconstruction",
        "transfer",
    ):
        for _ in range(3):
            trial = await apit.start_trial("control-full", stage)
            payload = (
                {"sequence": trial["item"]["sequence"]}
                if trial["exercise_id"] == "sequence-order-v1"
                else (
                    {"cell": [0, 0]}
                    if trial["exercise_id"] == "navigation-v1"
                    else {"objects": [{"object": "lantern", "attribute": "brass"}]}
                )
            )
            await apit.answer_trial(
                "control-full", trial["trial_id"], payload, confidence=0.5
            )
        await apit.complete_stage("control-full", stage)

    later = ApitService(apit.store, clock=lambda: now + timedelta(hours=25))
    for _ in range(3):
        trial = await later.start_trial("control-full", "retention")
        await later.answer_trial(
            "control-full",
            trial["trial_id"],
            {"objects": [{"object": "lantern", "attribute": "brass"}]},
            confidence=0.5,
        )
    await later.complete_stage("control-full", "retention")

    summary = await apit.analysis()
    arm = next(
        item for item in summary["arms"] if item["condition_id"] == "active_control"
    )
    assert arm["complete"] == 1
    assert arm["retention_n"] == 1


async def test_enroll_rejects_boolean_expectation(apit):
    with pytest.raises(PlatformInvalid, match="expectation"):
        await apit.enroll("bool-expectation", consent(), expectation=True)
    assert ApitEnrollRequest.model_validate(
        {
            "participant_id": "schema-bool",
            "expectation": 4,
            "consent": {
                "voluntary_participation": True,
                "local_data_processing": True,
                "withdrawal_acknowledged": True,
            },
        }
    ).expectation == 4
    with pytest.raises(ValidationError):
        ApitEnrollRequest.model_validate(
            {
                "participant_id": "schema-bool",
                "expectation": True,
                "consent": {
                    "voluntary_participation": True,
                    "local_data_processing": True,
                    "withdrawal_acknowledged": True,
                },
            }
        )


async def test_trial_answer_is_frozen_after_stage_assessment(apit):
    await apit.enroll("frozen-stage", consent(), expectation=4)
    trial = await apit.start_trial("frozen-stage", "baseline")
    await apit.record_assessment(
        "frozen-stage",
        stage="baseline",
        exercise_id="scene-recall-v1",
        score=0.5,
    )
    with pytest.raises(PlatformConflict, match="frozen"):
        await apit.answer_trial("frozen-stage", trial["trial_id"], {})
    stored = await apit.store.get_apit_trial(trial["trial_id"])
    assert stored["status"] == "assigned"
    accepted = await apit.store.answer_apit_trial(
        trial["trial_id"],
        participant_id="frozen-stage",
        stage="baseline",
        response={},
        score=0.0,
        correct=False,
        confidence=None,
        answered_at=datetime.now(timezone.utc).isoformat(),
    )
    assert accepted is False
    stored = await apit.store.get_apit_trial(trial["trial_id"])
    assert stored["status"] == "assigned"


def test_withdraw_confirmation_accepts_full_enrollment_pseudonym():
    participant = "p" * 100
    assert ApitWithdrawRequest(confirmation=participant).confirmation == participant
    with pytest.raises(ValidationError):
        ApitWithdrawRequest(confirmation="p" * 101)


async def test_trial_answer_rejects_invalid_direct_payloads(apit):
    await apit.enroll("direct-payload", consent(), expectation=4)
    trial = await apit.start_trial("direct-payload", "baseline")
    with pytest.raises(PlatformInvalid):
        await apit.answer_trial("direct-payload", trial["trial_id"], [])
    with pytest.raises(PlatformInvalid):
        await apit.answer_trial("direct-payload", trial["trial_id"], {}, confidence=1.5)
    with pytest.raises(PlatformInvalid):
        await apit.answer_trial("direct-payload", trial["trial_id"], {}, confidence=True)
    stored = await apit.store.get_apit_trial(trial["trial_id"])
    assert stored["status"] == "assigned"


def test_training_answer_rejects_boolean_confidence_and_latency():
    with pytest.raises(ValidationError):
        TrainingAnswer(trial_id="trial-bool", answer={}, confidence=True)
    with pytest.raises(ValidationError):
        TrainingAnswer(trial_id="trial-bool", answer={}, confidence=5, latency_ms=True)


def test_api_schemas_reject_boolean_score_and_confidence():
    with pytest.raises(ValidationError):
        ApitAssessmentRequest(
            stage="baseline",
            exercise_id="scene-recall-v1",
            score=True,
        )
    with pytest.raises(ValidationError):
        ApitTrialAnswerRequest(response={}, confidence=True)
    assert ApitAssessmentRequest(
        stage="baseline", exercise_id="scene-recall-v1", score=1
    ).score == 1.0


def test_analysis_plan_schema_rejects_boolean_looks():
    base = {
        "primary_contrast": "adaptive_scaffold vs active_control",
        "primary_stage": "transfer",
        "secondary_outcomes": ["scene_reconstruction"],
        "missing_data": "No imputation.",
        "multiplicity": "One primary contrast.",
        "exclusions": "None.",
    }
    with pytest.raises(ValidationError):
        ApitAnalysisPlan(**base, planned_sample_per_arm=True)
    with pytest.raises(ValidationError):
        ApitAnalysisPlan(**base, planned_sample_per_arm=12, interim_looks=[True])
    assert ApitAnalysisPlan(
        **base, planned_sample_per_arm=12, interim_looks=[6]
    ).interim_looks == [6]


async def test_assessment_rejects_boolean_score_and_unbounded_metadata(apit):
    await apit.enroll("assessment-validation", consent(), expectation=4)
    with pytest.raises(PlatformInvalid, match="score"):
        await apit.record_assessment(
            "assessment-validation",
            stage="baseline",
            exercise_id="scene-recall-v1",
            score=True,
        )
    with pytest.raises(PlatformInvalid, match="metadata"):
        await apit.record_assessment(
            "assessment-validation",
            stage="baseline",
            exercise_id="scene-recall-v1",
            score=0.8,
            metadata={"note": "x" * 600},
        )
    assert await apit._stage_assessment("assessment-validation", "baseline") is None


async def test_deleting_a_participant_preserves_the_allocation_slot(apit):
    first = await apit.enroll("deleted-slot", consent(), expectation=4)
    first_enrollment = first["enrollment"]
    await apit.store.delete_apit_participant("deleted-slot")
    withdrawals = await apit.store.list_apit_withdrawals(apit.experiment_id)
    assert [
        (row["block_index"], row["block_position"]) for row in withdrawals
    ] == [(first_enrollment["block_index"], first_enrollment["block_position"])]
    second = await apit.enroll("replacement-slot", consent(), expectation=4)
    second_enrollment = second["enrollment"]
    assert (
        second_enrollment["block_index"],
        second_enrollment["block_position"],
    ) != (
        first_enrollment["block_index"],
        first_enrollment["block_position"],
    )


async def test_trial_answer_is_scoped_to_the_service_experiment(apit):
    first = ApitService(apit.store, experiment_id="answer-experiment-one")
    second = ApitService(apit.store, experiment_id="answer-experiment-two")
    await first.enroll("answer-scope", consent(), expectation=4)
    trial = await first.start_trial("answer-scope", "baseline")
    with pytest.raises(PlatformNotFound):
        await second.answer_trial("answer-scope", trial["trial_id"], {})
    with pytest.raises(PlatformNotFound):
        await second.complete_stage("answer-scope", "baseline")
    assert await first.store.get_apit_trial(trial["trial_id"]) is not None


async def test_export_includes_trial_rows_csv_and_linked_session(apit):
    await apit.enroll("p6", consent(), expectation=4)
    for _ in range(3):
        trial = await apit.start_trial("p6", "transfer")
        await apit.answer_trial(
            "p6",
            trial["trial_id"],
            {"sequence": trial["item"]["sequence"]},
            confidence=0.7,
        )
    platform = PlatformService(apit.store)
    session = await platform.create_session(
        SessionCreate(
            user_id="p6",
            workflow_id="imagination_training",
            goal="Link an APIT assessment to a platform session",
            consent=ConsentIn(
                local_processing=True,
                non_clinical_acknowledgement=True,
                stop_control_acknowledgement=True,
            ),
            seed=7,
        )
    )
    session_id = session["session"]["session_id"]
    await apit.record_assessment(
        "p6",
        stage="transfer",
        exercise_id="sequence-order-v1",
        score=0.6,
        confidence=0.7,
        session_id=f"  {session_id}  ",
    )

    bundle = await apit.export()
    assert bundle["confidence_scale"] == "proportion_0_1"
    assert any("0 to 1" in note for note in bundle["analysis_notes"])
    assert len(bundle["trials"]) == 3
    assert all("answer" not in row for row in bundle["trials"])
    assert bundle["trials"][0]["stage"] == "transfer"
    assert bundle["trials"][0]["difficulty"] is not None
    assert len(bundle["linked_sessions"]) == 1
    linked = bundle["linked_sessions"][0]
    assert linked["session_id"] == session_id
    assert linked["link_provenance"] == "operator_entered_unverified"
    assert linked["verified_participant_link"] is False
    assert linked["workflow_id"] == "imagination_training"
    assert linked["phase"] == "baseline"
    assert linked["status"] == "active"
    assert linked["completed_at"] is None
    assert [row["status"] for row in linked["retention_checks"]] == ["scheduled"]
    assert linked["retention_checks"][0]["objective_score"] is None
    manifest = await apit.export_manifest()
    assert manifest["counts"]["trials"] == 3
    assert manifest["counts"]["linked_sessions"] == 1

    csv_export = await apit.export_trials_csv()
    assert csv_export["row_count"] == 3
    assert csv_export["filename"] == "imagina-apit-trials.csv"
    assert "Confidence is 0-1" in csv_export["note"]
    lines = csv_export["content"].strip().splitlines()
    assert lines[0].startswith("experiment_id,participant_id,protocol_version,condition")
    assert "answer" not in lines[0].split(",")
    assert len(lines) == 4
    assert "sequence-order-v1" in lines[1]


async def test_trial_session_link_is_enforced_derived_and_exported(apit):
    platform = PlatformService(apit.store)

    def session_payload(user: str, goal: str) -> SessionCreate:
        return SessionCreate(
            user_id=user,
            workflow_id="imagination_training",
            goal=goal,
            consent=ConsentIn(
                local_processing=True,
                non_clinical_acknowledgement=True,
                stop_control_acknowledgement=True,
            ),
            seed=11,
        )

    first = (await platform.create_session(session_payload("linked-p", "First")))["session"]
    second = (await platform.create_session(session_payload("linked-p", "Second")))["session"]
    await apit.enroll("linked-p", consent(), expectation=4)

    with pytest.raises(PlatformNotFound, match="unknown platform session"):
        await apit.start_trial("linked-p", "transfer", "ps_missing")
    with pytest.raises(PlatformInvalid, match="letters, digits"):
        await apit.start_trial("linked-p", "transfer", "not a session")

    trials = []
    for index in range(3):
        trial = await apit.start_trial("linked-p", "transfer", first["session_id"])
        assert trial["session_id"] == first["session_id"]
        if index == 0:
            with pytest.raises(PlatformConflict, match="different session"):
                await apit.start_trial("linked-p", "transfer", second["session_id"])
        await apit.answer_trial(
            "linked-p",
            trial["trial_id"],
            {"sequence": trial["item"]["sequence"]},
            confidence=0.8,
        )
        trials.append(trial)

    result = await apit.complete_stage("linked-p", "transfer")
    assert result["session_id"] == first["session_id"]
    bundle = await apit.export()
    assert {row["session_id"] for row in bundle["trials"]} == {first["session_id"]}
    assert [row["session_id"] for row in bundle["linked_sessions"]] == [first["session_id"]]
    assert bundle["linked_sessions"][0]["retention_checks"]
    csv_export = await apit.export_trials_csv()
    assert "session_id" in csv_export["content"].splitlines()[0].split(",")
    assert first["session_id"] in csv_export["content"]


async def test_retention_requires_elapsed_delay_and_anchor(apit):
    now = datetime.now(timezone.utc)
    service = ApitService(apit.store, clock=lambda: now)
    await service.enroll("retention-p", consent(), expectation=4)

    with pytest.raises(PlatformConflict, match="independent reconstruction"):
        await service.start_trial("retention-p", "retention")

    condition = (await service._enrollment("retention-p"))["condition"]
    await service.record_assessment(
        "retention-p",
        stage="independent_reconstruction",
        exercise_id=stage_exercise("independent_reconstruction", condition),
        score=0.6,
    )
    with pytest.raises(PlatformConflict, match="retention opens at"):
        await service.start_trial("retention-p", "retention")
    with pytest.raises(PlatformConflict, match="retention opens at"):
        await service.record_assessment(
            "retention-p",
            stage="retention",
            exercise_id="scene-recall-v1",
            score=0.6,
        )

    later = ApitService(apit.store, clock=lambda: now + timedelta(hours=25))
    trial = await later.start_trial("retention-p", "retention")
    assert trial["stage"] == "retention"
    assert trial["exercise_id"] == "scene-recall-v1"


async def test_analysis_plan_locks_protocol_and_is_exported(apit):
    protocol = protocol_public()
    plan = {
        "primary_contrast": "adaptive_scaffold vs active_control",
        "primary_stage": "transfer",
        "secondary_outcomes": ["retention", "confidence-accuracy calibration"],
        "missing_data": "Report stage coverage; do not impute a completed stage.",
        "multiplicity": "No p-values; report intervals and label exploratory contrasts.",
        "exclusions": "No post-enrollment exclusions; report all withdrawals.",
        "planned_sample_per_arm": 12,
        "interim_looks": [3, 6, 9],
    }
    result = await apit.register_analysis(
        plan,
        "locked before data",
        protocol["protocol_version"],
        protocol["protocol_digest"],
    )
    assert result["registration"]["protocol_digest"] == protocol["protocol_digest"]
    assert result["analysis_plan"]["primary_stage"] == "transfer"
    assert len(result["registration"]["plan_digest"]) == 64

    with pytest.raises(PlatformConflict):
        await apit.register_analysis(plan, protocol_version=protocol["protocol_version"])

    with pytest.raises(PlatformConflict):
        await apit.register_analysis(
            plan,
            protocol_version="apit-v1",
            protocol_digest_value=protocol["protocol_digest"],
        )

    bundle = await apit.export()
    assert len(bundle["registrations"]) == 1
    assert bundle["registrations"][0]["analysis_plan"]["primary_contrast"] == (
        "adaptive_scaffold vs active_control"
    )
    summary = await apit.analysis()
    assert summary["analysis_registration"]["registered"] is True
    assert summary["analysis_registration"]["plan_digest"] == result["registration"]["plan_digest"]
    assert summary["analysis_registration"]["planned_sample_per_arm"] == 12
    assert summary["analysis_registration"]["interim_looks"] == [3, 6, 9]
    assert summary["sample_monitoring"]["status"] == "planned"
    assert summary["sample_monitoring"]["maturity"] == "pre_interim"
    assert summary["sample_monitoring"]["next_look"] == 3
    assert summary["sample_monitoring"]["complete_per_arm"] == {
        "adaptive_scaffold": 0,
        "active_control": 0,
    }
    assert summary["data_quality"]["protocol_versions"] == []
    assert summary["data_quality"]["mixed_protocol_versions"] is False


async def test_analysis_flags_registration_after_data_collection(apit):
    protocol = protocol_public()
    await apit.enroll("late-registration", consent(), expectation=4)
    await apit.record_assessment(
        "late-registration", stage="baseline", exercise_id="scene-recall-v1", score=0.5
    )
    plan = {
        "primary_contrast": "adaptive_scaffold vs active_control",
        "primary_stage": "transfer",
        "secondary_outcomes": ["retention"],
        "missing_data": "Report stage coverage.",
        "multiplicity": "No p-values.",
        "exclusions": "No post-enrollment exclusions.",
    }
    await apit.register_analysis(
        plan,
        "registered after one baseline",
        protocol["protocol_version"],
        protocol["protocol_digest"],
    )
    summary = await apit.analysis(protocol["protocol_version"])
    registration = summary["analysis_registration"]
    assert registration["registered_before_data"] is False
    assert registration["first_data_at"] is not None
    assert "postdates data collection" in registration["timing_warning"]


def test_analysis_plan_rejects_wrong_contrast():
    with pytest.raises(PlatformInvalid):
        canonical_analysis_plan(
            {
                "primary_contrast": "static_perception vs active_control",
                "primary_stage": "transfer",
                "secondary_outcomes": ["retention"],
                "missing_data": "report coverage",
                "multiplicity": "none",
                "exclusions": "none",
            }
        )


def test_sample_monitoring_reports_position_without_stopping_authority():
    arms = [
        {"condition_id": "static_perception", "complete": 9},
        {"condition_id": "adaptive_scaffold", "complete": 3},
        {"condition_id": "active_control", "complete": 4},
    ]
    plan = {"planned_sample_per_arm": 6, "interim_looks": [3]}
    interim = sample_monitoring(arms, plan)
    assert interim["minimum_complete_primary_arm"] == 3
    assert interim["looks_crossed"] == [3]
    assert interim["maturity"] == "interim"
    assert "does not implement alpha spending" in interim["note"]

    final = sample_monitoring(
        [{**arm, "complete": 6} for arm in arms], {**plan, "interim_looks": [3, 5]}
    )
    assert final["maturity"] == "planned_final_reached"
    assert final["looks_crossed"] == [3, 5]
    assert final["next_look"] is None

    unplanned = sample_monitoring(arms, None)
    assert unplanned["maturity"] == "unplanned"
    assert unplanned["status"] == "no_planned_sample"


def test_analysis_plan_rejects_invalid_interim_looks():
    base = {
        "primary_contrast": "adaptive_scaffold vs active_control",
        "primary_stage": "transfer",
        "secondary_outcomes": ["retention"],
        "missing_data": "report coverage",
        "multiplicity": "none",
        "exclusions": "none",
    }
    for looks in ([3, 3], [6, 3], [12], [0], ["3"]):
        with pytest.raises(PlatformInvalid):
            canonical_analysis_plan({**base, "planned_sample_per_arm": 12, "interim_looks": looks})
    with pytest.raises(PlatformInvalid):
        canonical_analysis_plan({**base, "interim_looks": [3]})
    with pytest.raises(PlatformInvalid):
        canonical_analysis_plan(
            {**base, "planned_sample_per_arm": 12, "interim_looks": [1, 2, 3, 4, 5, 6]}
        )


async def test_export_digest_is_stable_and_manifest_matches(apit):
    await apit.enroll("digest-p", consent(), expectation=4)
    await apit.record_assessment(
        "digest-p", stage="baseline", exercise_id="scene-recall-v1", score=0.5
    )
    first = await apit.export()
    second = await apit.export()
    assert len(first["export_digest"]) == 64
    assert first["export_digest"] == second["export_digest"] == bundle_digest(first)

    tampered = {**first, "assessments": [*first["assessments"], {"stage": "transfer", "score": 1.0}]}
    assert bundle_digest(tampered) != first["export_digest"]

    manifest = await apit.export_manifest()
    assert manifest["export_digest"] == first["export_digest"]
    assert manifest["protocol_digest"] == first["protocol"]["protocol_digest"]
    assert manifest["counts"] == {
        "enrollments": 1,
        "assessments": 1,
        "trials": 0,
        "withdrawals": 0,
        "linked_sessions": 0,
        "registrations": 0,
    }
    assert manifest["algorithm"].startswith("sha256")


async def test_export_is_analysis_ready_and_contains_no_names(apit):
    await apit.enroll("p4", consent(), expectation=4)
    await apit.record_assessment(
        "p4", stage="baseline", exercise_id="scene-recall-v1", score=0.5
    )
    bundle = await apit.export()
    assert bundle["schema_version"] == "imagina-apit-export-v1"
    assert bundle["protocol"]["protocol_version"] == PROTOCOL_VERSION
    assert bundle["enrollments"][0]["participant_id"] == "p4"
    assert bundle["enrollments"][0]["expectancy"] == 4
    assert bundle["enrollments"][0]["expectancy_prompt_version"] == "expectancy-v1"
    assert bundle["assessments"][0]["stage"] == "baseline"
    assert "email" not in str(bundle).lower()
    assert any("null" in note for note in bundle["analysis_notes"])


async def test_analysis_can_filter_to_one_protocol_version(apit):
    await apit.enroll("current", consent(), expectation=4)
    await apit.store.create_enrollment(
        participant_id="legacy",
        experiment_id=apit.experiment_id,
        protocol_version="apit-v2",
        condition="active_control",
        block_index=99,
        block_position=0,
        consented_at="2026-11-01T00:00:00+00:00",
    )
    everything = await apit.analysis()
    assert everything["data_quality"]["mixed_protocol_versions"] is True
    assert everything["filtered_protocol_version"] is None

    current = await apit.analysis(PROTOCOL_VERSION)
    assert current["filtered_protocol_version"] == PROTOCOL_VERSION
    assert current["data_quality"]["mixed_protocol_versions"] is False
    assert current["data_quality"]["protocol_versions"] == [PROTOCOL_VERSION]
    assert sum(arm["enrolled"] for arm in current["arms"]) == 1

    legacy = await apit.analysis("apit-v2")
    assert legacy["data_quality"]["protocol_versions"] == ["apit-v2"]
    assert sum(arm["enrolled"] for arm in legacy["arms"]) == 1

    missing = await apit.analysis("apit-v0")
    assert sum(arm["enrolled"] for arm in missing["arms"]) == 0


def test_simulated_recovery_null_coverage_and_positive_signal():
    null = simulate_recovery(effect=0.0, n_per_arm=10, replicates=30, seed=7)
    assert null["simulated"] is True
    assert null["estimable"] == 30
    assert abs(null["bias"]) < 0.1
    assert null["ci_covers_zero_rate"] is not None
    assert null["ci_covers_zero_rate"] >= 0.8
    null_interval = null["ci_covers_zero_ci95"]
    assert null_interval is not None
    assert 0.0 <= null_interval[0] <= null["ci_covers_zero_rate"] <= null_interval[1] <= 1.0
    assert null["adjusted_estimable"] > 0
    assert null["adjusted_ci_covers_zero_rate"] >= 0.8
    adjusted_interval = null["adjusted_ci_covers_zero_ci95"]
    assert adjusted_interval is not None
    assert (
        0.0
        <= adjusted_interval[0]
        <= null["adjusted_ci_covers_zero_rate"]
        <= adjusted_interval[1]
        <= 1.0
    )

    positive = simulate_recovery(effect=0.35, n_per_arm=10, replicates=30, seed=7)
    assert positive["mean_estimate"] == pytest.approx(0.35, abs=0.1)
    assert positive["bias"] == pytest.approx(0.0, abs=0.1)
    assert positive["ci_excludes_zero_rate"] >= 0.6
    detection_interval = positive["ci_excludes_zero_ci95"]
    assert detection_interval is not None
    assert (
        0.0
        <= detection_interval[0]
        <= positive["ci_excludes_zero_rate"]
        <= detection_interval[1]
        <= 1.0
    )
    assert positive["adjusted_ci_excludes_zero_rate"] >= 0.6
    assert positive["warning"].startswith("Pipeline sanity check")


def test_simulated_missingness_reports_completion_bias_and_coverage():
    mcar = simulate_missingness(
        effect=0.35,
        n_per_arm=10,
        replicates=20,
        dropout=0.2,
        mechanism="mcar",
        seed=7,
    )
    assert mcar["simulated"] is True
    assert mcar["mechanism"] == "mcar"
    assert 0.6 <= mcar["completion_rate"] <= 0.95
    assert mcar["realized_effect"] is not None
    assert mcar["bias"] == pytest.approx(0.0, abs=0.05)
    assert mcar["ci_covers_true_effect_rate"] >= 0.6
    assert mcar["ci_covers_true_effect_ci95"] is not None
    assert mcar["coverage_target"] == "true_effect"
    assert mcar["bias_target"] == "realized_effect"
    assert mcar["adjusted_bias"] == pytest.approx(
        mcar["adjusted_mean_estimate"] - mcar["realized_effect"], abs=1e-3
    )
    assert "not" in mcar["warning"].lower()

    mar = simulate_missingness(
        effect=0.35,
        n_per_arm=10,
        replicates=20,
        dropout=0.2,
        mechanism="mar",
        seed=7,
    )
    assert mar["mechanism"] == "mar"
    assert mar["completion_rate"] < 1.0
    assert mar["adjusted_mean_estimate"] is not None
    assert mar["adjusted_ci_covers_true_effect_rate"] is not None


def test_simulated_missingness_rejects_out_of_range_inputs():
    with pytest.raises(PlatformInvalid):
        simulate_missingness(effect=1.5)
    with pytest.raises(PlatformInvalid):
        simulate_missingness(n_per_arm=2)
    with pytest.raises(PlatformInvalid):
        simulate_missingness(replicates=5)
    with pytest.raises(PlatformInvalid):
        simulate_missingness(dropout=0.9)
    with pytest.raises(PlatformInvalid):
        simulate_missingness(mechanism="not-a-mechanism")


async def test_delete_all_data_removes_apit_trials_and_assessments():
    root = Path(__file__).resolve().parents[3] / ".pytest_tmp2" / "erase" / uuid.uuid4().hex
    root.mkdir(parents=True, exist_ok=True)
    store = PlatformStore(str(root / "erase.db"))
    await store.initialize()
    when = datetime.now(timezone.utc).isoformat()
    participant = "erase-participant"
    enrolled = await store.create_block_enrollment(
        participant_id=participant,
        experiment_id="erase-experiment",
        protocol_version=PROTOCOL_VERSION,
        block_size=3,
        order_factory=lambda _: [
            "adaptive_scaffold",
            "active_control",
            "static_perception",
        ],
        consented_at=when,
        expectation=None,
    )
    assert enrolled is not None
    assert await store.add_apit_assessment(
        assessment_id="erase-assessment",
        participant_id=participant,
        stage="baseline",
        exercise_id="rotation",
        dimension="mental_rotation",
        score=0.5,
        confidence=0.5,
        session_id=None,
        metadata={},
        recorded_at=when,
    ) is not None
    assert await store.create_apit_trial(
        trial_id="erase-trial",
        participant_id=participant,
        stage="baseline",
        exercise_id="rotation",
        dimension="mental_rotation",
        trial_index=0,
        item={},
        answer={},
        assigned_at=when,
    ) is not None
    await store.insert_authored_preparation_protocol(
        {
            "protocol_id": "erase-protocol",
            "digest": "erase-digest",
            "content_class": "user_authored",
            "title": "Erase protocol",
            "protocol_json": "{}",
            "created_at": when,
        }
    )
    await store.create_preparation_authorization(
        {
            "authorization_id": "erase-authorization",
            "protocol_id": "erase-protocol",
            "protocol_version": "v1",
            "protocol_digest": "erase-digest",
            "decision": "approved",
            "scope": "local_research",
            "rationale": "erase test",
            "authorized_by": "erase-reviewer",
            "review_ids": [],
            "attestation": True,
            "decided_at": when,
            "recorded_at": when,
        }
    )
    before = await store.data_counts()
    assert before["apit_trials"] == 1
    assert before["apit_assessments"] == 1
    assert before["apit_enrollments"] == 1
    assert before["apit_block_allocations"] == 1
    assert before["authored_protocols"] == 1
    assert before["preparation_authorizations"] == 1

    await store.delete_all_data()

    after = await store.data_counts()
    assert after["apit_trials"] == 0
    assert after["apit_assessments"] == 0
    assert after["apit_enrollments"] == 0
    assert after["apit_block_allocations"] == 0
    assert after["authored_protocols"] == 0
    assert after["preparation_authorizations"] == 0
    integrity = await store.data_integrity()
    assert integrity["ok"] is True
    assert integrity["issues"] == []


async def test_delete_all_data_rolls_back_when_counting_fails(monkeypatch):
    root = Path(__file__).resolve().parents[3] / ".pytest_tmp2" / "erase" / uuid.uuid4().hex
    root.mkdir(parents=True, exist_ok=True)
    store = PlatformStore(str(root / "rollback.db"))
    await store.initialize()
    await store.create_session(
        user_id="rollback-user",
        workflow_id="guided_preparation",
        goal="rollback",
        phase="intake",
        consent={},
        context={},
        world=None,
        protocol_id=None,
        scenario_id=None,
        followup_due_at=None,
    )

    async def fail_counts(db):
        raise RuntimeError("injected count failure")

    monkeypatch.setattr(store_module, "_table_counts", fail_counts)
    with pytest.raises(RuntimeError, match="injected count failure"):
        await store.delete_all_data()
    monkeypatch.undo()

    assert (await store.data_counts())["sessions"] == 1


async def test_delete_user_data_rolls_back_earlier_deletes():
    root = Path(__file__).resolve().parents[3] / ".pytest_tmp2" / "erase" / uuid.uuid4().hex
    root.mkdir(parents=True, exist_ok=True)
    store = PlatformStore(str(root / "user-rollback.db"))
    await store.initialize()
    when = datetime.now(timezone.utc).isoformat()
    user = "rollback-pseudonym"
    await store.create_session(
        user_id=user,
        workflow_id="guided_preparation",
        goal="rollback",
        phase="intake",
        consent={},
        context={},
        world=None,
        protocol_id=None,
        scenario_id=None,
        followup_due_at=None,
    )
    await store.create_protocol_review(
        {
            "review_id": "rollback-review",
            "protocol_id": "protocol-that-does-not-exist",
            "protocol_version": "v1",
            "protocol_digest": "rollback-digest",
            "reviewer_id": user,
            "reviewer_role": "research_reviewer",
            "decision": "approved_with_scope",
            "scope": "local_research",
            "conditions": "[]",
            "conflicts": "[]",
            "reviewed_at": when,
            "recorded_at": when,
        }
    )
    await store.create_preparation_authorization(
        {
            "authorization_id": "rollback-authorization",
            "protocol_id": "protocol-that-does-not-exist",
            "protocol_version": "v1",
            "protocol_digest": "rollback-digest",
            "decision": "approved",
            "scope": "local_research",
            "rationale": "rollback test",
            "authorized_by": user,
            "review_ids": ["rollback-review"],
            "attestation": True,
            "decided_at": when,
            "recorded_at": when,
        }
    )
    db = await store._connect()
    await db.execute(
        """CREATE TRIGGER abort_session_delete BEFORE DELETE ON platform_sessions
           BEGIN SELECT RAISE(ABORT, 'injected session delete'); END"""
    )
    await db.commit()
    await db.close()

    with pytest.raises(sqlite3.IntegrityError, match="injected session delete"):
        await store.delete_user_data(user)

    counts = await store.data_counts()
    assert counts["sessions"] == 1
    assert counts["protocol_reviews"] == 1
    assert counts["preparation_authorizations"] == 1


async def test_delete_user_data_nulls_apit_session_provenance():
    root = Path(__file__).resolve().parents[3] / ".pytest_tmp2" / "erase" / uuid.uuid4().hex
    root.mkdir(parents=True, exist_ok=True)
    store = PlatformStore(str(root / "erase-apit-link.db"))
    await store.initialize()
    when = datetime.now(timezone.utc).isoformat()
    session = await store.create_session(
        user_id="erase-session-owner",
        workflow_id="guided_preparation",
        goal="erase linked APIT provenance",
        phase="intake",
        consent={},
        context={},
        world=None,
        protocol_id=None,
        scenario_id=None,
        followup_due_at=None,
    )
    session_id = session["session_id"]
    await store.create_block_enrollment(
        participant_id="erase-apit-pseudonym",
        experiment_id="erase-experiment",
        protocol_version="apit-v2.2",
        block_size=3,
        order_factory=lambda _index: [
            "static_perception",
            "adaptive_scaffold",
            "active_control",
        ],
        consented_at=when,
        expectation=4,
    )
    await store.add_apit_assessment(
        assessment_id="erase-linked-assessment",
        participant_id="erase-apit-pseudonym",
        stage="baseline",
        exercise_id="scene-recall-v1",
        dimension="scene_reconstruction",
        score=0.5,
        confidence=0.5,
        session_id=session_id,
        metadata={},
        recorded_at=when,
    )
    await store.create_apit_trial(
        trial_id="erase-linked-trial",
        participant_id="erase-apit-pseudonym",
        stage="baseline",
        exercise_id="scene-recall-v1",
        dimension="scene_reconstruction",
        trial_index=1,
        item={},
        answer={},
        assigned_at=when,
        session_id=session_id,
    )

    await store.delete_user_data("erase-session-owner")

    assessments = await store.list_apit_assessments("erase-apit-pseudonym")
    assert len(assessments) == 1
    assert assessments[0]["session_id"] is None
    db = await store._connect()
    try:
        cursor = await db.execute(
            "SELECT session_id FROM platform_apit_trials WHERE trial_id = ?",
            ("erase-linked-trial",),
        )
        row = await cursor.fetchone()
    finally:
        await db.close()
    assert row is not None and row["session_id"] is None


async def test_delete_user_data_removes_attributed_authorization():
    root = Path(__file__).resolve().parents[3] / ".pytest_tmp2" / "erase" / uuid.uuid4().hex
    root.mkdir(parents=True, exist_ok=True)
    store = PlatformStore(str(root / "erase-user.db"))
    await store.initialize()
    when = datetime.now(timezone.utc).isoformat()
    await store.create_preparation_authorization(
        {
            "authorization_id": "attributed-authorization",
            "protocol_id": "protocol-that-does-not-exist",
            "protocol_version": "v1",
            "protocol_digest": "attributed-digest",
            "decision": "approved",
            "scope": "local_research",
            "rationale": "attribution test",
            "authorized_by": "erase-operator",
            "review_ids": [],
            "attestation": True,
            "decided_at": when,
            "recorded_at": when,
        }
    )

    counts = await store.delete_user_data("erase-operator")

    assert counts["preparation_authorizations"] == 1
    assert (await store.data_counts())["preparation_authorizations"] == 0


async def test_withdraw_apit_participant_overwrites_disk_marker():
    root = Path(__file__).resolve().parents[3] / ".pytest_tmp2" / "erase" / uuid.uuid4().hex
    root.mkdir(parents=True, exist_ok=True)
    store = PlatformStore(str(root / "withdraw.db"))
    await store.initialize()
    marker = "APIT-WITHDRAW-MARKER-8c4e2b71"
    created = await store.create_block_enrollment(
        participant_id=marker,
        experiment_id="withdraw-experiment",
        protocol_version="apit-v2.2",
        block_size=3,
        order_factory=lambda _: ["control", "adaptive", "guided"],
        consented_at=datetime.now(timezone.utc).isoformat(),
        expectation=None,
    )
    assert created is not None
    database = root / "withdraw.db"
    wal = Path(str(database) + "-wal")
    before = database.read_bytes() + (wal.read_bytes() if wal.exists() else b"")
    assert marker.encode("utf-8") in before

    result = await store.withdraw_apit_participant(
        marker, withdrawn_at=datetime.now(timezone.utc).isoformat()
    )
    assert result is not None and result["deleted"] is True
    after = database.read_bytes() + (wal.read_bytes() if wal.exists() else b"")
    assert marker.encode("utf-8") not in after


async def test_data_integrity_counts_all_apit_ledgers(apit):
    await apit.enroll("counted", consent(), expectation=4)
    await apit.withdraw("counted", "counted")
    integrity = await apit.store.data_integrity()
    assert integrity["counts"]["block_allocations"] == 1
    assert integrity["counts"]["withdrawals"] == 1
    assert integrity["counts"]["protocol_reviews"] == 0
    assert integrity["ok"] is True


async def test_data_integrity_flags_allocation_mismatch():
    root = Path(__file__).resolve().parents[3] / ".pytest_tmp2" / "erase" / uuid.uuid4().hex
    root.mkdir(parents=True, exist_ok=True)
    store = PlatformStore(str(root / "allocation-mismatch.db"))
    await store.initialize()
    created = await store.create_block_enrollment(
        participant_id="allocation-mismatch",
        experiment_id="mismatch-experiment",
        protocol_version="apit-v2.2",
        block_size=3,
        order_factory=lambda _: ["control", "adaptive", "guided"],
        consented_at=datetime.now(timezone.utc).isoformat(),
        expectation=None,
    )
    assert created is not None
    db = await store._connect()
    await db.execute(
        "UPDATE platform_apit_enrollments SET condition = ? WHERE participant_id = ?",
        ("guided", "allocation-mismatch"),
    )
    await db.commit()
    await db.close()

    integrity = await store.data_integrity()

    assert integrity["ok"] is False
    issue = next(
        item for item in integrity["issues"] if item["code"] == "apit_allocation_mismatch"
    )
    assert issue["count"] == 1
    assert issue["sample_ids"] == ["allocation-mismatch"]


async def test_data_integrity_accepts_legacy_derived_allocation():
    root = Path(__file__).resolve().parents[3] / ".pytest_tmp2" / "erase" / uuid.uuid4().hex
    root.mkdir(parents=True, exist_ok=True)
    store = PlatformStore(str(root / "legacy-allocation.db"))
    await store.initialize()
    when = datetime.now(timezone.utc).isoformat()
    for index, condition in enumerate(
        ("static_perception", "adaptive_scaffold", "active_control")
    ):
        await store.create_enrollment(
            participant_id=f"legacy-{index}",
            experiment_id="legacy-experiment",
            protocol_version="apit-v2.1",
            condition=condition,
            block_index=0,
            block_position=index,
            consented_at=when,
            expectation=4,
        )

    integrity = await store.data_integrity()

    assert integrity["ok"] is True
    assert integrity["issues"] == []


async def test_data_integrity_flags_invalid_allocation_order():
    root = Path(__file__).resolve().parents[3] / ".pytest_tmp2" / "erase" / uuid.uuid4().hex
    root.mkdir(parents=True, exist_ok=True)
    store = PlatformStore(str(root / "allocation-order.db"))
    await store.initialize()
    created = await store.create_block_enrollment(
        participant_id="allocation-order",
        experiment_id="order-experiment",
        protocol_version="apit-v2.2",
        block_size=3,
        order_factory=lambda _: ["control", "adaptive", "guided"],
        consented_at=datetime.now(timezone.utc).isoformat(),
        expectation=None,
    )
    assert created is not None
    db = await store._connect()
    await db.execute(
        """UPDATE platform_apit_block_allocations SET order_json = ?
           WHERE experiment_id = ? AND block_index = 0""",
        ('["control", "control", "guided"]', "order-experiment"),
    )
    await db.commit()
    await db.close()

    integrity = await store.data_integrity()

    assert integrity["ok"] is False
    issue = next(
        item for item in integrity["issues"] if item["code"] == "apit_allocation_order"
    )
    assert issue["count"] == 1
    assert issue["sample_ids"] == ["order-experiment/apit-v2.2/0"]


async def test_data_integrity_flags_withdrawal_outside_allocation():
    root = Path(__file__).resolve().parents[3] / ".pytest_tmp2" / "erase" / uuid.uuid4().hex
    root.mkdir(parents=True, exist_ok=True)
    store = PlatformStore(str(root / "withdrawal-slot.db"))
    await store.initialize()
    await store.create_block_enrollment(
        participant_id="withdrawal-slot",
        experiment_id="withdrawal-experiment",
        protocol_version="apit-v2.2",
        block_size=3,
        order_factory=lambda _: ["control", "adaptive", "guided"],
        consented_at=datetime.now(timezone.utc).isoformat(),
        expectation=None,
    )
    await store.add_apit_withdrawal(
        experiment_id="withdrawal-experiment",
        protocol_version="apit-v2.2",
        block_index=0,
        block_position=99,
        withdrawn_at=datetime.now(timezone.utc).isoformat(),
    )

    integrity = await store.data_integrity()

    assert integrity["ok"] is False
    issue = next(
        item for item in integrity["issues"] if item["code"] == "apit_withdrawal_slot"
    )
    assert issue["count"] == 1


async def test_data_integrity_flags_review_without_protocol():
    root = Path(__file__).resolve().parents[3] / ".pytest_tmp2" / "erase" / uuid.uuid4().hex
    root.mkdir(parents=True, exist_ok=True)
    store = PlatformStore(str(root / "orphan-review.db"))
    await store.initialize()
    when = datetime.now(timezone.utc).isoformat()
    await store.create_protocol_review(
        {
            "review_id": "orphan-review",
            "protocol_id": "protocol-that-does-not-exist",
            "protocol_version": "v1",
            "protocol_digest": "orphan-digest",
            "reviewer_id": "orphan-reviewer",
            "reviewer_role": "research_reviewer",
            "decision": "approved_with_scope",
            "scope": "local_research",
            "conditions": "[]",
            "conflicts": "[]",
            "reviewed_at": when,
            "recorded_at": when,
        }
    )

    integrity = await store.data_integrity()

    assert integrity["ok"] is False
    assert "orphan_protocol_reviews" in {issue["code"] for issue in integrity["issues"]}


async def test_data_integrity_flags_authorization_without_protocol():
    root = Path(__file__).resolve().parents[3] / ".pytest_tmp2" / "erase" / uuid.uuid4().hex
    root.mkdir(parents=True, exist_ok=True)
    store = PlatformStore(str(root / "orphan-auth.db"))
    await store.initialize()
    when = datetime.now(timezone.utc).isoformat()
    await store.create_preparation_authorization(
        {
            "authorization_id": "orphan-authorization",
            "protocol_id": "protocol-that-does-not-exist",
            "protocol_version": "v1",
            "protocol_digest": "orphan-digest",
            "decision": "approved",
            "scope": "local_research",
            "rationale": "orphan test",
            "authorized_by": "orphan-reviewer",
            "review_ids": [],
            "attestation": True,
            "decided_at": when,
            "recorded_at": when,
        }
    )

    integrity = await store.data_integrity()

    assert integrity["ok"] is False
    assert "orphan_preparation_authorizations" in {
        issue["code"] for issue in integrity["issues"]
    }


def test_simulated_recovery_rejects_out_of_range_inputs():
    with pytest.raises(PlatformInvalid):
        simulate_recovery(n_per_arm=2)
    with pytest.raises(PlatformInvalid):
        simulate_recovery(replicates=5)
    with pytest.raises(PlatformInvalid):
        simulate_recovery(effect=1.5)


def test_analysis_flags_mixed_protocol_versions():
    enrollments = [
        {"participant_id": "a", "condition": "adaptive_scaffold", "protocol_version": "apit-v2"},
        {"participant_id": "b", "condition": "active_control", "protocol_version": "apit-v2.1"},
    ]
    summary = analysis_summary(enrollments, [])
    assert summary["data_quality"]["protocol_versions"] == ["apit-v2", "apit-v2.1"]
    assert summary["data_quality"]["mixed_protocol_versions"] is True


def test_analysis_reports_stage_prerequisite_violations():
    enrollments = [
        {"participant_id": "p1", "condition": "adaptive_scaffold", "protocol_version": PROTOCOL_VERSION}
    ]
    summary = analysis_summary(
        enrollments,
        [{"participant_id": "p1", "stage": "transfer", "score": 0.5}],
    )
    assert summary["data_quality"]["stage_prerequisite_violations"] == 1
    assert summary["data_quality"]["stage_prerequisite_details"] == [
        {"stage": "transfer", "missing": ["independent_reconstruction"]}
    ]
    reversed_order = analysis_summary(
        enrollments,
        [
            {"participant_id": "p1", "stage": "independent_reconstruction", "score": 0.5},
            {"participant_id": "p1", "stage": "supported_reconstruction", "score": 0.5},
            {"participant_id": "p1", "stage": "baseline", "score": 0.5},
        ],
    )
    assert reversed_order["data_quality"]["stage_prerequisite_violations"] == 2
    assert reversed_order["data_quality"]["stage_prerequisite_details"] == [
        {"stage": "independent_reconstruction", "missing": ["supported_reconstruction"]},
        {"stage": "supported_reconstruction", "missing": ["baseline"]},
    ]
    ordered = analysis_summary(
        enrollments,
        [
            {"participant_id": "p1", "stage": stage, "score": 0.5}
            for stage in (
                "baseline",
                "supported_reconstruction",
                "independent_reconstruction",
                "transfer",
            )
        ],
    )
    assert ordered["data_quality"]["stage_prerequisite_violations"] == 0


def test_analysis_suppresses_effect_when_protocol_versions_are_mixed():
    enrollments = [
        {
            "participant_id": f"p{i}",
            "condition": "adaptive_scaffold",
            "protocol_version": "apit-v2.1" if i == 0 else PROTOCOL_VERSION,
        }
        for i in range(3)
    ] + [
        {"participant_id": f"c{i}", "condition": "active_control", "protocol_version": PROTOCOL_VERSION}
        for i in range(3)
    ]
    assessments = [
        {"participant_id": f"p{i}", "stage": "baseline", "score": 0.4} for i in range(3)
    ] + [
        {"participant_id": f"p{i}", "stage": "transfer", "score": 0.8} for i in range(3)
    ] + [
        {"participant_id": f"c{i}", "stage": "baseline", "score": 0.4} for i in range(3)
    ] + [
        {"participant_id": f"c{i}", "stage": "transfer", "score": 0.4} for i in range(3)
    ]
    summary = analysis_summary(enrollments, assessments)
    assert summary["eligible"] is False
    assert summary["effect_estimate"] is None
    assert summary["baseline_adjusted_contrast"] is None
    assert "more than one APIT protocol version" in summary["eligibility_reason"]
    assert summary["data_quality"]["mixed_protocol_versions"] is True


def test_analysis_suppresses_adjusted_contrast_below_three_per_primary_arm():
    enrollments = [
        {"participant_id": f"p{i}", "condition": "adaptive_scaffold", "protocol_version": PROTOCOL_VERSION}
        for i in range(2)
    ] + [
        {"participant_id": f"c{i}", "condition": "active_control", "protocol_version": PROTOCOL_VERSION}
        for i in range(2)
    ]
    assessments = [
        {"participant_id": f"p{i}", "stage": "baseline", "score": 0.3} for i in range(2)
    ] + [
        {"participant_id": f"p{i}", "stage": "transfer", "score": 0.7} for i in range(2)
    ] + [
        {"participant_id": f"c{i}", "stage": "baseline", "score": 0.3} for i in range(2)
    ] + [
        {"participant_id": f"c{i}", "stage": "transfer", "score": 0.3} for i in range(2)
    ]
    summary = analysis_summary(enrollments, assessments)
    assert summary["eligible"] is False
    assert summary["baseline_adjusted_contrast"] is None


def test_analysis_suppresses_adjusted_contrast_with_incomplete_baselines():
    enrollments = [
        {"participant_id": f"p{i}", "condition": "adaptive_scaffold"}
        for i in range(3)
    ] + [
        {"participant_id": f"c{i}", "condition": "active_control"} for i in range(3)
    ]
    assessments = [
        {"participant_id": "p0", "stage": "baseline", "score": 0.2},
        {"participant_id": "p1", "stage": "baseline", "score": 0.3},
        {"participant_id": "c0", "stage": "baseline", "score": 0.3},
        {"participant_id": "c1", "stage": "baseline", "score": 0.4},
    ] + [
        {"participant_id": f"p{i}", "stage": "transfer", "score": 0.7} for i in range(3)
    ] + [
        {"participant_id": f"c{i}", "stage": "transfer", "score": 0.3} for i in range(3)
    ]
    summary = analysis_summary(enrollments, assessments)
    assert summary["eligible"] is True
    assert summary["baseline_adjusted_contrast"] is None
    assert "three paired" in summary["baseline_adjusted_note"]


def test_analysis_suppresses_effect_below_three_per_primary_arm():
    enrollments = [
        {"participant_id": f"p{i}", "condition": "adaptive_scaffold"} for i in range(2)
    ]
    enrollments += [
        {"participant_id": f"c{i}", "condition": "active_control"} for i in range(3)
    ]
    assessments = [
        {"participant_id": f"p{i}", "stage": "transfer", "score": 0.7} for i in range(2)
    ]
    summary = analysis_summary(enrollments, assessments)
    assert summary["eligible"] is False
    assert summary["effect_estimate"] is None
    assert "Not estimated" in summary["eligibility_reason"]
    assert summary["data_quality"]["with_transfer"] == 2


def test_analysis_reports_exploratory_difference_with_three_per_arm():
    enrollments = [
        {"participant_id": f"p{i}", "condition": "adaptive_scaffold"} for i in range(3)
    ]
    enrollments += [
        {"participant_id": f"c{i}", "condition": "active_control"} for i in range(3)
    ]
    assessments = [
        {"participant_id": f"p{i}", "stage": "transfer", "score": score}
        for i, score in enumerate((0.8, 0.9, 1.0))
    ] + [
        {"participant_id": f"c{i}", "stage": "transfer", "score": score}
        for i, score in enumerate((0.4, 0.5, 0.6))
    ]
    summary = analysis_summary(enrollments, assessments)
    assert summary["eligible"] is True
    assert summary["effect_estimate"]["difference"] == pytest.approx(0.4)
    assert summary["effect_estimate"]["n_adaptive"] == 3
    assert len(summary["effect_estimate"]["ci95"]) == 2
    assert "not causal" in summary["effect_estimate"]["interpretation"]


def test_analysis_reports_baseline_and_expectancy_balance_descriptively():
    enrollments = [
        {"participant_id": "p0", "condition": "adaptive_scaffold", "expectancy": 5},
        {"participant_id": "p1", "condition": "adaptive_scaffold", "expectancy": 6},
        {"participant_id": "c0", "condition": "active_control", "expectancy": 2},
        {"participant_id": "c1", "condition": "active_control"},
    ]
    assessments = [
        {"participant_id": "p0", "stage": "baseline", "score": 0.4},
        {"participant_id": "p1", "stage": "baseline", "score": 0.6},
        {"participant_id": "c0", "stage": "baseline", "score": 0.8},
        {"participant_id": "c1", "stage": "baseline", "score": 0.6},
    ]
    summary = analysis_summary(enrollments, assessments)
    arms = {arm["condition_id"]: arm for arm in summary["arms"]}

    assert arms["adaptive_scaffold"]["baseline_mean"] == pytest.approx(0.5)
    assert arms["adaptive_scaffold"]["expectancy_mean"] == pytest.approx(5.5)
    assert arms["active_control"]["baseline_mean"] == pytest.approx(0.7)
    assert arms["active_control"]["expectancy_mean"] == pytest.approx(2.0)
    assert arms["active_control"]["expectancy_n"] == 1
    assert summary["data_quality"]["expectancy_recorded"] == 3
    assert summary["data_quality"]["expectancy_missing"] == 1
    assert any("unvalidated" in note for note in summary["notes"])


async def test_participant_withdrawal_deletes_apit_rows_and_requires_confirmation(apit):
    await apit.enroll("withdraw-me", consent(), expectation=4)
    await apit.record_assessment(
        "withdraw-me", stage="baseline", exercise_id="scene-recall-v1", score=0.5
    )
    with pytest.raises(PlatformForbidden):
        await apit.withdraw("withdraw-me", "wrong")
    result = await apit.withdraw("withdraw-me", "withdraw-me")
    assert result["deleted"] == {"enrollment": 1, "assessments": 1, "trials": 0}
    assert result["deleted"]["enrollment"] == 1
    assert "sessions" in result["note"]
    with pytest.raises(PlatformNotFound):
        await apit.participant_summary("withdraw-me")
    summary = await apit.analysis()
    assert summary["data_quality"]["withdrawn"] == 1
    assert "allocation slots remain" in summary["data_quality"]["withdrawal_note"]
    bundle = await apit.export()
    assert len(bundle["withdrawals"]) == 1
    withdrawal = bundle["withdrawals"][0]
    assert withdrawal["protocol_version"] == PROTOCOL_VERSION
    assert withdrawal["block_index"] == 0
    assert withdrawal["block_position"] == 0
    assert result["withdrawn_at"] == withdrawal["withdrawn_at"]
    manifest = await apit.export_manifest()
    assert manifest["counts"]["withdrawals"] == 1


async def test_concurrent_enrollment_assigns_distinct_block_positions(apit):
    first, second = await asyncio.gather(
        apit.enroll("race-a", consent(), expectation=4),
        apit.enroll("race-b", consent(), expectation=4),
    )
    positions = sorted(
        [first["enrollment"]["block_position"], second["enrollment"]["block_position"]]
    )
    assert positions == [0, 1]
    conditions = {
        first["enrollment"]["condition"],
        second["enrollment"]["condition"],
    }
    assert len(conditions) == 2


async def test_concurrent_withdrawal_records_one_tombstone(apit):
    await apit.enroll("withdraw-race", consent(), expectation=4)
    results = await asyncio.gather(
        apit.withdraw("withdraw-race", "withdraw-race"),
        apit.withdraw("withdraw-race", "withdraw-race"),
        return_exceptions=True,
    )
    assert sum(isinstance(item, PlatformNotFound) for item in results) == 1
    assert await apit.store.count_apit_withdrawals(apit.experiment_id) == 1


async def test_concurrent_assessment_records_one_stage_result(apit):
    await apit.enroll("assess-race", consent(), expectation=4)
    results = await asyncio.gather(
        apit.record_assessment(
            "assess-race", stage="baseline", exercise_id="scene-recall-v1", score=0.5
        ),
        apit.record_assessment(
            "assess-race", stage="baseline", exercise_id="scene-recall-v1", score=0.7
        ),
        return_exceptions=True,
    )
    assert sum(isinstance(item, PlatformConflict) for item in results) == 1
    assessments = await apit.store.list_apit_assessments("assess-race")
    assert len([item for item in assessments if item["stage"] == "baseline"]) == 1


async def test_concurrent_trial_start_returns_one_open_trial(apit):
    await apit.enroll("trial-race", consent(), expectation=4)
    first, second = await asyncio.gather(
        apit.start_trial("trial-race", "baseline"),
        apit.start_trial("trial-race", "baseline"),
    )
    assert first["trial_id"] == second["trial_id"]
    trials = await apit.store.list_apit_trials("trial-race", "baseline")
    assert len(trials) == 1


async def test_concurrent_trial_answer_keeps_one_scored_response(apit):
    await apit.enroll("answer-race", consent(), expectation=4)
    trial = await apit.start_trial("answer-race", "baseline")
    response = {"objects": [{"object": "chair", "attribute": "weathered"}]}
    results = await asyncio.gather(
        apit.answer_trial("answer-race", trial["trial_id"], response, confidence=0.4),
        apit.answer_trial("answer-race", trial["trial_id"], response, confidence=0.9),
        return_exceptions=True,
    )
    assert sum(isinstance(item, PlatformConflict) for item in results) == 1
    stored = await apit.store.get_apit_trial(trial["trial_id"])
    assert stored["status"] == "answered"


async def test_trial_csv_neutralizes_formula_in_participant_id(apit):
    await apit.enroll("=SUM(1,1)", consent(), expectation=4)
    await apit.start_trial("=SUM(1,1)", "baseline")
    export = await apit.export_trials_csv()
    assert "'=SUM(1,1)" in export["content"]
    assert "\n=SUM(1,1)" not in export["content"]


def test_sample_monitoring_does_not_credit_a_missing_primary_arm():
    arms = [{"condition_id": "adaptive_scaffold", "complete": 8}]
    result = sample_monitoring(arms, {"planned_sample_per_arm": 6, "interim_looks": [3]})
    assert result["minimum_complete_primary_arm"] == 0
    assert result["maturity"] == "pre_interim"
    assert result["looks_crossed"] == []


def test_sample_monitoring_uses_full_protocol_completion():
    arms = [
        {
            "condition_id": "adaptive_scaffold",
            "complete": 1,
            "complete_full_protocol": 0,
        },
        {
            "condition_id": "active_control",
            "complete": 2,
            "complete_full_protocol": 1,
        },
    ]
    result = sample_monitoring(
        arms, {"planned_sample_per_arm": 6, "interim_looks": [1, 3]}
    )
    assert result["complete_per_arm"] == {
        "adaptive_scaffold": 1,
        "active_control": 2,
    }
    assert result["complete_full_protocol_per_arm"] == {
        "adaptive_scaffold": 0,
        "active_control": 1,
    }
    assert result["minimum_complete_primary_arm"] == 0
    assert result["maturity"] == "pre_interim"


async def test_concurrent_analysis_registration_creates_one_record(apit):
    plan = {
        "primary_contrast": "adaptive_scaffold vs active_control",
        "primary_stage": "transfer",
        "secondary_outcomes": ["retention"],
        "missing_data": "report coverage",
        "multiplicity": "none",
        "exclusions": "none",
    }
    results = await asyncio.gather(
        apit.register_analysis(plan),
        apit.register_analysis(plan),
        return_exceptions=True,
    )
    assert sum(1 for result in results if isinstance(result, dict)) == 1
    assert sum(1 for result in results if isinstance(result, PlatformConflict)) == 1
    assert len(await apit.registrations()) == 1


async def test_mixed_protocol_analysis_does_not_attach_a_single_version_plan(apit):
    plan = {
        "primary_contrast": "adaptive_scaffold vs active_control",
        "primary_stage": "transfer",
        "secondary_outcomes": ["retention"],
        "missing_data": "report coverage",
        "multiplicity": "none",
        "exclusions": "none",
    }
    await apit.enroll("current", consent(), expectation=4)
    await apit.register_analysis(plan)
    await apit.store.create_enrollment(
        participant_id="legacy",
        experiment_id=apit.experiment_id,
        protocol_version="apit-v2",
        condition="active_control",
        block_index=99,
        block_position=0,
        consented_at="2026-11-01T00:00:00+00:00",
    )
    pooled = await apit.analysis()
    assert pooled["data_quality"]["mixed_protocol_versions"] is True
    assert pooled["analysis_registration"]["registered"] is False
    assert pooled["sample_monitoring"]["status"] == "no_planned_sample"
    current = await apit.analysis(PROTOCOL_VERSION)
    assert current["analysis_registration"]["registered"] is True


def test_difference_interval_controls_null_rejection():
    generator = __import__("random").Random(20261204)
    rejections = 0
    replicates = 200
    for replicate in range(replicates):
        arms = []
        for _ in range(2):
            arms.append(
                [
                    min(1.0, max(0.0, generator.gauss(0.55, 0.15) + generator.gauss(0.0, 0.18)))
                    for _ in range(10)
                ]
            )
        interval = _difference_ci(arms[0], arms[1], seed=replicate)
        assert interval is not None
        if interval[0] > 0.0 or interval[1] < 0.0:
            rejections += 1
    assert rejections / replicates <= 0.08


def test_adjusted_interval_controls_null_rejection():
    generator = __import__("random").Random(20261205)
    rejections = 0
    replicates = 100
    for replicate in range(replicates):
        rows = []
        for arm in (0, 1):
            for _ in range(8):
                baseline = min(1.0, max(0.0, generator.gauss(0.55, 0.15)))
                transfer = min(1.0, max(0.0, baseline + generator.gauss(0.0, 0.18)))
                rows.append((baseline, transfer, arm))
        result = _adjusted_difference(rows, seed=replicate)
        assert result is not None and result["ci95"] is not None
        if result["ci95"][0] > 0.0 or result["ci95"][1] < 0.0:
            rejections += 1
    assert rejections / replicates <= 0.07
