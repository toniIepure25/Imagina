import asyncio
from types import SimpleNamespace

import pytest

from app.services import replay_service
from app.services.signal_simulator import SignalSimulator


def test_same_seed_produces_identical_output():
    sim1 = SignalSimulator(seed=42, scenario="improving_user")
    sim2 = SignalSimulator(seed=42, scenario="improving_user")

    for i in range(10):
        _, fv1 = sim1.generate_window("s1", i, {"vividness": 5, "stability": 5, "focus": 5}, 30)
        _, fv2 = sim2.generate_window("s2", i, {"vividness": 5, "stability": 5, "focus": 5}, 30)
        assert fv1.theta_power == fv2.theta_power
        assert fv1.alpha_power == fv2.alpha_power
        assert fv1.simulated_imagery_strength == fv2.simulated_imagery_strength


def test_different_seed_produces_different_output():
    sim1 = SignalSimulator(seed=42, scenario="improving_user")
    sim2 = SignalSimulator(seed=99, scenario="improving_user")

    _, fv1 = sim1.generate_window("s1", 5, {"vividness": 5}, 30)
    _, fv2 = sim2.generate_window("s2", 5, {"vividness": 5}, 30)
    assert fv1.theta_power != fv2.theta_power or fv1.alpha_power != fv2.alpha_power


@pytest.mark.asyncio
async def test_replay_start_is_idempotent_while_running(monkeypatch):
    entered = asyncio.Event()
    release = asyncio.Event()
    sends = []

    async def fake_list_events(_session_id):
        return [SimpleNamespace(event_type="feature_vector", payload={"x": 1})]

    async def fake_send(_session_id, _event_type, _payload):
        sends.append(1)
        entered.set()
        await release.wait()

    monkeypatch.setattr(replay_service.event_store, "list_events", fake_list_events)
    monkeypatch.setattr(replay_service.ws_manager, "send", fake_send)
    monkeypatch.setattr(replay_service.ws_manager, "is_connected", lambda _session_id: True)

    first = asyncio.create_task(replay_service.replay_to_websocket("replay-race", 1.0))
    await asyncio.wait_for(entered.wait(), timeout=2)

    await replay_service.replay_to_websocket("replay-race", 1.0)

    assert sends == [1]
    assert replay_service.is_replay_running("replay-race") is True

    release.set()
    await asyncio.wait_for(first, timeout=2)
    assert replay_service.is_replay_running("replay-race") is False


def test_unknown_scenario_is_rejected():
    with pytest.raises(ValueError, match="Unknown scenario"):
        SignalSimulator(seed=42, scenario="not-a-scenario")
