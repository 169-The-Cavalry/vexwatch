# Three stages:
#   base  - Python + our dependencies + our code
#   test  - base + pytest; the build FAILS if any test fails
#   app   - base, set up to run the web server (this is what gets deployed)
#
#   docker build --target test .    # run the tests
#   docker build --target app  .    # build the real thing

FROM python:3.12-slim AS base
WORKDIR /app
# Install dependencies first so Docker can reuse this layer when only code changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .


FROM base AS test
RUN pip install --no-cache-dir -r requirements-dev.txt && python -m pytest -q


FROM base AS app
# Don't run as root inside the container
RUN useradd --create-home appuser
USER appuser

# Hosting services such as Google Cloud Run tell the app which port to use
# through $PORT. On our servers it falls back to 8000.
ENV PORT=8000
EXPOSE 8000

# gunicorn is a production web server. Keep ONE worker: the cache and the
# match "watcher" live in memory and must be shared by every request.
CMD exec gunicorn --bind 0.0.0.0:$PORT --workers 1 --threads 8 --timeout 60 app:app
