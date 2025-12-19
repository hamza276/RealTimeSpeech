from __future__ import annotations

import asyncio
import logging
import queue
import signal
from datetime import datetime, timezone
from typing import Any

from speech_stream_processor.audio.microphone import MicrophoneStream
from speech_stream_processor.audio.wav_writer import WavWriter
from speech_stream_processor.broadcast.hub import BroadcastHub
from speech_stream_processor.config import Settings, load_settings
from speech_stream_processor.deepgram.client import DeepgramStreamer, TranscriptEvent
from speech_stream_processor.logging_config import configure_logging
from speech_stream_processor.server.ws_server import run_ws_server

logger = logging.getLogger(__name__)


def _timestamp() -> str:
    return datetime.now(tz=timezone.utc).strftime("%Y%m%dT%H%M%SZ")


async def _run_async(settings: Settings) -> None:
    stop_event = asyncio.Event()

    def _request_stop(_signum: int, _frame: Any) -> None:
        if not stop_event.is_set():
            logger.info("Shutdown requested...")
            stop_event.set()

    signal.signal(signal.SIGINT, _request_stop)
    signal.signal(signal.SIGTERM, _request_stop)

    settings.out_dir.mkdir(parents=True, exist_ok=True)
    wav_path = settings.out_dir / f"{settings.audio_filename_prefix}_{_timestamp()}.wav"

    audio_queue_writer: "queue.Queue[bytes | None]" = queue.Queue(maxsize=0)
    audio_queue_transcriber: "queue.Queue[bytes | None]" = queue.Queue(
        maxsize=settings.deepgram_audio_queue_maxsize
    )

    writer = WavWriter(
        out_path=wav_path,
        audio_queue=audio_queue_writer,
        channels=settings.channels,
        sample_rate=settings.sample_rate,
        sample_width_bytes=settings.sample_width_bytes,
    )
    writer.start()

    mic = MicrophoneStream(
        sample_rate=settings.sample_rate,
        channels=settings.channels,
        chunk_ms=settings.chunk_ms,
        device=settings.audio_input_device,
        sinks=[
            ("wav_writer", audio_queue_writer, True),
            ("deepgram", audio_queue_transcriber, False),
        ],
    )

    hub = BroadcastHub(per_client_queue_size=settings.ws_per_client_queue)

    async def on_transcript(event: TranscriptEvent) -> None:
        await hub.broadcast(event.to_json())

    transcriber = DeepgramStreamer(
        api_key=settings.deepgram_api_key,
        base_url=settings.deepgram_url,
        params=settings.deepgram_query_params(),
        audio_queue=audio_queue_transcriber,
        on_transcript=on_transcript,
        send_interim=settings.send_interim,
    )

    try:
        mic.start()
        async with asyncio.TaskGroup() as tg:
            tg.create_task(
                run_ws_server(
                    host=settings.ws_host,
                    port=settings.ws_port,
                    path=settings.ws_path,
                    hub=hub,
                    stop_event=stop_event,
                )
            )
            tg.create_task(transcriber.run(stop_event))
            await stop_event.wait()
    finally:
        logger.info("Stopping microphone and writer...")
        mic.stop()
        for q in (audio_queue_transcriber, audio_queue_writer):
            try:
                q.put_nowait(None)
            except Exception:
                pass

        writer.stop()
        await asyncio.to_thread(writer.join, timeout=5)
        await hub.close()


def run() -> None:
    settings = load_settings()
    configure_logging(settings.log_level)
    logger.info(
        "Starting: ws://%s:%s%s | sample_rate=%sHz | chunk_ms=%sms | output=%s",
        settings.ws_host,
        settings.ws_port,
        settings.ws_path,
        settings.sample_rate,
        settings.chunk_ms,
        settings.out_dir,
    )

    try:
        asyncio.run(_run_async(settings))
    except KeyboardInterrupt:
        logger.info("Interrupted.")
