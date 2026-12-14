"""Tests for the unified IMAGINA platform (HYPERION, EIDOLON, HYPNOS, and orchestration)."""
from __future__ import annotations

import asyncio
import base64
import csv
import io
import json
import os
import random
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import aiosqlite
import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api import platform as platform_api
from app.core.platform import adaptive, eidolon, hypnos, phase_contrast, signing, tasks, world_diff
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
from app.core.platform.service import PlatformService, _project_stat, integrity_digest
from app.core.platform.store import (
    DuplicateEventConflict,
    PlatformStore,
    SessionPhaseConflict,
    SessionStatusConflict,
)
from app.core.platform.tasks import EXERCISES, EXERCISES_BY_ID, expected_chance, generate_item, score_item
from app.main import _finite_error_value
from app.schemas.platform import RestoreWorldRevisionRequest
from app.storage import database, migration_runner
from app.storage.migration_runner import current_version, run_migrations
from app.storage.migrations import v001_legacy_schema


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


def test_sequence_chance_is_not_reported_as_a_single_level():
    assert expected_chance("sequence-order-v1") is None


def test_scene_chance_is_not_reported_as_zero():
    assert expected_chance("scene-recall-v1") is None


@pytest.mark.parametrize(
    ("exercise_id", "key"),
    [
        ("rotation-v1", "relation"),
        ("source-attribution-v1", "source"),
        ("fold-v1", "choice"),
        ("assembly-v1", "choice"),
    ],
)
def test_expected_chance_matches_random_choice_responding(exercise_id, key):
    rng = random.Random(20261203)
    trials = 4_000
    total = 0.0
    for seed in range(trials):
        public, answer = generate_item(exercise_id, 0.5, seed)
        response = {key: rng.choice(public["options"])}
        score, _, _ = score_item(exercise_id, answer, response)
        total += score
    observed = total / trials
    assert abs(observed - expected_chance(exercise_id)) < 0.025


def test_navigation_endpoints_are_not_clustered():
    """A blind modal-cell guess must not beat the declared 1/25 chance level."""
    counts: dict[tuple[int, int], int] = {}
    trials = 2_000
    for seed in range(trials):
        _, answer = generate_item("navigation-v1", 0.5, seed)
        cell = tuple(answer["cell"])
        counts[cell] = counts.get(cell, 0) + 1
    assert len(counts) == 24
    assert (0, 0) not in counts
    assert max(counts.values()) / trials < 0.08


