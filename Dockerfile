# Damascus — runs the full self-improvement loop offline, no GPU or network.
FROM python:3.11-slim

# `make` drives every entrypoint (setup / mock-loop / loop / dashboard).
RUN apt-get update \
    && apt-get install -y --no-install-recommends make \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Create the project virtualenv that the Makefile / loop.sh expect
# (`make mock-loop` runs .venv/bin/python). Copy only the deps manifest and the
# Makefile first so this layer caches across source edits.
COPY requirements.txt Makefile ./
RUN make setup

# Copy the rest of the repo (the host .venv is excluded via .dockerignore).
COPY . .

# Deterministic offline run: `docker run <image>` needs no GPU and no network.
ENV MOCK_MODEL=1
CMD ["make", "mock-loop"]
