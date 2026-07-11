# Damascus — runs the full self-improvement loop offline, no GPU or network.
FROM python:3.11-slim

# `make` drives every entrypoint (setup / mock-loop / loop / dashboard).
RUN apt-get update \
    && apt-get install -y --no-install-recommends make \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install deps first so the layer caches across source edits.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the repo.
COPY . .

# Deterministic offline run: `docker run <image>` needs no GPU and no network.
ENV MOCK_MODEL=1
CMD ["make", "mock-loop"]
