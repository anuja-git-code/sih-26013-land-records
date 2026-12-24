FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /srv

RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 && \
    rm -rf /var/lib/apt/lists/*

# Build context is the repository root (see docker-compose.yml).
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Keep the repo layout: the backend resolves the project root two levels above
# the package (backend/app/store.py -> /srv), so app must live at /srv/backend/app
# for /srv/data/sample to be found.
COPY backend/app ./backend/app
# The sample dataset is baked in so the demo works with no external data.
COPY data ./data

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8000"]
