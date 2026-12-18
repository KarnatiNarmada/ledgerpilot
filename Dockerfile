# The LedgerPilot API as a container, for Google Cloud Run.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv

# Dependencies first, so Docker can reuse this layer when only the code changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY migrations ./migrations
COPY alembic.ini .

# Run as a normal user, not root.
RUN useradd --create-home appuser && mkdir -p data/uploads && chown -R appuser /srv
USER appuser

# Cloud Run tells the container which port to listen on in $PORT.
# Migrations run first, so the database schema is always up to date before the API starts.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.api:app --host 0.0.0.0 --port ${PORT:-8080}"]
