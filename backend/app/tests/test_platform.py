"""Tests for the unified IMAGINA platform (HYPERION, EIDOLON, HYPNOS, and orchestration)."""
from __future__ import annotations

import asyncio
import base64
import csv
import io
import json
import sqlite3
import subprocess
import sys
import uuid
from pathlib import Path

import aiosqlite
import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api import platform as platform_api
from app.core.platform import adaptive, eidolon, hypnos, phase_contrast, signing, world_diff
from app.core.platform.contracts import (
    ConsentIn,
    ObservationIn,
    PhaseAdvance,
    ReflectionIn,
    SensorReplayIn,
    SessionCreate,
    TrainingAnswer,
)
from app.core.platform.errors import (
    CapabilityDisabled,
    PlatformConflict,
    PlatformError,
    PlatformForbidden,
    PlatformInvalid,
    PlatformNotFound,
)
from app.core.platform.sensor_quality import assess_replay_windows
from app.core.platform.service import PlatformService, integrity_digest
from app.core.platform.store import PlatformStore
from app.core.platform.tasks import EXERCISES, EXERCISES_BY_ID, generate_item, score_item
from app.storage.migration_runner import current_version, run_migrations


def _response_for(exercise_id: str, answer: dict) -> dict:
    if exercise_id == "rotation-v1":
        return {"relation": answer["relation"]}
    if exercise_id == "navigation-v1":
        return {"cell": answer["cell"]}
    if exercise_id == "scene-recall-v1":
        return {"objects": answer["objects"]}
    if exercise_id == "source-attribution-v1":
        return {"source": answer["source"]}
    if exercise_id == "sequence-order-v1":
        return {"sequence": answer["sequence"]}
    if exercise_id == "fold-v1":
        return {"choice": answer["choice"]}
    if exercise_id == "assembly-v1":
        return {"choice": answer["choice"]}
    raise AssertionError(exercise_id)


def _consent() -> ConsentIn:
    return ConsentIn(
        local_processing=True,
        non_clinical_acknowledgement=True,
        stop_control_acknowledgement=True,
    )


@pytest.fixture
async def platform():
    root = Path(__file__).resolve().parents[3] / ".pytest_tmp2" / "platform" / uuid.uuid4().hex
    root.mkdir(parents=True, exist_ok=True)
    service = PlatformService(PlatformStore(str(root / "platform.db")))
    await service.store.initialize()
    return service


async def _create(service: PlatformService, workflow: str = "public_speaking_rehearsal") -> dict:
    return await service.create_session(
        SessionCreate(
            user_id="pilot-user",
            workflow_id=workflow,
            goal="Rehearse a project update for a small audience",
            consent=_consent(),
            seed=1234,
        )
    )


async def test_rehearsal_difficulty_controls_stage_scaffolding(platform):
    snapshot = await platform.create_session(
        SessionCreate(
            user_id="pilot-user",
            workflow_id="public_speaking_rehearsal",
            goal="Rehearse a project update",
            consent=_consent(),
            experience={"rehearsal_difficulty": "challenging"},
            seed=1234,
        )
    )
    assert snapshot["experience"]["rehearsal_difficulty"] == "challenging"
    assert snapshot["experience"]["scaffolding"]["objective_visible"] is False
    assert "not a validated difficulty manipulation" in snapshot["experience"]["scaffolding"]["support_note"]
    standard = await _create(platform)
    assert standard["experience"]["rehearsal_difficulty"] == "standard"
    assert standard["experience"]["scaffolding"]["objective_visible"] is True
    with pytest.raises(PlatformInvalid):
        await platform.create_session(
            SessionCreate(
                user_id="pilot-user",
                workflow_id="public_speaking_rehearsal",
                goal="Rehearse a project update",
                consent=_consent(),
                experience={"rehearsal_difficulty": "extreme"},
                seed=1234,
            )
        )


async def _answer_open_trial(service: PlatformService, session_id: str, correct: bool = True) -> dict:
    snapshot = await service.snapshot(session_id)
    trial = snapshot["open_trial"]
    stored = await service.store.get_trial(trial["trial_id"])
    answer = stored["answer"]
    if not correct:
        if stored["exercise_id"] == "rotation-v1":
            answer = {"relation": "mirrored" if answer["relation"] == "rotated" else "rotated"}
        elif stored["exercise_id"] == "navigation-v1":
            answer = {"cell": [4, 4] if answer["cell"] != [4, 4] else [0, 0]}
        elif stored["exercise_id"] == "source-attribution-v1":
            answer = {"source": "new" if answer["source"] == "seen" else "seen"}
        elif stored["exercise_id"] == "scene-recall-v1":
            answer = {"objects": []}
        else:
            answer = {"sequence": []}
    return await service.answer_trial(
        session_id,
        TrainingAnswer(
            trial_id=trial["trial_id"],
            answer=_response_for(stored["exercise_id"], answer),
            confidence=7,
            latency_ms=2100,
        ),
    )


# ------------------------------------------------------------------ generators
async def test_v025_migration_creates_platform_tables():
    root = Path(__file__).resolve().parents[3] / ".pytest_tmp2" / "migration" / uuid.uuid4().hex
    root.mkdir(parents=True, exist_ok=True)
    db = await aiosqlite.connect(str(root / "migration.db"))
    try:
        await run_migrations(db)
        assert await current_version(db) == 38
        cursor = await db.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name LIKE 'platform_%'"
        )
        tables = {row[0] for row in await cursor.fetchall()}
        assert {
            "platform_sessions",
            "platform_events",
            "platform_observations",
            "platform_trials",
            "platform_followups",
            "platform_apit_enrollments",
            "platform_apit_assessments",
            "platform_apit_trials",
            "platform_custom_scenarios",
            "platform_worlds",
            "platform_world_revisions",
        } <= tables
    finally:
        await db.close()


@pytest.mark.parametrize("exercise_id", [item.exercise_id for item in EXERCISES])
def test_generation_is_deterministic_and_hides_the_answer(exercise_id):
    first, answer = generate_item(exercise_id, 0.5, 99)
    second, answer2 = generate_item(exercise_id, 0.5, 99)
    assert first == second and answer == answer2
    for key in ("answer", "relation", "source", "cell"):
        assert key not in first


def test_scoring_partial_and_exact_behaviour():
    public, answer = generate_item("scene-recall-v1", 0.3, 7)
    assert public["scene"]
    full = score_item("scene-recall-v1", answer, {"objects": answer["objects"]})
    half = score_item("scene-recall-v1", answer, {"objects": answer["objects"][:1]})
    empty = score_item("scene-recall-v1", answer, {"objects": []})
    assert full[0] == 1.0 and full[1] is True
    assert 0 < half[0] < 1.0
    assert empty[0] == 0.0 and empty[1] is False

    _, nav_answer = generate_item("navigation-v1", 0.2, 3)
    score, correct, feedback = score_item("navigation-v1", nav_answer, {"cell": nav_answer["cell"]})
    assert score == 1.0 and correct is True and "Correct" in feedback


def test_unknown_exercise_is_rejected():
    with pytest.raises(ValueError):
        generate_item("nope", 0.5, 1)


# -------------------------------------------------------------------- policy
def test_fold_item_is_deterministic_and_scored_exactly():
    first, answer = generate_item("fold-v1", 0.9, 20261126)
    second, replay = generate_item("fold-v1", 0.9, 20261126)

    assert first == second
    assert answer == replay
    assert first["task"] == "choice"
    assert len(first["folds"]) == 3
    assert len(first["options"]) == 4
    assert len(set(first["options"])) == 4
    assert answer["choice"] in first["options"]
    score, correct, feedback = score_item("fold-v1", answer, {"choice": answer["choice"]})
    assert (score, correct) == (1.0, True)
    assert "unfolded" in feedback.lower()
    wrong = next(option for option in first["options"] if option != answer["choice"])
    assert score_item("fold-v1", answer, {"choice": wrong})[0] == 0.0
    assert EXERCISES_BY_ID["fold-v1"].dimension == "mental_transformation"


def test_assembly_item_tracks_valid_moves_and_scores_exactly():
    item, answer = generate_item("assembly-v1", 0.8, 424242)

    assert item["task"] == "choice"
    assert len(item["options"]) == 4
    assert len(set(item["options"])) == 4
    assert answer["choice"] in item["options"]
    assert len(item["moves"]) == 4
    assert all(move.startswith("Move the top block from peg ") for move in item["moves"])
    assert EXERCISES_BY_ID["assembly-v1"].dimension == "object_manipulation"
    score, correct, feedback = score_item("assembly-v1", answer, {"choice": answer["choice"]})
    assert (score, correct) == (1.0, True)
    assert "final configuration" in feedback.lower()
    wrong = next(option for option in item["options"] if option != answer["choice"])
    assert score_item("assembly-v1", answer, {"choice": wrong})[0] == 0.0


def test_policy_covers_under_sampled_dimensions_first():
    stats = {
        "mental_rotation": adaptive.DimensionStat(
            "mental_rotation", n=5, successes=4, scores=(1, 1, 1, 0, 1)
        ),
        "scene_reconstruction": adaptive.DimensionStat(
            "scene_reconstruction", n=5, successes=2, scores=(0, 1, 0, 1, 0)
        ),
        "source_attribution": adaptive.DimensionStat(
            "source_attribution", n=2, successes=1, scores=(1, 0)
        ),
        "temporal_stability": adaptive.DimensionStat(
            "temporal_stability", n=2, successes=1, scores=(1, 0)
        ),
        "spatial_navigation": adaptive.DimensionStat("spatial_navigation", n=0),
    }
    decision = adaptive.choose_next(stats, ("mental_rotation",))
    assert decision.dimension == "mental_transformation"
    assert "Coverage floor" in decision.rationale
    assert decision.exercise_id == "fold-v1"
    assert 0.05 <= decision.difficulty <= 1.0


def test_policy_prefers_goal_dimension_once_coverage_is_met():
    stats = {
        "mental_rotation": adaptive.DimensionStat(
            "mental_rotation", n=4, successes=2, scores=(1, 0, 1, 0)
        ),
        "scene_reconstruction": adaptive.DimensionStat(
            "scene_reconstruction", n=4, successes=2, scores=(0.1, 0.2, 0.1, 0.2)
        ),
        "spatial_navigation": adaptive.DimensionStat(
            "spatial_navigation", n=4, successes=2, scores=(1, 0, 1, 0)
        ),
        "source_attribution": adaptive.DimensionStat(
            "source_attribution", n=4, successes=2, scores=(1, 0, 1, 0)
        ),
        "temporal_stability": adaptive.DimensionStat(
            "temporal_stability", n=4, successes=2, scores=(1, 0, 1, 0)
        ),
        "mental_transformation": adaptive.DimensionStat(
            "mental_transformation", n=4, successes=2, scores=(1, 0, 1, 0)
        ),
        "object_manipulation": adaptive.DimensionStat(
            "object_manipulation", n=4, successes=2, scores=(1, 0, 1, 0)
        ),
    }
    decision = adaptive.choose_next(stats, ("scene_reconstruction",))
    assert decision.dimension == "scene_reconstruction"
    assert decision.coverage["mental_rotation"] == 4


def test_policy_respects_explicit_difficulty_cap():
    stats = {
        "mental_rotation": adaptive.DimensionStat(
            "mental_rotation", n=20, successes=20, scores=tuple(1 for _ in range(20))
        ),
    }
    decision = adaptive.choose_next(stats, ("mental_rotation",), difficulty_cap=0.4)
    assert decision.difficulty <= 0.4


def test_progress_has_no_composite_and_reports_uncertainty():
    stats = {
        "mental_rotation": adaptive.DimensionStat(
            "mental_rotation", n=3, successes=2, scores=(1, 1, 0), confidences=(0.7, 0.8, 0.5)
        ),
    }
    report = adaptive.progress_report(stats, "L1_BEHAVIORAL_ASSISTED")
    assert report["composite"] is None
    assert len(report["dimensions"]) == len(adaptive.DIMENSIONS)
    rotation = next(item for item in report["dimensions"] if item["dimension"] == "mental_rotation")
    assert rotation["interval_95"][0] <= rotation["posterior_mean"] <= rotation["interval_95"][1]
    assert rotation["brier"] is not None
    assert rotation["status"] == "descriptive_only"


# -------------------------------------------------------------------- eidolon
def test_world_generation_is_deterministic_and_labelled():
    first = eidolon.generate_world("presentation_hall", 42)
    second = eidolon.generate_world("presentation_hall", 42)
    assert first == second
    assert first["provider"] == "procedural-local"
    assert first["provenance"]["deterministic"] is True
    assert first["audio"]["status"] == "descriptor_only"
    assert eidolon.generate_world("presentation_hall", 43)["objects"] != first["objects"]


