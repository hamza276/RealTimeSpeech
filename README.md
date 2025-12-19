# Real-Time Speech Stream Processor (Deepgram)

**Python 3.13.1** application that:

- Records microphone audio continuously to a WAV file
- Streams audio to Deepgram for live speech-to-text
- Broadcasts transcript events over a local WebSocket server for any JS client
- Includes a modern, responsive JavaScript client with live UI

![Running code](Running-code.png)

## Architecture

**Concurrency model:** `asyncio` + threads

- **Thread (microphone):** captures PCM (`linear16`) audio from the microphone into queues
- **Thread (WAV writer):** writes audio to disk continuously
- **Async task (Deepgram):** streams audio to Deepgram WebSocket + receives transcript events
- **Async task (WS server):** broadcasts transcript events to all connected WebSocket clients

## Setup

### 1) Create & activate a venv (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -U pip
```

### 2) Install dependencies

```powershell
pip install -e ".[dev]"
```

### 3) Configure environment variables

Copy the example environment file and add your Deepgram API key:

```powershell
Copy-Item env.example .env
# Edit .env and add your Deepgram API key
```

Or set the key directly in PowerShell:

```powershell
$env:DEEPGRAM_API_KEY="YOUR_DEEPGRAM_KEY"
```

**Required:**
- `DEEPGRAM_API_KEY` – Get yours at [console.deepgram.com](https://console.deepgram.com/)

**Optional settings:**

| Variable | Default | Description |
|----------|---------|-------------|
| `WS_HOST` | `0.0.0.0` | WebSocket server host |
| `WS_PORT` | `8765` | WebSocket server port |
| `WS_PATH` | `/ws` | WebSocket endpoint path |
| `OUT_DIR` | `recordings` | Directory for audio recordings |
| `AUDIO_INPUT_DEVICE` | (system default) | Input device index or name |
| `SEND_INTERIM` | `false` | Stream interim results to clients |
| `LOG_LEVEL` | `INFO` | Logging verbosity |

See `env.example` for the full list of supported environment variables.

## Run

Start the Python server:

```powershell
speech-stream-processor
```

Open the JS client:

- Open `web/client.html` in a browser (it connects to `ws://localhost:8765/ws`).

## Message format

The server broadcasts JSON messages like:

```json
{"type":"transcript","text":"hello world","is_final":true,"confidence":0.98,"start":0.0,"duration":1.2,"received_at":"2025-01-01T00:00:00+00:00"}
```

## JavaScript Client Features

The web client (`web/client.html`) includes:

- **Live interim results** – See words as they're being spoken
- **Final transcript history** – Timestamped transcript segments
- **Connection status** – Visual indicator with auto-reconnect
- **Audio visualizer** – Animated bars showing active listening
- **Latency display** – Real-time latency monitoring
- **Segment counter** – Track number of transcribed segments
- **Configurable WebSocket URL** – Click the URL in footer to change

## Docker

Build and run with Docker:

```powershell
docker build -t speech-stream-processor .
docker run -e DEEPGRAM_API_KEY="your_key" -p 8765:8765 speech-stream-processor
```

> **Note:** Docker containers have limited microphone access. You may need to pass through audio devices depending on your OS.

## Known Limitations

- Microphone capture uses `sounddevice` (PortAudio). On some systems you may need to install PortAudio or use a supported wheel.
- Docker support is limited for microphone access (container audio input varies by OS).
- Requires Python 3.13.1 or higher.

## Tests

```powershell
python -m pytest
```

## Project Structure

```
├── src/speech_stream_processor/
│   ├── audio/          # Microphone capture & WAV recording
│   ├── broadcast/      # WebSocket broadcast hub
│   ├── deepgram/       # Deepgram STT streaming client
│   ├── server/         # WebSocket server
│   ├── config.py       # Environment configuration
│   └── app.py          # Main application orchestrator
├── web/client.html     # JavaScript client (enhanced UI)
├── tests/              # Unit tests
├── Dockerfile          # Container support
├── env.example         # Environment template
└── pyproject.toml      # Project dependencies
```
