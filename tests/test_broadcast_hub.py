from __future__ import annotations

import asyncio

import pytest

from speech_stream_processor.broadcast.hub import BroadcastHub


class FakeWebSocket:
    def __init__(self) -> None:
        self.messages: list[str] = []
        self.closed = False

    async def send(self, message: str) -> None:
        self.messages.append(message)

    async def close(self) -> None:
        self.closed = True


@pytest.mark.asyncio
async def test_broadcast_sends_to_all_clients() -> None:
    hub = BroadcastHub(per_client_queue_size=10)
    ws1 = FakeWebSocket()
    ws2 = FakeWebSocket()

    await hub.register(ws1)
    await hub.register(ws2)

    await hub.broadcast("hello")
    await asyncio.sleep(0.05)

    assert ws1.messages == ["hello"]
    assert ws2.messages == ["hello"]

    await hub.close()


@pytest.mark.asyncio
async def test_unregister_stops_sending() -> None:
    hub = BroadcastHub(per_client_queue_size=10)
    ws = FakeWebSocket()
    await hub.register(ws)
    await hub.unregister(ws)

    await hub.broadcast("hello")
    await asyncio.sleep(0.05)

    assert ws.messages == []
    await hub.close()

