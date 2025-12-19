from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from typing import Any

import websockets

from speech_stream_processor.broadcast.hub import BroadcastHub

logger = logging.getLogger(__name__)


async def run_ws_server(
    *,
    host: str,
    port: int,
    path: str,
    hub: BroadcastHub,
    stop_event: asyncio.Event,
) -> None:
    async def _handler(websocket: Any, *args: Any) -> None:
        request_path = None
        if hasattr(websocket, "request") and hasattr(websocket.request, "path"):
            request_path = websocket.request.path
        elif hasattr(websocket, "path"):
            request_path = websocket.path
        elif args:
            request_path = args[0]
        
        if isinstance(request_path, str) and "?" in request_path:
            request_path = request_path.split("?", 1)[0]

        logger.debug("Client connecting to path: %s (expected: %s)", request_path, path)
        
        if request_path != path:
            logger.warning("Rejecting connection to invalid path: %s", request_path)
            with suppress(Exception):
                await websocket.close(code=1008, reason="Invalid path")
            return

        await hub.register(websocket)
        try:
            async for _ in websocket:
                pass
        except websockets.ConnectionClosed:
            pass
        finally:
            await hub.unregister(websocket)

    logger.info("WebSocket server listening on ws://%s:%s%s", host, port, path)
    async with websockets.serve(
        _handler,
        host,
        port,
        ping_interval=20,
        ping_timeout=20,
        max_size=2**20,
    ):
        await stop_event.wait()
