from app.websocket.manager import ConnectionManager


class FakeWebSocket:
    def __init__(self) -> None:
        self.accepted = False
        self.closed: int | None = None

    async def accept(self) -> None:
        self.accepted = True

    async def close(self, code: int = 1000) -> None:
        self.closed = code


async def test_new_connection_closes_previous_and_survives_its_disconnect():
    manager = ConnectionManager()
    first = FakeWebSocket()
    second = FakeWebSocket()

    await manager.connect("session", first)
    await manager.connect("session", second)

    assert first.accepted is True
    assert first.closed == 1000
    assert second.accepted is True
    assert manager.is_connected("session") is True

    assert manager.is_current("session", second) is True
    assert manager.is_current("session", first) is False

    manager.disconnect("session", first)
    assert manager.is_connected("session") is True

    manager.disconnect("session", second)
    assert manager.is_connected("session") is False


async def test_disconnect_without_socket_removes_the_current_connection():
    manager = ConnectionManager()
    ws = FakeWebSocket()

    await manager.connect("session", ws)
    manager.disconnect("session")

    assert manager.is_connected("session") is False


async def test_reconnecting_the_same_socket_does_not_close_it():
    manager = ConnectionManager()
    ws = FakeWebSocket()

    await manager.connect("session", ws)
    await manager.connect("session", ws)

    assert ws.closed is None
    assert manager.is_connected("session") is True
