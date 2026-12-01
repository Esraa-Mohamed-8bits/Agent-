# Sira AI: one image that serves the API, the WebSocket and the built React UI.
#
#   docker build -t sira-ai .
#   docker run --env-file .env -p 8000:8000 sira-ai
#
# Secrets are never baked into the image: pass them at run time (--env-file / compose).

# ---- 1. Frontend build ------------------------------------------------------
FROM node:22-bookworm-slim AS frontend
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# The prebuild step copies the evaluation sentences for /recorder.html.
COPY evaluation/datasets/testset.json /src/evaluation/datasets/testset.json
RUN npm run build

# ---- 2. Python runtime ------------------------------------------------------
FROM python:3.12-slim-bookworm AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
# ffmpeg converts the free TTS voice's MP3 stream to PCM.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --uid 10001 sira
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install -r requirements.txt
COPY backend/app ./app
COPY --from=frontend /src/frontend/dist /app/frontend/dist

ENV FRONTEND_DIST=/app/frontend/dist \
    DATABASE_PATH=/app/data/sira.sqlite3
# backend/data (the default relative DATABASE_PATH, also in .env.example) points at the
# volume, so a .env copied from .env.example still stores data there and stays writable.
# Writable by any user id as well: hosts such as Hugging Face Spaces run the
# container under their own uid instead of the image's user.
RUN mkdir -p /app/data && chown -R sira:sira /app/data && chmod 1777 /app/data \
    && ln -s /app/data /app/backend/data
USER sira
VOLUME ["/app/data"]
EXPOSE 8000

# ProxyHandler({}): a proxy set in the environment must not intercept the local probe.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os,urllib.request as u,sys; o=u.build_opener(u.ProxyHandler({})); sys.exit(o.open('http://127.0.0.1:%s/health' % os.environ.get('PORT','8000'), timeout=4).status != 200)"

# PORT is set by some hosts (Render, Railway, Cloud Run); 8000 otherwise.
ENV PORT=8000
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port \"$PORT\" --proxy-headers --forwarded-allow-ips='*'"]