def test_scenario_progress_must_be_in_order():
    progress = eidolon.validate_stage_progress("public_speaking", ["arrive"])
    assert progress["next_stage"] == "opening"
    with pytest.raises(ValueError):
        eidolon.validate_stage_progress("public_speaking", ["opening"])
    with pytest.raises(ValueError):
        eidolon.validate_stage_progress("public_speaking", ["arrive", "arrive"])


# --------------------------------------------------------------------- hypnos
def test_enabled_protocols_are_non_clinical_and_disabled_ones_raise():
    enabled = [p for p in hypnos.list_protocols() if p["enabled"]]
    assert {p["content_class"] for p in enabled} <= {
        "general_relaxation",
        "guided_imagery",
        "mental_rehearsal",
    }
    with pytest.raises(hypnos.ProtocolDisabled):
        hypnos.get_protocol("hypnosis-research-v1")
    with pytest.raises(hypnos.ProtocolDisabled):
        hypnos.get_protocol("clinical-hypnosis-v1")


def test_protocol_narration_is_free_of_coercive_suggestions():
    for protocol in hypnos.PROTOCOLS.values():
        if protocol["authorization"] != "enabled":
            continue
        hypnos._check_content(protocol)
    protocol = hypnos.get_protocol("calm-baseline-v1")
    assert "stop" in protocol["controls"]
    assert "not hypnosis" in protocol["claims"].lower()


async def test_authored_preparation_protocol_is_immutable_and_playable(platform):
    payload = {
        "title": "Focus before speaking",
        "purpose": "A short attention orientation before a rehearsal.",
        "eligibility": "Adults who can sit comfortably and stop at any time.",
        "limitations": "Non-clinical practice only; not a treatment or validated training.",
        "content_class": "guided_imagery",
        "steps": [
            {
                "title": "Settle",
                "narration": "Sit comfortably and notice three points of contact with the chair.",
                "duration_seconds": 30,
            },
            {
                "title": "Orient",
                "narration": "Name one thing you can see and one sound you can hear.",
                "duration_seconds": 20,
            },
        ],
    }
    created = await platform.create_authored_preparation_protocol(payload)
    protocol = created["protocol"]
    assert protocol["authored"] is True
    assert protocol["duration_seconds"] == 50
    assert protocol["authorization"] == "enabled"
    assert protocol["protocol_id"].startswith("authored-focus-before-speaking-")
    assert created["protocol_digest"] == hypnos.protocol_digest(
        protocol["protocol_id"], {protocol["protocol_id"]: protocol}
    )

    duplicate = await platform.create_authored_preparation_protocol(payload)
    assert duplicate["protocol"]["protocol_id"] == protocol["protocol_id"]

    listed = await platform.preparation_protocols()
    authored = [item for item in listed["protocols"] if item["source"] == "authored"]
    assert [item["protocol_id"] for item in authored] == [protocol["protocol_id"]]
    assert authored[0]["enabled"] is True

    preview = await platform.preview_protocol(
        protocol["protocol_id"],
        ConsentIn(
            local_processing=True,
            non_clinical_acknowledgement=True,
            stop_control_acknowledgement=True,
        ),
        8,
    )
    assert preview["allowed"] is True
    assert preview["protocol"]["steps"][1]["index"] == 1

    snapshot = await platform.create_session(
        SessionCreate(
            user_id="authored-protocol-user",
            workflow_id="guided_preparation",
            goal="Practice an authored preparation protocol",
            consent=ConsentIn(
                local_processing=True,
                non_clinical_acknowledgement=True,
                stop_control_acknowledgement=True,
            ),
            experience={"protocol_id": protocol["protocol_id"], "comfort_before": 7},
        )
    )
    assert snapshot["preparation"]["protocol"]["protocol_id"] == protocol["protocol_id"]
    assert snapshot["preparation"]["protocol"]["steps"][0]["title"] == "Settle"

    session_id = snapshot["session"]["session_id"]
    await platform.record_preparation_step(session_id, 0, 4)
    await platform.record_preparation_step(session_id, 1, 5)
    await platform.advance(session_id, PhaseAdvance(payload={"comfort_after": 6}))
    history = await platform.preparation_history("authored-protocol-user")
    assert history["count"] == 1
    entry = history["sessions"][0]
    assert entry["session_id"] == session_id
    assert entry["protocol"]["protocol_id"] == protocol["protocol_id"]
    assert entry["completed_step_count"] == 2
    assert entry["completed_steps"] == [0, 1]
    assert [check["comfort"] for check in entry["comfort_checks"]] == [7, 6]
    assert [check["timing"] for check in entry["comfort_checks"]] == [
        "before_preparation",
        "after_preparation",
    ]
    assert entry["comfort_before"] == 7
    assert entry["comfort_after"] == 6
    assert entry["comfort_change"] == -1
    assert entry["phase"] == "reflection"
    assert entry["stopped"] is False
    assert (await platform.preparation_history("another-user"))["count"] == 0
    with pytest.raises(PlatformInvalid, match="comfort_before"):
        await platform.create_session(
            SessionCreate(
                user_id="authored-protocol-user",
                workflow_id="guided_preparation",
                goal="Invalid comfort baseline",
                consent=ConsentIn(
                    local_processing=True,
                    non_clinical_acknowledgement=True,
                    stop_control_acknowledgement=True,
                ),
                experience={
                    "protocol_id": protocol["protocol_id"],
                    "comfort_before": 11,
                },
            )
        )



async def test_expert_authorized_protocol_requires_two_reviews_and_revocable_decision(platform, monkeypatch):
    key_file = (
        Path(__file__).resolve().parents[3]
        / ".pytest_tmp2"
        / "signing"
        / f"auth-{uuid.uuid4().hex}.pem"
    )
    monkeypatch.setenv("IMAGINA_SIGNING_KEY_PATH", str(key_file))
    platform.create_signing_key()
    payload = {
        "title": "Reviewed focus protocol",
        "purpose": "A short attention orientation before a rehearsal.",
        "eligibility": "Adults who can sit comfortably and stop at any time.",
        "limitations": "Non-clinical practice only; not a treatment or validated training.",
        "content_class": "guided_imagery",
        "requires_expert_authorization": True,
        "steps": [
            {
                "title": "Settle",
                "narration": "Sit comfortably and notice three points of contact with the chair.",
                "duration_seconds": 30,
            }
        ],
    }
    created = await platform.create_authored_preparation_protocol(payload)
    protocol = created["protocol"]
    protocol_id = protocol["protocol_id"]
    assert protocol["requires_expert_authorization"] is True
    digest = created["protocol_digest"]
    consent = ConsentIn(
        local_processing=True,
        non_clinical_acknowledgement=True,
        stop_control_acknowledgement=True,
    )
    with pytest.raises(CapabilityDisabled, match="expert authorization"):
        await platform.preview_protocol(protocol_id, consent, 7)

    review_base = {
        "protocol_version": protocol["version"],
        "protocol_digest": digest,
        "reviewer_role": "research_scientist",
        "decision": "approved_with_scope",
        "scope": "Non-clinical adult volunteers in a supervised setting.",
        "conditions": "Stop on request; no memory suggestion.",
        "conflicts": "None declared.",
        "reviewed_at": "2026-11-01",
        "attestation": True,
    }
    await platform.record_protocol_review(
        protocol_id, {**review_base, "reviewer_id": "reviewer-a"}
    )
    state = await platform.preparation_authorization(protocol_id)
    assert state["eligible"] is False
    assert state["approved_reviewers"] == 1
    with pytest.raises(PlatformConflict, match="two distinct approvals"):
        await platform.decide_preparation_authorization(
            protocol_id,
            {
                "authorized_by": "operator",
                "decision": "authorized",
                "scope": "Pilot use",
                "rationale": "Attempt before the second independent review.",
                "attestation": True,
            },
        )

    await platform.record_protocol_review(
        protocol_id, {**review_base, "reviewer_id": "reviewer-b"}
    )
    state = await platform.preparation_authorization(protocol_id)
    assert state["eligible"] is True
    assert state["approved_reviewers"] == 2
    decision = await platform.decide_preparation_authorization(
        protocol_id,
        {
            "authorized_by": "operator",
            "decision": "authorized",
            "scope": "Pilot use with the reviewed non-clinical script.",
            "rationale": "Two independent approvals cover the current digest.",
            "attestation": True,
        },
    )
    assert decision["requires_expert_authorization"] is True
    assert decision["decision"]["signature_status"] == "signed"
    assert decision["decision"]["signature_verification"]["valid"] is True
    assert decision["decision"]["signature"]["algorithm"] == "Ed25519"
    confirmed = await platform.preparation_authorization(protocol_id)
    assert confirmed["latest_decision"]["signature_verification"]["valid"] is True
    preview = await platform.preview_protocol(protocol_id, consent, 7)
    assert preview["allowed"] is True

    with sqlite3.connect(platform.store._db_path) as db:
        db.execute(
            "UPDATE platform_preparation_authorizations SET scope = ? "
            "WHERE authorization_id = ?",
            ("tampered scope", decision["decision"]["authorization_id"]),
        )
        db.commit()
    tampered = await platform.preparation_authorization(protocol_id)
    assert tampered["authorization_state"] == "invalid_signature"
    with pytest.raises(CapabilityDisabled, match="expert authorization"):
        await platform.preview_protocol(protocol_id, consent, 7)

    await platform.decide_preparation_authorization(
        protocol_id,
        {
            "authorized_by": "operator",
            "decision": "revoked",
            "scope": "Pilot use",
            "rationale": "Revoked after a content concern in the pilot.",
            "attestation": True,
        },
    )
    with pytest.raises(CapabilityDisabled, match="expert authorization"):
        await platform.preview_protocol(protocol_id, consent, 7)


async def test_disabled_protocol_cannot_receive_authorization(platform):
    with pytest.raises(CapabilityDisabled, match="disabled protocols"):
        await platform.decide_preparation_authorization(
            "hypnosis-research-v1",
            {
                "authorized_by": "operator",
                "decision": "authorized",
                "scope": "Research",
                "rationale": "Attempt to authorize a disabled protocol.",
                "attestation": True,
            },
        )


async def test_phase_contrast_is_descriptive_and_requires_pairs(platform):
    rows = [
        {
            "session_id": f"s{index}",
            "phase": phase,
            "score": score,
            "correct": score >= 0.5,
            "confidence": 7,
            "latency_ms": 900,
            "answered_at": "2026-11-27T10:00:00+00:00",
        }
        for index, baseline, training in [
            (1, 0.4, 0.7),
            (2, 0.6, 0.5),
            (3, 0.5, 0.8),
        ]
        for phase, score in (("baseline", baseline), ("training", training))
    ]
    summary = phase_contrast.phase_contrast(rows)
    phases = {item["phase"]: item for item in summary["phase_summary"]["phases"]}
    assert phases["baseline"]["answered_trials"] == 3
    assert phases["training"]["mean_score"] == 0.6667
    contrast = summary["baseline_vs_training"]
    assert contrast["paired_sessions"] == 3
    assert contrast["positive_sessions"] == 2
    assert contrast["negative_sessions"] == 1
    assert contrast["status"] == "descriptive_only"
    assert any("not a randomized" in warning for warning in contrast["warnings"])

    sparse = phase_contrast.phase_contrast(rows[:2])
    assert sparse["baseline_vs_training"]["status"] == "insufficient_data"
    assert sparse["baseline_vs_training"]["mean_difference"] is None
    assert "no causal" in sparse["baseline_vs_training"]["warnings"][-1].lower()

    unanswered = [{**rows[0], "answered_at": None}]
    assert phase_contrast.summarize_phases(unanswered)["phases"] == []

def test_world_diff_identifies_added_removed_and_moved_objects():
    before = {
        "objects": [
            {
                "object_id": "a",
                "kind": "bench",
                "label": "Bench",
                "position": [0, 0, 0],
                "rotation_deg": 0,
                "scale": 1,
                "interaction": "Sit and breathe.",
            },
            {"object_id": "b", "kind": "light", "label": "Lamp", "position": [1, 0, 0]},
        ]
    }
    after = {
        "objects": [
            {
                "object_id": "a",
                "kind": "bench",
                "label": "Bench",
                "position": [0, 0, 1],
                "rotation_deg": 90,
                "scale": 1.5,
                "interaction": "Turn toward the window.",
            },
            {"object_id": "c", "kind": "planter", "label": "Fern", "position": [2, 0, 0]},
        ]
    }
    result = world_diff.compare_world_specs(
        before,
        after,
        before_meta={"time_of_day": "night", "weather": "fog"},
        after_meta={"time_of_day": "day", "weather": "fog"},
    )
    assert result["changed"] is True
    assert [item["object_id"] for item in result["added"]] == ["c"]
    assert [item["object_id"] for item in result["removed"]] == ["b"]
    assert result["modified"][0]["object_id"] == "a"
    assert result["modified"][0]["changes"][0]["field"] == "position"
    assert {change["field"] for change in result["modified"][0]["changes"]} == {
        "position",
        "rotation_deg",
        "scale",
        "interaction",
    }
    assert result["metadata_changes"] == [
        {"field": "time_of_day", "before": "night", "after": "day"}
    ]
    empty = world_diff.compare_world_specs({"objects": []}, {"objects": []})
    assert empty["changed"] is False

