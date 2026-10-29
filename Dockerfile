# ==============================================================================
# Production Dockerfile for AI News Aggregator
# Multi-purpose container: runs FastAPI, background APScheduler, scrapers & agents.
# ==============================================================================
FROM python:3.12-slim

# Prevent Python from writing .pyc files and enable immediate stdout flushing
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Install minimal OS dependencies for network & Postgres drivers
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies first for caching efficiency
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application source code and frontend
COPY app/ app/
COPY frontend/ frontend/

# Expose default HTTP port
EXPOSE 8000

# Start Uvicorn dynamically binding to Render's $PORT (or 8000 default)
CMD ["sh", "-c", "uvicorn app.api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

