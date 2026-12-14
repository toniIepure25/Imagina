"""Tests for registered N-of-1 design templates (design records, not evidence)."""
from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from app.api import platform as platform_api
from app.core.platform import protocols
from app.core.platform.contracts import ConsentIn, SessionCreate, iso, utcnow
from app.core.platform.errors import PlatformError, PlatformInvalid, PlatformNotFound
from app.core.platform.service import PlatformService
from app.core.platform.store import PlatformStore


@pytest.fixture
async def platform():
    root = Path(__file__).resolve().parents[3] / ".pytest_tmp2" / "protocols" / uuid.uuid4().hex
    root.mkdir(parents=True, exist_ok=True)
    service = PlatformService(PlatformStore(str(root / "platform.db")))
    await service.store.initialize()
    return service


async def _register(service: PlatformService, user_id: str = "researcher-1") -> dict:
    return await service.register_protocol(
        user_id=user_id,
        contrast="guided_vs_rehearsal",
        primary_dimension="scene_reconstruction",
        sessions_per_arm=4,
        retention_days=14,
        seed=20261126,
    )


async def _completed_session(
    service: PlatformService,
    *,
    user_id: str,
    dimension: str,
    score: float,
    phase: str = "complete",
) -> str:
    snapshot = await service.create_session(
        SessionCreate(
            user_id=user_id,
            workflow_id="imagination_training",
            goal="Practise a dimension for a registered design",
            consent=ConsentIn(
                local_processing=True,
                non_clinical_acknowledgement=True,
                stop_control_acknowledgement=True,
            ),
            seed=11,
        )
    )
    session_id = snapshot["session"]["session_id"]
    assigned_at = iso(utcnow())
    await service.store.assign_trial(
        session_id,
        phase="training",
        exercise_id="scene-recall-v1",
        dimension=dimension,
        difficulty=0.4,
        trial_index=1,
        item={},
        answer={},
        assigned_at=assigned_at,
    )
    trial = next(
        item
        for item in await service.store.list_trials(session_id)
        if item["phase"] == "training"
    )
    await service.store.answer_trial(
        trial["trial_id"],
        response={},
        correct=score >= 0.5,
        score=score,
        confidence=6,
        latency_ms=1200,
        answered_at=assigned_at,
    )
    if phase == "complete":
        await service.store.update_session(
            session_id, phase="complete", status="completed", completed_at=assigned_at
        )
    return session_id


def test_paired_summary_is_descriptive_and_requires_three_pairs():
    plan = protocols.build_plan(
        contrast="guided_vs_rehearsal",
        primary_dimension="scene_reconstruction",
        sessions_per_arm=4,
        retention_days=14,
        seed=5,
    )
    links = [
        {
            "slot_index": item["session_index"],
            "arm": item["arm"],
            "session_id": f"s{item['session_index']}",
            "score": 0.8 if item["arm"] == "A" else 0.5,
        }
        for item in plan["schedule"][:6]
    ]
    summary = protocols.paired_summary(plan, links)
    assert summary["status"] == "descriptive_only"
    assert summary["complete_pairs"] == 3
    assert summary["median_difference"] == 0.3
    assert summary["mean_difference"] == 0.3
    assert summary["bootstrap_resamples"] == 4000
    low, high = summary["bootstrap_interval"]
    assert low <= summary["median_difference"] <= high
    assert any("no causal claim" in item for item in summary["warnings"])

    sparse = protocols.paired_summary(plan, links[:3])
    assert sparse["status"] == "insufficient_pairs"
    assert sparse["median_difference"] is None
    assert sparse["bootstrap_interval"] is None


async def test_attach_sessions_in_planned_order_and_analyse(platform: PlatformService):
    record = await _register(platform, user_id="attached-user")
    schedule = record["plan"]["schedule"]
    for slot in schedule:
        session_id = await _completed_session(
            platform,
            user_id="attached-user",
            dimension="scene_reconstruction",
            score=0.8 if slot["arm"] == "A" else 0.5,
        )
        detail = await platform.attach_protocol_session(
            record["registration_id"], "attached-user", session_id
        )
        assert detail["attachments"][-1]["slot_index"] == slot["session_index"]
        assert detail["attachments"][-1]["arm"] == slot["arm"]

    assert detail["attached_sessions"] == len(schedule)
    assert detail["next_slot"] is None
    assert detail["analysis"]["complete_pairs"] == record["sessions_per_arm"]
    assert detail["analysis"]["median_difference"] == 0.3
    assert detail["analysis"]["status"] == "descriptive_only"
    assert any("self-selected" in item for item in detail["analysis"]["warnings"])

    detached = await platform.detach_protocol_session(
        record["registration_id"], "attached-user"
    )
    assert detached["attached_sessions"] == len(schedule) - 1
    assert detached["next_slot"] == len(schedule)
    with pytest.raises(PlatformError) as duplicate:
        await platform.attach_protocol_session(
            record["registration_id"], "attached-user", detail["attachments"][0]["session_id"]
        )
    assert "already attached" in duplicate.value.message
    reattached = await _completed_session(
        platform,
        user_id="attached-user",
        dimension="scene_reconstruction",
        score=0.5,
    )
    detail = await platform.attach_protocol_session(
        record["registration_id"], "attached-user", reattached
    )
    assert detail["attached_sessions"] == len(schedule)

    await platform.withdraw_protocol(record["registration_id"], "attached-user")
    assert await platform.store.list_protocol_sessions(
        record["registration_id"], "attached-user"
    ) == []