async def test_authored_protocol_rejects_clinical_framing_and_coercive_text(platform):
    base = {
        "title": "Evening calm",
        "purpose": "A brief non-clinical orientation exercise.",
        "eligibility": "Adults who can sit comfortably and stop at any time.",
        "limitations": "Non-clinical practice only; not a treatment or validated training.",
        "content_class": "general_relaxation",
        "steps": [
            {
                "title": "Settle",
                "narration": "Sit comfortably and let your hands rest on your legs.",
                "duration_seconds": 30,
            }
        ],
    }
    with pytest.raises(PlatformInvalid, match="clinical or hypnosis"):
        await platform.create_authored_preparation_protocol(
            {**base, "title": "Clinical calming protocol"}
        )
    with pytest.raises(PlatformInvalid, match="enabled non-clinical"):
        await platform.create_authored_preparation_protocol(
            {**base, "content_class": "clinical"}
        )
    coercive = {
        **base,
        "steps": [
            {
                "title": "Settle",
                "narration": "You will forget everything that happened before this session.",
                "duration_seconds": 30,
            }
        ],
    }
    with pytest.raises(PlatformInvalid, match="prohibited suggestion"):
        await platform.create_authored_preparation_protocol(coercive)


async def test_local_signing_key_signs_manifest_and_detects_tampering(platform, monkeypatch):
    key_file = (
        Path(__file__).resolve().parents[3]
        / ".pytest_tmp2"
        / "signing"
        / f"{uuid.uuid4().hex}.pem"
    )
    monkeypatch.setenv("IMAGINA_SIGNING_KEY_PATH", str(key_file))
    assert platform.signing_key_info()["exists"] is False
    with pytest.raises(PlatformConflict, match="no signing key"):
        await platform.sign_apit_manifest()

    created = platform.create_signing_key()
    assert created["exists"] is True
    assert created["created"] is True
    assert key_file.exists()
    assert "PRIVATE KEY" not in json.dumps(created)
    key_id = created["key_id"]

    signed = await platform.sign_apit_manifest()
    signature = signed.pop("signature")
    assert signature["key_id"] == key_id
    assert signature["algorithm"] == "Ed25519"
    assert signing.verify_signature(signed, signature)["valid"] is True
    assert signing.verify_signature({**signed, "export_digest": "0" * 64}, signature)["valid"] is False
    canonical = json.dumps(signed, sort_keys=True, separators=(",", ":")).encode()
    public = serialization.load_pem_public_key(signature["public_key"].encode("ascii"))
    public.verify(base64.b64decode(signature["signature"]), canonical)
    with pytest.raises(InvalidSignature):
        public.verify(
            base64.b64decode(signature["signature"]),
            json.dumps({**signed, "export_digest": "0" * 64}, sort_keys=True, separators=(",", ":")).encode(),
        )

    duplicate = platform.create_signing_key()
    assert duplicate["created"] is False
    assert duplicate["key_id"] == key_id
    rotated = platform.create_signing_key(replace_existing=True)
    assert rotated["key_id"] != key_id


