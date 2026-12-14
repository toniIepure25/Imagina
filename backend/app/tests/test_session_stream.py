import asyncio

import pytest

from app.websocket import session_stream


@pytest.mark.asyncio
async def test_session_loop_rejects_unknown_provider(monkeypatch):
    emitted = []

    async def fail_session(_session_id):
        class Meta:
            signal_provider_id = "unknown.provider"

        return Meta()

    async def capture(session_id, event_type, payload):
        emitted.append((session_id, event_type, payload))

    monkeypatch.setattr(session_stream.session_service, "get_session", fail_session)
    monkeypatch.setattr(session_stream, "_emit", capture)
    monkeypatch.setattr(session_stream, "get_provider", lambda _provider_id: None)

    await session_stream.run_session_loop("session-unknown")

    assert emitted == [
        ("session-unknown", "session_error", {"message": "Signal provider unknown.provider is unavailable."})
    ]


@pytest.mark.asyncio
async def test_session_loop_rejects_missing_metadata(monkeypatch):
    emitted = []

    async def missing_session(_session_id):
        raise RuntimeError("database unavailable")

    async def capture(session_id, event_type, payload):
        emitted.append((session_id, event_type, payload))

    monkeypatch.setattr(session_stream.session_service, "get_session", missing_session)
    monkeypatch.setattr(session_stream, "_emit", capture)

    await session_stream.run_session_loop("session-missing")

    assert emitted == [
        ("session-missing", "session_error", {"message": "Session metadata unavailable"})
    ]


@pytest.mark.asyncio
async def test_concurrent_start_is_rejected_during_provider_start(monkeypatch):
    emitted = []
    starts = []
    provider_started = asyncio.Event()
    release_provider = asyncio.Event()

    class FakeProvider:
        def metadata(self):
            return {"window_collection_implemented": True, "session_start_allowed": True}

        def health(self):
            return {"session_start_allowed": True}

        async def start(self, *_args, **_kwargs):
            starts.append(1)
            provider_started.set()
            await release_provider.wait()

        async def stop(self, *_args, **_kwargs):
            return None

    async def get_session(_session_id):
        class Meta:
            signal_provider_id = "fake.provider"

        return Meta()

    async def capture(session_id, event_type, payload):
        emitted.append((session_id, event_type, payload))

    monkeypatch.setattr(session_stream.session_service, "get_session", get_session)
    monkeypatch.setattr(session_stream, "get_provider", lambda _provider_id: FakeProvider())
    monkeypatch.setattr(session_stream, "_emit", capture)
    monkeypatch.setattr(session_stream.ws_manager, "is_connected", lambda _session_id: False)

    first = asyncio.create_task(
        session_stream.run_session_loop("session-concurrent", baseline={"focus": 5})
    )
    await asyncio.wait_for(provider_started.wait(), timeout=2)

    await session_stream.run_session_loop("session-concurrent", baseline={"focus": 5})

    assert starts == [1]
    assert emitted == [
        ("session-concurrent", "session_error", {"message": "Session loop is already running"})
    ]

    release_provider.set()
    await asyncio.wait_for(first, timeout=2)