def test_navigation_forward_load_increases_with_difficulty():
    medians = []
    for difficulty in (0.0, 0.5, 1.0):
        counts = sorted(
            generate_item("navigation-v1", difficulty, seed)[0]["moves"].count("forward 1")
            for seed in range(400)
        )
        medians.append(counts[len(counts) // 2])
    assert medians[0] < medians[1] < medians[2]


def test_expected_chance_matches_random_navigation_responding():
    rng = random.Random(20261204)
    trials = 5_000
    total = 0.0
    for seed in range(trials):
        _, answer = generate_item("navigation-v1", 0.5, seed)
        response = {"cell": [rng.randrange(5), rng.randrange(5)]}
        score, _, _ = score_item("navigation-v1", answer, response)
        total += score
    assert abs(total / trials - expected_chance("navigation-v1")) < 0.015


def _sensor_consent() -> ConsentIn:
    return ConsentIn(
        local_processing=True,
        non_clinical_acknowledgement=True,
        stop_control_acknowledgement=True,
        optional_sensors=True,
    )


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


async def test_streamed_export_matches_in_memory_export(platform, tmp_path):
    await _create(platform)
    expected = await platform.export_all_data()
    expected.pop("integrity")
    target = tmp_path / "streamed-export.json"
    result = await platform.export_all_data_to_path(target)
    streamed = json.loads(target.read_text(encoding="utf-8"))
    assert streamed["scope"] == expected["scope"]
    assert "Legacy ANIMUS Studio" in streamed["scope"]
    digest = streamed.pop("integrity")["digest"]
    assert digest == result["digest"]
    assert digest == integrity_digest(streamed)
    def strip_timestamps(value):
        if isinstance(value, dict):
            return {
                key: strip_timestamps(item)
                for key, item in value.items()
                if key not in {"exported_at", "generated_at", "digest"}
            }
        if isinstance(value, list):
            return [strip_timestamps(item) for item in value]
        return value

    left = strip_timestamps(streamed)
    right = strip_timestamps(expected)

    def first_difference(a, b, path=""):
        if type(a) is not type(b):
            return f"{path}: type {type(a)} != {type(b)}"
        if isinstance(a, dict):
            for key in sorted(set(a) | set(b)):
                if key not in a or key not in b:
                    return f"{path}.{key}: missing"
                found = first_difference(a[key], b[key], f"{path}.{key}")
                if found:
                    return found
            return None
        if isinstance(a, list):
            if len(a) != len(b):
                return f"{path}: length {len(a)} != {len(b)}"
            for index, (left_item, right_item) in enumerate(zip(a, b)):
                found = first_difference(left_item, right_item, f"{path}[{index}]")
                if found:
                    return found
            return None
        if a != b:
            return f"{path}: {a!r} != {b!r}"
        return None

    difference = first_difference(left, right)
    assert difference is None, difference
    assert not (tmp_path / "streamed-export.json.sections").exists()


async def test_backup_preserves_session_and_is_verifiable(platform, tmp_path):
    created = await _create(platform)
    session_id = created["session"]["session_id"]
    backup = await platform.store.backup_to(tmp_path / "backup.db")

    assert backup["integrity"] == "ok"
    assert backup["sessions"] >= 1
    assert backup["migration_version"] >= 1
    assert backup["table_counts"]["sessions"] == backup["sessions"]
    from app.core.platform.store import _DATA_TABLES

    assert set(backup["table_counts"]) == set(_DATA_TABLES)

    restored = PlatformService(PlatformStore(backup["path"]))
    await restored.store.initialize()
    snapshot = await restored.snapshot(session_id)
    assert snapshot["session"]["workflow_id"] == "public_speaking_rehearsal"
    assert snapshot["session"]["phase"] == created["session"]["phase"]


async def test_backup_rejects_the_live_database(platform):
    with pytest.raises(ValueError, match="different file-backed database"):
        await platform.store.backup_to(platform.store._db_path)


async def test_failed_backup_preserves_the_previous_backup(platform, tmp_path):
    target = tmp_path / "backup.db"
    first = await platform.store.backup_to(target)
    assert first["integrity"] == "ok"
    previous = target.read_bytes()
    lock = sqlite3.connect(platform.store._db_path)
    try:
        lock.execute("BEGIN EXCLUSIVE")
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            await platform.store.backup_to(target)
    finally:
        lock.rollback()
        lock.close()
    assert target.exists()
    assert target.read_bytes() == previous


async def test_transition_session_rejects_a_stale_expected_phase(platform):
    created = await _create(platform)
    session_id = created["session"]["session_id"]
    event = {"type": "phase.completed", "phase": "baseline", "payload": {}}

    await platform.store.transition_session(
        session_id,
        phase="preparation",
        status="active",
        completed_at=None,
        events=[{**event, "type": "session.phase_changed", "phase": "preparation"}],
        expected_phase="baseline",
    )

    with pytest.raises(SessionPhaseConflict, match="expected baseline, found preparation"):
        await platform.store.transition_session(
            session_id,
            phase="preparation",
            status="active",
            completed_at=None,
            events=[event],
            expected_phase="baseline",
        )

    snapshot = await platform.snapshot(session_id)
    assert snapshot["session"]["phase"] == "preparation"
    phase_changes = [
        item
        for item in await platform.store.list_events(session_id)
        if item["type"] == "session.phase_changed"
    ]
    assert len(phase_changes) == 1


async def test_concurrent_transitions_have_one_winner(platform):
    created = await _create(platform)
    session_id = created["session"]["session_id"]
    event = {"type": "phase.completed", "phase": "baseline", "payload": {}}

    async def transition() -> str:
        try:
            await platform.store.transition_session(
                session_id,
                phase="preparation",
                status="active",
                completed_at=None,
                events=[event],
                expected_phase="baseline",
            )
        except SessionPhaseConflict:
            return "conflict"
        return "committed"

    outcomes = await asyncio.gather(transition(), transition())
    assert sorted(outcomes) == ["committed", "conflict"]


async def test_concurrent_status_changes_have_one_winner(platform):
    created = await _create(platform)
    session_id = created["session"]["session_id"]

    async def pause() -> str:
        try:
            await platform.store.set_session_status(
                session_id,
                status="paused",
                event_type="session.pause",
                phase="baseline",
                payload={},
                expected_status="active",
            )
        except SessionStatusConflict:
            return "conflict"
        return "committed"

    outcomes = await asyncio.gather(pause(), pause())
    assert sorted(outcomes) == ["committed", "conflict"]
    pauses = [
        item
        for item in await platform.store.list_events(session_id)
        if item["type"] == "session.pause"
    ]
    assert len(pauses) == 1


async def test_append_event_once_has_one_winner(platform):
    created = await _create(platform)
    session_id = created["session"]["session_id"]

    async def append() -> str:
        try:
            await platform.store.append_event_once(
                session_id,
                "experience.stage_completed",
                "experience",
                {"stage_id": "opening"},
                unique_key="stage_id",
                unique_value="opening",
            )
        except DuplicateEventConflict:
            return "conflict"
        return "committed"

    outcomes = await asyncio.gather(append(), append())
    assert sorted(outcomes) == ["committed", "conflict"]
    events = [
        item
        for item in await platform.store.list_events(session_id)
        if item["type"] == "experience.stage_completed"
    ]
    assert len(events) == 1


async def test_killed_writer_leaves_no_partial_event(platform):
    created = await _create(platform)
    session_id = created["session"]["session_id"]
    before = await platform.store.list_events(session_id)
    script = (
        "import sqlite3, sys, time\n"
        "db = sqlite3.connect(sys.argv[1])\n"
        "db.execute('BEGIN IMMEDIATE')\n"
        "db.execute(\n"
        "    'INSERT INTO platform_events (session_id, seq, type, phase, payload_json) '\n"
        "    'VALUES (?, ?, ?, ?, ?)',\n"
        "    (sys.argv[2], 999, 'crash.partial', 'baseline', '{}'),\n"
        ")\n"
        "print('ready', flush=True)\n"
        "time.sleep(30)\n"
    )
    process = subprocess.Popen(
        [sys.executable, "-c", script, platform.store._db_path, session_id],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert process.stdout is not None
        assert process.stdout.readline().strip() == "ready"
    finally:
        process.kill()
        process.wait(timeout=10)

    after = await platform.store.list_events(session_id)
    assert after == before
    assert all(event["type"] != "crash.partial" for event in after)
    db = await aiosqlite.connect(platform.store._db_path)
    try:
        cursor = await db.execute("PRAGMA integrity_check")
        assert (await cursor.fetchone())[0] == "ok"
    finally:
        await db.close()


async def test_multiprocess_appends_keep_one_contiguous_sequence(platform):
    created = await _create(platform)
    session_id = created["session"]["session_id"]
    before = await platform.store.list_events(session_id)
    last_seq = max((event["seq"] for event in before), default=0)
    script = (
        "import asyncio, sys, time\n"
        "from app.core.platform.store import PlatformStore\n"
        "async def main():\n"
        "    store = PlatformStore(sys.argv[1])\n"
        "    time.sleep(0.2)\n"
        "    for index in range(10):\n"
        "        await store.append_event(sys.argv[2], 'concurrency.probe', 'baseline',\n"
        "                                 {'worker': sys.argv[3], 'index': index})\n"
        "asyncio.run(main())\n"
    )
    processes = [
        subprocess.Popen(
            [sys.executable, "-c", script, platform.store._db_path, session_id, worker],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for worker in ("a", "b", "c", "d")
    ]
    for process in processes:
        stdout, stderr = process.communicate(timeout=60)
        assert process.returncode == 0, stderr or stdout

    events = [
        event
        for event in await platform.store.list_events(session_id)
        if event["type"] == "concurrency.probe"
    ]
    assert len(events) == 40
    seqs = [event["seq"] for event in events]
    assert seqs == list(range(last_seq + 1, last_seq + 41))
    stored = {
        (event["payload"]["worker"], event["payload"]["index"])
        for event in events
    }
    assert stored == {(worker, index) for worker in ("a", "b", "c", "d") for index in range(10)}

    db = await aiosqlite.connect(platform.store._db_path)
    try:
        cursor = await db.execute("PRAGMA integrity_check")
        assert (await cursor.fetchone())[0] == "ok"
    finally:
        await db.close()


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_server(port: int, process: subprocess.Popen[Any]) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"server exited with {process.returncode}")
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/api/health", timeout=1
            ) as response:
                if response.status == 200:
                    return
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep(0.2)
    raise RuntimeError("server did not become healthy")


async def test_killed_server_preserves_committed_session(tmp_path):
    db_path = tmp_path / "server-kill.db"
    env = os.environ.copy()
    env["IMAGINA_DB_PATH"] = str(db_path)
    port = _free_port()
    backend_root = Path(__file__).resolve().parents[2]
    command = [
        sys.executable,
        "-m",
        "uvicorn",
        "app.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
    ]

    def start() -> subprocess.Popen[Any]:
        process = subprocess.Popen(
            command,
            cwd=backend_root,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        _wait_for_server(port, process)
        return process

    payload = json.dumps(
        {
            "user_id": "server-kill-user",
            "workflow_id": "guided_preparation",
            "goal": "Survive an unexpected server termination",
            "consent": {
                "local_processing": True,
                "non_clinical_acknowledgement": True,
                "stop_control_acknowledgement": True,
            },
        }
    ).encode()

    process = start()
    try:
        request = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/platform/sessions",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            assert response.status == 201
            session_id = json.load(response)["session"]["session_id"]

        def second_create() -> None:
            try:
                urllib.request.urlopen(
                    urllib.request.Request(
                        f"http://127.0.0.1:{port}/api/platform/sessions",
                        data=payload,
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    ),
                    timeout=10,
                ).close()
            except Exception:
                pass

        worker = threading.Thread(target=second_create)
        worker.start()
        time.sleep(0.05)
    finally:
        process.kill()
        process.wait(timeout=10)
        worker.join(timeout=10)

    process = start()
    try:
        with urllib.request.urlopen(
            f"http://127.0.0.1:{port}/api/platform/sessions/{session_id}", timeout=10
        ) as response:
            assert response.status == 200
            assert json.load(response)["session"]["session_id"] == session_id
    finally:
        process.kill()
        process.wait(timeout=10)

    with sqlite3.connect(db_path) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        rows = db.execute(
            "SELECT s.session_id, s.last_seq, COUNT(e.seq), MAX(e.seq) "
            "FROM platform_sessions s LEFT JOIN platform_events e "
            "ON e.session_id = s.session_id GROUP BY s.session_id"
        ).fetchall()
    assert rows
    for _session, last_seq, event_count, max_seq in rows:
        assert max_seq == last_seq
        assert event_count == last_seq


async def test_disk_full_during_event_append_rolls_back(platform, monkeypatch):
    created = await _create(platform)
    session_id = created["session"]["session_id"]
    before = await platform.store.list_events(session_id)
    with sqlite3.connect(platform.store._db_path) as db:
        last_seq = db.execute(
            "SELECT last_seq FROM platform_sessions WHERE session_id = ?", (session_id,)
        ).fetchone()[0]

    original_connect = platform.store._connect

    async def limited_connect():
        db = await original_connect()
        page_count = (await (await db.execute("PRAGMA page_count")).fetchone())[0]
        await db.execute(f"PRAGMA max_page_count = {int(page_count)}")
        return db

    monkeypatch.setattr(platform.store, "_connect", limited_connect)
    with pytest.raises(sqlite3.OperationalError, match="full"):
        await platform.store.append_event(
            session_id, "disk.full", "baseline", {"blob": "x" * 500_000}
        )
    monkeypatch.setattr(platform.store, "_connect", original_connect)

    after = await platform.store.list_events(session_id)
    assert after == before
    assert all(event["type"] != "disk.full" for event in after)
    with sqlite3.connect(platform.store._db_path) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute(
            "SELECT last_seq FROM platform_sessions WHERE session_id = ?", (session_id,)
        ).fetchone()[0] == last_seq

    seq = await platform.store.append_event(session_id, "recovered.after.full", "baseline", {})
    assert seq == last_seq + 1


async def test_corrupted_database_fails_closed_at_startup(tmp_path, monkeypatch):
    db_path = tmp_path / "corrupted.db"
    service = PlatformService(PlatformStore(str(db_path)))
    await service.create_session(
        SessionCreate(
            user_id="corruption-user",
            workflow_id="guided_preparation",
            goal="Detect a corrupted local database",
            consent=_consent(),
        )
    )
    with sqlite3.connect(db_path) as db:
        page_size = db.execute("PRAGMA page_size").fetchone()[0]
    raw = bytearray(db_path.read_bytes())
    offset = page_size * 3
    raw[offset : offset + 64] = b"\xff" * 64
    db_path.write_bytes(raw)
    corrupted = db_path.read_bytes()

    monkeypatch.setattr(database, "DB_PATH", str(db_path))
    with pytest.raises(RuntimeError, match="integrity check failed"):
        await database.init_db()
    after = db_path.read_bytes()
    assert len(after) == len(corrupted)
    assert after[100:] == corrupted[100:]


async def test_healthy_database_passes_startup_integrity_check(tmp_path, monkeypatch):
    db_path = tmp_path / "healthy.db"
    monkeypatch.setattr(database, "DB_PATH", str(db_path))
    await database.init_db()
    with sqlite3.connect(db_path) as db:
        assert db.execute("PRAGMA quick_check").fetchone()[0] == "ok"


async def test_advance_maps_a_phase_conflict_to_platform_conflict(platform, monkeypatch):
    created = await _create(platform)
    session_id = created["session"]["session_id"]
    await _answer_open_trial(platform, session_id)

    async def conflict(*args, **kwargs):
        raise SessionPhaseConflict("stale")

    monkeypatch.setattr(platform.store, "transition_session", conflict)
    with pytest.raises(PlatformConflict, match="changed concurrently"):
        await platform.advance(session_id, PhaseAdvance())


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
        assert await current_version(db) == 42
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


def _full_credit_response(exercise_id: str, answer: dict[str, Any]) -> dict[str, Any]:
    if exercise_id == "scene-recall-v1":
        return {"objects": [dict(item) for item in answer["objects"]]}
    key = {
        "rotation-v1": "relation",
        "source-attribution-v1": "source",
        "fold-v1": "choice",
        "assembly-v1": "choice",
        "navigation-v1": "cell",
        "sequence-order-v1": "sequence",
    }[exercise_id]
    value = answer[key]
    return {key: list(value) if isinstance(value, list) else value}


@pytest.mark.parametrize("exercise_id", [item.exercise_id for item in EXERCISES])
def test_answer_key_earns_full_credit_across_difficulties_and_seeds(exercise_id):
    for difficulty in (0.0, 1.0):
        for seed in range(150):
            _, answer = generate_item(exercise_id, difficulty, seed)
            score, correct, _ = score_item(
                exercise_id, answer, _full_credit_response(exercise_id, answer)
            )
            assert score == 1.0 and correct is True, (difficulty, seed)


@pytest.mark.parametrize(
    ("exercise_id", "key"),
    [
        ("rotation-v1", "relation"),
        ("source-attribution-v1", "source"),
        ("fold-v1", "choice"),
        ("assembly-v1", "choice"),
    ],
)
def test_distractor_options_never_earn_credit(exercise_id, key):
    for difficulty in (0.0, 1.0):
        for seed in range(150):
            public, answer = generate_item(exercise_id, difficulty, seed)
            assert answer[key] in public["options"]
            for option in public["options"]:
                if option == answer[key]:
                    continue
                score, correct, _ = score_item(exercise_id, answer, {key: option})
                assert score < 1.0 and correct is False, (difficulty, seed, option)


def test_scoring_partial_and_exact_behaviour():
    public, answer = generate_item("scene-recall-v1", 0.3, 7)
    assert public["scene"]
    first_scene_object = answer["objects"][0]
    assert f"{first_scene_object['object']}: {first_scene_object['attribute']}" in public["scene"]
    assert public["scored_attributes"] == ["object", "attribute"]
    assert "not scored" in public["prompt"]
    full = score_item("scene-recall-v1", answer, {"objects": answer["objects"]})
    half = score_item("scene-recall-v1", answer, {"objects": answer["objects"][:1]})
    empty = score_item("scene-recall-v1", answer, {"objects": []})
    assert full[0] == 1.0 and full[1] is True
    assert 0 < half[0] < 1.0
    assert empty[0] == 0.0 and empty[1] is False
    objects_only = [
        {"object": item["object"], "attribute": "not-a-real-attribute"}
        for item in answer["objects"]
    ]
    objects_only[0]["attribute"] = answer["objects"][0]["attribute"]
    near_miss = score_item("scene-recall-v1", answer, {"objects": objects_only})
    assert near_miss[0] < 0.6
    assert near_miss[1] is False

    assembly_public, _ = generate_item("assembly-v1", 0.5, 4)
    assert "bottom to top" in assembly_public["prompt"]

    _, nav_answer = generate_item("navigation-v1", 0.2, 3)
    score, correct, feedback = score_item("navigation-v1", nav_answer, {"cell": nav_answer["cell"]})
    assert score == 1.0 and correct is True and "Correct" in feedback

    for malformed in (
        "14",
        [1.9, 4.9],
        [nav_answer["cell"][0], nav_answer["cell"][1], 99],
        [True, nav_answer["cell"][1]],
        {"0": nav_answer["cell"][0], "1": nav_answer["cell"][1]},
    ):
        assert score_item("navigation-v1", nav_answer, {"cell": malformed})[0] == 0.0

    objects = answer["objects"]
    duplicate_same = [*objects, objects[0]]
    assert score_item("scene-recall-v1", answer, {"objects": duplicate_same})[0] < 1.0
    assert score_item("scene-recall-v1", answer, {"objects": [objects[0], *objects]})[0] == (
        score_item("scene-recall-v1", answer, {"objects": duplicate_same})[0]
    )
    conflicting = {**objects[0], "attribute": "not-a-real-attribute"}
    assert score_item("scene-recall-v1", answer, {"objects": [*objects, conflicting]})[0] == 0.0

    _, sequence = generate_item("sequence-order-v1", 0.5, 11)
    exact = score_item("sequence-order-v1", sequence, {"sequence": sequence["sequence"]})
    extra = score_item(
        "sequence-order-v1", sequence, {"sequence": [*sequence["sequence"], "extra"]}
    )
    assert exact[0] == 1.0
    assert extra[0] < 1.0
    missing = score_item(
        "sequence-order-v1", sequence, {"sequence": sequence["sequence"][:-1]}
    )
    assert missing[0] < 1.0
    assert missing[1] is False
    assert extra[1] is False


def test_navigation_path_is_executable_and_pose_is_stated():
    delta = {"north": (0, 1), "east": (1, 0), "south": (0, -1), "west": (-1, 0)}
    order = ("north", "east", "south", "west")
    for difficulty in (0.0, 0.5, 1.0):
        for seed in range(30):
            public, answer = generate_item("navigation-v1", difficulty, seed)
            assert "facing north" in public["prompt"]
            assert "south edge" in public["prompt"]
            x, y = public["start"]
            heading = public["facing"]
            for move in public["moves"]:
                if move == "turn left":
                    heading = order[(order.index(heading) - 1) % 4]
                elif move == "turn right":
                    heading = order[(order.index(heading) + 1) % 4]
                else:
                    dx, dy = delta[heading]
                    nx, ny = x + dx, y + dy
                    assert 0 <= nx <= 4 and 0 <= ny <= 4
                    x, y = nx, ny
            assert [x, y] == answer["cell"]


def test_items_do_not_reward_a_constant_or_copy_response():
    _, scene = generate_item("scene-recall-v1", 0.5, 8)
    full_canonical = [
        {"object": obj, "attribute": attr}
        for obj in tasks._SCENE_OBJECTS
        for attr in tasks._SCENE_ATTRIBUTES
    ]
    canonical_score = score_item("scene-recall-v1", scene, {"objects": full_canonical})
    object_only = score_item(
        "scene-recall-v1", scene, {"objects": [item["object"] for item in scene["objects"]]}
    )
    assert canonical_score[1] is False
    assert object_only[1] is False

    for difficulty in (0.0, 0.34, 0.67, 1.0):
        for seed in range(40):
            _, assembly = generate_item("assembly-v1", difficulty, seed)
            public, _ = generate_item("assembly-v1", difficulty, seed)
            assert assembly["choice"] != tasks._pegs_label(public["initial"])

    for seed in range(100):
        public, _ = generate_item("navigation-v1", 0.5, seed)
        assert all("blocked" not in move for move in public["moves"])


def test_progress_trend_is_chronological_and_interval_is_exact():
    rows = [
        {
            "dimension": "scene_reconstruction",
            "score": score,
            "answered_at": f"2026-01-01T00:0{index}:00+00:00",
        }
        for index, score in enumerate((0.2, 0.2, 0.2, 1.0, 1.0, 1.0))
    ]
    stats = adaptive.stats_from_trials(reversed(rows))
    report = adaptive.progress_report(stats, "L1_BEHAVIORAL_ASSISTED")
    dimension = next(
        item for item in report["dimensions"] if item["dimension"] == "scene_reconstruction"
    )
    assert dimension["trend_recent_minus_early"] == 0.8

    low, high = adaptive.DimensionStat("x", n=3, successes=1).interval()
    assert low == pytest.approx(0.0084, abs=0.0005)
    assert high == pytest.approx(0.9057, abs=0.0005)


def _grid_cells(grid: list[str]) -> frozenset[tuple[int, int]]:
    return frozenset(
        (x, y) for y, row in enumerate(grid) for x, value in enumerate(row) if value == "■"
    )


def _rotate_cells(cells: frozenset[tuple[int, int]], turns: int) -> frozenset[tuple[int, int]]:
    result = set(cells)
    for _ in range(turns % 4):
        result = {(2 - y, x) for x, y in result}
    return frozenset(result)


def _mirror_cells(cells: frozenset[tuple[int, int]]) -> frozenset[tuple[int, int]]:
    return frozenset((2 - x, y) for x, y in cells)


def test_rotation_items_are_unambiguous_for_every_generated_seed():
    for seed in range(500):
        public, answer = generate_item("rotation-v1", 0.8, seed)
        left = _grid_cells(public["left"])
        right = _grid_cells(public["right"])
        rotations = {_rotate_cells(left, turn) for turn in range(4)}
        if answer["relation"] == "rotated":
            assert right in rotations
            assert right != left
            assert _mirror_cells(left) not in rotations
        else:
            assert right == _mirror_cells(left)
            assert right not in rotations


def test_fold_sequences_only_fold_an_occupied_edge():
    inverse = {label: fold for fold, label in tasks._FOLD_LABELS.items()}
    all_cells = frozenset((x, y) for x in range(3) for y in range(3))
    for seed in range(300):
        public, answer = generate_item("fold-v1", 1.0, seed)
        assert 1 <= len(public["folds"]) <= 3
        footprint = set(all_cells)
        for label in public["folds"]:
            axis, side = inverse[label]
            xs = {x for x, _ in footprint}
            ys = {y for _, y in footprint}
            assert (axis == "x" and (0 if side == "left" else 2) in xs) or (
                axis == "y" and (0 if side == "top" else 2) in ys
            )
            footprint = set(tasks._fold_cells(footprint, axis, side))
        assert answer["choice"] in public["options"]
        assert len(set(public["options"])) == 4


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


def test_next_difficulty_nudges_both_directions_and_clamps():
    stat = adaptive.DimensionStat("mental_rotation", n=10, successes=5)
    assert adaptive.next_difficulty(stat, 0.9) == 0.543
    assert adaptive.next_difficulty(stat, 0.2) == 0.407
    assert adaptive.next_difficulty(stat, 0.85) == 0.543
    assert adaptive.next_difficulty(stat, 0.4) == 0.407
    assert adaptive.next_difficulty(stat, 0.5) == 0.475
    high = adaptive.DimensionStat("mental_rotation", n=10, successes=10)
    low = adaptive.DimensionStat("mental_rotation", n=10, successes=0)
    assert adaptive.next_difficulty(high, 1.0) == 0.9
    assert adaptive.next_difficulty(low, 0.0) == 0.05


def test_timestamp_parser_handles_empty_invalid_naive_and_offset_values():
    assert adaptive._parse_timestamp(None) is None
    assert adaptive._parse_timestamp("") is None
    assert adaptive._parse_timestamp("not-a-timestamp") is None
    naive = adaptive._parse_timestamp("2026-01-01T10:00:00")
    assert naive is not None and naive.tzinfo == timezone.utc
    offset = adaptive._parse_timestamp("2026-01-01T10:00:00+02:00")
    assert offset is not None and offset.hour == 8 and offset.tzinfo == timezone.utc


def test_practice_plan_marks_today_due_upcoming_and_new():
    now = datetime(2026, 1, 10, 12, tzinfo=timezone.utc)
    trials = [
        {"dimension": "mental_rotation", "score": 1.0, "answered_at": "2026-01-10T08:00:00Z"},
        {"dimension": "scene_reconstruction", "score": 1.0, "answered_at": "2026-01-08T12:00:00Z"},
        {"dimension": "spatial_navigation", "score": 1.0, "answered_at": "2026-01-09T13:00:00Z"},
        {"dimension": "bogus", "score": 1.0, "answered_at": "2026-01-09T13:00:00Z"},
    ]
    sessions = [
        {"context": {"user_goal_dimensions": ["scene_reconstruction", "scene_reconstruction", "bogus"]}}
    ]
    plan = adaptive.practice_plan(trials, sessions, now=now)
    by_dimension = {item["dimension"]: item for item in plan["dimensions"]}
    assert by_dimension["mental_rotation"]["status"] == "practised_today"
    assert by_dimension["scene_reconstruction"]["status"] == "due"
    assert by_dimension["scene_reconstruction"]["goal_selected"] is True
    assert by_dimension["spatial_navigation"]["status"] == "upcoming"
    assert by_dimension["source_attribution"]["status"] == "new"
    assert by_dimension["source_attribution"]["last_practised_at"] is None


def test_policy_rejects_an_allowlist_with_no_eligible_dimension():
    with pytest.raises(ValueError, match="no eligible dimensions"):
        adaptive.choose_next({}, (), dimension_allowlist=["not-a-dimension"])


def test_policy_coverage_uses_binary_observations_not_raw_trials():
    stats = {
        "mental_rotation": adaptive.DimensionStat(
            "mental_rotation", n=5, successes=0, scores=(0.5,) * 5, binary_n=0
        ),
        "scene_reconstruction": adaptive.DimensionStat(
            "scene_reconstruction", n=2, successes=1, scores=(1, 0), binary_n=2
        ),
    }
    decision = adaptive.choose_next(stats, ("mental_rotation",))
    assert decision.dimension == "mental_rotation"
    assert decision.coverage["mental_rotation"] == 5
    assert decision.binary_coverage["mental_rotation"] == 0
    assert "binary observations" in decision.rationale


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
    assert rotation["interval_method"] == "clopper_pearson_exact"
    assert rotation["interval_interpretation"].startswith("descriptive only")
    assert rotation["brier"] is not None
    assert rotation["status"] == "descriptive_only"


def test_graded_scores_use_binary_correctness_for_the_beta_posterior():
    trials = [
        {"dimension": "scene_reconstruction", "score": 0.9, "correct": True, "answered_at": "2026-01-01T10:00:00Z"},
        {"dimension": "scene_reconstruction", "score": 0.5, "correct": False, "answered_at": "2026-01-01T10:01:00Z"},
        {"dimension": "scene_reconstruction", "score": 0.1, "correct": False, "answered_at": "2026-01-01T10:02:00Z"},
    ]
    stat = adaptive.stats_from_trials(trials)["scene_reconstruction"]
    assert stat.n == 3
    assert stat.beta_n == 3
    assert stat.successes == 1.0
    assert stat.mean == pytest.approx(0.5)
    assert stat.beta_mean == pytest.approx(0.375)

    report = adaptive.progress_report({"scene_reconstruction": stat}, "L1_BEHAVIORAL_ASSISTED")
    row = next(item for item in report["dimensions"] if item["dimension"] == "scene_reconstruction")
    assert row["observations"] == 3
    assert row["binary_observations"] == 3
    assert row["mean_score"] == pytest.approx(0.5)
    assert row["posterior_mean"] == pytest.approx(0.375)


async def test_retention_trials_do_not_change_adaptive_stats(platform):
    snapshot = await _create(platform)
    session_id = snapshot["session"]["session_id"]
    answered = await _answer_open_trial(platform, session_id)
    dimension = answered["trial"]["dimension"]
    before = next(
        row for row in (await platform.progress("pilot-user"))["dimensions"]
        if row["dimension"] == dimension
    )
    assert before["observations"] == 1

    db = await platform.store._connect()
    try:
        await db.execute(
            "UPDATE platform_trials SET phase = 'followup' WHERE session_id = ? AND status = 'answered'",
            (session_id,),
        )
        await db.commit()
    finally:
        await db.close()

    after = next(
        row for row in (await platform.progress("pilot-user"))["dimensions"]
        if row["dimension"] == dimension
    )
    assert after["observations"] == 0
    plan_row = next(
        row for row in (await platform.progress("pilot-user"))["practice_plan"]["dimensions"]
        if row["dimension"] == dimension
    )
    assert plan_row["answered"] == 0
    assert plan_row["status"] == "new"


def test_projected_stat_uses_binary_correctness_and_normalized_confidence():
    base = adaptive.DimensionStat("scene_reconstruction")
    projected = _project_stat(base, score=0.7, correct=True, confidence=7)
    assert projected.n == 1
    assert projected.beta_n == 1
    assert projected.successes == 1.0
    assert projected.scores == (0.7,)
    assert projected.confidences == (0.7,)
    assert projected.beta_mean == pytest.approx(0.75)
    assert projected.calibration_pairs == ((0.7, 1.0),)


def test_graded_scores_without_correctness_do_not_invent_binary_trials():
    trials = [{"dimension": "scene_reconstruction", "score": 0.8, "answered_at": "2026-01-01T10:00:00Z"}]
    stat = adaptive.stats_from_trials(trials)["scene_reconstruction"]
    assert stat.n == 1
    assert stat.beta_n == 0
    assert stat.successes == 0.0
    assert stat.beta_mean == pytest.approx(0.5)
    report = adaptive.progress_report({"scene_reconstruction": stat}, "L1_BEHAVIORAL_ASSISTED")
    row = next(item for item in report["dimensions"] if item["dimension"] == "scene_reconstruction")
    assert row["binary_observations"] == 0
    assert row["status"] == "insufficient_data"


def test_brier_uses_each_trial_with_both_confidence_and_score():
    trials = [
        {"dimension": "mental_rotation", "score": 1.0, "correct": True, "confidence": 8},
        {"dimension": "mental_rotation", "score": 0.0, "correct": False, "confidence": 2},
        {"dimension": "mental_rotation", "score": 1.0, "correct": True, "confidence": None},
    ]
    stat = adaptive.stats_from_trials(trials)["mental_rotation"]
    assert stat.n == 3
    assert len(stat.calibration_pairs) == 2

    report = adaptive.progress_report({"mental_rotation": stat}, "L1_BEHAVIORAL_ASSISTED")
    row = next(item for item in report["dimensions"] if item["dimension"] == "mental_rotation")
    assert row["brier"] == pytest.approx(0.04)
    assert row["brier_observations"] == 2


def test_brier_for_graded_tasks_uses_binary_correctness_not_partial_score():
    trials = [
        {"dimension": "scene_reconstruction", "score": 0.9, "correct": True, "confidence": 9},
        {"dimension": "scene_reconstruction", "score": 0.5, "correct": False, "confidence": 5},
    ]
    stat = adaptive.stats_from_trials(trials)["scene_reconstruction"]
    assert stat.calibration_pairs == ((0.9, 1.0), (0.5, 0.0))
    report = adaptive.progress_report({"scene_reconstruction": stat}, "L1_BEHAVIORAL_ASSISTED")
    row = next(item for item in report["dimensions"] if item["dimension"] == "scene_reconstruction")
    assert row["mean_score"] == pytest.approx(0.7)
    assert row["brier"] == pytest.approx(0.13)


def test_clopper_pearson_interval_covers_binary_rate_at_least_nominally():
    rng = random.Random(20261205)
    true_rate = 0.4
    trials_per_user = 5
    replicates = 2000
    covered = 0
    for _ in range(replicates):
        successes = sum(1 for _ in range(trials_per_user) if rng.random() < true_rate)
        low, high = adaptive.DimensionStat(
            "x", n=trials_per_user, successes=float(successes), binary_n=trials_per_user
        ).interval()
        assert low <= successes / trials_per_user <= high
        if low <= true_rate <= high:
            covered += 1
    coverage = covered / replicates
    assert coverage >= 0.95, coverage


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


def test_authored_protocol_checks_all_rendered_text():
    def payload(**overrides):
        base = {
            "title": "Focus before speaking",
            "purpose": "A short attention orientation before a rehearsal.",
            "eligibility": "Adults who can sit comfortably and stop at any time.",
            "limitations": "Non-clinical practice only; not a treatment or validated training.",
            "content_class": "general_relaxation",
            "steps": [
                {
                    "title": "Settle",
                    "narration": "Sit comfortably and notice three points of contact with the chair.",
                    "duration_seconds": 30,
                }
            ],
        }
        base.update(overrides)
        return base

    with pytest.raises(ValueError, match="clinical or hypnosis"):
        hypnos.build_authored_protocol(
            payload(limitations="Clinically validated treatment for anxiety; cures panic attacks."),
            "2026-12-10T00:00:00+00:00",
        )
    with pytest.raises(ValueError, match="prohibited suggestion"):
        hypnos.build_authored_protocol(
            payload(
                steps=[
                    {
                        "title": "You cannot move",
                        "narration": "Sit comfortably and notice three points of contact with the chair.",
                        "duration_seconds": 30,
                    }
                ]
            ),
            "2026-12-10T00:00:00+00:00",
        )
    with pytest.raises(ValueError, match="clinical or hypnosis"):
        hypnos.build_authored_protocol(
            payload(eligibility="Adults receiving therapy for a diagnosis."),
            "2026-12-10T00:00:00+00:00",
        )


def test_protocol_narration_is_free_of_coercive_suggestions():
    for protocol in hypnos.PROTOCOLS.values():
        if protocol["authorization"] != "enabled":
            continue
        hypnos._check_content(protocol)
    protocol = hypnos.get_protocol("calm-baseline-v1")
    assert "stop" in protocol["controls"]
    assert "not hypnosis" in protocol["claims"].lower()


async def test_comfort_before_is_labelled_with_the_preparation_phase(platform):
    snapshot = await platform.create_session(
        SessionCreate(
            user_id="comfort-phase-user",
            workflow_id="public_speaking_rehearsal",
            goal="Rehearse a project update for a small audience",
            consent=ConsentIn(
                local_processing=True,
                non_clinical_acknowledgement=True,
                stop_control_acknowledgement=True,
            ),
            experience={"comfort_before": 6},
        )
    )
    before = next(
        item
        for item in snapshot["observations"]
        if item["source"] == "preparation.comfort_check"
        and item["value"]["timing"] == "before_preparation"
    )
    assert before["phase"] == "preparation"
    assert before["value"]["comfort"] == 6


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
    with pytest.raises(PlatformInvalid, match="comfort_after"):
        await platform.advance(session_id, PhaseAdvance(payload={"comfort_after": True}))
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
    with pytest.raises(PlatformForbidden, match="below the guided-preparation threshold"):
        await platform.create_session(
            SessionCreate(
                user_id="authored-protocol-user",
                workflow_id="guided_preparation",
                goal="Low comfort baseline",
                consent=ConsentIn(
                    local_processing=True,
                    non_clinical_acknowledgement=True,
                    stop_control_acknowledgement=True,
                ),
                experience={
                    "protocol_id": protocol["protocol_id"],
                    "comfort_before": 2,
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
    with pytest.raises(CapabilityDisabled, match="expert authorization"):
        await platform.create_session(
            SessionCreate(
                user_id="pilot-user",
                workflow_id="guided_preparation",
                goal="Try a reviewed preparation",
                consent=consent,
                experience={"protocol_id": protocol_id},
            )
        )

    review_base = {
        "protocol_version": protocol["version"],
        "protocol_digest": digest,
        "reviewer_role": "research_scientist",
        "decision": "approved_with_scope",
        "scope": "Non-clinical adult volunteers in a supervised setting.",
        "conditions": "Stop on request; no memory suggestion.",
        "conflicts": "None declared.",
        "reviewed_at": datetime.now(timezone.utc).date().isoformat(),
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
    launched = await platform.create_session(
        SessionCreate(
            user_id="pilot-user",
            workflow_id="guided_preparation",
            goal="Try a reviewed preparation",
            consent=consent,
            experience={"protocol_id": protocol_id},
        )
    )
    assert launched["session"]["phase"] == "preparation"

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


async def test_later_blocking_review_disables_an_authorized_protocol(platform):
    created = await platform.create_authored_preparation_protocol(
        {
            "title": "Review invalidation protocol",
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
    )
    protocol = created["protocol"]
    protocol_id = protocol["protocol_id"]
    digest = created["protocol_digest"]
    review_base = {
        "protocol_version": protocol["version"],
        "protocol_digest": digest,
        "reviewer_role": "research_scientist",
        "decision": "approved_with_scope",
        "scope": "Non-clinical adult volunteers in a supervised setting.",
        "conditions": "Stop on request; no memory suggestion.",
        "conflicts": "None declared.",
        "reviewed_at": datetime.now(timezone.utc).date().isoformat(),
        "attestation": True,
    }
    with pytest.raises(PlatformInvalid, match="precede"):
        await platform.record_protocol_review(
            protocol_id,
            {**review_base, "reviewer_id": "reviewer-old", "reviewed_at": "2020-01-01"},
        )
    for reviewer_id in ("reviewer-a", "reviewer-b"):
        await platform.record_protocol_review(
            protocol_id, {**review_base, "reviewer_id": reviewer_id}
        )
    await platform.decide_preparation_authorization(
        protocol_id,
        {
            "authorized_by": "operator",
            "decision": "authorized",
            "scope": "Pilot use with the reviewed non-clinical script.",
            "rationale": "Two independent approvals cover the current digest.",
            "attestation": True,
        },
    )
    authorized = await platform.preparation_authorization(protocol_id)
    assert authorized["authorization_state"] == "authorized"
    catalogue = await platform.protocol_catalogue()
    listed = next(item for item in catalogue if item["protocol_id"] == protocol_id)
    assert listed["enabled"] is True
    assert listed["authorization_state"] == "authorized"
    consent = ConsentIn(
        local_processing=True,
        non_clinical_acknowledgement=True,
        stop_control_acknowledgement=True,
    )
    session_id = (
        await platform.create_session(
            SessionCreate(
                user_id="review-invalidation-user",
                workflow_id="guided_preparation",
                goal="Use an authorized preparation",
                consent=consent,
                experience={"protocol_id": protocol_id},
            )
        )
    )["session"]["session_id"]

    await platform.record_protocol_review(
        protocol_id,
        {
            **review_base,
            "reviewer_id": "reviewer-c",
            "decision": "rejected",
            "scope": "Rejected after review of the current narrative.",
        },
    )
    blocked = await platform.preparation_authorization(protocol_id)
    assert blocked["eligible"] is False
    assert blocked["blocking_reviews"] == 1
    assert blocked["authorization_state"] == "blocked_by_review"
    catalogue = await platform.protocol_catalogue()
    listed = next(item for item in catalogue if item["protocol_id"] == protocol_id)
    assert listed["enabled"] is False
    assert listed["authorization_state"] == "blocked_by_review"
    stopped = await platform.snapshot(session_id)
    assert stopped["preparation"]["protocol"] is None
    assert stopped["preparation"]["disabled"] is True
    with pytest.raises(CapabilityDisabled, match="expert authorization"):
        await platform.advance(session_id, PhaseAdvance())
    with pytest.raises(CapabilityDisabled, match="expert authorization"):
        await platform.preview_protocol(protocol_id, consent, 7)


async def test_erasing_a_reviewer_disables_its_authorization(platform, monkeypatch):
    key_file = (
        Path(__file__).resolve().parents[3]
        / ".pytest_tmp2"
        / "signing"
        / f"erase-review-{uuid.uuid4().hex}.pem"
    )
    monkeypatch.setenv("IMAGINA_SIGNING_KEY_PATH", str(key_file))
    platform.create_signing_key()
    created = await platform.create_authored_preparation_protocol(
        {
            "title": "Reviewed erase protocol",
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
    )
    protocol = created["protocol"]
    protocol_id = protocol["protocol_id"]
    initial = await platform.preparation_protocols()
    initial_protocol = next(
        item for item in initial["protocols"] if item["protocol_id"] == protocol_id
    )
    assert initial_protocol["requires_expert_authorization"] is True
    assert initial_protocol["enabled"] is False
    review_base = {
        "protocol_version": protocol["version"],
        "protocol_digest": created["protocol_digest"],
        "reviewer_role": "research_scientist",
        "decision": "approved_with_scope",
        "scope": "Non-clinical adult volunteers in a supervised setting.",
        "conditions": "Stop on request; no memory suggestion.",
        "conflicts": "None declared.",
        "reviewed_at": datetime.now(timezone.utc).date().isoformat(),
        "attestation": True,
    }
    for reviewer_id in ("reviewer-a", "reviewer-b"):
        await platform.record_protocol_review(
            protocol_id, {**review_base, "reviewer_id": reviewer_id}
        )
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
    assert decision["decision"]["signature_verification"]["valid"] is True
    assert (await platform.preparation_authorization(protocol_id))["authorization_state"] == "authorized"

    erased = await platform.delete_user_data("reviewer-a", "ERASE USER")
    assert erased["counts"]["protocol_reviews"] == 1

    state = await platform.preparation_authorization(protocol_id)
    assert state["authorization_state"] == "evidence_missing"
    assert state["missing_review_count"] == 1
    assert state["latest_decision"]["evidence_missing"] is True
    listed = await platform.preparation_protocols()
    authored = next(item for item in listed["protocols"] if item["protocol_id"] == protocol_id)
    assert authored["requires_expert_authorization"] is True
    assert authored["enabled"] is False
    with pytest.raises(CapabilityDisabled, match="expert authorization"):
        await platform.preview_protocol(
            protocol_id,
            ConsentIn(
                local_processing=True,
                non_clinical_acknowledgement=True,
                stop_control_acknowledgement=True,
            ),
            7,
        )

    reviewer_c = {**review_base, "reviewer_id": "reviewer-c"}
    concurrent = await asyncio.gather(
        platform.record_protocol_review(protocol_id, reviewer_c),
        platform.record_protocol_review(protocol_id, reviewer_c),
    )
    assert concurrent[0]["review"]["review_id"] == concurrent[1]["review"]["review_id"]
    assert concurrent[0]["review"]["reviewer_id"] == "reviewer-c"
    assert len(await platform.store.list_protocol_reviews(protocol_id)) == 2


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
            "exercise_id": "scene-recall-v1",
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

async def test_guided_preparation_does_not_schedule_an_unreachable_followup(platform):
    snapshot = await platform.create_session(
        SessionCreate(
            user_id="guided-user",
            workflow_id="guided_preparation",
            goal="Practise a short preparation",
            consent=_consent(),
        )
    )
    assert snapshot["session"]["followups"] == []
    assert snapshot["session"]["phase"] == "preparation"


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
    reordered = world_diff.compare_world_specs(
        {"objects": [{"object_id": "a"}, {"object_id": "b"}], "palette": ["#000000"]},
        {"objects": [{"object_id": "b"}, {"object_id": "a"}], "palette": ["#ffffff"]},
    )
    assert reordered["changed"] is True
    assert reordered["ordering_changed"] == ["b", "a"]
    assert {item["field"] for item in reordered["metadata_changes"]} == {"palette"}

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
    for field, value in (
        ("algorithm", "RSA"),
        ("scope", "nothing"),
        ("signed_digest", "0" * 64),
    ):
        assert signing.verify_signature(signed, {**signature, field: value})["valid"] is False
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


async def test_trial_assignment_collision_returns_existing_open_trial(platform, monkeypatch):
    snapshot = await _create(platform)
    session = snapshot["session"]
    before = await platform.store.get_open_trial(session["session_id"])
    events_before = await platform.store.list_events(session["session_id"])

    async def prepare(*args, **kwargs):
        trial = {
            **before,
            "trial_id": "tr_collision",
            "phase": "baseline",
            "answer": {},
            "assigned_at": "2026-11-27T00:00:00+00:00",
        }
        return trial, {"type": "trial.assigned", "phase": "baseline", "payload": {}}, {}

    async def conflict(*args, **kwargs):
        raise sqlite3.IntegrityError("UNIQUE constraint failed")

    monkeypatch.setattr(platform, "_prepare_trial", prepare)
    monkeypatch.setattr(platform.store, "assign_trial", conflict)
    assigned = await platform._assign_trial(session)
    assert assigned["trial_id"] == before["trial_id"]
    assert len(await platform.store.list_events(session["session_id"])) == len(events_before)


async def test_session_creation_persists_the_first_trial_with_the_session(platform):
    snapshot = await _create(platform)
    session_id = snapshot["session"]["session_id"]
    events = await platform.store.list_events(session_id)
    assert [event["type"] for event in events] == ["session.created", "training.assigned"]
    assert [event["seq"] for event in events] == [1, 2]
    assert snapshot["session"]["last_seq"] == 2
    assert snapshot["open_trial"] is not None
    assert snapshot["session"]["trial_count"] == 1


async def test_session_creation_fails_before_persisting_when_trial_preparation_fails(
    platform, monkeypatch
):
    async def unavailable(*args, **kwargs):
        raise sqlite3.OperationalError("injected preparation failure")

    monkeypatch.setattr(platform, "_prepare_trial", unavailable)
    with pytest.raises(sqlite3.OperationalError, match="injected preparation failure"):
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


async def test_cancelled_session_followup_is_not_due(platform):
    created = await platform.store.create_session(
        user_id="cancel-followup-user",
        workflow_id="imagination_training",
        goal="Cancel before the retention check",
        phase="baseline",
        consent={},
        context={},
        world=None,
        protocol_id=None,
        scenario_id=None,
        followup_due_at="2020-01-01T00:00:00Z",
    )
    session_id = created["session_id"]
    assert [item["session_id"] for item in await platform.store.due_followups("cancel-followup-user")] == [
        session_id
    ]
    await platform.store.set_session_status(
        session_id,
        status="cancelled",
        event_type="session.cancel",
        phase="baseline",
        payload={"reason": "test"},
        expected_status="active",
    )
    assert await platform.store.due_followups("cancel-followup-user") == []


# --------------------------------------------------------------- orchestration
async def test_flagship_flow_persists_all_phases(platform, monkeypatch):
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
    assert "answer" not in first["trial"]
    assert "answer" not in first["next_trial"]
    assert first["next_difficulty"] == first["next_trial"]["difficulty"]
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

    original_assign = platform.store.assign_trial

    async def conflict(*args, **kwargs):
        raise sqlite3.IntegrityError("UNIQUE constraint failed")

    monkeypatch.setattr(platform.store, "assign_trial", conflict)
    raced = await platform.retention_task(session_id, followup["followup_id"])
    assert raced["trial_id"] == retention["trial_id"]
    monkeypatch.setattr(platform.store, "assign_trial", original_assign)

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
    assert answered["early"] is True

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
    assert payload["early"] is True

    snapshot = await platform.complete_followup(
        session_id,
        followup["followup_id"],
        ReflectionIn(vividness=5, control=6, comfort=8, agency=8),
    )
    assert snapshot["session"]["phase"] == "complete"
    assert snapshot["session"]["status"] == "completed"
    completed_followup = (await platform.store.list_followups(session_id))[0]
    completed_payload = json.loads(completed_followup["payload_json"])
    assert completed_payload["early"] is True
    assert completed_payload["due_at"] == followup["due_at"]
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


async def test_sensor_data_requires_optional_sensor_consent(platform):
    session_id = (await _create(platform))["session"]["session_id"]
    with pytest.raises(PlatformForbidden, match="optional_sensors"):
        await platform.record_observation(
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


async def test_observation_authorization_is_enforced(platform):
    snapshot = await platform.create_session(
        SessionCreate(
            user_id="pilot-user",
            workflow_id="public_speaking_rehearsal",
            goal="Rehearse a project update for a small audience",
            consent=_sensor_consent(),
            seed=1234,
        )
    )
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
    session_id = (
        await platform.create_session(
            SessionCreate(
                user_id="pilot-user",
                workflow_id="public_speaking_rehearsal",
                goal="Rehearse a project update for a small audience",
                consent=_sensor_consent(),
                seed=1234,
            )
        )
    )["session"]["session_id"]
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


def test_session_training_payloads_are_bounded():
    consent = ConsentIn(
        local_processing=True,
        non_clinical_acknowledgement=True,
        stop_control_acknowledgement=True,
    )
    with pytest.raises(ValidationError):
        SessionCreate(
            user_id="pilot-user",
            workflow_id="public_speaking_rehearsal",
            goal="Rehearse a short update",
            consent=consent,
            experience={"note": "x" * 9000},
        )
    with pytest.raises(ValidationError):
        PhaseAdvance(payload={"a": {"b": {"c": {"d": {"e": {"f": 1}}}}}})
    with pytest.raises(ValidationError):
        TrainingAnswer(trial_id="trial-1", answer={"note": "x" * 9000}, confidence=5)
    assert TrainingAnswer(trial_id="trial-1", answer={"selection": [1, 2]}, confidence=5)


def test_observation_payload_is_bounded():
    with pytest.raises(ValidationError):
        ObservationIn(
            kind="self_report",
            modality="subjective",
            value={"note": "x" * 9000},
            source="slider",
            authorization="research_local",
        )
    with pytest.raises(ValidationError):
        ObservationIn(
            kind="self_report",
            modality="subjective",
            value={"vividness": 5},
            source="slider",
            authorization="research_local",
            provenance={"a": {"b": {"c": {"d": {"e": {"f": 1}}}}}},
        )
    accepted = ObservationIn(
        kind="self_report",
        modality="subjective",
        value={"vividness": 5},
        source="slider",
        authorization="research_local",
        provenance={"instrument": "vividness-slider"},
    )
    assert accepted.value["vividness"] == 5


def test_sensor_replay_provenance_is_bounded():
    with pytest.raises(ValidationError):
        SensorReplayIn(
            schema_version="imagina-sensor-replay-v1",
            modality="cardiac",
            source="offline-replay.fixture",
            authorization="research_local",
            sample_rate_hz=64,
            units="ms",
            provenance={"note": "x" * 9000},
            windows=[{"start_s": 0.0, "end_s": 2.0, "features": {"rr": 800}}],
        )
    accepted = SensorReplayIn(
        schema_version="imagina-sensor-replay-v1",
        modality="cardiac",
        source="offline-replay.fixture",
        authorization="research_local",
        sample_rate_hz=64,
        units="ms",
        provenance={"fixture": "rr-800"},
        windows=[{"start_s": 0.0, "end_s": 2.0, "features": {"rr": 800}}],
    )
    assert accepted.provenance["fixture"] == "rr-800"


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


async def test_advance_requires_the_configured_trial_target(platform):
    session_id = (await _create(platform, "imagination_training"))["session"]["session_id"]
    await _answer_open_trial(platform, session_id)
    snapshot = await platform.advance(session_id, PhaseAdvance())
    assert snapshot["session"]["phase"] == "training"
    first = await _answer_open_trial(platform, session_id)
    assert first["phase_complete"] is False
    with pytest.raises(PlatformConflict, match="complete 3 trial"):
        await platform.advance(session_id, PhaseAdvance())
    await _answer_open_trial(platform, session_id)
    second = await _answer_open_trial(platform, session_id)
    assert second["phase_complete"] is True
    snapshot = await platform.advance(session_id, PhaseAdvance())
    assert snapshot["session"]["phase"] == "reflection"


async def test_advance_from_phase_blocks_a_stale_retry(platform):
    session_id = (await _create(platform))["session"]["session_id"]
    await _answer_open_trial(platform, session_id)

    first = await platform.advance(session_id, PhaseAdvance(from_phase="baseline"))
    assert first["session"]["phase"] != "baseline"

    with pytest.raises(PlatformConflict, match="phase changed concurrently"):
        await platform.advance(session_id, PhaseAdvance(from_phase="baseline"))


async def test_advance_request_id_is_idempotent(platform):
    session_id = (await _create(platform, "imagination_training"))["session"]["session_id"]
    await _answer_open_trial(platform, session_id)

    first = await platform.advance(
        session_id, PhaseAdvance(request_id="advance-request-0001")
    )
    assert first["session"]["phase"] == "training"
    events_after_first = await platform.store.list_events(session_id)

    second = await platform.advance(
        session_id, PhaseAdvance(request_id="advance-request-0001")
    )
    assert second["session"]["phase"] == "training"
    assert second["session"]["updated_at"] == first["session"]["updated_at"]
    events_after_second = await platform.store.list_events(session_id)
    assert len(events_after_second) == len(events_after_first)
    changed = [
        event
        for event in events_after_second
        if event["type"] == "session.phase_changed"
        and event["payload"].get("to") == "training"
    ]
    assert len(changed) == 1
    assert changed[0]["payload"]["request_id"] == "advance-request-0001"


async def test_advance_request_id_cannot_be_reused_for_different_content(platform):
    session_id = (await _create(platform, "imagination_training"))["session"]["session_id"]
    await _answer_open_trial(platform, session_id)
    await platform.advance(
        session_id,
        PhaseAdvance(notes="first transition", request_id="advance-request-0002"),
    )
    events_before = await platform.store.list_events(session_id)
    with pytest.raises(PlatformConflict, match="different transition"):
        await platform.advance(
            session_id,
            PhaseAdvance(notes="different content", request_id="advance-request-0002"),
        )
    assert len(await platform.store.list_events(session_id)) == len(events_before)


async def test_concurrent_reflection_is_recorded_once(platform):
    session_id = (await _create(platform))["session"]["session_id"]
    await platform.store.update_session(session_id, phase="reflection")
    other = PlatformService(store=platform.store)
    results = await asyncio.gather(
        platform.record_reflection(
            session_id, ReflectionIn(vividness=6, control=7, comfort=8, agency=8)
        ),
        other.record_reflection(
            session_id, ReflectionIn(vividness=2, control=3, comfort=4, agency=5)
        ),
        return_exceptions=True,
    )
    assert sum(not isinstance(result, Exception) for result in results) == 1
    assert any(
        isinstance(result, PlatformConflict) and "already recorded" in str(result)
        for result in results
    )
    snapshot = await platform.snapshot(session_id)
    reflections = [
        item for item in snapshot["observations"] if item["source"] == "reflection.form"
    ]
    assert len(reflections) == 1
    assert sum(
        event["type"] == "reflection.recorded" for event in snapshot["events"]
    ) == 1


async def test_reflection_is_rejected_outside_reflection_phase(platform):
    session_id = (await _create(platform))["session"]["session_id"]
    with pytest.raises(PlatformConflict, match="reflection phase"):
        await platform.record_reflection(
            session_id, ReflectionIn(vividness=5, control=5, comfort=5, agency=5)
        )


async def test_paused_session_rejects_all_content_mutations(platform):
    session_id = (await _create(platform))["session"]["session_id"]
    await platform.set_status(session_id, "pause")
    with pytest.raises(PlatformConflict, match="active"):
        await _answer_open_trial(platform, session_id)
    with pytest.raises(PlatformConflict, match="active"):
        await platform.record_observation(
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
    with pytest.raises(PlatformConflict, match="active"):
        await platform.record_sensor_replay(
            session_id,
            SensorReplayIn(
                schema_version="imagina-sensor-replay-v1",
                modality="oculomotor",
                source="offline-replay.fixture",
                authorization="research_local",
                sample_rate_hz=60,
                units="normalized",
                windows=[{"start_s": 0.0, "end_s": 1.0, "features": {"pupil": 0.4}}],
            ),
        )
    resumed = await platform.set_status(session_id, "resume")
    assert resumed["session"]["status"] == "active"


async def test_status_change_rolls_back_when_event_append_fails(platform):
    session_id = (await _create(platform))["session"]["session_id"]
    db = await platform.store._connect()
    try:
        await db.execute("DROP TABLE platform_events")
        await db.commit()
    finally:
        await db.close()
    with pytest.raises(sqlite3.OperationalError):
        await platform.set_status(session_id, "pause")
    session = await platform.store.get_session(session_id)
    assert session is not None
    assert session["status"] == "active"


async def test_observation_insert_rolls_back_when_event_append_fails(platform):
    session_id = (
        await platform.create_session(
            SessionCreate(
                user_id="pilot-user",
                workflow_id="public_speaking_rehearsal",
                goal="Rehearse a project update for a small audience",
                consent=_sensor_consent(),
                seed=1234,
            )
        )
    )["session"]["session_id"]
    db = await platform.store._connect()
    try:
        await db.execute("DROP TABLE platform_events")
        await db.commit()
    finally:
        await db.close()
    with pytest.raises(sqlite3.OperationalError):
        await platform.record_observation(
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
    assert await platform.store.list_observations(session_id) == []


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

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request, exc):
        return JSONResponse(status_code=422, content={"detail": _finite_error_value(exc.errors())})

    @app.exception_handler(PlatformError)
    async def handler(request, exc):
        return JSONResponse(status_code=exc.status_code, content={"detail": {"code": exc.code}})

    monkeypatch.setattr(platform_api, "platform_service", platform)
    with TestClient(app) as client:
        yield client


async def test_session_listing_supports_offset_pagination(platform):
    for _ in range(3):
        await _create(platform)
    first = await platform.list_sessions("pilot-user", limit=2)
    second = await platform.list_sessions("pilot-user", limit=2, offset=2)
    assert first["offset"] == 0 and first["limit"] == 2
    assert len(first["sessions"]) == 2
    assert second["offset"] == 2
    assert len(second["sessions"]) == 1


def test_api_validation_errors_are_json_for_non_finite_numbers(api_client):
    for value in ("NaN", "Infinity", "-Infinity"):
        response = api_client.post(
            "/api/platform/worlds/preview",
            content=('{"template_id":"corridor","seed":' + value + "}").encode(),
            headers={"content-type": "application/json"},
        )
        assert response.status_code == 422, response.text
        assert response.headers["content-type"].startswith("application/json")
        assert isinstance(response.json()["detail"], list)


def test_world_and_progress_endpoints_reject_malformed_pseudonyms(api_client):
    body = {
        "user_id": "../evil",
        "name": "probe",
        "template_id": "corridor",
    }
    assert api_client.post("/api/platform/worlds/saved", json=body).status_code == 422
    assert api_client.get("/api/platform/progress/%20").status_code == 422
    assert api_client.get("/api/platform/sessions?user_id=%20").status_code == 422
    assert api_client.get("/api/platform/sessions/" + "a" * 8001).status_code == 422


def test_integer_identifiers_reject_booleans_and_floats():
    with pytest.raises(ValidationError):
        RestoreWorldRevisionRequest(user_id="u-probe", revision=True)
    with pytest.raises(ValidationError):
        RestoreWorldRevisionRequest(user_id="u-probe", revision=1.0)
    with pytest.raises(ValidationError):
        SessionCreate(
            user_id="u-probe",
            workflow_id="wf",
            goal="probe goal",
            consent=ConsentIn(
                local_processing=True,
                non_clinical_acknowledgement=True,
                stop_control_acknowledgement=True,
            ),
            seed=True,
        )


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

    with sqlite3.connect(platform.store._db_path) as db:
        db.execute(
            """INSERT INTO platform_protocol_sessions
               (registration_id, user_id, slot_index, arm, session_id, dimension, score,
                target_trials, linked_at)
               VALUES ('reg-probe', 'pilot-user', 0, 'A', ?, 'scene_reconstruction', 1.0, 1, 'now')""",
            (session_id,),
        )
        db.commit()

    deleted = await platform.delete_session(session_id)
    assert deleted == {"deleted": True, "session_id": session_id}
    with pytest.raises(PlatformNotFound):
        await platform.snapshot(session_id)
    assert await platform.store.list_events(session_id) == []
    assert await platform.store.list_trials(session_id) == []
    assert await platform.store.list_followups(session_id) == []
    assert await platform.store.list_all_protocol_sessions() == []


async def test_deleted_session_payload_is_overwritten_on_disk(tmp_path):
    store = PlatformStore(str(tmp_path / "secure-delete.db"))
    await store.initialize()
    marker = "SECURE-DELETE-MARKER-7f3c1a9e"
    created = await store.create_session(
        user_id="pseudonym-secure-delete",
        workflow_id="public-speaking-rehearsal",
        goal=marker,
        phase="baseline",
        consent={"local_processing": True},
        context={"marker": marker},
        world=None,
        protocol_id=None,
        scenario_id=None,
        followup_due_at=None,
        created_event={"type": "session.created", "phase": "baseline", "payload": {"marker": marker}},
    )
    database = tmp_path / "secure-delete.db"
    assert marker.encode("utf-8") in database.read_bytes()
    assert await store.delete_session(created["session_id"])
    assert marker.encode("utf-8") not in database.read_bytes()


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
    assert created.status_code == 201, created.text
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


def test_api_answer_response_omits_answer_keys(api_client):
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
    assert created.status_code == 201, created.text
    session_id = created.json()["session"]["session_id"]
    trial_id = created.json()["open_trial"]["trial_id"]
    answered = api_client.post(
        f"/api/platform/sessions/{session_id}/trials/answer",
        json={
            "trial_id": trial_id,
            "answer": {},
            "confidence": 5,
            "latency_ms": 100,
        },
    )
    assert answered.status_code == 200, answered.text
    body = answered.json()
    assert "answer" not in body["trial"]
    if body["next_trial"] is not None:
        assert "answer" not in body["next_trial"]
        assert body["next_difficulty"] == body["next_trial"]["difficulty"]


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
        "DELETE", "/api/platform/data?confirmation=delete+everything"
    )
    assert denied.status_code in (400, 422)
    erased = api_client.request(
        "DELETE", "/api/platform/data?confirmation=DELETE+LOCAL+DATA"
    )
    assert erased.status_code == 200, erased.text
    scope = erased.json()["scope"]
    assert "APIT records" in scope
    assert "Legacy ANIMUS Studio" in scope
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
        assert session.status_code == 201, session.text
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
        assert world.status_code == 201, world.text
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
        assert scenario.status_code == 201, scenario.text
        return {
            "session": session.json()["session"]["session_id"],
            "world": world.json()["world_id"],
            "scenario": scenario.json()["scenario_id"],
        }

    target = create_records("erase-target")
    keep = create_records("erase-keep")

    denied = api_client.request(
        "DELETE",
        "/api/platform/data/users/erase-target?confirmation=erase",
    )
    assert denied.status_code in (400, 422)
    no_body = api_client.delete("/api/platform/data")
    assert no_body.status_code in (400, 422)
    assert isinstance(no_body.json()["detail"], list)
    assert api_client.get(f"/api/platform/sessions/{target['session']}").status_code == 200

    erased = api_client.request(
        "DELETE",
        "/api/platform/data/users/erase-target?confirmation=ERASE+USER",
    )
    assert erased.status_code == 200, erased.text
    body = erased.json()
    assert body["deleted"] is True
    assert body["user_id"] == "erase-target"
    assert body["counts"]["sessions"] == 1
    assert body["counts"]["saved_worlds"] == 1
    assert body["counts"]["world_revisions"] == 1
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
    assert summary["counts"]["world_revisions"] == 1
    assert summary["counts"]["custom_scenarios"] == 1


def test_custom_scenario_cannot_be_launched_by_another_pseudonym(api_client):
    created = api_client.post(
        "/api/platform/scenarios/custom",
        json={
            "user_id": "scenario-owner",
            "title": "Owner-only rehearsal",
            "summary": "A scripted scene used to check pseudonym scoping.",
            "default_world": "gallery",
            "stages": [
                {"title": "Open", "objective": "Begin.", "prompt": "Begin."},
                {"title": "Close", "objective": "End.", "prompt": "End."},
            ],
        },
    )
    assert created.status_code == 201, created.text
    scenario_id = created.json()["scenario_id"]
    response = api_client.post(
        "/api/platform/sessions",
        json={
            "user_id": "scenario-other",
            "workflow_id": "public_speaking_rehearsal",
            "goal": "Try another pseudonym's scenario",
            "consent": {
                "local_processing": True,
                "non_clinical_acknowledgement": True,
                "stop_control_acknowledgement": True,
            },
            "experience": {"scenario_id": scenario_id},
        },
    )
    assert response.status_code == 403, response.text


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
        "reviewed_at": datetime.now(timezone.utc).date().isoformat(),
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
    duplicate = api_client.post(
        f"/api/platform/preparation/protocols/{protocol_id}/reviews", json=payload
    )
    assert duplicate.status_code == 200, duplicate.text
    assert duplicate.json()["idempotent_replay"] is True
    assert duplicate.json()["review"]["review_id"] == body["review"]["review_id"]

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
    assert created.status_code == 201, created.text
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
    assert session.status_code == 201, session.text
    snapshot = session.json()
    assert snapshot["experience"]["scenario"]["source"] == "user_authored"
    assert snapshot["experience"]["scenario"]["title"] == payload["title"]
    assert snapshot["experience"]["world"]["template_id"] == "presentation_hall"

    blocked_delete = api_client.delete(
        f"/api/platform/scenarios/custom/{custom['scenario_id']}",
        params={"user_id": "author-001"},
    )
    assert blocked_delete.status_code == 409, blocked_delete.text
    assert blocked_delete.json()["detail"]["code"] == "conflict"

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
    assert created.status_code == 201, created.text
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
    assert created.status_code == 201, created.text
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
    assert created.status_code == 201, created.text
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
    assert saved.status_code == 201, saved.text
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


def _world_authored_payload(world: dict) -> list[dict]:
    return [
        {
            "object_id": obj["object_id"],
            "kind": obj["kind"],
            "label": obj["label"],
            "x": obj["position"][0],
            "y": obj["position"][1],
            "z": obj["position"][2],
            "rotation_deg": obj.get("rotation_deg", 0.0),
            "scale": obj.get("scale", 1.0),
            "interaction": obj.get("interaction", ""),
        }
        for obj in world["world"]["objects"]
        if obj.get("authored")
    ]


def test_world_prop_ids_and_rename_cas(api_client):
    saved = api_client.post(
        "/api/platform/worlds/saved",
        json={
            "user_id": "world-integrity-user",
            "name": "Integrity hall",
            "template_id": "presentation_hall",
            "seed": 7,
            "authored_props": [
                {"kind": "chair", "label": "Alpha", "x": -1, "y": 0, "z": 0},
                {"kind": "planter", "label": "Beta", "x": 0, "y": 0, "z": 0},
                {"kind": "stone", "label": "Gamma", "x": 1, "y": 0, "z": 0},
            ],
        },
    )
    assert saved.status_code == 201, saved.text
    world = saved.json()
    initial = _world_authored_payload(world)
    assert [prop["object_id"] for prop in initial] == [
        "authored-01",
        "authored-02",
        "authored-03",
    ]
    history = api_client.get(
        f"/api/platform/worlds/saved/{world['world_id']}/revisions",
        params={"user_id": "world-integrity-user"},
    ).json()["revisions"]
    assert history[0]["created_at"] == world["updated_at"]

    edited = api_client.post(
        f"/api/platform/worlds/saved/{world['world_id']}/props",
        json={
            "user_id": "world-integrity-user",
            "expected_updated_at": world["updated_at"],
            "authored_props": initial[1:],
        },
    )
    assert edited.status_code == 200, edited.text
    edited_world = edited.json()
    surviving = _world_authored_payload(edited_world)
    assert [prop["label"] for prop in surviving] == ["Beta", "Gamma"]
    assert [prop["object_id"] for prop in surviving] == ["authored-02", "authored-03"]

    compared = api_client.get(
        "/api/platform/worlds/saved/compare",
        params={
            "user_id": "world-integrity-user",
            "from_world_id": world["world_id"],
            "from_revision": 1,
            "to_world_id": world["world_id"],
            "to_revision": 2,
        },
    )
    assert compared.status_code == 200, compared.text
    diff = compared.json()["diff"]
    assert [item["object_id"] for item in diff["removed"]] == ["authored-01"]
    assert [item["label"] for item in diff["removed"]] == ["Alpha"]
    assert diff["added"] == []
    assert diff["modified"] == []

    stale = api_client.patch(
        f"/api/platform/worlds/saved/{world['world_id']}",
        params={"user_id": "world-integrity-user"},
        json={"name": "Stale rename", "expected_updated_at": world["updated_at"]},
    )
    assert stale.status_code == 409, stale.text
    renamed = api_client.patch(
        f"/api/platform/worlds/saved/{world['world_id']}",
        params={"user_id": "world-integrity-user"},
        json={
            "name": "Fresh rename",
            "expected_updated_at": edited_world["updated_at"],
        },
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["name"] == "Fresh rename"


def test_world_history_default_and_import_bounds(api_client):
    saved = api_client.post(
        "/api/platform/worlds/saved",
        json={
            "user_id": "world-history-user",
            "name": "History hall",
            "template_id": "gallery",
            "seed": 3,
        },
    )
    assert saved.status_code == 201, saved.text
    world = saved.json()
    for index in range(21):
        renamed = api_client.patch(
            f"/api/platform/worlds/saved/{world['world_id']}",
            params={"user_id": "world-history-user"},
            json={"name": f"History {index}", "expected_updated_at": world["updated_at"]},
        )
        assert renamed.status_code == 200, renamed.text
        world = renamed.json()
    history = api_client.get(
        f"/api/platform/worlds/saved/{world['world_id']}/revisions",
        params={"user_id": "world-history-user"},
    )
    assert history.status_code == 200, history.text
    assert len(history.json()["revisions"]) == 22

    imported = api_client.post(
        "/api/platform/worlds/import",
        json={
            "user_id": "world-history-user",
            "bundle": {
                "schema_version": "imagina-world-bundle-v1",
                "world": {
                    "name": "Imported",
                    "template_id": "gallery",
                    "seed": 1,
                    "time_of_day": "day",
                    "weather": "clear",
                },
                "exported_at": "x" * 200000,
            },
        },
    )
    assert imported.status_code == 422, imported.text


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
    assert saved.status_code == 201, saved.text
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
    assert edited_world["world"]["world_id"] == world["world"]["world_id"]
    assert edited_world["world"]["palette"] != world["world"]["palette"]
    assert edited_world["world"]["lighting"]["fog_density"] == 0.0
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
    assert bundle["revision"] == 3
    assert bundle["content_digest"] == edited_world["content_digest"]
    assert bundle["updated_at"] == edited_world["updated_at"]
    tampered_bundle = {
        **bundle,
        "world": {**bundle["world"], "seed": bundle["world"]["seed"] + 1},
    }
    tampered = api_client.post(
        "/api/platform/worlds/import",
        json={"user_id": "world-user", "bundle": tampered_bundle},
    )
    assert tampered.status_code == 422, tampered.text
    assert bundle["world"]["authored_props"] == [
        {
            "object_id": "authored-01",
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
        "interactive",
    }
    metadata = {
        item["field"]: item for item in compared["diff"]["metadata_changes"]
    }
    assert set(metadata) == {"name", "time_of_day", "weather", "palette", "lighting"}
    assert metadata["name"]["before"] == "Evening hall"
    assert metadata["name"]["after"] == "Renamed hall"
    assert metadata["time_of_day"]["after"] == "day"
    assert metadata["weather"]["after"] == "clear"
    assert metadata["palette"]["before"][0] == "#0a1020"
    assert metadata["palette"]["after"][0] == "#a9c7e8"
    assert metadata["lighting"]["before"]["fog_density"] == 0.65
    assert metadata["lighting"]["after"]["fog_density"] == 0.0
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

    omitted_token = api_client.post(
        f"/api/platform/worlds/saved/{world['world_id']}/restore",
        json={"user_id": "world-user", "revision": 1},
    )
    assert omitted_token.status_code == 409, omitted_token.text
    restored = api_client.post(
        f"/api/platform/worlds/saved/{world['world_id']}/restore",
        json={
            "user_id": "world-user",
            "revision": 1,
            "expected_updated_at": props_world["updated_at"],
        },
    )
    assert restored.status_code == 200, restored.text
    assert restored.json()["restored_from_revision"] == 1
    source_digest = revisions[-1]["content_digest"]
    assert restored.json()["restored_from_digest"] == source_digest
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
    assert after_restore[0]["restored_from_revision"] == 1
    assert after_restore[0]["restored_from_digest"] == source_digest
    current = api_client.get(
        f"/api/platform/worlds/saved/{world['world_id']}/revisions",
        params={"user_id": "world-user"},
    ).json()["current"]
    assert current["revision"] == 5
    assert current["updated_at"] == restored_world["updated_at"]
    assert current["content_digest"] == restored_world["content_digest"]

    reverted = api_client.post(
        f"/api/platform/worlds/saved/{world['world_id']}/restore",
        json={
            "user_id": "world-user",
            "revision": 4,
            "expected_updated_at": restored_world["updated_at"],
        },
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
    assert rehearsal.status_code == 201, rehearsal.text
    rehearsal_body = rehearsal.json()
    rehearsal_world = rehearsal_body["experience"]["world"]
    assert (
        rehearsal_body["session"]["context"]["saved_world_content_digest"]
        == reverted_world["content_digest"]
    )
    assert (
        rehearsal_body["session"]["context"]["saved_world_updated_at"]
        == reverted_world["updated_at"]
    )
    created_event = next(
        event for event in rehearsal_body["events"] if event["type"] == "session.created"
    )
    assert (
        created_event["payload"]["saved_world_content_digest"]
        == reverted_world["content_digest"]
    )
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
    assert branch.status_code == 201, branch.text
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
            """INSERT INTO platform_protocol_sessions
               (registration_id, user_id, slot_index, arm, session_id, dimension,
                score, target_trials, linked_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "missing-registration",
                "integrity-user",
                1,
                "A",
                "missing-session",
                "mental_rotation",
                0.5,
                3,
                "2026-01-01T00:00:00+00:00",
            ),
        )
        await db.execute(
            """INSERT INTO platform_world_revisions
               (revision_id, world_id, revision, name, time_of_day, weather, world_json,
                source, content_digest, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "orphan-revision",
                "missing-world",
                1,
                "Orphan",
                "morning",
                "clear",
                "{}",
                "test",
                "3" * 64,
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
    assert {
        "orphan_events",
        "orphan_protocol_sessions",
        "orphan_protocol_links",
        "orphan_world_revisions",
        "registration_protocol_digest",
        "authored_protocol_digest",
    } <= codes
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

    for payload in ("\t=1+1", "\r=1+1"):
        db = await aiosqlite.connect(platform.store._db_path)
        try:
            await db.execute(
                "UPDATE platform_trials SET response_json = ? WHERE trial_id = ?",
                (payload, trial["trial_id"]),
            )
            await db.commit()
        finally:
            await db.close()
        escaped = await platform.export_trials_csv("pilot-user")
        rows = list(csv.DictReader(io.StringIO(escaped["content"])))
        assert rows[0]["response_json"].startswith("'" + payload[0])


async def test_database_connection_waits_for_a_contended_writer(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", str(tmp_path / "contention.db"))
    first = await database.get_db()
    second = await database.get_db()
    try:
        await first.execute("CREATE TABLE lock_probe (value INTEGER)")
        await first.commit()
        await first.execute("BEGIN IMMEDIATE")

        async def release():
            await asyncio.sleep(0.25)
            await first.commit()

        releaser = asyncio.create_task(release())
        started = time.perf_counter()
        await second.execute("INSERT INTO lock_probe VALUES (1)")
        await second.commit()
        elapsed = time.perf_counter() - started
        await releaser

        cursor = await second.execute("SELECT value FROM lock_probe")
        row = await cursor.fetchone()
        assert row is not None and row[0] == 1
        assert 0.2 <= elapsed < 4.5
    finally:
        await first.close()
        await second.close()


async def test_apit_add_column_migrations_are_retry_safe(tmp_path, monkeypatch):
    from app.storage.migrations import (
        v027_platform_world_parent,
        v029_platform_apit_expectancy,
        v032_platform_apit_allocations,
    )

    monkeypatch.setattr(database, "DB_PATH", str(tmp_path / "retry-migrations.db"))
    db = await database.get_db()
    try:
        await run_migrations(db)
        for module in (
            v027_platform_world_parent,
            v029_platform_apit_expectancy,
            v032_platform_apit_allocations,
        ):
            await module.upgrade(db)
            await module.upgrade(db)
        world_columns = await db.execute("PRAGMA table_info(platform_worlds)")
        assert "parent_world_id" in {row[1] for row in await world_columns.fetchall()}
        enrollment_columns = await db.execute("PRAGMA table_info(platform_apit_enrollments)")
        assert {"expectancy", "expectancy_prompt_version", "allocation_method"} <= {
            row[1] for row in await enrollment_columns.fetchall()
        }
    finally:
        await db.close()


async def test_failed_migration_rolls_back_partial_schema(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", str(tmp_path / "migration.db"))
    db = await database.get_db()

    original_upgrade = v001_legacy_schema.upgrade

    async def broken_upgrade(connection):
        await connection.execute("CREATE TABLE partial_probe (value INTEGER)")
        raise RuntimeError("simulated migration failure")

    monkeypatch.setattr(v001_legacy_schema, "upgrade", broken_upgrade)
    monkeypatch.setattr(
        migration_runner, "_MIGRATION_MODULES", ["app.storage.migrations.v001_legacy_schema"]
    )
    migration_runner.latest_version.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="simulated migration failure"):
            await migration_runner.run_migrations(db)
        assert await current_version(db) == 0
        cursor = await db.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='partial_probe'"
        )
        row = await cursor.fetchone()
        assert row is not None and row[0] == 0

        monkeypatch.setattr(v001_legacy_schema, "upgrade", original_upgrade)
        assert await migration_runner.run_migrations(db) == 1
        cursor = await db.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='sessions'"
        )
        row = await cursor.fetchone()
        assert row is not None and row[0] == 1
    finally:
        await db.close()
        migration_runner.latest_version.cache_clear()


async def test_failed_migration_on_existing_database_preserves_data_and_backup(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", str(tmp_path / "existing.db"))
    db = await database.get_db()
    original_upgrade = v001_legacy_schema.upgrade

    async def broken_upgrade(connection):
        await connection.execute("CREATE TABLE partial_probe (value INTEGER)")
        raise RuntimeError("simulated migration failure")

    monkeypatch.setattr(v001_legacy_schema, "upgrade", broken_upgrade)
    monkeypatch.setattr(
        migration_runner, "_MIGRATION_MODULES", ["app.storage.migrations.v001_legacy_schema"]
    )
    migration_runner.latest_version.cache_clear()
    try:
        await db.execute("CREATE TABLE existing_data (value TEXT)")
        await db.execute("INSERT INTO existing_data VALUES ('keep-me')")
        await db.commit()
        with pytest.raises(RuntimeError, match="simulated migration failure"):
            await migration_runner.run_migrations(db)

        cursor = await db.execute("SELECT value FROM existing_data")
        row = await cursor.fetchone()
        assert row is not None and row[0] == "keep-me"
        cursor = await db.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='partial_probe'"
        )
        row = await cursor.fetchone()
        assert row is not None and row[0] == 0
        backups = list((tmp_path / "backups").glob("pre-migration-*.db"))
        assert len(backups) == 1

        backup = await aiosqlite.connect(backups[0])
        try:
            cursor = await backup.execute("SELECT value FROM existing_data")
            row = await cursor.fetchone()
            assert row is not None and row[0] == "keep-me"
        finally:
            await backup.close()

        monkeypatch.setattr(v001_legacy_schema, "upgrade", original_upgrade)
        assert await migration_runner.run_migrations(db) == 1
    finally:
        await db.close()
        migration_runner.latest_version.cache_clear()


async def test_disk_full_before_migration_fails_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", str(tmp_path / "disk-full.db"))
    db = await database.get_db()
    original_execute = aiosqlite.Connection.execute

    async def failing_execute(connection, sql, *args, **kwargs):
        if isinstance(sql, str) and sql.lstrip().upper().startswith("VACUUM INTO"):
            raise OSError(28, "No space left on device")
        return await original_execute(connection, sql, *args, **kwargs)

    try:
        await db.execute("CREATE TABLE existing_data (value TEXT)")
        await db.execute("INSERT INTO existing_data VALUES ('keep-me')")
        await db.commit()
        monkeypatch.setattr(aiosqlite.Connection, "execute", failing_execute)
        with pytest.raises(RuntimeError, match="pre-migration backup failed"):
            await run_migrations(db)
        monkeypatch.setattr(aiosqlite.Connection, "execute", original_execute)

        assert await current_version(db) == 0
        cursor = await db.execute("SELECT value FROM existing_data")
        row = await cursor.fetchone()
        assert row is not None and row[0] == "keep-me"
        assert not list((tmp_path / "backups").glob("pre-migration-*.db"))
    finally:
        monkeypatch.setattr(aiosqlite.Connection, "execute", original_execute)
        await db.close()


async def test_process_kill_during_migration_recovers_on_restart(tmp_path, monkeypatch):
    db_path = tmp_path / "killed-migration.db"
    monkeypatch.setattr(database, "DB_PATH", str(db_path))
    script = (
        "import asyncio, sys\n"
        "from app.storage import database, migration_runner\n"
        "from app.storage.migrations import v001_legacy_schema\n"
        "database.DB_PATH = sys.argv[1]\n"
        "async def broken(connection):\n"
        "    await connection.execute('CREATE TABLE partial_probe (value INTEGER)')\n"
        "    print('ready', flush=True)\n"
        "    await asyncio.sleep(30)\n"
        "async def main():\n"
        "    migration_runner.latest_version.cache_clear()\n"
        "    migration_runner._MIGRATION_MODULES[:] = ['app.storage.migrations.v001_legacy_schema']\n"
        "    v001_legacy_schema.upgrade = broken\n"
        "    db = await database.get_db()\n"
        "    await migration_runner.run_migrations(db)\n"
        "asyncio.run(main())\n"
    )
    process = subprocess.Popen(
        [sys.executable, "-c", script, str(db_path)],
        cwd=str(Path(__file__).resolve().parents[1]),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert process.stdout is not None
        assert process.stdout.readline().strip() == "ready"
    finally:
        process.kill()
        process.wait(timeout=10)

    db = await database.get_db()
    try:
        cursor = await db.execute("PRAGMA quick_check")
        row = await cursor.fetchone()
        assert row is not None and row[0] == "ok"
        assert await current_version(db) == 0
        final = await run_migrations(db)
        assert final == migration_runner.latest_version()
    finally:
        await db.close()


def test_saved_world_stale_edit_is_rejected(api_client):
    created = api_client.post(
        "/api/platform/worlds/saved",
        json={
            "user_id": "stale-world-user",
            "name": "Stale hall",
            "template_id": "presentation_hall",
            "seed": 7,
            "time_of_day": "evening",
            "weather": "clear",
        },
    )
    assert created.status_code == 201, created.text
    world = created.json()
    stale = world["updated_at"]

    first = api_client.post(
        f"/api/platform/worlds/saved/{world['world_id']}/atmosphere",
        json={
            "user_id": "stale-world-user",
            "time_of_day": "night",
            "weather": "fog",
            "expected_updated_at": stale,
        },
    )
    assert first.status_code == 200, first.text

    retry = api_client.post(
        f"/api/platform/worlds/saved/{world['world_id']}/atmosphere",
        json={
            "user_id": "stale-world-user",
            "time_of_day": "day",
            "weather": "clear",
            "expected_updated_at": stale,
        },
    )
    assert retry.status_code == 409, retry.text
    assert retry.json()["detail"]["code"] == "conflict"

    history = api_client.get(
        f"/api/platform/worlds/saved/{world['world_id']}/revisions",
        params={"user_id": "stale-world-user"},
    ).json()
    assert [item["revision"] for item in history["revisions"]] == [2, 1]
    assert history["current"]["time_of_day"] == "night"


def test_world_authoring_rejects_blank_and_duplicate_fields(api_client):
    blank_world = api_client.post(
        "/api/platform/worlds/saved",
        json={
            "user_id": "validation-user",
            "name": "Blank atmosphere",
            "template_id": "presentation_hall",
            "time_of_day": "   ",
            "weather": "clear",
        },
    )
    assert blank_world.status_code == 422

    payload = {
        "user_id": "validation-user",
        "title": "Duplicate choices",
        "summary": "A scenario with indistinguishable options.",
        "default_world": "presentation_hall",
        "stages": [
            {"title": "One", "objective": "Open.", "prompt": "Open."},
            {
                "title": "Two",
                "objective": "Choose.",
                "prompt": "Choose.",
                "decision_prompt": "Which one?",
                "options": ["wait", "wait"],
            },
        ],
    }
    duplicate = api_client.post("/api/platform/scenarios/custom", json=payload)
    assert duplicate.status_code == 422, duplicate.text

    unknown_template = api_client.post(
        "/api/platform/sessions",
        json={
            "user_id": "validation-user",
            "workflow_id": "public_speaking_rehearsal",
            "goal": "Validate the template",
            "consent": {
                "local_processing": True,
                "non_clinical_acknowledgement": True,
                "stop_control_acknowledgement": True,
            },
            "experience": {"world_template": "no_such_world"},
        },
    )
    assert unknown_template.status_code == 422, unknown_template.text


def test_saved_worlds_with_the_same_recipe_get_unique_nested_ids(api_client):
    payload = {
        "user_id": "world-user",
        "name": "Same recipe",
        "template_id": "gallery",
        "seed": 7,
        "time_of_day": "day",
        "weather": "clear",
    }
    first = api_client.post("/api/platform/worlds/saved", json=payload)
    second = api_client.post("/api/platform/worlds/saved", json=payload)
    assert first.status_code == 201 and second.status_code == 201
    first_world = first.json()
    second_world = second.json()
    assert first_world["world_id"] != second_world["world_id"]
    assert first_world["world"]["world_id"] != second_world["world"]["world_id"]
    assert first_world["content_digest"] == second_world["content_digest"]


def test_create_endpoints_return_201_and_location(api_client):
    session = api_client.post(
        "/api/platform/sessions",
        json={
            "user_id": "created-api-user",
            "workflow_id": "imagination_training",
            "goal": "Check create semantics",
            "consent": {
                "local_processing": True,
                "non_clinical_acknowledgement": True,
                "stop_control_acknowledgement": True,
            },
        },
    )
    assert session.status_code == 201, session.text
    session_location = session.headers["location"]
    assert session_location == (
        f"/api/platform/sessions/{session.json()['session']['session_id']}"
    )
    assert api_client.get(session_location).status_code == 200

    world = api_client.post(
        "/api/platform/worlds/saved",
        json={
            "user_id": "created-api-user",
            "name": "Created world",
            "template_id": "gallery",
            "seed": 3,
            "time_of_day": "day",
            "weather": "clear",
        },
    )
    assert world.status_code == 201, world.text
    world_location = world.headers["location"]
    assert world_location == f"/api/platform/worlds/saved/{world.json()['world_id']}"
    fetched_world = api_client.get(
        world_location, params={"user_id": "created-api-user"}
    )
    assert fetched_world.status_code == 200, fetched_world.text
    assert fetched_world.json()["content_digest"] == world.json()["content_digest"]

    scenario = api_client.post(
        "/api/platform/scenarios/custom",
        json={
            "user_id": "created-api-user",
            "title": "Created scenario",
            "summary": "A short scene.",
            "default_world": "gallery",
            "stages": [
                {"title": "Open", "objective": "Begin.", "prompt": "Begin."},
                {"title": "Close", "objective": "End.", "prompt": "End."},
            ],
        },
    )
    assert scenario.status_code == 201, scenario.text
    scenario_location = scenario.headers["location"]
    assert scenario_location == (
        f"/api/platform/scenarios/custom/{scenario.json()['scenario_id']}"
    )
    assert api_client.get(
        scenario_location, params={"user_id": "created-api-user"}
    ).status_code == 200
