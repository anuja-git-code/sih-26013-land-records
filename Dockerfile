# Single-container image for Render (or any Docker host).
# Stage 1 builds the React dashboard. Stage 2 runs FastAPI, which serves the
# built dashboard and the /api routes on one port: the PORT env var if the host
# sets it (Render does), otherwise 8000.

FROM node:20-alpine AS ui

WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/index.html frontend/vite.config.js ./
COPY frontend/src ./src
RUN npm run build


FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000

WORKDIR /srv

RUN apt-get update && \
    apt-get install -y --no-install-recommends libexpat1 && \
    rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# The backend resolves the project root two levels above the package
# (backend/app/store.py -> root), so keep the repo layout under /srv:
# /srv/backend/app, /srv/data/sample and /srv/frontend/dist.
COPY backend/app ./backend/app
COPY data/sample ./data/sample
COPY --from=ui /ui/dist ./frontend/dist

EXPOSE 8000

# Single worker keeps memory low on small free instances. The host may send
# requests to any path, so let uvicorn bind all interfaces and use $PORT.
CMD ["sh", "-c", "exec uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
