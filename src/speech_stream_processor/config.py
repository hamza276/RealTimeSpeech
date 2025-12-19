from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any


def _load_dotenv() -> None:
    try:
        from dotenv import load_dotenv
    except Exception:
        return

    load_dotenv(override=False)


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    raw = raw.strip().lower()
    return raw in {"1", "true", "t", "yes", "y", "on"}


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return int(raw)


def _env_str(name: str, default: str) -> str:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw


def _env_optional_str(name: str) -> str | None:
    raw = os.getenv(name)
    if raw is None:
        return None
    raw = raw.strip()
    return raw or None


def _env_path(name: str, default: Path) -> Path:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return Path(raw)


def _env_device(name: str) -> int | str | None:
    raw = os.getenv(name)
    if raw is None:
        return None
    raw = raw.strip()
    if raw == "":
        return None
    try:
        return int(raw)
    except ValueError:
        return raw


@dataclass(frozen=True)
class Settings:
    deepgram_api_key: str

    deepgram_url: str = "wss://api.deepgram.com/v1/listen"
    deepgram_model: str = "nova-2"
    deepgram_language: str | None = None
    deepgram_punctuate: bool = True
    deepgram_smart_format: bool = True
    deepgram_interim_results: bool = True
    deepgram_endpointing_ms: int | None = 300
    deepgram_vad_events: bool = True

    deepgram_audio_queue_maxsize: int = 200

    sample_rate: int = 16_000
    channels: int = 1
    sample_width_bytes: int = 2
    chunk_ms: int = 100
    audio_input_device: int | str | None = None

    ws_host: str = "0.0.0.0"
    ws_port: int = 8765
    ws_path: str = "/ws"
    ws_per_client_queue: int = 100

    out_dir: Path = Path("recordings")
    audio_filename_prefix: str = "mic"

    log_level: str = "INFO"

    send_interim: bool = False

    def deepgram_query_params(self) -> dict[str, Any]:
        params: dict[str, Any] = {
            "model": self.deepgram_model,
            "encoding": "linear16",
            "sample_rate": self.sample_rate,
            "channels": self.channels,
            "punctuate": str(self.deepgram_punctuate).lower(),
            "smart_format": str(self.deepgram_smart_format).lower(),
            "interim_results": str(self.deepgram_interim_results).lower(),
            "vad_events": str(self.deepgram_vad_events).lower(),
        }
        if self.deepgram_language:
            params["language"] = self.deepgram_language
        if self.deepgram_endpointing_ms is not None:
            params["endpointing"] = self.deepgram_endpointing_ms
        return params


def load_settings() -> Settings:
    _load_dotenv()

    api_key = os.getenv("DEEPGRAM_API_KEY")
    if not api_key:
        raise RuntimeError(
            "DEEPGRAM_API_KEY is required. Create a Deepgram API key and set it as an environment variable."
        )

    endpointing_env = _env_optional_str("DEEPGRAM_ENDPOINTING_MS")
    endpointing_ms = None if endpointing_env is None else int(endpointing_env)

    return Settings(
        deepgram_api_key=api_key,
        deepgram_url=_env_str("DEEPGRAM_URL", "wss://api.deepgram.com/v1/listen"),
        deepgram_model=_env_str("DEEPGRAM_MODEL", "nova-2"),
        deepgram_language=_env_optional_str("DEEPGRAM_LANGUAGE"),
        deepgram_punctuate=_env_bool("DEEPGRAM_PUNCTUATE", True),
        deepgram_smart_format=_env_bool("DEEPGRAM_SMART_FORMAT", True),
        deepgram_interim_results=_env_bool("DEEPGRAM_INTERIM_RESULTS", True),
        deepgram_endpointing_ms=endpointing_ms,
        deepgram_vad_events=_env_bool("DEEPGRAM_VAD_EVENTS", True),
        deepgram_audio_queue_maxsize=_env_int("DEEPGRAM_AUDIO_QUEUE_MAXSIZE", 200),
        sample_rate=_env_int("SAMPLE_RATE", 16_000),
        channels=_env_int("CHANNELS", 1),
        chunk_ms=_env_int("CHUNK_MS", 100),
        audio_input_device=_env_device("AUDIO_INPUT_DEVICE"),
        ws_host=_env_str("WS_HOST", "0.0.0.0"),
        ws_port=_env_int("WS_PORT", 8765),
        ws_path=_env_str("WS_PATH", "/ws"),
        ws_per_client_queue=_env_int("WS_PER_CLIENT_QUEUE", 100),
        out_dir=_env_path("OUT_DIR", Path("recordings")),
        audio_filename_prefix=_env_str("AUDIO_FILENAME_PREFIX", "mic"),
        log_level=_env_str("LOG_LEVEL", "INFO"),
        send_interim=_env_bool("SEND_INTERIM", False),
    )
