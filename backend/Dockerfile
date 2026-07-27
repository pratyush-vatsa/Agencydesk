FROM python:3.12-slim

WORKDIR /app

# System deps needed by some Python packages (psycopg2, pillow-adjacent, etc.)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libpq-dev curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Persisted upload storage - mounted as a volume in production so files
# survive container restarts/rebuilds.
RUN mkdir -p /app/uploads
ENV FILE_STORAGE_ROOT=/app/uploads

EXPOSE 8000

# Run migrations, then start the real server. Deliberately 1 worker -
# this is tuned for a memory-constrained shared VM (e.g. a GCP e2-micro
# Always Free instance, 1 vCPU / 1GB RAM, likely already running other
# things) where a second worker would just compete for the same single
# core and double the memory footprint for no real benefit. Bump this up
# if you're deploying to a machine with real headroom to spare.
CMD alembic upgrade head && \
    uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