async def test_attach_rejects_incomplete_wrong_dimension_and_other_user(
    platform: PlatformService,
):
    record = await _register(platform, user_id="attach-owner")
    incomplete = await _completed_session(
        platform,
        user_id="attach-owner",
        dimension="scene_reconstruction",
        score=0.7,
        phase="training",
    )
    with pytest.raises(Exception) as conflict:
        await platform.attach_protocol_session(
            record["registration_id"], "attach-owner", incomplete
        )
    assert "completed session" in str(conflict.value)

    wrong = await _completed_session(
        platform, user_id="attach-owner", dimension="mental_rotation", score=0.7
    )
    with pytest.raises(PlatformInvalid):
        await platform.attach_protocol_session(
            record["registration_id"], "attach-owner", wrong
        )

    other = await _completed_session(
        platform, user_id="someone-else", dimension="scene_reconstruction", score=0.7
    )
    with pytest.raises(Exception) as forbidden:
        await platform.attach_protocol_session(
            record["registration_id"], "attach-owner", other
        )
    assert "another pseudonym" in str(forbidden.value)


def test_plan_is_balanced_and_deterministic():
    plan = protocols.build_plan(
        contrast="guided_vs_rehearsal",
        primary_dimension="scene_reconstruction",
        sessions_per_arm=5,
        retention_days=14,
        seed=7,
    )
    arms = [item["arm"] for item in plan["schedule"]]
    assert arms.count("A") == 5
    assert arms.count("B") == 5
    assert plan["total_sessions"] == 10
    replay = protocols.build_plan(
        contrast="guided_vs_rehearsal",
        primary_dimension="scene_reconstruction",
        sessions_per_arm=5,
        retention_days=14,
        seed=7,
    )
    assert replay == plan
    assert protocols.plan_digest(replay) == protocols.plan_digest(plan)


def test_plan_digest_changes_with_design():
    base = protocols.build_plan(
        contrast="guided_vs_rehearsal",
        primary_dimension="scene_reconstruction",
        sessions_per_arm=4,
        retention_days=14,
        seed=1,
    )
    other = protocols.build_plan(
        contrast="guided_vs_rehearsal",
        primary_dimension="scene_reconstruction",
        sessions_per_arm=4,
        retention_days=21,
        seed=1,
    )
    assert protocols.plan_digest(base) != protocols.plan_digest(other)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"contrast": "unknown", "primary_dimension": "scene_reconstruction"},
        {"contrast": "guided_vs_rehearsal", "primary_dimension": "charisma"},
        {"contrast": "guided_vs_rehearsal", "primary_dimension": "scene_reconstruction", "sessions_per_arm": 2},
        {"contrast": "guided_vs_rehearsal", "primary_dimension": "scene_reconstruction", "retention_days": 3},
    ],
)
def test_plan_rejects_out_of_range_design(kwargs):
    values = {
        "contrast": "guided_vs_rehearsal",
        "primary_dimension": "scene_reconstruction",
        "sessions_per_arm": 4,
        "retention_days": 14,
        "seed": 3,
    }
    values.update(kwargs)
    with pytest.raises(PlatformInvalid):
        protocols.build_plan(**values)


async def test_registration_round_trip_and_scope(platform: PlatformService):
    record = await _register(platform)
    assert record["status"] == "registered"
    assert record["content_digest"] == protocols.plan_digest(record["plan"])
    assert len(record["content_digest"]) == 64

    listed = await platform.list_protocols("researcher-1")
    assert [item["registration_id"] for item in listed["registrations"]] == [
        record["registration_id"]
    ]
    assert await platform.list_protocols("someone-else") == {
        "user_id": "someone-else",
        "registrations": [],
    }

    with pytest.raises(PlatformNotFound):
        await platform.withdraw_protocol(record["registration_id"], "someone-else")
    withdrawn = await platform.withdraw_protocol(record["registration_id"], "researcher-1")
    assert withdrawn["withdrawn"] is True
    assert (await platform.list_protocols("researcher-1"))["registrations"] == []


