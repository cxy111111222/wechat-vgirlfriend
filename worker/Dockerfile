# Blender 4.2 LTS headless worker image (adjust base image to your registry mirror)
FROM linuxserver/blender:latest

WORKDIR /app
RUN apt-get update && apt-get install -y python3-pip && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip3 install --no-cache-dir redis rq httpx jsonschema pydantic pydantic-settings

COPY worker worker
COPY orchestrator orchestrator
COPY schema schema
COPY assets /assets
COPY blender_addons /root/.config/blender/4.2/scripts/addons

ENV BLENDER_BIN=/usr/bin/blender
ENV ASSETS_ROOT=/assets
ENV PYTHONPATH=/app

CMD ["python3", "-m", "worker.consumer"]
