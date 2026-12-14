import time

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import app
from app.storage.database import init_db


@pytest.fixture(autouse=True)
async def setup_db(tmp_path, monkeypatch):
    db_path = str(tmp_path / "test.db")
    monkeypatch.setattr("app.storage.database.DB_PATH", db_path)
    await init_db()


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def test_health(client: AsyncClient):
    r = await client.get("/api/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"


async def test_untrusted_host_is_rejected():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://evil.test") as c:
        r = await c.get("/api/health")
    assert r.status_code == 400


async def test_security_headers_are_global(client: AsyncClient):
    r = await client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert r.headers["x-frame-options"] == "DENY"
    assert "microphone=()" in r.headers["permissions-policy"]
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["cross-origin-opener-policy"] == "same-origin"
    assert r.headers["cross-origin-resource-policy"] == "same-origin"
    assert r.headers["x-permitted-cross-domain-policies"] == "none"


async def test_studio_responses_are_not_browser_cached(client: AsyncClient):
    r = await client.get("/animus/studio/does-not-exist")
    assert r.status_code == 404
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["x-content-type-options"] == "nosniff"


async def test_tasks(client: AsyncClient):
    r = await client.get("/api/tasks")
    assert r.status_code == 200
    tasks = r.json()
    assert len(tasks) >= 3


async def test_session_lifecycle(client: AsyncClient):
    r = await client.post(
        "/api/sessions",
        json={
            "display_name": "smoke",
            "task_id": "corridor_simple",
            "safety_disclaimer_acknowledged": True,
        },
    )
    assert r.status_code == 200
    sid = r.json()["session_id"]

    r = await client.post(
        f"/api/sessions/{sid}/baseline",
        json={"focus": 7, "relaxation": 5, "vividness": 6, "fatigue": 2},
    )
    assert r.status_code == 200

    r = await client.post(f"/api/sessions/{sid}/start")
    assert r.status_code == 200
    assert r.json()["status"] == "running"

    r = await client.post(
        f"/api/sessions/{sid}/self-report",
        json={
            "vividness": 7, "stability": 6, "focus": 7, "relaxation": 5,
            "effort": 5, "fatigue": 3, "distraction": 2,
        },
    )
    assert r.status_code == 200

    r = await client.post(f"/api/sessions/{sid}/stop")
    assert r.status_code == 200
    assert r.json()["status"] == "completed"

    r = await client.get(f"/api/sessions/{sid}/summary")
    assert r.status_code == 200
    assert r.json()["session_id"] == sid


async def test_start_without_baseline_returns_conflict(client: AsyncClient):
    r = await client.post(
        "/api/sessions",
        json={
            "display_name": "smoke",
            "task_id": "corridor_simple",
            "safety_disclaimer_acknowledged": True,
        },
    )
    assert r.status_code == 200
    sid = r.json()["session_id"]

    r = await client.post(f"/api/sessions/{sid}/start")
    assert r.status_code == 409
    assert "Baseline is required" in r.text


def test_session_websocket_rejects_foreign_origin():
    with TestClient(app) as client:
        with pytest.raises(WebSocketDisconnect) as exc:
            with client.websocket_connect(
                "/ws/sessions/s_not_created",
                headers={"origin": "https://evil.test"},
            ):
                pass
    assert exc.value.code == 1008


def test_second_tab_replaces_the_first_session_socket():
    with TestClient(app) as client:
        created = client.post(
            "/api/sessions", json={"display_name": "multi-tab", "task_id": "corridor_simple"}
        )
        session_id = created.json()["session_id"]
        with client.websocket_connect(f"/ws/sessions/{session_id}") as first:
            with client.websocket_connect(f"/ws/sessions/{session_id}") as second:
                with pytest.raises(WebSocketDisconnect) as exc:
                    first.receive_json()
                assert exc.value.code == 1000
                second.send_json({"type": "unknown"})
                assert second.receive_json()["type"] == "session_error"


async def test_oversized_api_body_is_rejected(client: AsyncClient):
    r = await client.post(
        "/api/sessions",
        content=b"x" * 2_000_001,
        headers={"content-type": "application/json"},
    )
    assert r.status_code == 413
    assert r.json()["detail"]["code"] == "request_too_large"
    assert r.headers["cache-control"] == "no-store"


def test_start_session_uses_server_baseline_not_client_payload(monkeypatch):
    captured: list[tuple] = []

    async def fake_loop(*args):
        captured.append(args)

    monkeypatch.setattr("app.main.run_session_loop", fake_loop)

    with TestClient(app) as client:
        created = client.post(
            "/api/sessions", json={"display_name": "baseline-source", "task_id": "corridor_simple"}
        )
        session_id = created.json()["session_id"]
        with client.websocket_connect(f"/ws/sessions/{session_id}") as ws:
            ws.send_json({"type": "start_session", "baseline": {"focus": 999}})
            deadline = time.monotonic() + 2
            while not captured and time.monotonic() < deadline:
                time.sleep(0.01)

    assert captured == [(session_id, "improving_user", 42)]


def test_start_session_reports_missing_session():
    with TestClient(app) as client:
        with client.websocket_connect("/ws/sessions/s_missing") as ws:
            ws.send_json({"type": "start_session"})
            message = ws.receive_json()

    assert message["type"] == "session_error"
    assert message["payload"]["message"] == "Session not found"


def test_start_session_rejects_invalid_seed():
    with TestClient(app) as client:
        created = client.post(
            "/api/sessions", json={"display_name": "seed-validation", "task_id": "corridor_simple"}
        )
        session_id = created.json()["session_id"]
        with client.websocket_connect(f"/ws/sessions/{session_id}") as ws:
            ws.send_json({"type": "start_session", "seed": "not-an-integer"})
            message = ws.receive_json()

    assert message["type"] == "session_error"
    assert "seed must be an integer" in message["payload"]["message"]


def test_start_replay_rejects_invalid_speed():
    with TestClient(app) as client:
        created = client.post(
            "/api/sessions", json={"display_name": "speed-validation", "task_id": "corridor_simple"}
        )
        session_id = created.json()["session_id"]
        with client.websocket_connect(f"/ws/sessions/{session_id}") as ws:
            ws.send_json({"type": "start_replay", "speed": 0})
            message = ws.receive_json()

    assert message["type"] == "session_error"
    assert "speed must be a number" in message["payload"]["message"]


def test_start_session_rejects_unknown_scenario():
    with TestClient(app) as client:
        created = client.post(
            "/api/sessions", json={"display_name": "scenario-validation", "task_id": "corridor_simple"}
        )
        session_id = created.json()["session_id"]
        with client.websocket_connect(f"/ws/sessions/{session_id}") as ws:
            ws.send_json({"type": "start_session", "scenario": "not-a-scenario"})
            message = ws.receive_json()

    assert message["type"] == "session_error"
    assert "Unknown scenario" in message["payload"]["message"]


def test_replay_demo_rejects_unknown_scenario():
    with TestClient(app) as client:
        response = client.post("/api/replay/demo", json={"scenario": "not-a-scenario"})

    assert response.status_code == 422
    assert "Unknown scenario" in response.text


async def test_create_session_rejects_unknown_scenario(client: AsyncClient):
    r = await client.post("/api/sessions", json={"scenario": "not-a-scenario"})
    assert r.status_code == 422
    assert "Unknown scenario" in r.json()["detail"]


async def test_dataset_route_rejects_unsafe_id(client: AsyncClient):
    r = await client.get("/api/datasets/bad.id/manifest")
    assert r.status_code == 422


async def test_synthetic_study_rejects_unsafe_id(client: AsyncClient):
    r = await client.post(
        "/api/synthetic-runtime/studies",
        json={"study_id": "..\\escape"},
        headers={"Idempotency-Key": "test-unsafe-study"},
    )
    assert r.status_code == 422

PLATFORM_RESPONSE_KEYS = {
    "/api/platform/capabilities": {
        "claim_statement",
        "engines",
        "neural",
        "operating_ceiling",
        "prohibited_claims",
        "scientific_notes",
    },
    "/api/platform/catalog": {
        "exercises",
        "generation_providers",
        "protocols",
        "rehearsal_difficulties",
        "scenarios",
        "workflows",
        "worlds",
    },
    "/api/platform/protocols": {"protocols"},
    "/api/platform/worlds": {"templates"},
    "/api/platform/data/summary": {
        "claim_ceiling",
        "counts",
        "network_sync",
        "storage",
        "telemetry",
    },
    "/api/platform/data/integrity": {
        "checked_at",
        "counts",
        "foreign_key_violations",
        "issues",
        "note",
        "ok",
    },
    "/api/platform/apit/protocol": {
        "condition_delivery",
        "conditions",
        "design",
        "difficulty_policy",
        "expectancy",
        "experiment_id",
        "limitations",
        "outcome_dimensions",
        "prohibited_claims",
        "protocol_digest",
        "protocol_version",
        "randomization",
        "retention_policy",
        "stage_exercises",
        "stage_exercises_by_condition",
        "stages",
        "title",
        "transfer_exercise_id",
        "trials_per_stage",
    },
    "/api/platform/research/protocols/templates": {
        "analysis_plan",
        "boundary",
        "contrasts",
        "dimensions",
        "retention_days_range",
        "sessions_per_arm_range",
        "stopping_rule",
    },
    "/api/platform/scenarios": {"builtin", "custom"},
}


@pytest.mark.parametrize("path,expected", sorted(PLATFORM_RESPONSE_KEYS.items()))
async def test_platform_response_keys_are_stable(client: AsyncClient, path, expected):
    response = await client.get(path)
    assert response.status_code == 200, response.text
    body = response.json()
    assert isinstance(body, dict)
    assert set(body) == expected

@pytest.mark.parametrize(
    "path",
    [
        "/api/imagina/protocols/%2e%2e/%2e%2e/Windows",
        "/api/imagina/protocols/a%5Cb",
        "/api/imagina/protocols/C:",
        "/api/imagina/protocols/C:temp",
    ],
)
async def test_unsafe_resource_paths_are_rejected(client: AsyncClient, path: str):
    response = await client.get(path)
    assert response.status_code == 400
    assert response.json() == {"detail": "unsafe resource path"}


async def test_ordinary_resource_paths_are_not_blocked(client: AsyncClient):
    response = await client.get("/api/imagina/protocols/ordinary-user")
    assert response.status_code == 200
    colon = await client.get("/api/imagina/protocols/user:1")
    assert colon.status_code == 200

