import pytest

from app.schemas.session import SessionCreate
from app.services import session_service
from app.storage.database import init_db


@pytest.fixture(autouse=True)
async def setup_db(tmp_path, monkeypatch):
    db_path = str(tmp_path / "test.db")
    monkeypatch.setattr("app.storage.database.DB_PATH", db_path)
    await init_db()


async def test_create_session():
    session = await session_service.create_session(
        SessionCreate(display_name="test_user")
    )
    assert session.session_id
    assert session.status == "created"
    assert session.display_name == "test_user"


async def test_start_stop_session():
    session = await session_service.create_session(SessionCreate(safety_disclaimer_acknowledged=True))
    await session_service.store_baseline(
        session.session_id,
        {"focus": 6, "relaxation": 5, "vividness": 5, "fatigue": 3},
    )
    started = await session_service.start_session(session.session_id)
    assert started.status == "running"
    stopped = await session_service.stop_session(session.session_id)
    assert stopped.status == "completed"


async def test_start_requires_baseline():
    session = await session_service.create_session(SessionCreate(safety_disclaimer_acknowledged=True))
    with pytest.raises(Exception, match="Baseline is required"):
        await session_service.start_session(session.session_id)


async def test_store_baseline():
    session = await session_service.create_session(SessionCreate(safety_disclaimer_acknowledged=True))
    baseline = {
        "focus": 7, "relaxation": 6, "vividness": 5, "fatigue": 3,
    }
    await session_service.store_baseline(session.session_id, baseline)
    bl = await session_service.get_baseline(session.session_id)
    assert bl is not None
    assert bl["focus"] == 7


async def test_start_rejects_unregistered_provider():
    session = await session_service.create_session(
        SessionCreate(signal_provider_id="unknown.provider", safety_disclaimer_acknowledged=True)
    )
    await session_service.store_baseline(
        session.session_id,
        {"focus": 6, "relaxation": 5, "vividness": 5, "fatigue": 3},
    )
    with pytest.raises(Exception, match="not registered"):
        await session_service.start_session(session.session_id)


async def test_create_session_rejects_unknown_scenario():
    with pytest.raises(Exception, match="Unknown scenario: not-a-scenario"):
        await session_service.create_session(SessionCreate(scenario="not-a-scenario"))


async def test_completed_session_cannot_replace_baseline_or_self_report():
    session = await session_service.create_session(SessionCreate(safety_disclaimer_acknowledged=True))
    await session_service.store_baseline(
        session.session_id, {"focus": 6, "relaxation": 5, "vividness": 5, "fatigue": 3}
    )
    await session_service.start_session(session.session_id)
    await session_service.stop_session(session.session_id)

    with pytest.raises(Exception, match="Cannot set baseline in status completed"):
        await session_service.store_baseline(
            session.session_id, {"focus": 1, "relaxation": 1, "vividness": 1, "fatigue": 1}
        )
    with pytest.raises(Exception, match="Cannot submit self-report in status completed"):
        await session_service.store_self_report(session.session_id, {"vividness": 9})


async def test_concurrent_start_records_one_transition():
    import asyncio

    from app.storage import event_store

    session = await session_service.create_session(SessionCreate(safety_disclaimer_acknowledged=True))
    await session_service.store_baseline(
        session.session_id, {"focus": 6, "relaxation": 5, "vividness": 5, "fatigue": 3}
    )
    results = await asyncio.gather(
        session_service.start_session(session.session_id),
        session_service.start_session(session.session_id),
        return_exceptions=True,
    )
    assert sum(isinstance(item, Exception) for item in results) == 1
    events = await event_store.list_events(session.session_id, event_type="session_started")
    assert len(events) == 1


async def test_start_requires_safety_acknowledgement():
    session = await session_service.create_session(SessionCreate())
    await session_service.store_baseline(
        session.session_id, {"focus": 6, "relaxation": 5, "vividness": 5, "fatigue": 3}
    )
    with pytest.raises(Exception, match="Safety disclaimer"):
        await session_service.start_session(session.session_id)
