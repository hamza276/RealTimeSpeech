FROM python:3.13-slim

WORKDIR /app
COPY pyproject.toml README.md /app/
COPY src /app/src

RUN apt-get update \
  && apt-get install -y --no-install-recommends libportaudio2 \
  && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir -e .

ENV WS_HOST=0.0.0.0
ENV WS_PORT=8765
ENV WS_PATH=/ws

EXPOSE 8765

CMD ["speech-stream-processor"]
