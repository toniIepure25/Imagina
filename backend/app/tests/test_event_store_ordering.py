import pytest

from app.core.time import utcnow
from app.storage import event_store
from app.storage.database import init_db


@pytest.fixture(autouse=True)
async def setup_db(tmp_path, monkeypatch):
    monkeypatch.setattr("app.storage.database.DB_PATH", str(tmp_path / "test.db"))
    await init_db()


async def test_events_with_identical_timestamp_keep_insertion_order():
    timestamp = utcnow()
    await event_store.append_event("order-session", "second", {"n": 2}, timestamp)
    await event_store.append_event("order-session", "first", {"n": 1}, timestamp)

    events = await event_store.list_events("order-session")

    assert [event.event_type for event in events] == ["second", "first"]