async def test_export_contains_design_and_erasure_removes_it(platform: PlatformService):
    record = await _register(platform, user_id="researcher-2")
    exported = await platform.export_all_data()
    assert exported["registered_protocols"][0]["registration_id"] == record["registration_id"]
    assert exported["registered_protocols"][0]["content_digest"] == record["content_digest"]
    assert exported["counts"]["registered_protocols"] == 1
    assert exported["protocol_sessions"] == []

    erased = await platform.delete_user_data("researcher-2", "ERASE USER")
    assert erased["counts"]["registered_protocols"] == 1
    assert (await platform.export_all_data())["registered_protocols"] == []


async def test_export_includes_authored_preparation_protocols(platform: PlatformService):
    await platform.store.insert_authored_preparation_protocol(
        {
            "protocol_id": "authored-export-1",
            "digest": "digest-export-1",
            "content_class": "user_authored",
            "title": "Export check",
            "protocol_json": "{}",
            "created_at": "2026-12-07T00:00:00+00:00",
        }
    )

    await platform.store.create_preparation_authorization(
        {
            "authorization_id": "authorization-export-1",
            "protocol_id": "authored-export-1",
            "protocol_version": "v1",
            "protocol_digest": "digest-export-1",
            "decision": "approved",
            "scope": "local_research",
            "rationale": "export test",
            "authorized_by": "reviewer-export-1",
            "review_ids": [],
            "attestation": True,
            "decided_at": "2026-12-07T00:00:00+00:00",
            "recorded_at": "2026-12-07T00:00:00+00:00",
        }
    )

    exported = await platform.export_all_data()

    assert exported["counts"]["authored_protocols"] == 1
    assert exported["authored_protocols"][0]["protocol_id"] == "authored-export-1"
    assert exported["authored_protocols"][0]["title"] == "Export check"
    assert exported["counts"]["preparation_authorizations"] == 1
    assert exported["preparation_authorizations"][0]["authorization_id"] == "authorization-export-1"


async def test_api_contract(platform: PlatformService, monkeypatch):
    monkeypatch.setattr(platform_api, "platform_service", platform)
    app = FastAPI()

    @app.exception_handler(PlatformError)
    async def _handle(_request, exc: PlatformError):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    app.include_router(platform_api.router)
    client = TestClient(app)

    templates = client.get("/api/platform/research/protocols/templates")
    assert templates.status_code == 200
    assert len(templates.json()["contrasts"]) == 3
    assert "scene_reconstruction" in templates.json()["dimensions"]

    bad = client.post(
        "/api/platform/research/protocols",
        json={
            "user_id": "p1",
            "contrast": "guided_vs_rehearsal",
            "primary_dimension": "scene_reconstruction",
            "sessions_per_arm": 2,
            "retention_days": 14,
        },
    )
    assert bad.status_code == 422

    created = client.post(
        "/api/platform/research/protocols",
        json={
            "user_id": "p1",
            "contrast": "adaptive_vs_fixed",
            "primary_dimension": "mental_rotation",
            "sessions_per_arm": 3,
            "retention_days": 7,
            "seed": 11,
        },
    )
    assert created.status_code == 201
    registration_id = created.json()["registration_id"]
    assert created.json()["boundary"].startswith("Registered design only")

    assert client.get("/api/platform/research/protocols", params={"user_id": "p1"}).json()[
        "registrations"
    ][0]["registration_id"] == registration_id
    analysis = client.get(
        f"/api/platform/research/protocols/{registration_id}/analysis",
        params={"user_id": "p1"},
    )
    assert analysis.status_code == 200
    assert analysis.json()["analysis"]["status"] == "insufficient_pairs"
    assert analysis.json()["attached_sessions"] == 0
    missing = client.post(
        f"/api/platform/research/protocols/{registration_id}/sessions",
        json={"user_id": "p1", "session_id": "unknown-session"},
    )
    assert missing.status_code == 404
    assert client.delete(
        f"/api/platform/research/protocols/{registration_id}", params={"user_id": "other"}
    ).status_code == 404
    assert client.delete(
        f"/api/platform/research/protocols/{registration_id}", params={"user_id": "p1"}
    ).json()["withdrawn"] is True