async def test_signed_session_export_requires_key_and_detects_changes(platform, monkeypatch):
    key_file = (
        Path(__file__).resolve().parents[3]
        / ".pytest_tmp2"
        / "signing"
        / f"session-{uuid.uuid4().hex}.pem"
    )
    monkeypatch.setenv("IMAGINA_SIGNING_KEY_PATH", str(key_file))
    snapshot = await _create(platform)
    session_id = snapshot["session"]["session_id"]
    await _answer_open_trial(platform, session_id)
    with pytest.raises(PlatformConflict, match="no signing key"):
        await platform.export_signed_session(session_id)

    created = platform.create_signing_key()
    signed = await platform.export_signed_session(session_id)
    assert signed["schema_version"] == "imagina-platform-export-v2"
    assert signed["phase_analysis"]["phase_summary"]["phases"]
    signature = signed.pop("signature")
    assert signature["key_id"] == created["key_id"]
    assert signing.verify_signature(signed, signature)["valid"] is True

    document = {**signed, "signature": signature}
    root = Path(__file__).resolve().parents[3] / ".pytest_tmp2" / "signing"
    root.mkdir(parents=True, exist_ok=True)
    bundle_path = root / f"{uuid.uuid4().hex}-session-signed.json"
    bundle_path.write_text(json.dumps(document), encoding="utf-8")
    script = Path(__file__).resolve().parents[3] / "scripts" / "verify_signed_export.py"
    checked = subprocess.run(
        [
            sys.executable,
            str(script),
            str(bundle_path),
            "--expected-fingerprint",
            created["key_id"],
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert checked.returncode == 0, checked.stdout + checked.stderr
    assert json.loads(checked.stdout)["verified"] is True
    assert signing.verify_signature({**signed, "exported_at": "tampered"}, signature)["valid"] is False


async def test_retention_answer_rolls_back_when_followup_is_missing(platform):
    snapshot = await _create(platform)
    session_id = snapshot["session"]["session_id"]
    trial = snapshot["open_trial"]
    observation = {
        "observation_id": "obs_retention_conflict",
        "session_id": session_id,
        "phase": "followup",
        "kind": "task_response",
        "modality": "behavioural",
        "source": "hyperion.retention",
        "quality": 1.0,
        "authorization": "behavioural",
        "uncertainty": None,
        "value": {"trial_id": trial["trial_id"]},
        "provenance": {"scorer": "hyperion-v1"},
        "recorded_at": "2026-11-27T00:00:00+00:00",
    }
    with pytest.raises(KeyError):
        await platform.store.answer_trial_atomic(
            trial["trial_id"],
            response={"objects": []},
            correct=True,
            score=1.0,
            confidence=7,
            latency_ms=1200,
            answered_at="2026-11-27T00:00:00+00:00",
            observation=observation,
            events=[],
            followup_update={"followup_id": "fu_missing", "payload": {"objective_score": 1.0}},
        )
    stored = await platform.store.get_trial(trial["trial_id"])
    assert stored["status"] == "assigned"
    assert await platform.store.list_observations(session_id) == []


async def test_complete_followup_is_atomic_and_single_use(platform):
    snapshot = await _create(platform)
    session_id = snapshot["session"]["session_id"]
    followup = (await platform.store.list_followups(session_id))[0]
    observation = {
        "observation_id": "obs_followup",
        "session_id": session_id,
        "phase": "followup",
        "kind": "self_report",
        "modality": "subjective",
        "source": "followup.retention",
        "quality": 1.0,
        "authorization": "self_report",
        "uncertainty": None,
        "value": {"vividness": 5},
        "provenance": {"instrument": "imagina-reflection-v1"},
        "recorded_at": "2026-11-27T00:00:00+00:00",
    }
    event = {
        "type": "followup.completed",
        "phase": "complete",
        "payload": {"followup_id": followup["followup_id"]},
    }
    await platform.store.complete_followup_atomic(
        followup["followup_id"],
        session_id,
        payload={"vividness": 5},
        completed_at="2026-11-27T00:00:00+00:00",
        observation=observation,
        event=event,
    )
    with pytest.raises(ValueError, match="already completed"):
        await platform.store.complete_followup_atomic(
            followup["followup_id"],
            session_id,
            payload={"vividness": 1},
            completed_at="2026-11-27T00:01:00+00:00",
            observation={**observation, "observation_id": "obs_duplicate"},
            event=event,
        )
    session = await platform.store.get_session(session_id)
    assert session["phase"] == "complete"
    assert session["status"] == "completed"
    observations = await platform.store.list_observations(session_id, "followup")
    assert [item["observation_id"] for item in observations] == ["obs_followup"]
    assert [event["type"] for event in await platform.store.list_events(session_id)].count(
        "followup.completed"
    ) == 1


async def test_reflection_payload_commits_with_phase_transition(platform, monkeypatch):
    snapshot = await _create(platform)
    session_id = snapshot["session"]["session_id"]
    await platform.store.update_session(session_id, phase="reflection")
    payload = {
        "reflection": {
            "vividness": 6,
            "control": 7,
            "comfort": 8,
            "agency": 8,
            "note": "steady",
        }
    }

    async def unavailable(*args, **kwargs):
        raise RuntimeError("injected transition failure")

    with monkeypatch.context() as patch:
        patch.setattr(platform.store, "transition_session", unavailable)
        with pytest.raises(RuntimeError, match="injected transition failure"):
            await platform.advance(session_id, PhaseAdvance(payload=payload))
    failed = await platform.snapshot(session_id)
    assert failed["session"]["phase"] == "reflection"
    assert failed["observations"] == []

    advanced = await platform.advance(session_id, PhaseAdvance(payload=payload))
    assert advanced["session"]["phase"] == "followup"
    reflections = [
        item for item in advanced["observations"] if item["source"] == "reflection.form"
    ]
    assert len(reflections) == 1
    assert reflections[0]["value"]["vividness"] == 6
    assert any(event["type"] == "reflection.recorded" for event in advanced["events"])


async def test_preparation_skip_event_rolls_back_with_transition(platform, monkeypatch):
    snapshot = await _create(platform)
    session_id = snapshot["session"]["session_id"]
    await _answer_open_trial(platform, session_id)
    await platform.advance(session_id, PhaseAdvance(notes="baseline done"))
    before = await platform.store.list_events(session_id)

    async def unavailable(*args, **kwargs):
        raise RuntimeError("injected transition failure")

    monkeypatch.setattr(platform.store, "transition_session", unavailable)
    with pytest.raises(RuntimeError, match="injected transition failure"):
        await platform.advance(
            session_id,
            PhaseAdvance(payload={"skipped": True, "reason": "time constraint"}),
        )
    after = await platform.snapshot(session_id)
    assert after["session"]["phase"] == "preparation"
    assert [event["seq"] for event in after["events"]] == [
        event["seq"] for event in before
    ]
    assert all(event["type"] != "preparation.skipped" for event in after["events"])


async def test_answer_rolls_back_when_next_trial_conflicts(platform):
    snapshot = await _create(platform)
    session_id = snapshot["session"]["session_id"]
    trial = snapshot["open_trial"]
    events_before = await platform.store.list_events(session_id)
    observation = {
        "observation_id": "obs_conflict",
        "session_id": session_id,
        "phase": snapshot["session"]["phase"],
        "kind": "task_response",
        "modality": "behavioural",
        "source": "hyperion.scoring",
        "quality": 1.0,
        "authorization": "behavioural",
        "uncertainty": None,
        "value": {"trial_id": trial["trial_id"], "score": 1.0},
        "provenance": {"scorer": "hyperion-v1"},
        "recorded_at": "2026-11-27T00:00:00+00:00",
    }
    conflicting = {
        "trial_id": "tr_conflict",
        "session_id": session_id,
        "phase": snapshot["session"]["phase"],
        "exercise_id": "rotation-v1",
        "dimension": "spatial",
        "difficulty": 0.5,
        "trial_index": 0,
        "item": {},
        "answer": {},
        "assigned_at": "2026-11-27T00:00:00+00:00",
    }
    with pytest.raises(aiosqlite.IntegrityError):
        await platform.store.answer_trial_atomic(
            trial["trial_id"],
            response={"objects": []},
            correct=True,
            score=1.0,
            confidence=7,
            latency_ms=1500,
            answered_at="2026-11-27T00:00:00+00:00",
            observation=observation,
            events=[
                {
                    "session_id": session_id,
                    "type": "training.answered",
                    "phase": snapshot["session"]["phase"],
                    "payload": {},
                }
            ],
            next_trial=conflicting,
        )
    stored = await platform.store.get_trial(trial["trial_id"])
    assert stored["status"] == "assigned"
    assert await platform.store.list_observations(session_id) == []
    assert [event["seq"] for event in await platform.store.list_events(session_id)] == [
        event["seq"] for event in events_before
    ]


async def test_transition_rolls_back_when_trial_insert_conflicts(platform):
    snapshot = await _create(platform)
    session_id = snapshot["session"]["session_id"]
    before = await platform.store.get_session(session_id)
    events_before = await platform.store.list_events(session_id)
    conflicting = {
        "trial_id": "tr_conflict",
        "session_id": session_id,
        "phase": "training",
        "exercise_id": "rotation-v1",
        "dimension": "spatial",
        "difficulty": 0.5,
        "trial_index": 0,
        "item": {},
        "answer": {},
        "assigned_at": "2026-11-27T00:00:00+00:00",
    }
    with pytest.raises(aiosqlite.IntegrityError):
        await platform.store.transition_session(
            session_id,
            phase="training",
            status="active",
            completed_at=None,
            events=[
                {
                    "type": "phase.completed",
                    "phase": "baseline",
                    "payload": {},
                }
            ],
            trial=conflicting,
        )
    after = await platform.store.get_session(session_id)
    assert after["phase"] == before["phase"] == "baseline"
    assert after["status"] == before["status"] == "active"
    assert [event["seq"] for event in await platform.store.list_events(session_id)] == [
        event["seq"] for event in events_before
    ]
    assert await platform.store.get_open_trial(session_id) is not None


async def test_session_creation_compensates_when_trial_assignment_fails(
    platform, monkeypatch
):
    async def unavailable(*args, **kwargs):
        raise sqlite3.OperationalError("injected assignment failure")

    monkeypatch.setattr(platform, "_assign_trial", unavailable)
    with pytest.raises(sqlite3.OperationalError, match="injected assignment failure"):
        await _create(platform)
    assert await platform.store.list_sessions("pilot-user") == []


async def test_offline_verifier_pins_expected_fingerprint(platform, monkeypatch):
    key_file = (
        Path(__file__).resolve().parents[3]
        / ".pytest_tmp2"
        / "signing"
        / f"{uuid.uuid4().hex}.pem"
    )
    monkeypatch.setenv("IMAGINA_SIGNING_KEY_PATH", str(key_file))
    created = platform.create_signing_key()
    signed = await platform.sign_apit_manifest()
    signature = signed.pop("signature")
    manifest = dict(signed, signature=signature)
    root = Path(__file__).resolve().parents[3] / ".pytest_tmp2" / "signing"
    root.mkdir(parents=True, exist_ok=True)
    manifest_path = root / f"{uuid.uuid4().hex}-signed.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    script = Path(__file__).resolve().parents[3] / "scripts" / "verify_signed_export.py"

    pinned = subprocess.run(
        [
            sys.executable,
            str(script),
            str(manifest_path),
            "--expected-fingerprint",
            created["key_id"],
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert pinned.returncode == 0, pinned.stdout + pinned.stderr
    result = json.loads(pinned.stdout)
    assert result["verified"] is True
    assert result["fingerprint_pinned"] is True
    assert result["key_id"] == created["key_id"]

    wrong = subprocess.run(
        [
            sys.executable,
            str(script),
            str(manifest_path),
            "--expected-fingerprint",
            "0" * 16,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert wrong.returncode == 1
    assert json.loads(wrong.stdout)["verified"] is False
    assert "does not match" in wrong.stdout


# --------------------------------------------------------------- orchestration
async def test_flagship_flow_persists_all_phases(platform):
    snapshot = await _create(platform)
    session_id = snapshot["session"]["session_id"]
    assert snapshot["session"]["phase"] == "baseline"
    assert snapshot["open_trial"]["exercise_id"] == "scene-recall-v1"
    assert snapshot["experience"]["world"]["provider"] == "procedural-local"

    result = await _answer_open_trial(platform, session_id)
    assert result["score"] == 1.0
    assert result["phase_complete"] is True

    snapshot = await platform.advance(
        session_id, PhaseAdvance(payload={"skipped": True, "reason": "time constraint"})
    )
    assert snapshot["session"]["phase"] == "preparation"

    snapshot = await platform.advance(
        session_id, PhaseAdvance(payload={"stopped": True})
    )
    assert snapshot["session"]["phase"] == "experience"

    for index, stage in enumerate(eidolon.SCENARIOS["public_speaking"]["stages"]):
        decision = stage["decision_points"][0]["options"][0] if stage["decision_points"] else None
        progress = await platform.record_experience_stage(
            session_id, stage["stage_id"], decision, "noted", elapsed_seconds=30 + index
        )
    assert progress["complete"] is True
    timed = await platform.snapshot(session_id)
    assert [turn["character_id"] for turn in timed["experience"]["character_turns"]] == [
        "host",
        "audience_member",
    ]
    assert timed["experience"]["character_turns"][0]["line"] == (
        "Good. Pause, breathe, and let the room catch up."
    )
    alternatives = timed["experience"]["character_turns"][0]["alternatives"]
    assert [item["option"] for item in alternatives] == ["keep pace"]
    assert alternatives[0]["character_name"] == "Host"
    assert alternatives[0]["line"] == "Keep the thread. One sentence at a time."
    stage_events = [
        event for event in timed["events"] if event["type"] == "experience.stage_completed"
    ]
    assert [event["payload"]["elapsed_seconds"] for event in stage_events] == [30, 31, 32, 33, 34]

    snapshot = await platform.advance(session_id, PhaseAdvance())
    assert snapshot["session"]["phase"] == "training"
    assert snapshot["open_trial"] is not None

    first = await _answer_open_trial(platform, session_id)
    assert first["next_trial"] is not None
    second = await _answer_open_trial(platform, session_id)
    assert second["phase_complete"] is True

    snapshot = await platform.advance(session_id, PhaseAdvance())
    assert snapshot["session"]["phase"] == "reflection"
    await platform.record_reflection(
        session_id, ReflectionIn(vividness=6, control=7, comfort=8, agency=8, note="steady")
    )
    snapshot = await platform.advance(session_id, PhaseAdvance())
    assert snapshot["session"]["phase"] == "followup"
    assert snapshot["session"]["status"] == "active"
    assert snapshot["session"]["completed_at"] is None
    followup = snapshot["session"]["followups"][0]
    assert followup["status"] == "scheduled"

    retention = await platform.retention_task(session_id, followup["followup_id"])
    assert retention["exercise_id"] == "scene-recall-v1"
    assert retention["task"]["task"] == "scene"
    assert retention["status"] == "assigned"
    repeated = await platform.retention_task(session_id, followup["followup_id"])
    assert repeated["trial_id"] == retention["trial_id"]
    answered = await platform.answer_retention(
        session_id,
        followup["followup_id"],
        TrainingAnswer(
            trial_id=retention["trial_id"],
            answer={"objects": []},
            confidence=5,
            latency_ms=1200,
        ),
    )
    assert answered["score"] == 0.0
    assert answered["correct"] is False
    assert answered["held_out"] is True
    assert answered["form"] == 1

    second = await platform.retention_task(session_id, followup["followup_id"], form=2)
    assert second["form"] == 2
    assert second["trial_id"] != retention["trial_id"]
    assert second["task"]["scene"] != retention["task"]["scene"]
    second_trial = await platform.store.get_trial(second["trial_id"])
    exact = await platform.answer_retention(
        session_id,
        followup["followup_id"],
        TrainingAnswer(
            trial_id=second["trial_id"],
            answer=second_trial["answer"],
            confidence=5,
            latency_ms=900,
        ),
    )
    assert exact["score"] == 1.0
    assert exact["parallel_form"]["form_scores"] == {"1": 0.0, "2": 1.0}
    assert exact["parallel_form"]["mean"] == 0.5
    assert exact["parallel_form"]["absolute_difference"] == 1.0
    assert "not test-retest reliability" in exact["parallel_form"]["note"]
    updated_followup = next(
        item
        for item in await platform.store.list_followups(session_id)
        if item["followup_id"] == followup["followup_id"]
    )
    payload = json.loads(updated_followup["payload_json"])
    assert payload["objective_score"] == 0.0
    assert payload["objective_scores"] == {"1": 0.0, "2": 1.0}
    assert payload["parallel_form"]["n_forms"] == 2

    snapshot = await platform.complete_followup(
        session_id,
        followup["followup_id"],
        ReflectionIn(vividness=5, control=6, comfort=8, agency=8),
    )
    assert snapshot["session"]["phase"] == "complete"
    assert snapshot["session"]["status"] == "completed"
    assert snapshot["session"]["completed_at"] is not None

    events = await platform.store.list_events(session_id)
    assert [event["seq"] for event in events] == list(range(1, len(events) + 1))
    types = {event["type"] for event in events}
    assert {"session.created", "training.answered", "experience.stage_completed", "followup.completed"} <= types

    progress = await platform.progress("pilot-user")
    assert progress["composite"] is None
    assert progress["total_observations"] >= 3
    assert progress["claim_ceiling"] == "L1_BEHAVIORAL_ASSISTED"
    plan = progress["practice_plan"]
    assert plan["policy_version"] == "spacing-v1"
    assert plan["total_answered"] >= 3
    assert plan["next_practice"]["dimension"] in {
        item["dimension"] for item in plan["dimensions"]
    }
    assert len(plan["dimensions"]) == len(progress["dimensions"])
    assert len(progress["retention"]) == 1
    assert progress["retention"][0]["reflection"]["vividness"] == 5
    assert progress["retention"][0]["reflection"]["objective_score"] == 0.0
    assert progress["retention"][0]["reflection"]["objective_exercise"] == "scene-recall-v1"
    assert progress["retention"][0]["session_id"] == session_id


async def test_declined_consent_blocks_session(platform):
    with pytest.raises(PlatformForbidden):
        await platform.create_session(
            SessionCreate(
                user_id="u1",
                workflow_id="imagination_training",
                goal="Practise imagery",
                consent=ConsentIn(
                    local_processing=True,
                    non_clinical_acknowledgement=False,
                    stop_control_acknowledgement=True,
                ),
            )
        )


async def test_observation_authorization_is_enforced(platform):
    snapshot = await _create(platform)
    session_id = snapshot["session"]["session_id"]
    with pytest.raises(PlatformInvalid):
        await platform.record_observation(
            session_id,
            ObservationIn(
                kind="neural",
                modality="electrophysiology",
                value={"alpha": 0.4},
                source="openbci.simulated",
                quality=0.9,
                authorization="behavioural",
            ),
        )
    with pytest.raises(PlatformInvalid):
        await platform.record_observation(
            session_id,
            ObservationIn(
                kind="self_report",
                modality="subjective",
                value={"vividness": 5},
                source="slider",
                authorization="research_local",
            ),
        )
    observation = await platform.record_observation(
        session_id,
        ObservationIn(
            kind="neural",
            modality="electrophysiology",
            value={"alpha": 0.4},
            source="openbci.simulated",
            quality=0.9,
            authorization="simulated",
        ),
    )
    assert observation["observation"]["authorization"] == "simulated"
    progress = await platform.progress("pilot-user")
    assert progress["total_observations"] == 0


async def test_sensor_replay_records_quality_labelled_windows(platform):
    session_id = (await _create(platform))["session"]["session_id"]
    result = await platform.record_sensor_replay(
        session_id,
        SensorReplayIn(
            schema_version="imagina-sensor-replay-v1",
            modality="oculomotor",
            source="offline-replay.fixture",
            authorization="research_local",
            sample_rate_hz=60,
            units="normalized",
            uncertainty=0.2,
            provenance={"fixture": "pupil-window-v1"},
            windows=[
                {"start_s": 0.0, "end_s": 1.0, "quality": 0.9, "features": {"pupil": 0.4}},
                {"start_s": 1.0, "end_s": 2.0, "quality": 0.7, "features": {"pupil": 0.42}},
            ],
        ),
    )
    assert result["recorded"] == 2
    assert result["kind"] == "eye_tracking"
    assert result["mean_quality"] == 0.8
    assert "not live device data" in result["note"]

    stored = await platform.observations(session_id)
    assert stored["count"] == 2
    first = stored["observations"][0]
    assert first["modality"] == "oculomotor"
    assert first["authorization"] == "research_local"
    assert first["value"]["features"]["pupil"] == 0.4
    assert first["provenance"]["sample_rate_hz"] == 60
    assert first["provenance"]["window_index"] == 0
    assert result["quality_report"]["windows"] == 2
    assert result["quality_report"]["usable_fraction"] == 1.0
    assert result["quality_report"]["note"].startswith("Descriptive only")

    with pytest.raises(PlatformInvalid):
        await platform.record_sensor_replay(
            session_id,
            SensorReplayIn(
                schema_version="imagina-sensor-replay-v1",
                modality="electrophysiology",
                source="offline-replay.fixture",
                authorization="self_report",
                sample_rate_hz=250,
                units="uV",
                windows=[{"start_s": 0.0, "end_s": 1.0, "features": {"alpha": 0.4}}],
            ),
        )


def test_replay_quality_flags_flat_features_and_outliers():
    report = assess_replay_windows(
        [
            {"start_s": 0, "end_s": 1, "quality": 0.9, "features": {"a": 1.0, "b": 5.0}},
            {"start_s": 1, "end_s": 2, "quality": 0.9, "features": {"a": 2.0, "b": 5.0}},
            {"start_s": 2, "end_s": 3, "quality": 0.9, "features": {"a": 3.0, "b": 5.0}},
            {"start_s": 3, "end_s": 4, "quality": 0.9, "features": {"a": 100.0, "b": 5.0}},
        ]
    )
    assert report["features"]["b"]["flat"] is True
    assert "flat_feature:b" in report["flags"]
    assert report["features"]["a"]["robust_outliers"] == 1
    assert "robust_outliers:a" in report["flags"]
    assert report["outlier_windows"] == 1
    assert report["usable_fraction"] == 1.0


def test_sensor_replay_rejects_overlapping_windows():
    with pytest.raises(ValidationError):
        SensorReplayIn(
            schema_version="imagina-sensor-replay-v1",
            modality="cardiac",
            source="offline-replay.fixture",
            authorization="research_local",
            sample_rate_hz=64,
            units="ms",
            windows=[
                {"start_s": 0.0, "end_s": 2.0, "features": {"rr": 800}},
                {"start_s": 1.0, "end_s": 3.0, "features": {"rr": 810}},
            ],
        )


async def test_phase_guards_reject_premature_advance(platform):
    session_id = (await _create(platform, "imagination_training"))["session"]["session_id"]
    with pytest.raises(PlatformConflict):
        await platform.advance(session_id, PhaseAdvance())


async def test_disabled_protocol_cannot_start(platform):
    with pytest.raises(CapabilityDisabled):
        await platform.create_session(
            SessionCreate(
                user_id="u1",
                workflow_id="guided_preparation",
                goal="Try a preparation",
                consent=_consent(),
                experience={"protocol_id": "hypnosis-research-v1"},
            )
        )


async def test_preparation_without_consent_is_forbidden(platform):
    with pytest.raises(PlatformForbidden):
        await platform.preview_protocol(
            "calm-baseline-v1",
            ConsentIn(
                local_processing=True,
                non_clinical_acknowledgement=False,
                stop_control_acknowledgement=True,
            ),
            7,
        )
    allowed = await platform.preview_protocol("calm-baseline-v1", _consent(), 7)
    assert allowed["allowed"] is True


# ------------------------------------------------------------------------ API
@pytest.fixture
def api_client(platform, monkeypatch):
    app = FastAPI()
    app.include_router(platform_api.router)

    app.add_exception_handler(sqlite3.Error, platform_api.storage_error_handler)
    @app.exception_handler(PlatformError)
    async def handler(request, exc):
        return JSONResponse(status_code=exc.status_code, content={"detail": {"code": exc.code}})

    monkeypatch.setattr(platform_api, "platform_service", platform)
    with TestClient(app) as client:
        yield client


async def test_export_omits_answer_keys_and_delete_cascades(platform):
    snapshot = await _create(platform)
    session_id = snapshot["session"]["session_id"]
    await _answer_open_trial(platform, session_id)

    bundle = await platform.export_session(session_id)
    assert bundle["schema_version"] == "imagina-platform-export-v2"
    assert bundle["claim_ceiling"] == "L1_BEHAVIORAL_ASSISTED"
    assert bundle["events"]
    assert bundle["trials"][0]["item"]
    assert bundle["phase_analysis"]["phase_summary"]["phases"][0]["phase"] == "baseline"
    assert bundle["phase_analysis"]["baseline_vs_training"]["status"] == "insufficient_data"
    assert bundle["phase_analysis"]["phase_summary"]["warnings"]
    assert "response" in bundle["trials"][0]
    serialized = json.dumps(bundle)
    assert "answer_json" not in serialized
    assert all("answer" not in trial for trial in bundle["trials"])

    phases = await platform.export_session_phases_csv(session_id)
    assert phases["row_count"] == 1
    assert phases["filename"] == f"imagina-session-{session_id}-phases.csv"
    assert "Not an efficacy" in phases["note"]
    phase_rows = list(csv.DictReader(io.StringIO(phases["content"])))
    assert phase_rows[0]["phase"] == "baseline"
    assert phase_rows[0]["answered_trials"] == "1"
    assert phase_rows[0]["status"] == "insufficient_data"
    assert "Descriptive only" in phase_rows[0]["interpretation"]
    assert "answer_json" not in phases["content"]

    deleted = await platform.delete_session(session_id)
    assert deleted == {"deleted": True, "session_id": session_id}
    with pytest.raises(PlatformNotFound):
        await platform.snapshot(session_id)
    assert await platform.store.list_events(session_id) == []
    assert await platform.store.list_trials(session_id) == []
    assert await platform.store.list_followups(session_id) == []


def test_api_creates_and_reads_a_session(api_client):
    created = api_client.post(
        "/api/platform/sessions",
        json={
            "user_id": "api-user",
            "workflow_id": "public_speaking_rehearsal",
            "goal": "Rehearse a talk",
            "consent": {
                "local_processing": True,
                "non_clinical_acknowledgement": True,
                "stop_control_acknowledgement": True,
            },
            "seed": 11,
        },
    )
    assert created.status_code == 200, created.text
    body = created.json()
    session_id = body["session"]["session_id"]
    assert body["open_trial"]["item"]
    assert body["claims"]["operating_ceiling"] == "L1_BEHAVIORAL_ASSISTED"

    fetched = api_client.get(f"/api/platform/sessions/{session_id}")
    assert fetched.status_code == 200
    assert fetched.json()["session"]["session_id"] == session_id

    capabilities = api_client.get("/api/platform/capabilities").json()
    assert capabilities["engines"]["eidolon"]["providers"][0]["status"] == "available"
    assert capabilities["engines"]["hypnos"]["protocols"]

    catalog = api_client.get("/api/platform/preparation/protocols").json()["protocols"]
    assert any(protocol["enabled"] for protocol in catalog)
    disabled = [protocol for protocol in catalog if not protocol["enabled"]]
    assert disabled and disabled[0]["limitations"]

    exported = api_client.get(f"/api/platform/sessions/{session_id}/export")
    assert exported.status_code == 200
    assert "attachment" in exported.headers["content-disposition"]
    assert exported.json()["schema_version"] == "imagina-platform-export-v2"
    export_body = exported.json()
    assert len(export_body["integrity"]["digest"]) == 64
    assert export_body["integrity"]["algorithm"] == "sha256"
    phase_csv = api_client.get(f"/api/platform/sessions/{session_id}/export/phases.csv")
    assert phase_csv.status_code == 200
    assert phase_csv.text.startswith("phase,answered_trials")
    assert phase_csv.headers["content-type"].startswith("text/csv")
    assert phase_csv.headers["x-row-count"] == "0"
    assert "attachment" in phase_csv.headers["content-disposition"]
    assert api_client.get(
        "/api/platform/sessions/ps_missing/export/phases.csv"
    ).status_code == 404
    integrity = export_body.pop("integrity")
    assert integrity["digest"] == integrity_digest(export_body)
    assert export_body["session"]["session_id"] == session_id

    audit = api_client.get(f"/api/platform/sessions/{session_id}/audit")
    assert audit.status_code == 200
    audit_body = audit.json()
    assert audit_body["contiguous"] is True
    assert audit_body["first_seq"] == 1
    assert audit_body["event_count"] == len(audit_body["events"])
    assert len(audit_body["digest_sha256"]) == 64
    assert "answer" not in str(audit_body["events"]).lower()

    replay = api_client.get(f"/api/platform/sessions/{session_id}/replay")
    assert replay.status_code == 200
    replay_body = replay.json()
    assert replay_body["deterministic"] is True
    assert replay_body["contiguous"] is True
    assert replay_body["digest_sha256"] == audit_body["digest_sha256"]
    assert replay_body["steps"][0]["seq"] == 1
    assert replay_body["steps"][0]["type"] == "session.created"
    assert len(replay_body["steps"]) == audit_body["event_count"]
    assert replay_body["unrecognized_types"] == []
    assert replay_body["steps"][-1]["type"] in {
        "session.phase_changed",
        "phase.completed",
        "training.assigned",
        "followup.completed",
    }

    deleted = api_client.delete(f"/api/platform/sessions/{session_id}")
    assert deleted.status_code == 204
    assert api_client.get(f"/api/platform/sessions/{session_id}").status_code == 404
    assert api_client.get(f"/api/platform/sessions/{session_id}/export").status_code == 404
    assert api_client.get(f"/api/platform/sessions/{session_id}/audit").status_code == 404

    bad = api_client.post(
        "/api/platform/sessions",
        json={
            "user_id": "api-user",
            "workflow_id": "public_speaking_rehearsal",
            "goal": "Rehearse a talk",
            "consent": {
                "local_processing": True,
                "non_clinical_acknowledgement": False,
                "stop_control_acknowledgement": True,
            },
        },
    )
    assert bad.status_code == 403
    assert bad.json()["detail"]["code"] == "forbidden"


def test_api_storage_read_failure_is_structured(api_client, platform, monkeypatch):
    async def unavailable(*args, **kwargs):
        raise sqlite3.OperationalError("no such table: platform_sessions")

    monkeypatch.setattr(platform.store, "list_sessions", unavailable)
    response = api_client.get("/api/platform/sessions", params={"user_id": "storage-user"})
    assert response.status_code == 503, response.text
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["detail"]["code"] == "storage_unavailable"
    assert body["path"] == "/api/platform/sessions"
    assert "no such table" not in response.text
    assert "platform_sessions" not in response.text


def test_api_storage_write_failure_is_structured(api_client, platform, monkeypatch):
    async def unavailable(*args, **kwargs):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(platform.store, "create_session", unavailable)
    response = api_client.post(
        "/api/platform/sessions",
        json={
            "user_id": "storage-write-user",
            "workflow_id": "public_speaking_rehearsal",
            "goal": "Storage failure check",
            "consent": {
                "local_processing": True,
                "non_clinical_acknowledgement": True,
                "stop_control_acknowledgement": True,
            },
            "seed": 12,
        },
    )
    assert response.status_code == 503, response.text
    assert response.json()["detail"]["code"] == "storage_unavailable"
    assert "database is locked" not in response.text
    listed = api_client.get(
        "/api/platform/sessions", params={"user_id": "storage-write-user"}
    )
    assert listed.status_code == 200
    assert listed.json()["sessions"] == []


def test_api_apit_enrollment_and_export(api_client):
    protocol = api_client.get("/api/platform/apit/protocol")
    assert protocol.status_code == 200
    assert protocol.json()["protocol_version"] == "apit-v2.2"

    payload = {
        "participant_id": "p-api",
        "expectation": 4,
        "consent": {
            "voluntary_participation": True,
            "local_data_processing": True,
            "withdrawal_acknowledged": True,
        },
    }
    enrolled = api_client.post("/api/platform/apit/enroll", json=payload)
    assert enrolled.status_code == 200, enrolled.text
    assert enrolled.json()["assignment"]["condition_id"]
    assert enrolled.json()["enrollment"]["expectancy"] == 4

    invalid_expectation = api_client.post(
        "/api/platform/apit/enroll",
        json={**payload, "participant_id": "p-bad", "expectation": 9},
    )
    assert invalid_expectation.status_code == 422

    duplicate = api_client.post("/api/platform/apit/enroll", json=payload)
    assert duplicate.status_code == 409

    assessment = api_client.post(
        "/api/platform/apit/participants/p-api/assessments",
        json={
            "stage": "baseline",
            "exercise_id": "scene-recall-v1",
            "score": 0.5,
            "confidence": 0.6,
        },
    )
    assert assessment.status_code == 200, assessment.text
    summary = api_client.get("/api/platform/apit/participants/p-api").json()
    assert summary["stages"][0]["assessments"] == 1
    exported = api_client.get("/api/platform/apit/export").json()
    assert exported["enrollments"][0]["participant_id"] == "p-api"

    for _ in range(3):
        trial = api_client.post(
            "/api/platform/apit/participants/p-api/trials",
            json={"stage": "transfer"},
        ).json()
        assert "answer" not in trial
        answered = api_client.post(
            f"/api/platform/apit/participants/p-api/trials/{trial['trial_id']}/answer",
            json={"response": {"sequence": trial["item"]["sequence"]}, "confidence": 0.7},
        )
        assert answered.status_code == 200, answered.text
    recorded = api_client.post("/api/platform/apit/participants/p-api/stages/transfer/complete")
    assert recorded.status_code == 200, recorded.text
    trial_bundle = api_client.get("/api/platform/apit/export").json()
    assert len(trial_bundle["trials"]) == 3
    trial_csv = api_client.get("/api/platform/apit/export/trials.csv")
    assert trial_csv.status_code == 200
    assert trial_csv.headers["x-row-count"] == "3"
    assert trial_csv.text.startswith("experiment_id,participant_id,")
    assert "answer" not in trial_csv.text.splitlines()[0].split(",")
    assert recorded.json()["metadata"]["source"] == "apit_trial_runner"

    summary = api_client.get("/api/platform/data/summary").json()
    assert summary["storage"] == "local_sqlite"
    assert summary["network_sync"] is False
    assert summary["counts"]["apit_trials"] == 3
    assert summary["counts"]["apit_enrollments"] == 1

    exported = api_client.get("/api/platform/data/export")
    assert exported.status_code == 200
    assert exported.json()["schema_version"] == "imagina-local-export-v1"
    assert exported.json()["apit"]["enrollments"][0]["participant_id"] == "p-api"
    assert "answer" not in str(exported.json()["sessions"])
    bundle = exported.json()
    assert len(bundle["integrity"]["digest"]) == 64
    bundle_digest = bundle.pop("integrity")["digest"]
    assert bundle_digest == integrity_digest(bundle)

    denied = api_client.request(
        "DELETE", "/api/platform/data", json={"confirmation": "delete everything"}
    )
    assert denied.status_code in (400, 422)
    erased = api_client.request(
        "DELETE", "/api/platform/data", json={"confirmation": "DELETE LOCAL DATA"}
    )
    assert erased.status_code == 200, erased.text
    after = api_client.get("/api/platform/data/summary").json()
    assert all(value == 0 for value in after["counts"].values())


def test_user_erase_is_scoped_to_one_pseudonym(api_client):
    def create_records(user_id: str) -> dict[str, str]:
        session = api_client.post(
            "/api/platform/sessions",
            json={
                "user_id": user_id,
                "workflow_id": "imagination_training",
                "goal": "Erase scope check",
                "consent": {
                    "local_processing": True,
                    "non_clinical_acknowledgement": True,
                    "stop_control_acknowledgement": True,
                },
            },
        )
        assert session.status_code == 200, session.text
        world = api_client.post(
            "/api/platform/worlds/saved",
            json={
                "user_id": user_id,
                "name": f"{user_id} world",
                "template_id": "gallery",
                "seed": 7,
                "time_of_day": "day",
                "weather": "clear",
            },
        )
        assert world.status_code == 200, world.text
        scenario = api_client.post(
            "/api/platform/scenarios/custom",
            json={
                "user_id": user_id,
                "title": f"{user_id} scenario",
                "summary": "Scoped erase probe.",
                "default_world": "gallery",
                "stages": [
                    {"title": "Open", "objective": "Begin.", "prompt": "Begin."},
                    {"title": "Close", "objective": "End.", "prompt": "End."},
                ],
            },
        )
        assert scenario.status_code == 200, scenario.text
        return {
            "session": session.json()["session"]["session_id"],
            "world": world.json()["world_id"],
            "scenario": scenario.json()["scenario_id"],
        }

    target = create_records("erase-target")
    keep = create_records("erase-keep")

    denied = api_client.request(
        "DELETE",
        "/api/platform/data/users/erase-target",
        json={"confirmation": "erase"},
    )
    assert denied.status_code in (400, 422)
    assert api_client.get(f"/api/platform/sessions/{target['session']}").status_code == 200

    erased = api_client.request(
        "DELETE",
        "/api/platform/data/users/erase-target",
        json={"confirmation": "ERASE USER"},
    )
    assert erased.status_code == 200, erased.text
    body = erased.json()
    assert body["deleted"] is True
    assert body["user_id"] == "erase-target"
    assert body["counts"]["sessions"] == 1
    assert body["counts"]["saved_worlds"] == 1
    assert body["counts"]["custom_scenarios"] == 1
    assert body["counts"]["events"] >= 1

    assert api_client.get(f"/api/platform/sessions/{target['session']}").status_code == 404
    assert api_client.get(
        "/api/platform/worlds/saved", params={"user_id": "erase-target"}
    ).json()["worlds"] == []
    assert api_client.get(
        "/api/platform/scenarios", params={"user_id": "erase-target"}
    ).json()["custom"] == []

    assert api_client.get(f"/api/platform/sessions/{keep['session']}").status_code == 200
    kept_worlds = api_client.get(
        "/api/platform/worlds/saved", params={"user_id": "erase-keep"}
    ).json()["worlds"]
    assert [item["world_id"] for item in kept_worlds] == [keep["world"]]
    kept_custom = api_client.get(
        "/api/platform/scenarios", params={"user_id": "erase-keep"}
    ).json()["custom"]
    assert [item["scenario_id"] for item in kept_custom] == [keep["scenario"]]
    summary = api_client.get("/api/platform/data/summary").json()
    assert summary["counts"]["sessions"] == 1
    assert summary["counts"]["saved_worlds"] == 1
    assert summary["counts"]["custom_scenarios"] == 1


def test_protocol_review_is_recorded_without_enabling_playback(api_client):
    protocol_id = "hypnosis-research-v1"
    payload = {
        "reviewer_id": "reviewer-001",
        "reviewer_role": "clinical_psychologist",
        "decision": "approved_with_scope",
        "protocol_version": "hypnos-v1",
        "protocol_digest": hypnos.protocol_digest(protocol_id),
        "scope": "Non-clinical adult volunteers in a supervised research setting.",
        "conditions": "Stop on request; no memory suggestion; independent safety monitor.",
        "conflicts": "None declared.",
        "reviewed_at": "2026-11-01",
        "attestation": True,
    }
    created = api_client.post(
        f"/api/platform/preparation/protocols/{protocol_id}/reviews", json=payload
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["authorization"] == "disabled_pending_expert_review"
    assert body["authorization_changed"] is False
    assert "does not enable" in body["note"]

    protocols = api_client.get("/api/platform/preparation/protocols").json()
    reviewed = next(
        item for item in protocols["protocols"] if item["protocol_id"] == protocol_id
    )
    assert reviewed["enabled"] is False
    assert reviewed["review_count"] == 1
    assert reviewed["review_status"] == "recorded_pending_authorization"
    assert reviewed["protocol_digest"] == payload["protocol_digest"]

    listed = api_client.get(
        "/api/platform/preparation/reviews", params={"protocol_id": protocol_id}
    ).json()
    assert len(listed["reviews"]) == 1
    assert listed["reviews"][0]["decision"] == "approved_with_scope"
    assert "never enables" in listed["authorization_note"]
    exported = api_client.get("/api/platform/data/export").json()
    assert len(exported["protocol_reviews"]) == 1
    assert exported["counts"]["protocol_reviews"] == 1

    with pytest.raises(hypnos.ProtocolDisabled):
        hypnos.get_protocol(protocol_id)

    wrong_digest = api_client.post(
        f"/api/platform/preparation/protocols/{protocol_id}/reviews",
        json={**payload, "protocol_digest": "0" * 64},
    )
    assert wrong_digest.status_code == 422
    future = api_client.post(
        f"/api/platform/preparation/protocols/{protocol_id}/reviews",
        json={**payload, "reviewed_at": "2999-01-01"},
    )
    assert future.status_code == 422


def test_custom_scenario_authoring_and_session(api_client):
    payload = {
        "user_id": "author-001",
        "title": "Difficult feedback conversation",
        "summary": "Rehearse opening a feedback conversation with a colleague.",
        "default_world": "presentation_hall",
        "stages": [
            {
                "title": "Set the frame",
                "objective": "State the purpose in one sentence.",
                "prompt": "Open with the shared goal, not the complaint.",
            },
            {
                "title": "Name the observation",
                "objective": "Describe one observable behaviour.",
                "prompt": "Be specific and brief.",
                "decision_prompt": "The colleague becomes defensive. Do you pause or continue?",
                "options": ["pause", "continue"],
            },
        ],
    }
    created = api_client.post("/api/platform/scenarios/custom", json=payload)
    assert created.status_code == 200, created.text
    custom = created.json()
    assert custom["source"] == "user_authored"
    assert custom["scenario_id"].startswith("custom_")
    assert custom["stages"][1]["decision_points"][0]["options"] == ["pause", "continue"]

    listed = api_client.get("/api/platform/scenarios", params={"user_id": "author-001"}).json()
    assert [item["scenario_id"] for item in listed["custom"]] == [custom["scenario_id"]]
    assert len(listed["builtin"]) == 3
    assert listed["builtin"][0]["scenario_id"] != custom["scenario_id"]

    session = api_client.post(
        "/api/platform/sessions",
        json={
            "user_id": "author-001",
            "workflow_id": "public_speaking_rehearsal",
            "goal": "Rehearse feedback",
            "consent": {
                "local_processing": True,
                "non_clinical_acknowledgement": True,
                "stop_control_acknowledgement": True,
            },
            "experience": {"scenario_id": custom["scenario_id"]},
        },
    )
    assert session.status_code == 200, session.text
    snapshot = session.json()
    assert snapshot["experience"]["scenario"]["source"] == "user_authored"
    assert snapshot["experience"]["scenario"]["title"] == payload["title"]
    assert snapshot["experience"]["world"]["template_id"] == "presentation_hall"

    summary = api_client.get("/api/platform/data/summary").json()
    assert summary["counts"]["custom_scenarios"] == 1
    library = api_client.get(
        "/api/platform/worlds/library", params={"user_id": "author-001"}
    ).json()
    assert library["worlds"][0]["session_id"] == snapshot["session"]["session_id"]
    assert library["worlds"][0]["world"]["template_id"] == "presentation_hall"
    exported = api_client.get("/api/platform/data/export").json()
    assert exported["custom_scenarios"][0]["scenario_id"] == custom["scenario_id"]

    invalid = api_client.post(
        "/api/platform/scenarios/custom",
        json={**payload, "default_world": "no-such-world"},
    )
    assert invalid.status_code in (400, 422)


def test_custom_scenario_can_author_a_scripted_scene_partner(api_client):
    payload = {
        "user_id": "author-002",
        "title": "Asking for a deadline extension",
        "summary": "Rehearse a short request with a fixed scene partner.",
        "default_world": "presentation_hall",
        "character_name": "Dana",
        "stages": [
            {
                "title": "Open",
                "objective": "State the request.",
                "prompt": "Explain why the timeline slipped.",
            },
            {
                "title": "Respond",
                "objective": "Answer the pushback.",
                "prompt": "Hold the request without over-explaining.",
                "decision_prompt": "Dana asks whether the date is firm.",
                "options": ["yes", "no"],
                "reaction_one": "Then send me the revised plan today.",
                "reaction_two": "What would make it firm?",
            },
        ],
    }
    created = api_client.post("/api/platform/scenarios/custom", json=payload)
    assert created.status_code == 200, created.text
    custom = created.json()

    cast = {character["character_id"]: character for character in custom["characters"]}
    assert cast["partner"]["name"] == "Dana"
    assert cast["partner"]["role"] == "scene_partner"
    assert "not an AI character" in cast["partner"]["objective"]
    decision = custom["stages"][1]["decision_points"][0]
    assert decision["reactions"]["yes"]["line"] == "Then send me the revised plan today."
    assert decision["reactions"]["no"]["character_id"] == "partner"

    missing_partner = api_client.post(
        "/api/platform/scenarios/custom",
        json={**payload, "character_name": ""},
    )
    assert missing_partner.status_code in (400, 422)
    assert missing_partner.json()["detail"]["code"] == "invalid_request"
    with pytest.raises(ValueError, match="scene partner"):
        eidolon.build_custom_scenario(
            payload["title"],
            payload["summary"],
            payload["default_world"],
            payload["stages"],
            "",
        )

    missing_second_line = api_client.post(
        "/api/platform/scenarios/custom",
        json={
            **payload,
            "stages": [
                payload["stages"][0],
                {**payload["stages"][1], "reaction_two": ""},
            ],
        },
    )
    assert missing_second_line.status_code in (400, 422)
    with pytest.raises(ValueError, match="both options"):
        eidolon.build_custom_scenario(
            payload["title"],
            payload["summary"],
            payload["default_world"],
            [
                payload["stages"][0],
                {**payload["stages"][1], "reaction_two": ""},
            ],
            "Dana",
        )


def test_custom_scenario_delete_is_owner_scoped(api_client):
    payload = {
        "user_id": "author-delete",
        "title": "Delete me",
        "summary": "A temporary authored scenario.",
        "default_world": "rooftop",
        "stages": [
            {
                "title": "Open",
                "objective": "State the objective.",
                "prompt": "Begin.",
            },
            {
                "title": "Close",
                "objective": "Close the scene.",
                "prompt": "Finish.",
            },
        ],
    }
    created = api_client.post("/api/platform/scenarios/custom", json=payload)
    assert created.status_code == 200, created.text
    scenario_id = created.json()["scenario_id"]

    foreign = api_client.delete(
        f"/api/platform/scenarios/custom/{scenario_id}",
        params={"user_id": "someone-else"},
    )
    assert foreign.status_code == 403
    builtin = api_client.delete(
        "/api/platform/scenarios/custom/public_speaking",
        params={"user_id": "author-delete"},
    )
    assert builtin.status_code == 403
    missing_user = api_client.delete(f"/api/platform/scenarios/custom/{scenario_id}")
    assert missing_user.status_code == 422

    owner = api_client.delete(
        f"/api/platform/scenarios/custom/{scenario_id}",
        params={"user_id": "author-delete"},
    )
    assert owner.status_code == 204
    repeat = api_client.delete(
        f"/api/platform/scenarios/custom/{scenario_id}",
        params={"user_id": "author-delete"},
    )
    assert repeat.status_code == 404
    listed = api_client.get(
        "/api/platform/scenarios", params={"user_id": "author-delete"}
    ).json()
    assert listed["custom"] == []
    exported = api_client.get("/api/platform/data/export").json()
    assert scenario_id not in [item["scenario_id"] for item in exported["custom_scenarios"]]


def test_user_goal_dimensions_are_validated_and_exposed(api_client):
    created = api_client.post(
        "/api/platform/sessions",
        json={
            "user_id": "goal-user",
            "workflow_id": "imagination_training",
            "goal": "Practise mental rotation and scene reconstruction",
            "consent": {
                "local_processing": True,
                "non_clinical_acknowledgement": True,
                "stop_control_acknowledgement": True,
            },
            "goal_dimensions": ["mental_rotation", "scene_reconstruction"],
            "difficulty_cap": 0.3,
        },
    )
    assert created.status_code == 200, created.text
    snapshot = created.json()
    assert snapshot["policy"]["goal_dimensions"] == ["mental_rotation", "scene_reconstruction"]
    assert snapshot["policy"]["selected_goal_dimensions"] == [
        "mental_rotation",
        "scene_reconstruction",
    ]
    assert snapshot["policy"]["difficulty_cap"] == 0.3
    assert snapshot["open_trial"]["difficulty"] <= 0.3

    invalid = api_client.post(
        "/api/platform/sessions",
        json={
            "user_id": "goal-user",
            "workflow_id": "imagination_training",
            "goal": "Invalid goal",
            "consent": {
                "local_processing": True,
                "non_clinical_acknowledgement": True,
                "stop_control_acknowledgement": True,
            },
            "goal_dimensions": ["telepathy"],
        },
    )
    assert invalid.status_code in (400, 422)


def test_authored_world_props_support_rotation_and_scale(api_client):
    saved = api_client.post(
        "/api/platform/worlds/saved",
        json={
            "user_id": "world-geometry-user",
            "name": "Geometry hall",
            "template_id": "presentation_hall",
            "seed": 77,
            "time_of_day": "evening",
            "weather": "clear",
            "authored_props": [
                {
                    "kind": "bench",
                    "label": "Angled bench",
                    "x": 1.0,
                    "y": 0,
                    "z": -2.0,
                    "rotation_deg": 45,
                    "scale": 1.75,
                    "interaction": "  Rest both hands.\nName one shape.  ",
                },
                {
                    "kind": "screen",
                    "label": "Small screen",
                    "x": -2.0,
                    "y": 1.2,
                    "z": 0.5,
                    "rotation_deg": -90,
                    "scale": 0.75,
                },
            ],
        },
    )
    assert saved.status_code == 200, saved.text
    world = saved.json()
    authored = [obj for obj in world["world"]["objects"] if obj.get("authored")]
    assert [
        (obj["label"], obj["rotation_deg"], obj["scale"], obj["interaction"])
        for obj in authored
    ] == [
        ("Angled bench", 45.0, 1.75, "Rest both hands. Name one shape."),
        ("Small screen", -90.0, 0.75, ""),
    ]

    updated = api_client.post(
        f"/api/platform/worlds/saved/{world['world_id']}/props",
        json={
            "user_id": "world-geometry-user",
            "authored_props": [
                {
                    "kind": "podium",
                    "label": "Turned podium",
                    "x": 0.0,
                    "y": 0,
                    "z": 1.0,
                    "rotation_deg": -180,
                    "scale": 0.5,
                    "interaction": "Turn to face the back row.",
                }
            ],
        },
    )
    assert updated.status_code == 200, updated.text
    updated_authored = [
        obj for obj in updated.json()["world"]["objects"] if obj.get("authored")
    ]
    assert len(updated_authored) == 1
    assert updated_authored[0]["rotation_deg"] == -180.0
    assert updated_authored[0]["scale"] == 0.5
    assert updated_authored[0]["interaction"] == "Turn to face the back row."

    bundle = api_client.get(
        f"/api/platform/worlds/saved/{world['world_id']}/export",
        params={"user_id": "world-geometry-user"},
    ).json()
    assert bundle["world"]["authored_props"][0]["rotation_deg"] == -180.0
    assert bundle["world"]["authored_props"][0]["scale"] == 0.5
    assert (
        bundle["world"]["authored_props"][0]["interaction"]
        == "Turn to face the back row."
    )

    for field, value in (
        ("rotation_deg", 181),
        ("scale", 0.4),
        ("scale", 2.6),
        ("interaction", "x" * 161),
    ):
        invalid = api_client.post(
            f"/api/platform/worlds/saved/{world['world_id']}/props",
            json={
                "user_id": "world-geometry-user",
                "authored_props": [
                    {"kind": "bench", "label": "Invalid", "x": 0, "y": 0, "z": 0, field: value}
                ],
            },
        )
        assert invalid.status_code == 422, (field, value, invalid.text)


def test_saved_world_lifecycle(api_client):
    saved = api_client.post(
        "/api/platform/worlds/saved",
        json={
            "user_id": "world-user",
            "name": "Evening hall",
            "template_id": "presentation_hall",
            "seed": 42,
            "time_of_day": "night",
            "weather": "fog",
            "authored_props": [
                {"kind": "bench", "label": "Authored bench", "x": 1.5, "y": 0, "z": -1.0}
            ],
        },
    )
    assert saved.status_code == 200, saved.text
    world = saved.json()
    assert world["name"] == "Evening hall"
    assert world["world"]["seed"] == 42
    assert world["world"]["time_of_day"] == "night"
    authored = [obj for obj in world["world"]["objects"] if obj.get("authored")]
    assert [obj["label"] for obj in authored] == ["Authored bench"]
    assert authored[0]["position"] == [1.5, 0.0, -1.0]
    assert authored[0]["rotation_deg"] == 0.0
    assert authored[0]["scale"] == 1.0
    assert authored[0]["interaction"] == ""
    assert world["world"]["provenance"]["authored_props"] == 1

    listed = api_client.get(
        "/api/platform/worlds/saved", params={"user_id": "world-user"}
    ).json()
    assert [item["world_id"] for item in listed["worlds"]] == [world["world_id"]]

    renamed = api_client.patch(
        f"/api/platform/worlds/saved/{world['world_id']}",
        params={"user_id": "world-user"},
        json={"name": "Renamed hall"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Renamed hall"

    foreign_rename = api_client.patch(
        f"/api/platform/worlds/saved/{world['world_id']}",
        params={"user_id": "someone-else"},
        json={"name": "Not mine"},
    )
    assert foreign_rename.status_code == 403

    edited = api_client.post(
        f"/api/platform/worlds/saved/{world['world_id']}/atmosphere",
        json={"user_id": "world-user", "time_of_day": "day", "weather": "clear"},
    )
    assert edited.status_code == 200, edited.text
    edited_world = edited.json()
    assert edited_world["time_of_day"] == "day"
    assert edited_world["weather"] == "clear"
    assert edited_world["world"]["time_of_day"] == "day"
    assert edited_world["world"]["weather"] == "clear"
    assert edited_world["name"] == "Renamed hall"
    assert [item["object_id"] for item in edited_world["world"]["objects"]] == [
        item["object_id"] for item in world["world"]["objects"]
    ]
    assert edited_world["world"]["provenance"]["authored_props"] == 1
    assert [obj["label"] for obj in edited_world["world"]["objects"] if obj.get("authored")] == [
        "Authored bench"
    ]

    bundle = api_client.get(
        f"/api/platform/worlds/saved/{world['world_id']}/export",
        params={"user_id": "world-user"},
    ).json()
    assert bundle["world"]["authored_props"] == [
        {
            "kind": "bench",
            "label": "Authored bench",
            "x": 1.5,
            "y": 0.0,
            "z": -1.0,
            "rotation_deg": 0.0,
            "scale": 1.0,
            "interaction": "",
        }
    ]

    edited_props = api_client.post(
        f"/api/platform/worlds/saved/{world['world_id']}/props",
        json={
            "user_id": "world-user",
            "authored_props": [
                {"kind": "light", "label": "Warm lamp", "x": -2.0, "y": 1.0, "z": 0.5},
                {"kind": "planter", "label": "Fiddle leaf", "x": 2.5, "y": 0, "z": -1.5},
            ],
        },
    )
    assert edited_props.status_code == 200, edited_props.text
    props_world = edited_props.json()
    assert props_world["name"] == "Renamed hall"
    assert [obj["label"] for obj in props_world["world"]["objects"] if obj.get("authored")] == [
        "Warm lamp",
        "Fiddle leaf",
    ]
    assert props_world["world"]["provenance"]["authored_props"] == 2
    base_objects = [obj for obj in world["world"]["objects"] if not obj.get("authored")]
    assert [obj["object_id"] for obj in props_world["world"]["objects"] if not obj.get("authored")] == [
        obj["object_id"] for obj in base_objects
    ]
    assert props_world["world"]["time_of_day"] == "day"

    foreign_props = api_client.post(
        f"/api/platform/worlds/saved/{world['world_id']}/props",
        json={"user_id": "someone-else", "authored_props": []},
    )
    assert foreign_props.status_code == 403
    invalid_props = api_client.post(
        f"/api/platform/worlds/saved/{world['world_id']}/props",
        json={
            "user_id": "world-user",
            "authored_props": [{"kind": "volcano", "label": "Bad", "x": 0, "y": 0, "z": 0}],
        },
    )
    assert invalid_props.status_code == 422
    missing_props = api_client.post(
        "/api/platform/worlds/saved/does-not-exist/props",
        json={"user_id": "world-user", "authored_props": []},
    )
    assert missing_props.status_code == 404

    history = api_client.get(
        f"/api/platform/worlds/saved/{world['world_id']}/revisions",
        params={"user_id": "world-user"},
    )
    assert history.status_code == 200, history.text
    revisions = history.json()["revisions"]
    assert [item["revision"] for item in revisions] == [4, 3, 2, 1]
    assert [item["source"] for item in revisions] == [
        "edited",
        "edited",
        "renamed",
        "created",
    ]
    assert revisions[-1]["name"] == "Evening hall"
    assert revisions[-1]["time_of_day"] == "night"
    assert revisions[-1]["authored_props"] == 1
    assert revisions[0]["authored_props"] == 2
    assert len({item["content_digest"] for item in revisions}) == 4
    comparison = api_client.get(
        "/api/platform/worlds/saved/compare",
        params={
            "user_id": "world-user",
            "from_world_id": world["world_id"],
            "from_revision": 1,
            "to_world_id": world["world_id"],
            "to_revision": 4,
        },
    )
    assert comparison.status_code == 200, comparison.text
    compared = comparison.json()
    assert compared["cross_world"] is False
    assert compared["diff"]["changed"] is True
    assert [item["label"] for item in compared["diff"]["added"]] == ["Fiddle leaf"]
    assert compared["diff"]["removed"] == []
    changed_slot = compared["diff"]["modified"][0]
    assert changed_slot["object_id"] == "authored-01"
    assert changed_slot["label"] == "Warm lamp"
    assert {change["field"] for change in changed_slot["changes"]} == {
        "kind",
        "label",
        "position",
    }
    assert compared["diff"]["metadata_changes"] == [
        {"field": "name", "before": "Evening hall", "after": "Renamed hall"},
        {"field": "time_of_day", "before": "night", "after": "day"},
        {"field": "weather", "before": "fog", "after": "clear"},
    ]
    assert compared["diff"]["before_object_count"] == len(world["world"]["objects"])
    foreign_compare = api_client.get(
        "/api/platform/worlds/saved/compare",
        params={
            "user_id": "someone-else",
            "from_world_id": world["world_id"],
            "from_revision": 1,
            "to_world_id": world["world_id"],
            "to_revision": 4,
        },
    )
    assert foreign_compare.status_code == 403

    restored = api_client.post(
        f"/api/platform/worlds/saved/{world['world_id']}/restore",
        json={"user_id": "world-user", "revision": 1},
    )
    assert restored.status_code == 200, restored.text
    assert restored.json()["restored_from_revision"] == 1
    restored_world = restored.json()["world"]
    assert restored_world["name"] == "Renamed hall"
    assert restored_world["time_of_day"] == "night"
    assert restored_world["weather"] == "fog"
    assert [
        obj["label"] for obj in restored_world["world"]["objects"] if obj.get("authored")
    ] == ["Authored bench"]

    after_restore = api_client.get(
        f"/api/platform/worlds/saved/{world['world_id']}/revisions",
        params={"user_id": "world-user"},
    ).json()["revisions"]
    assert after_restore[0]["revision"] == 5
    assert after_restore[0]["source"] == "restored:1"

    reverted = api_client.post(
        f"/api/platform/worlds/saved/{world['world_id']}/restore",
        json={"user_id": "world-user", "revision": 4},
    )
    assert reverted.status_code == 200, reverted.text
    reverted_world = reverted.json()["world"]
    assert reverted_world["time_of_day"] == "day"
    assert [
        obj["label"] for obj in reverted_world["world"]["objects"] if obj.get("authored")
    ] == ["Warm lamp", "Fiddle leaf"]
    latest_history = api_client.get(
        f"/api/platform/worlds/saved/{world['world_id']}/revisions",
        params={"user_id": "world-user"},
    ).json()["revisions"]
    assert latest_history[0]["revision"] == 6
    assert latest_history[0]["source"] == "restored:4"
    assert len(latest_history) == 6

    foreign_history = api_client.get(
        f"/api/platform/worlds/saved/{world['world_id']}/revisions",
        params={"user_id": "someone-else"},
    )
    assert foreign_history.status_code == 403
    missing_revision = api_client.post(
        f"/api/platform/worlds/saved/{world['world_id']}/restore",
        json={"user_id": "world-user", "revision": 999},
    )
    assert missing_revision.status_code == 404
    invalid_revision = api_client.post(
        f"/api/platform/worlds/saved/{world['world_id']}/restore",
        json={"user_id": "world-user", "revision": 0},
    )
    assert invalid_revision.status_code == 422

    foreign_edit = api_client.post(
        f"/api/platform/worlds/saved/{world['world_id']}/atmosphere",
        json={"user_id": "someone-else", "time_of_day": "day", "weather": "clear"},
    )
    assert foreign_edit.status_code == 403

    invalid_edit = api_client.post(
        f"/api/platform/worlds/saved/{world['world_id']}/atmosphere",
        json={"user_id": "world-user", "time_of_day": "", "weather": "clear"},
    )
    assert invalid_edit.status_code == 422

    missing_edit = api_client.post(
        "/api/platform/worlds/saved/does-not-exist/atmosphere",
        json={"user_id": "world-user", "time_of_day": "day", "weather": "clear"},
    )
    assert missing_edit.status_code == 404

    exported = api_client.get("/api/platform/data/export").json()
    assert exported["saved_worlds"][0]["world_id"] == world["world_id"]
    assert exported["counts"]["saved_worlds"] == 1

    rehearsal = api_client.post(
        "/api/platform/sessions",
        json={
            "user_id": "world-user",
            "workflow_id": "public_speaking_rehearsal",
            "goal": "Rehearse in the saved hall",
            "consent": {
                "local_processing": True,
                "non_clinical_acknowledgement": True,
                "stop_control_acknowledgement": True,
            },
            "experience": {"saved_world_id": world["world_id"]},
            "seed": 7,
        },
    )
    assert rehearsal.status_code == 200, rehearsal.text
    rehearsal_world = rehearsal.json()["experience"]["world"]
    assert rehearsal_world["seed"] == 42
    assert rehearsal_world["time_of_day"] == "day"
    assert rehearsal_world["weather"] == "clear"
    assert [obj["label"] for obj in rehearsal_world["objects"] if obj.get("authored")] == [
        "Warm lamp",
        "Fiddle leaf",
    ]

    invalid = api_client.post(
        "/api/platform/worlds/saved",
        json={
            "user_id": "world-user",
            "name": "Nowhere",
            "template_id": "not-a-template",
        },
    )
    assert invalid.status_code in (400, 422)

    branch = api_client.post(
        f"/api/platform/worlds/saved/{world['world_id']}/branch",
        json={
            "user_id": "world-user",
            "name": "Morning variant",
            "time_of_day": "morning",
            "weather": "clear",
        },
    )
    assert branch.status_code == 200, branch.text
    variant = branch.json()
    assert variant["parent_world_id"] == world["world_id"]
    assert variant["seed"] == 42
    assert variant["time_of_day"] == "morning"
    assert variant["world"]["template_id"] == world["world"]["template_id"]
    assert [obj["label"] for obj in variant["world"]["objects"] if obj.get("authored")] == [
        "Warm lamp",
        "Fiddle leaf",
    ]

    bad_prop = api_client.post(
        "/api/platform/worlds/saved",
        json={
            "user_id": "world-user",
            "name": "Bad prop",
            "template_id": "presentation_hall",
            "authored_props": [{"kind": "volcano", "label": "Bad", "x": 0, "z": 0}],
        },
    )
    assert bad_prop.status_code == 422

    foreign_branch = api_client.post(
        f"/api/platform/worlds/saved/{world['world_id']}/branch",
        json={
            "user_id": "someone-else",
            "name": "Stolen variant",
            "time_of_day": "morning",
            "weather": "clear",
        },
    )
    assert foreign_branch.status_code == 403

    deleted_variant = api_client.delete(
        f"/api/platform/worlds/saved/{variant['world_id']}",
        params={"user_id": "world-user"},
    )
    assert deleted_variant.status_code == 204

    foreign_delete = api_client.delete(
        f"/api/platform/worlds/saved/{world['world_id']}",
        params={"user_id": "someone-else"},
    )
    assert foreign_delete.status_code == 403

    deleted = api_client.delete(
        f"/api/platform/worlds/saved/{world['world_id']}",
        params={"user_id": "world-user"},
    )
    assert deleted.status_code == 204
    remaining = api_client.get(
        "/api/platform/worlds/saved", params={"user_id": "world-user"}
    ).json()
    assert remaining["worlds"] == []

    missing = api_client.post(
        "/api/platform/sessions",
        json={
            "user_id": "world-user",
            "workflow_id": "public_speaking_rehearsal",
            "goal": "Rehearse in a deleted hall",
            "consent": {
                "local_processing": True,
                "non_clinical_acknowledgement": True,
                "stop_control_acknowledgement": True,
            },
            "experience": {"saved_world_id": world["world_id"]},
        },
    )
    assert missing.status_code in (400, 404, 422)


async def test_data_integrity_detects_orphans_and_corrupt_records(platform):
    await _create(platform)
    clean = await platform.data_integrity()
    assert clean["ok"] is True
    assert clean["issues"] == []
    assert clean["foreign_key_violations"] == []
    assert clean["counts"]["sessions"] == 1
    assert clean["checked_at"]

    db = await aiosqlite.connect(platform.store._db_path)
    try:
        await db.execute("PRAGMA foreign_keys = OFF")
        await db.execute(
            """INSERT INTO platform_events (session_id, seq, type, phase, payload_json)
               VALUES (?, ?, ?, ?, ?)""",
            ("missing-session", 1, "test.orphan", "intake", "{}"),
        )
        await db.execute(
            """INSERT INTO platform_apit_registrations
               (registration_id, experiment_id, protocol_version, protocol_digest,
                plan_version, plan_json, plan_digest, note, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "reg_corrupt",
                "integrity-experiment",
                "apit-v2.2",
                "0" * 64,
                "apit-analysis-plan-v1.1",
                "{}",
                "1" * 64,
                "",
                "2026-01-01T00:00:00+00:00",
            ),
        )
        await db.execute(
            """INSERT INTO platform_authored_preparation_protocols
               (protocol_id, digest, content_class, title, protocol_json, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                "corrupt-protocol",
                "2" * 64,
                "general_relaxation",
                "Corrupt",
                "{not-json",
                "2026-01-01T00:00:00+00:00",
            ),
        )
        await db.commit()
    finally:
        await db.close()

    report = await platform.data_integrity()
    assert report["ok"] is False
    codes = {issue["code"] for issue in report["issues"]}
    assert {"orphan_events", "registration_protocol_digest", "authored_protocol_digest"} <= codes
    orphan = next(issue for issue in report["issues"] if issue["code"] == "orphan_events")
    assert orphan["count"] == 1
    assert orphan["sample_ids"] == ["missing-session"]
    assert report["foreign_key_violations"]
    assert "never repairs" in report["note"]

async def test_interrupted_session_recovers_and_rejects_stale_work(platform):
    snapshot = await _create(platform)
    session_id = snapshot["session"]["session_id"]
    await _answer_open_trial(platform, session_id)
    baseline_events = await platform.store.list_events(session_id)

    path = platform.store._db_path
    restarted = PlatformService(PlatformStore(path))
    await restarted.store.initialize()
    reopened = await restarted.snapshot(session_id)
    assert reopened["session"]["status"] == "active"
    assert reopened["session"]["phase"] == "baseline"
    assert reopened["events"] == baseline_events
    assert reopened["open_trial"] is None
    assert len(await restarted.store.list_trials(session_id)) == 1

    await restarted.set_status(session_id, "pause")
    paused = await restarted.snapshot(session_id)
    assert paused["session"]["status"] == "paused"
    with pytest.raises(PlatformConflict, match="not active"):
        await restarted.advance(session_id, PhaseAdvance())

    await restarted.set_status(session_id, "resume")
    resumed = await restarted.snapshot(session_id)
    assert resumed["session"]["status"] == "active"
    advanced = await restarted.advance(
        session_id, PhaseAdvance(payload={"skipped": True, "reason": "resume after interruption"})
    )
    assert advanced["session"]["phase"] == "preparation"

    await restarted.set_status(session_id, "cancel")
    cancelled = await restarted.snapshot(session_id)
    assert cancelled["session"]["status"] == "cancelled"
    with pytest.raises(PlatformConflict, match="terminal"):
        await restarted.set_status(session_id, "cancel")
    with pytest.raises(PlatformConflict, match="not active"):
        await restarted.advance(session_id, PhaseAdvance())


async def test_concurrent_duplicate_answer_is_rejected_once(platform):
    snapshot = await _create(platform)
    session_id = snapshot["session"]["session_id"]
    trial = snapshot["open_trial"]
    assert trial is not None
    stored = await platform.store.get_trial(trial["trial_id"])
    answer = stored["answer"]

    second = PlatformService(PlatformStore(platform.store._db_path))
    await second.store.initialize()

    def request() -> TrainingAnswer:
        return TrainingAnswer(
            trial_id=trial["trial_id"], answer=answer, confidence=4, latency_ms=250
        )

    results = await asyncio.gather(
        platform.answer_trial(session_id, request()),
        second.answer_trial(session_id, request()),
        return_exceptions=True,
    )
    successes = [result for result in results if isinstance(result, dict)]
    conflicts = [result for result in results if isinstance(result, PlatformConflict)]
    assert len(successes) == 1
    assert len(conflicts) == 1
    assert "already answered" in str(conflicts[0])

    final = await platform.store.get_trial(trial["trial_id"])
    assert final["status"] == "answered"
    events = await platform.store.list_events(session_id)
    assert [event["type"] for event in events].count("training.answered") == 1
    observations = await platform.store.list_observations(session_id)
    assert (
        sum(1 for observation in observations if observation["kind"] == "task_response") == 1
    )

async def test_trials_csv_export_is_scoped_and_formula_safe(platform):
    snapshot = await _create(platform)
    session_id = snapshot["session"]["session_id"]
    await _answer_open_trial(platform, session_id)

    result = await platform.export_trials_csv("pilot-user")
    assert result["row_count"] == 1
    assert result["filename"].startswith("imagina-trials-")
    rows = list(csv.DictReader(io.StringIO(result["content"])))
    assert len(rows) == 1
    assert rows[0]["user_id"] == "pilot-user"
    assert rows[0]["session_id"] == session_id
    assert rows[0]["phase"] == "baseline"
    assert rows[0]["status"] == "answered"
    assert rows[0]["score"] in {"0.0", "1.0"}

    empty = await platform.export_trials_csv("another-user")
    assert empty["row_count"] == 0
    assert empty["content"].splitlines()[0].startswith("user_id,session_id")

    trial = (await platform.store.list_trials(session_id))[0]
    db = await aiosqlite.connect(platform.store._db_path)
    try:
        await db.execute(
            "UPDATE platform_trials SET response_json = ? WHERE trial_id = ?",
            ('=HYPERLINK("https://example.invalid")', trial["trial_id"]),
        )
        await db.commit()
    finally:
        await db.close()
    escaped = await platform.export_trials_csv("pilot-user")
    rows = list(csv.DictReader(io.StringIO(escaped["content"])))
    assert rows[0]["response_json"].startswith("'=")
