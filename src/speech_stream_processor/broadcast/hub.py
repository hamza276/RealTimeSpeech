from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from typing import Protocol

logger = logging.getLogger(__name__)


class WebSocketLike(Protocol):
    async def send(self, message: str) -> None: ...

    async def close(self) -> None: ...


class BroadcastHub:
    def __init__(self, *, per_client_queue_size: int = 100) -> None:
        self._per_client_queue_size = per_client_queue_size
        self._lock = asyncio.Lock()
        self._queues: dict[WebSocketLike, asyncio.Queue[str | None]] = {}
        self._sender_tasks: dict[WebSocketLike, asyncio.Task[None]] = {}
        self._closed = False

    async def register(self, websocket: WebSocketLike) -> None:
        async with self._lock:
            if self._closed:
                raise RuntimeError("BroadcastHub is closed")
            if websocket in self._queues:
                return
            queue: asyncio.Queue[str | None] = asyncio.Queue(maxsize=self._per_client_queue_size)
            task = asyncio.create_task(self._sender(websocket, queue))
            self._queues[websocket] = queue
            self._sender_tasks[websocket] = task

        logger.info("Client connected (%s total)", await self.client_count())

    async def unregister(self, websocket: WebSocketLike) -> None:
        async with self._lock:
            queue = self._queues.pop(websocket, None)
            task = self._sender_tasks.pop(websocket, None)

        if queue is not None:
            with suppress(asyncio.QueueFull):
                queue.put_nowait(None)

        current = asyncio.current_task()
        if task is not None and task is not current:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

        logger.info("Client disconnected (%s total)", await self.client_count())

    async def client_count(self) -> int:
        async with self._lock:
            return len(self._queues)

    async def broadcast(self, message: str) -> None:
        async with self._lock:
            items = list(self._queues.items())

        dropped = 0
        for websocket, client_queue in items:
            try:
                client_queue.put_nowait(message)
            except asyncio.QueueFull:
                dropped += 1
                logger.warning("Dropping message for slow client: %s", websocket)

        if dropped:
            logger.warning("Broadcast dropped for %s clients", dropped)

    async def close(self) -> None:
        async with self._lock:
            self._closed = True
            websockets = list(self._queues.keys())

        for ws in websockets:
            await self.unregister(ws)
            with suppress(Exception):
                await ws.close()

    async def _sender(self, websocket: WebSocketLike, client_queue: asyncio.Queue[str | None]) -> None:
        try:
            while True:
                message = await client_queue.get()
                if message is None:
                    return
                await websocket.send(message)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Sender failed; dropping client")
            with suppress(Exception):
                await self.unregister(websocket)
            with suppress(Exception):
                await websocket.close()

