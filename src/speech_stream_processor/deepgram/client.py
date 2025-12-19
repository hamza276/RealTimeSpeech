from __future__ import annotations

import asyncio
import json
import logging
import queue
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlencode

import websockets

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TranscriptEvent:
    text: str
    is_final: bool
    confidence: float | None
    start: float | None
    duration: float | None
    received_at: str

    def to_json(self) -> str:
        return json.dumps(
            {
                "type": "transcript",
                "text": self.text,
                "is_final": self.is_final,
                "confidence": self.confidence,
                "start": self.start,
                "duration": self.duration,
                "received_at": self.received_at,
            },
            ensure_ascii=False,
        )


class DeepgramStreamer:
    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        params: dict[str, Any],
        audio_queue: "queue.Queue[bytes | None]",
        on_transcript: Callable[[TranscriptEvent], Awaitable[None]],
        send_interim: bool,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url
        self._params = params
        self._audio_queue = audio_queue
        self._on_transcript = on_transcript
        self._send_interim = send_interim

        self._last_interim_sent: str = ""

    def _ws_url(self) -> str:
        return f"{self._base_url}?{urlencode(self._params)}"

    async def run(self, stop_event: asyncio.Event) -> None:
        backoff_s = 0.5
        while not stop_event.is_set():
            try:
                await self._run_once(stop_event)
                backoff_s = 0.5
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Deepgram streaming error; reconnecting in %.1fs", backoff_s)
                await asyncio.sleep(backoff_s)
                backoff_s = min(backoff_s * 2, 10.0)

    async def _run_once(self, stop_event: asyncio.Event) -> None:
        url = self._ws_url()
        headers = {"Authorization": f"Token {self._api_key}"}
        logger.info("Connecting to Deepgram (%s)", url)

        async with websockets.connect(
            url,
            additional_headers=headers,
            ping_interval=20,
            ping_timeout=20,
            max_size=2**22,
        ) as ws:
            async with asyncio.TaskGroup() as tg:
                tg.create_task(self._audio_sender(ws, stop_event))
                tg.create_task(self._message_receiver(ws, stop_event))

    async def _audio_sender(self, ws: Any, stop_event: asyncio.Event) -> None:
        while not stop_event.is_set():
            try:
                chunk = await asyncio.to_thread(self._audio_queue.get, True, 0.25)
            except queue.Empty:
                continue
            if chunk is None:
                break
            await ws.send(chunk)

        with suppress(Exception):
            await ws.send(json.dumps({"type": "CloseStream"}))
        with suppress(Exception):
            await ws.close()

    async def _message_receiver(self, ws: Any, stop_event: asyncio.Event) -> None:
        async for message in ws:
            if stop_event.is_set():
                return

            if isinstance(message, bytes):
                try:
                    message = message.decode("utf-8")
                except Exception:
                    continue

            try:
                payload = json.loads(message)
            except json.JSONDecodeError:
                continue

            msg_type = payload.get("type")
            if msg_type != "Results":
                continue

            channel = payload.get("channel") or {}
            alternatives = channel.get("alternatives") or []
            if not alternatives:
                continue

            alt0 = alternatives[0] or {}
            transcript = (alt0.get("transcript") or "").strip()
            if not transcript:
                continue

            is_final = bool(payload.get("is_final"))
            if not is_final and not self._send_interim:
                continue

            if not is_final:
                if transcript == self._last_interim_sent:
                    continue
                self._last_interim_sent = transcript
            else:
                self._last_interim_sent = ""

            conf_value = alt0.get("confidence")
            confidence = conf_value if isinstance(conf_value, (int, float)) else None

            start_value = payload.get("start")
            start = start_value if isinstance(start_value, (int, float)) else None

            duration_value = payload.get("duration")
            duration = duration_value if isinstance(duration_value, (int, float)) else None

            event = TranscriptEvent(
                text=transcript,
                is_final=is_final,
                confidence=confidence,
                start=start,
                duration=duration,
                received_at=datetime.now(tz=timezone.utc).isoformat(),
            )
            await self._on_transcript(event)
