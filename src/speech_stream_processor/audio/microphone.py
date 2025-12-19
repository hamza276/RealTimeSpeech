from __future__ import annotations

import logging
import queue
import threading
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class QueueSink:
    name: str
    queue: "queue.Queue[bytes | None]"
    critical: bool


class MicrophoneStream:
    def __init__(
        self,
        *,
        sample_rate: int,
        channels: int,
        chunk_ms: int,
        device: int | str | None,
        sinks: list[tuple[str, "queue.Queue[bytes | None]", bool]],
    ) -> None:
        self._sample_rate = sample_rate
        self._channels = channels
        self._chunk_ms = chunk_ms
        self._device = device
        self._sinks = [QueueSink(name=n, queue=q, critical=c) for n, q, c in sinks]

        self._stream: object | None = None
        self._lock = threading.Lock()
        self._stopped = threading.Event()
        self._dropped: dict[str, int] = {s.name: 0 for s in self._sinks}

    @property
    def dropped_counts(self) -> dict[str, int]:
        with self._lock:
            return dict(self._dropped)

    def start(self) -> None:
        try:
            import sounddevice as sd
        except Exception as exc:  # pragma: no cover
            raise RuntimeError(
                "sounddevice is required for microphone capture. Install with: pip install sounddevice"
            ) from exc

        blocksize = int(self._sample_rate * (self._chunk_ms / 1000))
        if blocksize <= 0:
            raise ValueError("chunk_ms must be > 0")

        def _callback(indata, _frames, _time, status) -> None:  # type: ignore[no-untyped-def]
            if self._stopped.is_set():
                return
            if status:
                logger.warning("Microphone status: %s", status)

            chunk = bytes(indata)
            for sink in self._sinks:
                try:
                    sink.queue.put_nowait(chunk)
                except queue.Full:
                    with self._lock:
                        self._dropped[sink.name] += 1
                    if sink.critical:
                        logger.error("Critical sink queue full (%s). Audio may be lost.", sink.name)

        try:
            stream = sd.RawInputStream(
                samplerate=self._sample_rate,
                blocksize=blocksize,
                channels=self._channels,
                dtype="int16",
                device=self._device,
                callback=_callback,
            )
            stream.start()
        except Exception as exc:
            raise RuntimeError(
                "Failed to start microphone stream. Check AUDIO_INPUT_DEVICE, permissions, and that an input device exists."
            ) from exc

        self._stream = stream
        logger.info(
            "Microphone started (sample_rate=%s, channels=%s, chunk_ms=%s, device=%s)",
            self._sample_rate,
            self._channels,
            self._chunk_ms,
            self._device,
        )

    def stop(self) -> None:
        self._stopped.set()
        stream = self._stream
        self._stream = None
        if stream is None:
            return

        try:
            stream.stop()
        except Exception:
            logger.exception("Error stopping microphone stream")
        try:
            stream.close()
        except Exception:
            logger.exception("Error closing microphone stream")

