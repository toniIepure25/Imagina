"""Tests for APIT randomization, assessment validation, and export."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.core.platform.apit import (
    CONDITIONS,
    PROTOCOL_VERSION,
    ApitConsent,
    ApitService,
    analysis_summary,
    bundle_digest,
    canonical_analysis_plan,
    condition_for_position,
    next_adaptive_difficulty,
    protocol_public,
    sample_monitoring,
    simulate_recovery,
    stage_exercise,
)
from app.core.platform.contracts import ConsentIn, SessionCreate
from app.core.platform.errors import PlatformConflict, PlatformForbidden, PlatformInvalid, PlatformNotFound
from app.core.platform.service import PlatformService
from app.core.platform.store import PlatformStore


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


async def test_duplicate_enrollment_and_incomplete_consent_are_rejected(apit):
    await apit.enroll("p1", consent(), expectation=4)
    with pytest.raises(PlatformConflict):
        await apit.enroll("p1", consent(), expectation=4)
    with pytest.raises(PlatformForbidden):
        await apit.enroll("p2", consent(voluntary_participation=False), expectation=4)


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
    with pytest.raises(PlatformNotFound):
        await apit.record_assessment("nobody", stage="baseline", exercise_id="scene-recall-v1", score=0.5)

    baseline = await apit.record_assessment(
        "p3", stage="baseline", exercise_id="scene-recall-v1", score=0.4, confidence=0.5
    )
    assert baseline["dimension"] == "scene_reconstruction"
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
        session_id=session_id,
    )

    bundle = await apit.export()
    assert len(bundle["trials"]) == 3
    assert all("answer" not in row for row in bundle["trials"])
    assert bundle["trials"][0]["stage"] == "transfer"
    assert bundle["trials"][0]["difficulty"] is not None
    assert len(bundle["linked_sessions"]) == 1
    linked = bundle["linked_sessions"][0]
    assert linked["session_id"] == session_id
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

    await service.record_assessment(
        "retention-p",
        stage="independent_reconstruction",
        exercise_id="scene-recall-v1",
        score=0.6,
    )
    with pytest.raises(PlatformConflict, match="retention opens at"):
        await service.start_trial("retention-p", "retention")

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


def test_simulated_recovery_recovers_null_and_positive_effects():
    null = simulate_recovery(effect=0.0, n_per_arm=10, replicates=30, seed=7)
    assert null["simulated"] is True
    assert null["estimable"] == 30
    assert abs(null["bias"]) < 0.1
    assert null["coverage95"] is not None and null["coverage95"] >= 0.8

    positive = simulate_recovery(effect=0.35, n_per_arm=10, replicates=30, seed=7)
    assert positive["mean_estimate"] == pytest.approx(0.35, abs=0.1)
    assert positive["bias"] == pytest.approx(0.0, abs=0.1)
    assert positive["warning"].startswith("Pipeline sanity check")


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
