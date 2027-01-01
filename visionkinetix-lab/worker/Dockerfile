# Build from the visionkinetix-lab folder:  docker build -f worker/Dockerfile .
FROM ubuntu:24.04
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-venv ffmpeg libgl1 libglib2.0-0t64 ca-certificates && rm -rf /var/lib/apt/lists/*
WORKDIR /app/worker
COPY worker/requirements.txt ./
RUN python3 -m venv /venv && /venv/bin/pip install --no-cache-dir -q -r requirements.txt
COPY sports /app/sports
COPY worker/vklab ./vklab
ENV PATH=/venv/bin:$PATH VK_MODELS=/app/models VK_DATA_DIR=/data PYTHONUNBUFFERED=1
# The player detector is downloaded and checked now, so the running analyzer only needs the database and film storage.
RUN python -m vklab models && mkdir -p /data && chown 1000:1000 /data
USER 1000:1000
ENV HOME=/tmp
STOPSIGNAL SIGTERM
CMD ["python", "-m", "vklab", "worker"]
