from __future__ import annotations

import logging
import queue
import threading
import wave
from pathlib import Path

logger = logging.getLogger(__name__)


class WavWriter(threading.Thread):
    def __init__(
        self,
        *,
        out_path: Path,
        audio_queue: "queue.Queue[bytes | None]",
        channels: int,
        sample_rate: int,
        sample_width_bytes: int,
    ) -> None:
        super().__init__(name="wav-writer", daemon=True)
        self._out_path = out_path
        self._audio_queue = audio_queue
        self._channels = channels
        self._sample_rate = sample_rate
        self._sample_width_bytes = sample_width_bytes
        self._stop_event = threading.Event()

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        self._out_path.parent.mkdir(parents=True, exist_ok=True)
        logger.info("Recording WAV to %s", self._out_path)
        try:
            with wave.open(str(self._out_path), "wb") as wf:
                wf.setnchannels(self._channels)
                wf.setsampwidth(self._sample_width_bytes)
                wf.setframerate(self._sample_rate)

                while not self._stop_event.is_set():
                    try:
                        chunk = self._audio_queue.get(timeout=0.25)
                    except queue.Empty:
                        continue
                    if chunk is None:
                        break
                    wf.writeframes(chunk)
        except Exception:
            logger.exception("WAV writer failed")

